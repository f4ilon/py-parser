from bs4 import BeautifulSoup
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlsplit

import requests


class _ZakupkiAdapter(requests.adapters.HTTPAdapter):
    """Используем корневой сертификат НУЦ только для запросов к zakupki.gov.ru."""

    def send(self, request, **kwargs):
        kwargs["verify"] = str(Path(__file__).with_name("russian_trusted_root_ca.pem"))
        return super().send(request, **kwargs)


headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}

_session = requests.Session()
_session.headers.update(headers)
_session.mount("https://zakupki.gov.ru/", _ZakupkiAdapter())
_session.mount("https://zakupki.gov.ru:443/", _ZakupkiAdapter())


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
        timeout=30,
    )


def _fetch_page(url: str):
    response = _session.get(url, headers=headers, timeout=15)
    response.raise_for_status()

    if _is_anubis_challenge(response):
        response = _solve_anubis_challenge(response.text, url, _session)
        response.raise_for_status()

    response.encoding = response.apparent_encoding
    return response


def _normalize(text: str) -> str:
    return " ".join(text.split())


def parse_by_titles(url: str, titles: list[str]) -> list[str]:
    """Загружает страницу один раз и возвращает значения в порядке заголовков."""
    try:
        response = _fetch_page(url)
    except requests.exceptions.SSLError as e:
        raise RuntimeError(
            f"Ошибка TLS при подключении к {urlsplit(url).hostname}. "
            f"Книга оставлена в input для повторной обработки. {e}"
        ) from e
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"Ошибка при загрузке страницы: {e}", file=sys.stderr)
        return ["Ошибка"] * len(titles)

    soup = BeautifulSoup(response.text, "html.parser")
    keys = [_normalize(title) for title in titles]
    missing = set(keys)
    values = {}
    for tag in soup.find_all(["div", "span"]):
        key = _normalize(tag.get_text())
        if key not in missing:
            continue
        target = tag.find_next_sibling()
        if target is None:
            continue
        value = _normalize(target.get_text())
        if value:
            values[key] = value
            missing.remove(key)
            if not missing:
                break

    if missing:
        print(f"Не найдены значения для {url} — {', '.join(sorted(missing))}", file=sys.stderr)
    return [values.get(key, "Ошибка") for key in keys]


def parse_by_title(url: str, text_title: str) -> str:
    return parse_by_titles(url, [text_title])[0]


if __name__ == "__main__":
    example_url = (
        "https://zakupki.gov.ru/epz/order/notice/notice223/common-info.html"
        "?noticeGuid=a673684b-9665-4fce-b483-b050ed4638d8&regNumber=32616128360"
    )
    fields = ["Реестровый номер извещения", "Способ осуществления закупки"]
    print(*parse_by_titles(example_url, fields), sep="\n")
