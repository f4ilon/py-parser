import shutil
from pathlib import Path

from openpyxl import load_workbook

import parser as parser_module


ROOT = Path(__file__).resolve().parents[1]
TEST_DATA = ROOT / "test-data.xlsx"
TITLES = ["Цена договора", "Заключение договора", "Срок исполнения"]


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
            "Цена договора": f"{row * 1000:,},00 ₽".replace(",", " "),
            "Заключение договора": f"{row:02d}.01.2026",
            "Срок исполнения": f"01.01.2026 — 3{row % 10}.12.2026",
        }

    return expected


def make_html(values):
    items = "".join(
        f'<div class="common-text__title">{title}</div>'
        f'<div class="common-text__value">{values[title]}</div>'
        for title in TITLES
    )
    return f"<html><body>{items}</body></html>"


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

    monkeypatch.setattr(parser_module.requests, "get", fake_get)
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
        assert ws.cell(row=row, column=3).value == expected[url]["Цена договора"]
        assert ws.cell(row=row, column=4).value == expected[url]["Заключение договора"]
        assert ws.cell(row=row, column=5).value == expected[url]["Срок исполнения"]

    assert len(requests_urls) == len(expected) * len(TITLES)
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
        for column in range(3, 6):
            ws.cell(row=row, column=column).value = "done"
    wb.save(input_file)

    requests_urls = []

    def fake_get(url, *args, **kwargs):
        requests_urls.append(url)
        raise AssertionError("requests should not be called for a processed file")

    monkeypatch.setattr(parser_module.requests, "get", fake_get)

    app_module.parse(input_file)

    assert requests_urls == []
    assert (tmp_path / "output" / "test-data.xlsx").exists()
    assert not input_file.exists()
