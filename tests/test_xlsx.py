import shutil
from pathlib import Path

import pytest
from openpyxl import load_workbook

from xlsx import cell_value, save_cell, save_workbook, xlsx_info


ROOT = Path(__file__).resolve().parents[1]
TEST_DATA = ROOT / "test-data.xlsx"


def test_xlsx_info_finds_unfilled_urls_in_test_data():
    assert xlsx_info(TEST_DATA) == [[2, 2], 10]


def test_xlsx_info_returns_zero_when_file_is_fully_processed(tmp_path):
    file_path = tmp_path / "filled.xlsx"
    shutil.copyfile(TEST_DATA, file_path)

    wb = load_workbook(file_path)
    ws = wb.active
    for row in range(2, ws.max_row + 1):
        for column in range(3, ws.max_column + 1):
            ws.cell(row=row, column=column).value = "value"
    wb.save(file_path)

    assert xlsx_info(file_path) == [[0, 0], 0]


def test_cell_value_and_save_cell(tmp_path):
    file_path = tmp_path / "copy.xlsx"
    shutil.copyfile(TEST_DATA, file_path)

    url = cell_value(file_path, [2, 2])
    assert isinstance(url, str)
    assert url.startswith("https://")

    save_cell(file_path, [2, 2], "208 656,00 ₽")

    wb = load_workbook(file_path)
    ws = wb.active
    assert ws.cell(row=2, column=3).value == "208 656,00 ₽"


def test_failed_save_keeps_original_and_cleans_up(tmp_path, monkeypatch):
    source = tmp_path / "input.xlsx"
    shutil.copyfile(TEST_DATA, source)
    wb = load_workbook(source)

    def failed_save(path):
        path.write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(wb, "save", failed_save)
    with pytest.raises(OSError, match="disk full"):
        save_workbook(wb, source)
    assert source.read_bytes() == TEST_DATA.read_bytes()
    assert list(tmp_path.iterdir()) == [source]
