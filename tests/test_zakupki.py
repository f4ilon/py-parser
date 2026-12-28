from datetime import datetime
from types import SimpleNamespace

from openpyxl import Workbook, load_workbook

import parser
from zakupki import extract_fields


CARD = """
<div class="cardMainInfo">
  <span class="cardMainInfo__purchaseLink"><a>№ 52540101550260000330000</a></span>
  <span class="cardMainInfo__state">Исполнение</span>
  <div class="cardMainInfo__section">
    <span class="cardMainInfo__title">Заказчик</span>
    <span class="cardMainInfo__content"><a>Картинная галерея</a></span>
  </div>
  <div class="rightBlock__tittle">Цена договора</div>
  <div class="rightBlock__price">123&nbsp;400,00 ₽</div>
  <div class="rightBlock__tittle">Размещено</div>
  <div class="rightBlock__text">04.01.2026</div>
</div>
<section>
  <span class="section__title">Номер договора</span>
  <span class="section__info">209</span>
</section>
<section>
  <span class="section__title">Идентификационный код заказчика</span>
  <span class="section__info">52540101550254001001</span>
</section>
<div class="card-common">
  <span class="common-text__title-inn">ИНН</span>
  <span class="common-text__value">2540101550</span>
</div>
<div class="card-common">
  <span class="common-text__title-inn">КПП</span>
  <span class="common-text__value">001002003</span>
</div>
"""


def test_only_requested_fields_are_written_in_their_original_columns(app_module, tmp_path, monkeypatch):
    source = tmp_path / "card.xlsx"
    wb = Workbook()
    labels = [
        "ID", "url", "Номер договора", "Заказчик", "Цена договора", "Размещено",
        None, "Идентификационный код заказчика", "КПП", "Договор",
    ]
    wb.active.append(labels)
    wb.active.append(["id", "https://zakupki.gov.ru/card"])
    wb.save(source)
    monkeypatch.setattr(parser, "_fetch_page", lambda url: SimpleNamespace(text=CARD))
    ws = load_workbook(app_module.parse(source, delay=0)).active
    assert list(ws.values) == [
        tuple(labels),
        ("id", "https://zakupki.gov.ru/card", 209, "Картинная галерея", 123400,
         datetime(2026, 1, 4), None, "52540101550254001001", "001002003", "№ 52540101550260000330000"),
    ]
    assert ws["E2"].number_format == '#,##0.00 "₽"'
    assert ws["H2"].data_type == ws["I2"].data_type == "s"


def test_labels_are_not_confused_with_unrelated_text_or_the_next_field():
    html = """
    <div>Номер договора</div><div>неверное значение</div>
    <div hidden><span class="section__title">Номер договора</span>
      <span class="section__info">0</span></div>
    <span class="section__title">Пустое поле</span>
    <span class="section__title">Позиция плана закупки</span>
    <span class="section__info"><a>№ 97 <b>Текст</b> закупки</a></span>
    """ + CARD
    assert extract_fields(html, [
        " НОМЕР   договора ", "Пустое поле", "Позиция плана закупки", "Исполнение", "ИНН",
    ]) == ["209", "Ошибка", "№ 97 Текст закупки", "Ошибка", "2540101550"]


def test_notice_fields_and_nested_identifiers():
    html = """
    <div class="registry-entry__body-title">Объект закупки</div>
    <div class="registry-entry__body-value">Поставка</div>
    <div class="price-block__title">Начальная цена</div><div class="price-block__value">42 ₽</div>
    <div class="data-block__title">Обновлено</div><div class="data-block__value">01.02.2026</div>
    <div class="common-text__value common-text__value--gray">ИНН</div>
    <div class="ml-1 common-text__value">1234567890</div>
    <div class="common-text__value common-text__value--gray">КПП</div>
    <div class="ml-1 common-text__value">012345678</div>
    """
    assert extract_fields(html, ["Обновлено", "ИНН", "КПП", "Объект закупки", "Начальная цена"]) == [
        "01.02.2026", "1234567890", "012345678", "Поставка", "42 ₽",
    ]


def test_arbitrary_gray_label_is_not_limited_to_a_list_of_names():
    html = """
    <section>
      <span class="section__title">Новое&nbsp;поле <b>ЕИС</b><i class="tooltip">справка</i></span>
      <span class="section__info">Да</span>
    </section>
    """
    assert extract_fields(html, ["Новое поле ЕИС", "Договор"]) == ["Да", "Ошибка"]
