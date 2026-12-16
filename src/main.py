from pathlib import Path
from tqdm import tqdm
import sys
import tomllib
import time


from parser import parse_by_title
from xlsx import save_cell, cell_value, xlsx_info
from fs import get_xlsx




try:
    with open("config.toml", "rb") as f:
        config = tomllib.load(f)
except:
    print("config.toml не найден")
    input()
    sys.exit()

settings = config["settings"]
sleep_time = settings['sleep_time']
title_text = settings['title']



def get_input_files():
    files = get_xlsx('input')
    if not files:
        print("Нет файлов для обработки")
        input()
        sys.exit()
    elif len(files) % 10 == 1:
        print(f"В очереди {len(files)} файл")
    elif len(files) % 10 <= 4:
        print(f"В очереди {len(files)} файла")
    else:
        print(f"В очереди {len(files)} файлов")
    return files


def parse(input_file):
    output_dir = Path("output")
    output_dir.mkdir(parents=True, exist_ok=True)

    params = xlsx_info(input_file)
    if params[1] == 0:
        print(f"Файл {input_file.name} уже обработан")
        input_file.rename(output_dir / input_file.name)
        return

    for _ in tqdm(range(params[1]), desc=f"Обработка файла {input_file.name}", unit="%"):
        url = cell_value(input_file, params[0])

        for x in range(len(title_text)):
        
            parse_result = parse_by_title(url, title_text[x])

            save_cell(input_file, [params[0][0], params[0][1] + x], parse_result)

        params[0][0] += 1
        time.sleep(sleep_time)

    input_file.rename(output_dir / input_file.name)

    
def main():

    queue = get_input_files()

    for file in queue:
        parse(file)
    print("Все файлы обработаны")
    input()
    sys.exit()


if __name__ == '__main__':
    main()