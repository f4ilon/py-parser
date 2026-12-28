from pathlib import Path
import subprocess
import sys

from openpyxl import load_workbook
import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("flag", "expected", "code"), [
    ("--help", "Быстрый старт", 0),
    ("-h", "Ссылки на договоры", 0),
    ("/?", "pyParser.exe --fields", 0),
    ("--fields", "Договор №62460225783260001160000|Договор №52460087269260002450000", 0),
    ("--version", "pyParser 1.4.0", 0),
    ("--wrong", "Неизвестные параметры", 2),
])
def test_cli_does_not_read_config_or_process_files(tmp_path, flag, expected, code):
    p = subprocess.run(
        [sys.executable, "-X", "utf8", ROOT / "src/main.py", flag],
        cwd=tmp_path, capture_output=True, encoding="utf-8", timeout=30,
    )
    assert p.returncode == code
    assert expected in (p.stderr if code else p.stdout)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(("filename", "count"), [("contract.xlsx", 22), ("notice-contracts.xlsx", 2)])
def test_example_fields_are_documented_and_ready_to_fill(filename, count):
    from xlsx import pending_urls

    reference = (ROOT / "docs/fields.md").read_text(encoding="utf-8")
    book = load_workbook(ROOT / "examples" / filename)
    try:
        [(url, fields)] = pending_urls(book.active)
        assert url.value.startswith("https://zakupki.gov.ru/")
        assert len(fields) == count
        assert all(field in reference for field in fields.values())
    finally:
        book.close()
