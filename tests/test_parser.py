import hashlib
from pathlib import Path
import ssl

import requests

import parser as parser_module


def test_zakupki_ca_is_used_only_on_exact_https_origin(monkeypatch):
    verification = []

    def fake_send(self, request, **kwargs):
        verification.append(kwargs["verify"])
        response = requests.Response()
        response.status_code = 200
        response._content = b"ok"
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", fake_send)
    with monkeypatch.context() as context:
        context.setattr(parser_module._session, "trust_env", False)
        for url in (
            "https://zakupki.gov.ru/card",
            "https://zakupki.gov.ru:443/another",
            "https://zakupki.gov.ru.example.test/",
            "https://example.test/",
        ):
            parser_module._session.get(url)
    ca_file = Path(parser_module.__file__).with_name("russian_trusted_root_ca.pem")
    assert verification == [str(ca_file), str(ca_file), True, True]
    pem = ca_file.read_text(encoding="ascii")
    assert pem.count("-----BEGIN CERTIFICATE-----") == 1
    der = ssl.PEM_cert_to_DER_cert(pem)
    assert hashlib.sha256(der).hexdigest() == (
        "d26d2d0231b7c39f92cc738512ba54103519e4405d68b5bd703e9788ca8ecf31"
    )


class FakeResponse:
    def __init__(self, text, http_error=False):
        self.text = text
        self.apparent_encoding = "utf-8"
        self.encoding = "utf-8"
        self._http_error = http_error

    def raise_for_status(self):
        if self._http_error:
            raise requests.HTTPError("HTTP error")


def test_parse_by_title_returns_next_sibling_text(monkeypatch):
    html = (
        "<html><body>"
        '<div class="common-text__title">Цена договора</div>'
        '<div class="common-text__value"> 208 656,00 ₽ </div>'
        '<div class="common-text__title">Срок исполнения</div>'
        '<div class="common-text__value">01.01.2026 — 31.12.2026</div>'
        "</body></html>"
    )
    monkeypatch.setattr(
        parser_module._session, "get", lambda *args, **kwargs: FakeResponse(html)
    )

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "208 656,00 ₽"
    assert (
        parser_module.parse_by_title("https://example.test", "Срок исполнения")
        == "01.01.2026 — 31.12.2026"
    )


def test_parse_by_title_finds_span_section_title(monkeypatch):
    html = (
        "<html><body>"
        '<section class="blockInfo__section">'
        '<span class="section__title">Способ закупки</span>'
        '<span class="section__info">'
        "Закупка у единственного поставщика (подрядчика, исполнителя)"
        "</span>"
        "</section>"
        "</body></html>"
    )
    monkeypatch.setattr(
        parser_module._session, "get", lambda *args, **kwargs: FakeResponse(html)
    )

    assert (
        parser_module.parse_by_title("https://example.test", "Способ закупки")
        == "Закупка у единственного поставщика (подрядчика, исполнителя)"
    )


def test_parse_by_title_returns_error_on_request_failure(monkeypatch):
    def fake_get(*args, **kwargs):
        raise requests.ConnectionError("network is unavailable")

    monkeypatch.setattr(parser_module._session, "get", fake_get)

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "Ошибка"


def test_parse_by_title_returns_error_on_http_error(monkeypatch):
    monkeypatch.setattr(
        parser_module._session,
        "get",
        lambda *args, **kwargs: FakeResponse("<html></html>", http_error=True),
    )

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "Ошибка"


def test_parse_by_title_returns_error_when_title_is_missing(monkeypatch):
    html = "<html><body><div class='common-text__title'>Другой заголовок</div></body></html>"
    monkeypatch.setattr(
        parser_module._session, "get", lambda *args, **kwargs: FakeResponse(html)
    )

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "Ошибка"


def test_parse_by_titles_handles_empty_values_and_reordered_titles(monkeypatch):
    html = (
        '<div class="common-text__title">Цена</div><div class="common-text__value">  </div>'
        '<span class="section__title">Дата</span><span class="section__info">01.01.2026</span>'
        '<div class="common-text__title">Срок</div>'
    )
    monkeypatch.setattr(parser_module._session, "get", lambda *a, **kw: FakeResponse(html))
    assert parser_module.parse_by_titles(
        "https://example.test", ["Срок", "Дата", "Цена", "Дата"]
    ) == ["Ошибка", "01.01.2026", "Ошибка", "01.01.2026"]


