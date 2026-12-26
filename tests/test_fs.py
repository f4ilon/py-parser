from fs import get_xlsx


def test_get_xlsx_creates_folder_and_returns_only_xlsx(tmp_path):
    folder = tmp_path / "input"

    files = get_xlsx(folder)
    assert folder.is_dir()
    assert files == []

    (folder / "one.xlsx").write_text("x")
    (folder / "two.xlsx").write_text("x")
    (folder / "~$locked.xlsx").write_text("x")
    (folder / "notes.txt").write_text("x")
    (folder / "notxlsx").write_text("x")
    (folder / "archive.xlsx").mkdir()
    (folder / "three.XLSX").write_text("x")

    names = sorted(path.name for path in get_xlsx(folder))
    assert names == ["one.xlsx", "three.XLSX", "two.xlsx"]
