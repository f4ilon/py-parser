from copy import copy
import math
from pathlib import Path
import sys
import time
import tomllib

from openpyxl import load_workbook
from tqdm import tqdm

from fs import get_xlsx, move_to_output
from parser import parse_by_titles
from xlsx import pending_urls, save_workbook


def load_delay() -> float:
    with open("config.toml", "rb") as f:
        settings = tomllib.load(f).get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Отсутствует раздел [settings]")

    delay = settings.get("sleep_time")
    if type(delay) not in (int, float) or not math.isfinite(delay) or delay < 0:
        raise ValueError("sleep_time должен быть неотрицательным числом")
    return delay


def parse(input_file: Path, delay: float | None = None) -> Path:
    if delay is None:
        delay = load_delay()
    wb = load_workbook(input_file)
    errors = 0
    try:
        ws = wb.active
        urls = list(pending_urls(ws))
        if not urls:
            print(f"Файл {input_file.name} уже обработан")
        else:
            for link, fields in tqdm(urls, desc=f"Обработка файла {input_file.name}", unit="URL"):
                values = parse_by_titles(link.value.strip(), list(fields.values()))
                for col, value in zip(fields, values, strict=True):
                    cell = ws.cell(link.row, col)
                    # Текст со страницы может начинаться с "=".
                    cell.value = value
                    cell.data_type = "s"
                    if "\n" in value:
                        alignment = copy(cell.alignment)
                        alignment.wrap_text = True
                        cell.alignment = alignment
                    if value == "Ошибка":
                        errors += 1
                save_workbook(wb, input_file)
                time.sleep(delay)
    finally:
        wb.close()

    if errors:
        print(f"{input_file.name} — ячеек с ошибками {errors}", file=sys.stderr)
    return move_to_output(input_file)


def main() -> int:
    try:
        delay = load_delay()
    except (OSError, ValueError) as error:
        print(f"Ошибка в config.toml — {error}", file=sys.stderr)
        return 1

    try:
        queue = get_xlsx("input")
    except OSError as error:
        print(f"Не удалось открыть папку input — {error}", file=sys.stderr)
        return 1
    if not queue:
        print("Нет файлов для обработки")
        return 0

    print(f"Файлов в очереди — {len(queue)}")
    failures = 0
    for file in queue:
        try:
            result = parse(file, delay)
            print(f"Сохранено в {result}")
        except Exception as error:
            failures += 1
            print(f"Не удалось обработать {file.name} — {error}", file=sys.stderr)

    if failures:
        print(f"Файлов с ошибками — {failures}")
        return 1
    print("Все файлы обработаны")
    return 0


if __name__ == "__main__":
    status = main()
    if sys.stdin.isatty() and sys.stdout.isatty():
        try:
            input("Нажмите Enter для выхода")
        except EOFError:
            pass
    sys.exit(status)
