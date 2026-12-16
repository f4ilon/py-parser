from bs4 import BeautifulSoup
import hashlib
import json
import re
import sys
import time
from urllib.parse import urlsplit

import requests
import urllib3


urllib3.disable_warnings()


headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}

_session = requests.Session()
_session.headers.update(headers)


def _is_anubis_challenge(response) -> bool:
    return 'id="anubis_challenge"' in response.text


def _read_json_script(html: str, script_id: str):
    match = re.search(
        rf'<script[^>]*id="{re.escape(script_id)}"[^>]*>(.*?)</script>',
        html,
        re.DOTALL,
    )
    if not match:
        return None
    return json.loads(match.group(1))


def _solve_anubis_challenge(challenge_html: str, url: str, session):
    """Pass the Anubis proof-of-work browser check and return the page response."""
    data = _read_json_script(challenge_html, "anubis_challenge")
    if not data:
        raise ValueError("anubis_challenge data not found")

    challenge = data["challenge"]
    rules = data.get("rules", {})
    difficulty = int(challenge.get("difficulty", rules.get("difficulty", 0)))
    random_data = challenge["randomData"].encode("utf-8")
    challenge_id = challenge["id"]

    prefix = _read_json_script(challenge_html, "anubis_base_prefix") or ""
    if prefix and not prefix.startswith("/"):
        prefix = "/" + prefix
    prefix = prefix.rstrip("/")

    started = time.monotonic()
    full_bytes = difficulty // 2
    check_nibble = difficulty % 2 == 1
    zero_bytes = b"\x00" * full_bytes
    nonce = 0

    while True:
        digest = hashlib.sha256(random_data + str(nonce).encode("ascii")).digest()
        if digest[:full_bytes] == zero_bytes and (
            not check_nibble or digest[full_bytes] >> 4 == 0
        ):
            break
        nonce += 1

    elapsed_ms = int((time.monotonic() - started) * 1000)
    response_hash = digest.hex()

    parts = urlsplit(url)
    base_url = f"{parts.scheme}://{parts.netloc}"
    pass_url = f"{base_url}{prefix}/.within.website/x/cmd/anubis/api/pass-challenge"

    return session.get(
        pass_url,
        params={
            "id": challenge_id,
            "response": response_hash,
            "nonce": nonce,
            "redir": url,
            "elapsedTime": elapsed_ms,
        },
        headers=headers,
        verify=False,
        timeout=30,
    )


def _fetch_page(url: str):
    response = _session.get(url, headers=headers, verify=False, timeout=15)
    response.raise_for_status()

    if _is_anubis_challenge(response):
        response = _solve_anubis_challenge(response.text, url, _session)
        response.raise_for_status()

    response.encoding = response.apparent_encoding
    return response


def _find_title_element(soup, text_title: str):
    target_text = text_title.strip()
    for tag in soup.find_all(["div", "span"]):
        if tag.string is not None and tag.string.strip() == target_text:
            return tag
    return None


def parse_by_title(url: str, text_title: str):
    """
    Парсит страницу, находит элемент с текстом заголовка (div или span)
    и берёт текст следующего за ним элемента.
    
    Args:
        url: URL страницы для парсинга
        text_title: Текст заголовка для поиска
        
    Returns:
        Найденное значение или Ошибка
    """

    try:
        response = _fetch_page(url)
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"Ошибка при загрузке страницы: {e}", file=sys.stderr)
        return 'Ошибка'
    
    soup = BeautifulSoup(response.text, 'html.parser')

    title = _find_title_element(soup, text_title)

    try:
        target = title.find_next_sibling()
        result = target.text.lstrip().rstrip()
    except Exception as e:
        print(f"Ошибка при работе со страницой: {e}", file=sys.stderr)
        return 'Ошибка'
    
    return result


if __name__ == '__main__':
    print(parse_by_title('https://zakupki.gov.ru/epz/order/notice/notice223/common-info.html?noticeGuid=a673684b-9665-4fce-b483-b050ed4638d8&regNumber=32616128360', 'Реестровый номер извещения'))
    print(parse_by_title('https://zakupki.gov.ru/epz/order/notice/notice223/common-info.html?noticeGuid=a673684b-9665-4fce-b483-b050ed4638d8&regNumber=32616128360', 'Способ осуществления закупки'))
