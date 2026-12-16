import requests

import parser as parser_module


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
        parser_module.requests, "get", lambda *args, **kwargs: FakeResponse(html)
    )

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "208 656,00 ₽"
    assert (
        parser_module.parse_by_title("https://example.test", "Срок исполнения")
        == "01.01.2026 — 31.12.2026"
    )


def test_parse_by_title_returns_error_on_request_failure(monkeypatch):
    def fake_get(*args, **kwargs):
        raise requests.ConnectionError("network is unavailable")

    monkeypatch.setattr(parser_module.requests, "get", fake_get)

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "Ошибка"


def test_parse_by_title_returns_error_on_http_error(monkeypatch):
    monkeypatch.setattr(
        parser_module.requests,
        "get",
        lambda *args, **kwargs: FakeResponse("<html></html>", http_error=True),
    )

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "Ошибка"


def test_parse_by_title_returns_error_when_title_is_missing(monkeypatch):
    html = "<html><body><div class='common-text__title'>Другой заголовок</div></body></html>"
    monkeypatch.setattr(
        parser_module.requests, "get", lambda *args, **kwargs: FakeResponse(html)
    )

    assert parser_module.parse_by_title("https://example.test", "Цена договора") == "Ошибка"
