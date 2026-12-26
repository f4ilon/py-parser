from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import load_workbook


def is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _is_url(value) -> bool:
    return isinstance(value, str) and value.strip().startswith("https://")


def _first_url(ws):
    for row in ws.iter_rows():
        for cell in row:
            if _is_url(cell.value):
                return cell
    return None


def pending_urls(ws):
    """Ищем столбец по первой ссылке, даже если эта строка уже обработана."""
    first = _first_url(ws)
    if first is None:
        return
    col = first.column
    for link, result in ws.iter_rows(min_row=first.row, min_col=col, max_col=col + 1):
        if _is_url(link.value) and is_blank(result.value):
            yield link.row, col, link.value.strip()


def save_workbook(wb, path: Path):
    """Заменяем исходный файл только после успешной записи всей книги."""
    with NamedTemporaryFile(dir=path.parent, prefix="~$", suffix=".xlsx", delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        wb.save(temp_path)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def xlsx_info(input_file: str | Path):
    wb = load_workbook(input_file)
    try:
        urls = list(pending_urls(wb.active))
        if not urls:
            return [[0, 0], 0]
        row, col, _ = urls[0]
        return [[row, col], len(urls)]
    finally:
        wb.close()


def save_cell(input_file: str | Path, cell: list[int], value: str):
    wb = load_workbook(input_file)
    try:
        wb.active.cell(row=cell[0], column=cell[1] + 1).value = value
        save_workbook(wb, Path(input_file))
    finally:
        wb.close()


def cell_value(input_file: str | Path, cell: list[int]):
    wb = load_workbook(input_file)
    try:
        return wb.active.cell(row=cell[0], column=cell[1]).value
    finally:
        wb.close()
