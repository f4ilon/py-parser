from datetime import datetime
import shutil
from pathlib import Path

import pytest
import requests
from openpyxl import Workbook, load_workbook

import parser as parser_module


ROOT = Path(__file__).resolve().parents[1]
TEST_DATA = ROOT / "test-data.xlsx"
TITLE = "Способ закупки"


class FakeResponse:
    def __init__(self, text):
        self.text = text
        self.apparent_encoding = "utf-8"
        self.encoding = "utf-8"

    def raise_for_status(self):
        return None


def make_expected_values():
    wb = load_workbook(TEST_DATA)
    ws = wb.active
    expected = {}

    for row in range(2, ws.max_row + 1):
        url = ws.cell(row=row, column=2).value
        expected[url] = {
            "Цена договора": f"{row} 000 ₽",
            "Заключение договора": f"{row:02}.01.2026",
            "Срок исполнения": "31.12.2026",
            "Наименование документа": "Протокол, составленный по результатам закупки",
            "Наименование протокола закупки": "—",
            "Дата документа": f"{row:02}.01.2026 (МСК+7)",
            "Номер документа": f"№ {row}",
        }

    return expected


def make_html(value):
    return (
        "<html><body>"
        '<section class="blockInfo__section">'
        f'<span class="section__title">{TITLE}</span>'
        f'<span class="section__info">{value}</span>'
        "</section>"
        "</body></html>"
    )


def test_pipeline_processes_test_data_and_moves_result(app_module, tmp_path, monkeypatch):
    expected = make_expected_values()
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    input_file = input_dir / "test-data.xlsx"
    shutil.copyfile(TEST_DATA, input_file)

    requests_urls = []
    sleeps = []

    def fake_get(url, *args, **kwargs):
        requests_urls.append(url)
        fields = list(expected[url].items())
        ordinary = "".join(
            f'<div class="rightBlock__tittle">{k}</div><div class="rightBlock__text">{v}</div>'
            for k, v in fields[:3]
        )
        labels = "".join(f"<div>{k}</div>" for k, _ in fields[3:])
        cells = "".join(
            f'<div class="table_info">{v if v != "—" else ""}</div>'
            for _, v in fields[3:]
        )
        return FakeResponse(
            ordinary
            + f'<section><div class="header-grey-light"><div class="row">{labels}</div></div>'
            + f'<div class="row">{cells}</div></section>'
        )

    monkeypatch.setattr(parser_module._session, "get", fake_get)
    monkeypatch.setattr(app_module.time, "sleep", lambda seconds: sleeps.append(seconds))

    app_module.parse(input_file)

    output_file = tmp_path / "output" / "test-data.xlsx"
    assert output_file.exists()
    assert not input_file.exists()

    wb = load_workbook(output_file)
    ws = wb.active
    assert ws.max_row == 11

    urls = [ws.cell(row=row, column=2).value for row in range(2, 12)]
    assert urls == list(expected)

    headers = next(load_workbook(TEST_DATA).active.values)
    assert next(ws.values) == headers
    for row, url in enumerate(expected, start=2):
        assert ws.cell(row=row, column=2).value == url
        saved = dict(zip(headers[2:], (c.value for c in ws[row][2:]), strict=True))
        assert saved == {
            **expected[url],
            "Цена договора": row * 1000,
            "Заключение договора": datetime(2026, 1, row),
        }

    assert len(requests_urls) == len(expected)
    assert sleeps == [5] * len(expected)


def test_pipeline_moves_already_processed_file_without_requests(
    app_module, tmp_path, monkeypatch
):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    input_file = input_dir / "test-data.xlsx"
    shutil.copyfile(TEST_DATA, input_file)

    wb = load_workbook(input_file)
    ws = wb.active
    for row in range(2, ws.max_row + 1):
        for col in range(3, ws.max_column + 1):
            ws.cell(row=row, column=col).value = "Готово"
    wb.save(input_file)

    requests_urls = []

    def fake_get(url, *args, **kwargs):
        requests_urls.append(url)
        raise AssertionError("requests should not be called for a processed file")

    monkeypatch.setattr(parser_module._session, "get", fake_get)

    app_module.parse(input_file)

    assert requests_urls == []
    assert (tmp_path / "output" / "test-data.xlsx").exists()
    assert not input_file.exists()