def test_failed_request_returns_one_error_per_title(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        raise requests.Timeout()

    monkeypatch.setattr(parser_module._session, "get", fake_get)
    assert parser_module.parse_by_titles("https://example.test", ["Цена", "Дата"]) == [
        "Ошибка", "Ошибка"
    ]
    assert calls == ["https://example.test"]


DOCUMENT_HEADER = """
<div class="header-grey-light text-cap-micro text-uppercase">
  <div class="row pt-3 pb-3 b-top b-bottom">
    <div class="col-5">Наименование документа</div>
    <div class="col-3">Наименование протокола закупки</div>
    <div class="col-2">Дата документа</div>
    <div class="col-2">Номер документа</div>
  </div>
</div>
"""
DOCUMENT_ROW = """
<div class="row bt-4 pb-4 pt-4 text-base-mid b-bottom">
  <div class="col-5 table_info">Протокол, составленный по результатам закупки</div>
  <div class="col-3 table_info"> &nbsp; </div>
  <div class="col-2 table_info">11.11.2025<span class="timeZoneName">(МСК+7)</span></div>
  <div class="col-2 table_info"></div>
</div>
"""


def test_document_table_preserves_empty_cells_and_excel_order(monkeypatch):
    html = "<section>" + DOCUMENT_HEADER + DOCUMENT_ROW + "</section>"
    monkeypatch.setattr(parser_module, "_fetch_page", lambda url: FakeResponse(html))
    assert parser_module.parse_by_titles("https://example.test", [
        "Дата документа", "Наименование документа", "НОМЕР ДОКУМЕНТА",
        "Наименование протокола закупки", "Дата документа",
    ]) == [
        "11.11.2025 (МСК+7)", "Протокол, составленный по результатам закупки",
        "—", "—", "11.11.2025 (МСК+7)",
    ]


def test_document_rows_stay_aligned_and_do_not_include_other_tables(monkeypatch):
    second = """
    <div class="row">
      <div class="table_info"><a>Решение</a></div>
      <div class="table_info">Итоговый протокол</div>
      <div class="table_info">12.11.2025</div>
      <div class="table_info">001</div>
    </div>
    """
    html = "<section>" + DOCUMENT_HEADER + DOCUMENT_ROW + second + "</section>"
    html += "<section>" + DOCUMENT_HEADER + second + "</section>"
    monkeypatch.setattr(parser_module, "_fetch_page", lambda url: FakeResponse(html))
    assert parser_module.parse_by_titles("https://example.test", [
        "Номер документа", "Наименование протокола закупки", "Дата документа",
    ]) == ["—\n001", "—\nИтоговый протокол", "11.11.2025 (МСК+7)\n12.11.2025"]


def test_empty_document_table_does_not_return_neighboring_header(monkeypatch):
    html = ("<section>" + DOCUMENT_HEADER + "</section>"
            '<div class="price-block__title">Цена</div><div class="price-block__value">100 ₽</div>')
    monkeypatch.setattr(parser_module, "_fetch_page", lambda url: FakeResponse(html))
    assert parser_module.parse_by_titles(
        "https://example.test", ["Наименование документа", "Цена"]
    ) == ["Ошибка", "100 ₽"]


def test_missing_documents_message_is_scoped_to_the_correct_section(monkeypatch):
    html = """
    <h2 class="blockInfo__title">Основание для заключения договора</h2>
    <div class="blockInfo__section"><section class="blockInfo__section section">
      <span class="section__title">Сведения отсутствуют</span>
    </section></div>
    <div class="rightBlock__tittle">Цена договора</div><div class="rightBlock__price">100 ₽</div>
    """
    monkeypatch.setattr(parser_module, "_fetch_page", lambda url: FakeResponse(html))
    fields = ["Наименование документа", "Наименование протокола закупки",
              "Дата документа", "Номер документа", "Цена договора", "Другое"]
    assert parser_module.parse_by_titles("https://example.test", fields) == (
        ["Сведения отсутствуют"] * 4 + ["100 ₽", "Ошибка"]
    )
    html = html.replace("Основание для заключения договора", "Другой раздел")
    assert parser_module.parse_by_title("https://example.test", "Дата документа") == "Ошибка"


def test_parse_by_title_passes_anubis_challenge(monkeypatch):
    challenge_html = (
        "<html><head>"
        '<script id="anubis_challenge" type="application/json">'
        '{"rules":{"algorithm":"fast","difficulty":2},'
        '"challenge":{"id":"challenge-1","randomData":"test-random-data","difficulty":2}}'
        "</script>"
        '<script id="anubis_base_prefix" type="application/json">""</script>'
        "</head><body>Проверка браузера</body></html>"
    )
    actual_html = (
        "<html><body>"
        '<div class="common-text__title">Способ закупки</div>'
        '<div class="common-text__value">Электронный аукцион</div>'
        "</body></html>"
    )
    calls = []

    def fake_get(url, params=None, **kwargs):
        calls.append((url, params))
        if params is None:
            return FakeResponse(challenge_html)
        return FakeResponse(actual_html)

    monkeypatch.setattr(parser_module._session, "get", fake_get)

    assert (
        parser_module.parse_by_title("https://zakupki.gov.ru/page?x=1", "Способ закупки")
        == "Электронный аукцион"
    )

    assert len(calls) == 2
    pass_url, params = calls[1]
    assert pass_url == "https://zakupki.gov.ru/.within.website/x/cmd/anubis/api/pass-challenge"
    assert params["id"] == "challenge-1"
    assert params["redir"] == "https://zakupki.gov.ru/page?x=1"
    assert params["nonce"] >= 0
    assert len(params["response"]) == 64
    assert params["response"].startswith("00")
