import shutil
from pathlib import Path

from openpyxl import load_workbook

from xlsx import cell_value, save_cell, xlsx_info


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
        for column in range(3, 6):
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
