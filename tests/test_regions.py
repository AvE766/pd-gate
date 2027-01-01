"""Форматы ОАЭ, Турции и СНГ. Полный перечень: bench/regions_probe.py, здесь он весь должен проходить."""
import re

import pytest

from bench.regions_probe import CASES
from pdgate import engine


def left(text, hint=None):
    full, _, spans = engine.detect([(text, hint)])
    for s in sorted(spans, key=lambda s: -s.start):
        full = full[:s.start] + "_" + full[s.stop:]
    return full


@pytest.mark.parametrize("line", CASES)
def test_known_format(line):
    _, _, text, *head = [x.strip() for x in line.split(" | ")]
    hidden = re.search(r"\{\{(.+?)\}\}", text)[1]
    out = left(re.sub(r"[{}]", "", text), head[0] if head else None)
    assert not [w for w in re.findall(r"\w+", hidden) if w in re.findall(r"\w+", out)], out


@pytest.mark.parametrize("text", [
    "Флешка 64 GB 2000 рублей", "Ресторан в Dubai Mall открыт", "Business Bay, 1200 AED за ночь", "Курс 34 TL 500 не берём", "Отель на 120 комнат в Business Bay", "Invoice dated 4 February 2026",
    "Рейс FZ 981 в Dubai", "Договор от 2026-04-11 подписан", "Meeting on 12 May 2026", "Коробка 40 CM 500 штук", "Park and House, 2026", "Турция, Анталья, июнь", "Поставка 2026 года в Dubai South",
    "Security Tower B закрыта", "Накладная 0564821733 готова", "БИК 044525225 указан", "Чек 0004581229 пробит", "Не давите на ручку", "Фото с датой пришлите", "Курс 120 лари", "Двести тысяч пятьсот рублей за машину",
    "Заказ четыре ноль семь семь один три восемь два готов", "Коробка номер 12 стоит 4500 рублей", "Meeting at office, Dubai", "Lunch for the whole family", "Артикул 20208000", "Дверь открыта, дом большой"])
def test_ordinary(text):
    assert left(text) == text
