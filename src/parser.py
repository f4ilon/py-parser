from bs4 import BeautifulSoup
import requests
import urllib3
import sys


urllib3.disable_warnings()


headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}


def parse_by_title(url: str, text_title: str):
    """
    Парсит страницу и находит common-text__title и берёт следующий элемент.
    
    Args:
        url: URL страницы для парсинга
        title_text: Текст заголовка для поиска
        
    Returns:
        Найденное значение или Ошибка
    """

    try:
        response = requests.get(url, headers=headers, verify=False, timeout=10)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
    except requests.RequestException as e:
        print(f"Ошибка при загрузке страницы: {e}", file=sys.stderr)
        return 'Ошибка'
    
    soup = BeautifulSoup(response.text, 'html.parser')

    title = soup.find('div', string=text_title)

    try:
        target = title.find_next_sibling()
        result = target.text.lstrip().rstrip()
    except Exception as e:
        print(f"Ошибка при работе со страницой: {e}", file=sys.stderr)
        return 'Ошибка'
    
    return result


if __name__ == '__main__':
    print(parse_by_title('https://zakupki.gov.ru/epz/order/notice/notice223/common-info.html?noticeGuid=a673684b-9665-4fce-b483-b050ed4638d8&regNumber=32616128360', 'Реестровый номер извещения'))
    print(parse_by_title('https://zakupki.gov.ru/epz/order/notice/notice223/common-info.html?noticeGuid=a673684b-9665-4fce-b483-b050ed4638d8&regNumber=32616128360', 'Способ осуществления закупки'))