import math
from pathlib import Path
import sys
import time
import tomllib

from openpyxl import load_workbook
from tqdm import tqdm

from fs import get_xlsx, move_to_output
from parser import parse_by_titles
from xlsx import is_blank, pending_urls, save_workbook


def load_settings() -> tuple[list[str], float]:
    with open("config.toml", "rb") as f:
        settings = tomllib.load(f).get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Отсутствует раздел [settings]")

    titles = settings.get("title")
    if isinstance(titles, str):
        titles = [titles]
    if not isinstance(titles, list) or not titles or not all(
        isinstance(title, str) and title.strip() for title in titles
    ):
        raise ValueError("title должен содержать один или несколько непустых заголовков")

    delay = settings.get("sleep_time")
    if type(delay) not in (int, float) or not math.isfinite(delay) or delay < 0:
        raise ValueError("sleep_time должен быть неотрицательным числом")
    return titles, delay


def parse(input_file: Path, settings: tuple[list[str], float] | None = None) -> Path:
    titles, delay = settings if settings is not None else load_settings()
    wb = load_workbook(input_file)
    errors = 0
    try:
        ws = wb.active
        urls = list(pending_urls(ws))
        if not urls:
            print(f"Файл {input_file.name} уже обработан")
        else:
            for row, col, url in tqdm(urls, desc=f"Обработка файла {input_file.name}", unit="URL"):
                values = parse_by_titles(url, titles)
                for offset, value in enumerate(values, start=1):
                    cell = ws.cell(row, col + offset)
                    if is_blank(cell.value):
                        # Текст со страницы может начинаться с "=".
                        cell.value = value
                        cell.data_type = "s"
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
        settings = load_settings()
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
            result = parse(file, settings)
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