def test_multiple_documents_share_one_excel_row(app_module, tmp_path, monkeypatch):
    source = tmp_path / "documents.xlsx"
    wb = Workbook()
    wb.active.append(["url", "Номер документа", "Дата документа"])
    wb.active.append(["https://example.test/card"])
    wb.save(source)
    html = """
    <section>
      <div class="header-grey-light"><div class="row">
        <div>Дата документа</div><div>Номер документа</div>
      </div></div>
      <div class="row"><div class="table_info">11.11.2025</div><div class="table_info"></div></div>
      <div class="row"><div class="table_info">12.11.2025</div><div class="table_info">002</div></div>
    </section>
    """
    monkeypatch.setattr(parser_module, "_fetch_page", lambda url: FakeResponse(html))
    result = app_module.parse(source, delay=0)
    sheet = load_workbook(result).active
    assert sheet.max_row == 2
    assert sheet["B2"].value == "—\n002"
    assert sheet["C2"].value == "11.11.2025\n12.11.2025"
    assert sheet["B2"].alignment.wrap_text and sheet["C2"].alignment.wrap_text


def test_pipeline_only_processes_pending_urls(app_module, tmp_path, monkeypatch):
    source = tmp_path / "sparse.xlsx"
    wb = Workbook()
    ws = wb.active
    ws["G1"] = " URL "
    ws["H1"] = TITLE
    ws["G2"] = " https://example.test/first "
    ws["G4"] = "Итого"
    ws["G5"] = "https://example.test/done"
    ws["H5"] = 0
    ws["G6"] = "https://example.test/last"
    ws["G7"] = "https://example.test/saved"
    ws["H7"] = "Готово"
    wb.save(source)
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return FakeResponse(make_html("Аукцион"))

    monkeypatch.setattr(parser_module._session, "get", fake_get)
    monkeypatch.setattr(app_module.time, "sleep", lambda _: None)
    app_module.parse(source)

    ws = load_workbook(tmp_path / "output" / source.name).active
    assert calls == ["https://example.test/first", "https://example.test/last"]
    assert ws["H2"].value == ws["H6"].value == "Аукцион"
    assert ws["H3"].value is None and ws["H4"].value is None
    assert ws["H5"].value == 0
    assert ws["H7"].value == "Готово"


def test_pipeline_reads_all_titles_once_and_preserves_existing_cells(
    app_module, tmp_path, monkeypatch
):
    (tmp_path / "config.toml").write_text(
        '[settings]\nsleep_time = 0\ntitle = ["Устаревшее поле"]',
        encoding="utf-8",
    )
    source = tmp_path / "contracts.xlsx"
    wb = Workbook()
    wb.active.append(["url", "Цена договора", "Дата", "Срок исполнения", "Примечание"])
    wb.active.append(["https://example.test", None, None, None, "Моя заметка"])
    wb.save(source)
    html = (
        '<div class="rightBlock__tittle">Цена&nbsp;договора</div>'
        '<div class="rightBlock__price">208&nbsp;656,00 ₽</div>'
        '<span class="section__title">Срок <b>исполнения</b></span>'
        '<span class="section__info">01.01.2026\n  —  31.12.2026</span>'
        '<div class="common-text__title">Примечание</div><div class="common-text__value">С сайта</div>'
    )
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        return FakeResponse(html)

    monkeypatch.setattr(parser_module._session, "get", fake_get)
    monkeypatch.setattr(app_module.time, "sleep", lambda _: None)
    app_module.parse(source)
    assert calls == ["https://example.test"]
    ws = load_workbook(tmp_path / "output" / source.name).active
    assert list(ws.values)[1:] == [
        ("https://example.test", 208656, "Ошибка", "01.01.2026 — 31.12.2026", "Моя заметка")
    ]


def test_queue_keeps_broken_file_and_avoids_overwriting_output(app_module, tmp_path, monkeypatch):
    folder = tmp_path / "input"
    folder.mkdir()
    broken = folder / "a.xlsx"
    broken.write_bytes(b"broken")
    previous = tmp_path / "output" / "b.xlsx"
    previous.parent.mkdir()
    previous.write_bytes(b"old")
    wb = Workbook()
    wb.active.append(["url", TITLE])
    wb.active.append(["https://example.test"])
    wb.save(folder / "b.xlsx")
    monkeypatch.setattr(parser_module._session, "get", lambda *a, **kw: FakeResponse(make_html("=1+1")))
    monkeypatch.setattr(app_module.time, "sleep", lambda _: None)

    assert app_module.main() == 1
    assert list(folder.iterdir()) == [broken]
    assert previous.read_bytes() == b"old"
    value = load_workbook(previous.with_name("b (1).xlsx")).active["B2"]
    assert value.value == "=1+1"
    assert value.data_type == "s"


