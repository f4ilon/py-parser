from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import load_workbook


def is_blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _is_url(value) -> bool:
    return isinstance(value, str) and value.strip().startswith("https://")


def _read_headers(ws):
    """Находим заголовок URL и сохраняем номера столбцов для записи результатов."""
    for row in ws.iter_rows():
        links = [
            cell for cell in row
            if isinstance(cell.value, str) and cell.value.strip().casefold() == "url"
        ]
        if not links:
            continue
        if len(links) > 1:
            raise ValueError("В строке заголовков должно быть только одно поле «url»")
        header = links[0]
        fields = {}
        for cell in row[header.column:]:
            if is_blank(cell.value):
                continue
            if not isinstance(cell.value, str) or cell.data_type in ("f", "e"):
                raise ValueError(f"В ячейке {cell.coordinate} ожидается текстовый заголовок")
            fields[cell.column] = cell.value.strip()
        if not fields:
            raise ValueError("Укажите названия полей справа от заголовка «url»")
        return header, fields
    raise ValueError("На активном листе не найден заголовок «url»")


def pending_urls(ws):
    """Для каждой ссылки возвращаем только незаполненные поля этой строки."""
    header, fields = _read_headers(ws)
    for row in range(header.row + 1, ws.max_row + 1):
        link = ws.cell(row, header.column)
        if not _is_url(link.value):
            continue
        missing = {
            col: title for col, title in fields.items() if is_blank(ws.cell(row, col).value)
        }
        if missing:
            yield link, missing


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
        link, _ = urls[0]
        return [[link.row, link.column], len(urls)]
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
