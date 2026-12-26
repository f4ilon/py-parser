from pathlib import Path


def get_xlsx(folder_path: str | Path) -> list[Path]:
    folder = Path(folder_path)
    folder.mkdir(parents=True, exist_ok=True)

    return sorted(
        file
        for file in folder.iterdir()
        if file.suffix.lower() == ".xlsx" and not file.name.startswith("~$") and file.is_file()
    )


def move_to_output(source: Path) -> Path:
    folder = Path("output")
    folder.mkdir(exist_ok=True)
    target = folder / source.name
    number = 1
    while target.exists():
        target = folder / f"{source.stem} ({number}){source.suffix}"
        number += 1
    return source.rename(target)