@pytest.mark.parametrize("setting", ["sleep_time = false", "sleep_time = -1", "sleep_time = nan"])
def test_invalid_settings_rejected_before_processing(app_module, tmp_path, setting):
    (tmp_path / "config.toml").write_text(f"[settings]\n{setting}", encoding="utf-8")
    assert app_module.main() == 1
    assert not (tmp_path / "output").exists()


def test_delay_without_title_setting(app_module, tmp_path):
    (tmp_path / "config.toml").write_text(
        '[settings]\nsleep_time = 0.5', encoding="utf-8"
    )
    assert app_module.load_delay() == 0.5


def test_restart_after_interruption_skips_completed_rows(app_module, tmp_path, monkeypatch):
    source = tmp_path / "restart.xlsx"
    wb = Workbook()
    wb.active.append(["url", TITLE])
    urls = ["https://example.test/1", "https://example.test/2"]
    for url in urls:
        wb.active.append([url])
    wb.save(source)
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return FakeResponse(make_html("Аукцион"))

    monkeypatch.setattr(parser_module._session, "get", fake_get)
    monkeypatch.setattr(app_module.time, "sleep", lambda _: None)
    with pytest.raises(KeyboardInterrupt):
        app_module.parse(source)
    ws = load_workbook(source).active
    assert ws["B2"].value == "Аукцион"
    assert ws["B3"].value is None

    result = app_module.parse(source)
    assert calls == [urls[0], urls[1], urls[1]]
    assert load_workbook(result).active["B3"].value == "Аукцион"


def test_tls_failure_keeps_file_for_retry(app_module, tmp_path, monkeypatch, capsys):
    folder = tmp_path / "input"
    folder.mkdir()
    path = folder / "test-data.xlsx"
    shutil.copyfile(TEST_DATA, path)
    calls = []

    def fail_tls(url, **kwargs):
        calls.append(url)
        raise requests.exceptions.SSLError("CERTIFICATE_VERIFY_FAILED")

    monkeypatch.setattr(parser_module._session, "get", fail_tls)
    monkeypatch.setattr(app_module.time, "sleep", lambda _: pytest.fail("unexpected delay"))
    assert app_module.main() == 1
    assert len(calls) == 1
    assert "Ошибка TLS" in capsys.readouterr().err
    assert path.read_bytes() == TEST_DATA.read_bytes()
    assert not (tmp_path / "output" / path.name).exists()


def test_queue_reads_each_header_and_only_requests_missing_fields(app_module, tmp_path, monkeypatch):
    folder = tmp_path / "input"
    folder.mkdir()
    first = Workbook()
    first.active.append(["Отчёт за год"])
    first.active.append(["Сайт", "ID", "Url", "Цена", None, "  Срок  ", "Дата"])
    first.active.append(["https://other.test", 5, "https://example.test/1", 0, "Заметка"])
    first.save(folder / "a.xlsx")
    second = Workbook()
    second.active.append(["url", "Дата", "Цена"])
    second.active.append(["https://example.test/2"])
    second.save(folder / "b.xlsx")
    calls = []

    def fake_parse(url, fields):
        calls.append((url, fields))
        return [f"Значение {field}" for field in fields]

    monkeypatch.setattr(app_module, "parse_by_titles", fake_parse)
    monkeypatch.setattr(app_module.time, "sleep", lambda _: None)
    assert app_module.main() == 0
    assert calls == [
        ("https://example.test/1", ["Срок", "Дата"]),
        ("https://example.test/2", ["Дата", "Цена"]),
    ]
    assert list(load_workbook("output/a.xlsx").active.values)[2] == (
        "https://other.test", 5, "https://example.test/1", 0, "Заметка", "Значение Срок", "Значение Дата"
    )
    assert list(load_workbook("output/b.xlsx").active.values)[1] == (
        "https://example.test/2", "Значение Дата", "Значение Цена"
    )


@pytest.mark.parametrize("headers", [
    ["ID", "Ссылка", "Цена"], ["ID", "url"], ["url", "  "], ["url", 123], ["URL", "url", "Цена"]
])
def test_invalid_headers_leave_file_in_input(app_module, tmp_path, monkeypatch, headers):
    folder = tmp_path / "input"
    folder.mkdir()
    path = folder / "invalid.xlsx"
    wb = Workbook()
    wb.active.append(headers)
    wb.active.append(["https://example.test", "https://another.test"])
    wb.save(path)
    original = path.read_bytes()
    monkeypatch.setattr(app_module, "parse_by_titles", lambda *_: pytest.fail("unexpected request"))
    assert app_module.main() == 1
    assert path.read_bytes() == original
    assert not (tmp_path / "output" / path.name).exists()
