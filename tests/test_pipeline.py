import shutil
from pathlib import Path

from openpyxl import load_workbook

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
