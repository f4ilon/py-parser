import math
from pathlib import Path
import sys
import time
import tomllib

from openpyxl import load_workbook
from tqdm import tqdm

from fs import get_xlsx, move_to_output
from parser import parse_by_titles
from xlsx import pending_urls, save_workbook, write_result


VERSION = "1.4.0"
HELP = f"""pyParser {VERSION} — выгрузка данных ЕИС в Excel

Быстрый старт
  1. Распакуйте ZIP и откройте папку с pyParser.exe и config.toml.
  2. Скопируйте examples/contract.xlsx или examples/notice-contracts.xlsx
     в папку input. Создайте её, если запускаете программу впервые.
  3. На активном листе под заголовком url укажите полный адрес https://...
     Справа от url оставьте только нужные заголовки. Закройте книгу.
  4. Запустите pyParser.exe без параметров. Готовая книга появится в output.

Как выбрать поля
  Карточка договора          Номер договора, Цена договора, ИНН, Договор
  Сведения о договорах       Договор, Ссылки на договоры
  Основание для заключения   Наименование документа, Дата документа

Каждое название пишите в своей ячейке. На вкладке «Сведения о договорах»
несколько договоров попадут в одну ячейку через | в порядке на странице.
Чтобы обновить значение, очистите его и верните копию книги в input.
Не работайте с единственным экземпляром важных данных. Программа сохраняет
изменения после каждой строки, а затем перемещает книгу.

Команды
  pyParser.exe              Обработать книги из input
  pyParser.exe --help       Показать эту справку (также -h или /?)
  pyParser.exe --fields     Показать справочник полей
  pyParser.exe --version    Показать версию

Папки input и output и файл config.toml ищутся в текущей рабочей папке.
Подробная инструкция и решение проблем приведены в README.md из ZIP."""


def cli(args: list[str]) -> int:
    if not args:
        return main()
    if args in (["--help"], ["-h"], ["/?"]):
        print(HELP)
    elif args == ["--version"]:
        print(f"pyParser {VERSION}")
    elif args == ["--fields"]:
        root = Path(__file__).resolve().parent
        if not getattr(sys, "frozen", False):
            root = root.parent
        print((root / "docs" / "fields.md").read_text(encoding="utf-8"))
    else:
        print("Неизвестные параметры. Для справки используйте --help.", file=sys.stderr)
        return 2
    return 0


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
                for (col, title), value in zip(fields.items(), values, strict=True):
                    write_result(ws.cell(link.row, col), title, value)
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
        print("Поместите файл .xlsx в папку input. Справка — pyParser.exe --help")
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
    status = cli(sys.argv[1:])
    if len(sys.argv) == 1 and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            input("Нажмите Enter для выхода")
        except EOFError:
            pass
    sys.exit(status)
