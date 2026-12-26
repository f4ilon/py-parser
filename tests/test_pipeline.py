import shutil
from pathlib import Path

import pytest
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
        methods = ["Электронный аукцион", "Закупка у единственного поставщика"]
        expected[url] = methods[row % len(methods)]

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
        return FakeResponse(make_html(expected[url]))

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

    for row, url in enumerate(expected, start=2):
        assert ws.cell(row=row, column=2).value == url
        assert ws.cell(row=row, column=3).value == expected[url]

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
        ws.cell(row=row, column=3).value = "Электронный аукцион"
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


def test_pipeline_only_processes_pending_urls(app_module, tmp_path, monkeypatch):
    source = tmp_path / "sparse.xlsx"
    wb = Workbook()
    ws = wb.active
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
        '[settings]\nsleep_time = 0\ntitle = ["Цена договора", "Дата", "Срок исполнения", "Примечание"]',
        encoding="utf-8",
    )
    source = tmp_path / "contracts.xlsx"
    wb = Workbook()
    wb.active.append(["https://example.test", None, None, None, "Моя заметка"])
    wb.save(source)
    html = (
        "<div>Цена&nbsp;договора</div><div>208&nbsp;656,00 ₽</div>"
        "<span>Срок <b>исполнения</b></span><span>01.01.2026\n  —  31.12.2026</span>"
        "<div>Примечание</div><div>С сайта</div>"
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
    assert list(ws.values) == [
        ("https://example.test", "208 656,00 ₽", "Ошибка", "01.01.2026 — 31.12.2026", "Моя заметка")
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
    wb.active.append(["https://example.test"])
    wb.save(folder / "b.xlsx")
    monkeypatch.setattr(parser_module._session, "get", lambda *a, **kw: FakeResponse(make_html("=1+1")))
    monkeypatch.setattr(app_module.time, "sleep", lambda _: None)

    assert app_module.main() == 1
    assert list(folder.iterdir()) == [broken]
    assert previous.read_bytes() == b"old"
    value = load_workbook(previous.with_name("b (1).xlsx")).active["B1"]
    assert value.value == "=1+1"
    assert value.data_type == "s"


@pytest.mark.parametrize("setting", ['title = []', 'title = [" "]', 'sleep_time = -1', 'sleep_time = nan'])
def test_invalid_settings_rejected_before_processing(app_module, tmp_path, setting):
    other = "sleep_time = 0" if setting.startswith("title") else 'title = "Цена"'
    (tmp_path / "config.toml").write_text(f"[settings]\n{other}\n{setting}", encoding="utf-8")
    assert app_module.main() == 1
    assert not (tmp_path / "output").exists()


def test_single_title_setting(app_module, tmp_path):
    (tmp_path / "config.toml").write_text(
        '[settings]\nsleep_time = 0.5\ntitle = "Цена"', encoding="utf-8"
    )
    assert app_module.load_settings() == (["Цена"], 0.5)


def test_restart_after_interruption_skips_completed_rows(app_module, tmp_path, monkeypatch):
    source = tmp_path / "restart.xlsx"
    wb = Workbook()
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
    assert ws["B1"].value == "Аукцион"
    assert ws["B2"].value is None

    result = app_module.parse(source)
    assert calls == [urls[0], urls[1], urls[1]]
    assert load_workbook(result).active["B2"].value == "Аукцион"
