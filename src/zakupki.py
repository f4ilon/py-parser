"""Извлечение полей из HTML карточек договоров и извещений ЕИС."""

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag


# В разных шаблонах ЕИС серые подписи и их значения имеют разные классы.
# rightBlock__tittle с двойной t встречается в карточках договоров.
FIELD_PAIRS = {
    "section__title": {"section__info"},
    "cardMainInfo__title": {"cardMainInfo__content"},
    "rightBlock__tittle": {"rightBlock__price", "rightBlock__text"},
    "common-text__title": {"common-text__value"},
    "common-text__title-inn": {"common-text__value"},
    "common-text__value--gray": {"common-text__value"},
    "registry-entry__body-title": {"registry-entry__body-value"},
    "price-block__title": {"price-block__value"},
    "data-block__title": {"data-block__value"},
}


def _normalize(text: str) -> str:
    return " ".join(text.split())


def field_key(title: str) -> str:
    return _normalize(title).rstrip(":").rstrip().casefold()


def _value_after(label: Tag, value_classes: set[str]) -> str:
    # Не выходим из блока и не читаем значение следующей подписи.
    for sibling in label.next_siblings:
        if not isinstance(sibling, Tag):
            continue
        classes = sibling.get("class", ())
        if FIELD_PAIRS.keys() & classes:
            break
        if value_classes.intersection(classes):
            return _normalize(sibling.get_text(" "))
    return ""


def _contracts(soup: BeautifulSoup) -> dict[str, str]:
    """В извещении ссылки на реестр и на печатные формы содержат разные номера."""
    contracts = {}
    for link in soup.select('table a[href*="/epz/contractfz223/search/results.html?"]'):
        url = urljoin("https://zakupki.gov.ru/", link["href"])
        if not url.startswith("https://zakupki.gov.ru/epz/contractfz223/search/results.html?"):
            continue
        match = re.fullmatch(r"Договор\s*№\s*([0-9]+)", _normalize(link.get_text(" ")), re.I)
        if match:
            contracts.setdefault(f"Договор №{match[1]}", url)
    if contracts:
        return {
            "договор": "|".join(contracts),
            "ссылки на договоры": "|".join(contracts.values()),
        }

    # В карточке самого договора сохраняем прежний формат реестрового номера.
    registry = soup.select_one(".cardMainInfo__purchaseLink")
    if registry:
        number = _normalize(registry.get_text(" "))
        if number.startswith("№"):
            return {"договор": number}
    return {}


def _card_fields(soup: BeautifulSoup, requested: set[str]) -> dict[str, str]:
    fields = {}
    if requested & {"договор", "ссылки на договоры"}:
        fields.update(_contracts(soup))

    for label in soup.find_all(class_=list(FIELD_PAIRS)):
        key = field_key(label.get_text(" "))
        if key not in requested or key in fields:
            continue
        kind = next(c for c in label["class"] if c in FIELD_PAIRS)
        value = _value_after(label, FIELD_PAIRS[kind])
        if value:
            fields[key] = value
    return fields


DOCUMENT_FIELDS = {
    "наименование документа",
    "наименование протокола закупки",
    "дата документа",
    "номер документа",
}


def _table_columns(soup, requested: set[str]) -> dict[str, str]:
    """Читаем столбцы таблиц ЕИС по позиции заголовка в строке."""
    columns = {}
    document_fields = requested & DOCUMENT_FIELDS
    if document_fields:
        for heading in soup.select("h2.blockInfo__title"):
            if _normalize(heading.get_text()).casefold() != "основание для заключения договора":
                continue
            section = heading.find_next_sibling()
            if section and _normalize(section.get_text(" ")).casefold() == "сведения отсутствуют":
                columns.update(dict.fromkeys(document_fields, "Сведения отсутствуют"))
            break

    for header in soup.select(".header-grey-light > .row"):
        labels = [
            field_key(cell.get_text(" "))
            for cell in header.find_all("div", recursive=False)
        ]
        selected = {
            i: label for i, label in enumerate(labels)
            if label in requested and label not in columns
        }
        if not selected:
            continue

        rows = []
        for row in header.parent.find_next_siblings():
            if "row" not in row.get("class", []):
                break
            cells = row.find_all("div", class_="table_info", recursive=False)
            if not cells:
                break
            rows.append(cells)

        # Не смещаем значения соседних полей при нарушенной разметке.
        if not rows or any(len(row) != len(labels) for row in rows):
            columns.update(dict.fromkeys(selected.values(), "Ошибка"))
            continue
        for index, label in selected.items():
            columns[label] = "\n".join(
                _normalize(row[index].get_text(" ")) or "—" for row in rows
            )
    return columns


def extract_fields(html: str, titles: list[str]) -> list[str]:
    """Возвращает только запрошенные поля в порядке столбцов Excel."""
    soup = BeautifulSoup(html, "html.parser")
    for hidden in soup.select('[hidden], .d-none, [aria-hidden="true"], .tooltip'):
        hidden.decompose()

    keys = [field_key(title) for title in titles]
    requested = set(keys)
    values = _table_columns(soup, requested)
    values.update(_card_fields(soup, requested - values.keys()))
    return [values.get(key, "Ошибка") for key in keys]
