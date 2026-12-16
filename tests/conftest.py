import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture
def app_module(tmp_path, monkeypatch):
    """Import main.py using an isolated working directory and config."""
    (tmp_path / "config.toml").write_text(
        '[settings]\n'
        'debug = false\n'
        'sleep_time = 5\n'
        'title = ["Цена договора", "Заключение договора", "Срок исполнения"]\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    sys.modules.pop("main", None)
    import main

    yield main
    sys.modules.pop("main", None)
