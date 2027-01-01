"""Имена иностранцев латиницей: люди прячутся, компании, места и программы остаются."""
import pytest

from pdgate import engine


def left(text, hint=None):
    full, _, spans = engine.detect([(text, hint)])
    for s in sorted(spans, key=lambda s: -s.start):
        full = full[:s.start] + "_" + full[s.stop:]
    return full


@pytest.mark.parametrize("text, hidden", [
    ("В Дубае на месте работает Anil Deshmukh, ему можно писать", ["Anil", "Deshmukh"]),
    ("Договор подписал Jürgen Hoffmeister вчера", ["Jürgen", "Hoffmeister"]),
    ("ключи у Pedro на ресепшене", ["Pedro"]),
    ("BRANDT, Wolfgang", ["BRANDT", "Wolfgang"]),
    ("Thomas & Molly Whitfield", ["Thomas", "Molly", "Whitfield"]),
    ("interpreter needed, ask Stephen", ["Stephen"]),
    ("вчера Anahit говорит, что вход с другой улицы", ["Anahit"]),
])
def test_people(text, hidden):
    out = left(text)
    assert not [w for w in hidden if w in out], out


@pytest.mark.parametrize("text", [
    "Ставим Java, Docker и Figma на ноутбук", "Квартира в Marina Gate, рядом Dubai Mall", "Оплата через Apple Pay или Google Pay", "Бронь в Hilton Garden Hotel на май",
    "Toyota Camry и Kia Rio в наличии", "Payment is due in May and June", "The Service Agreement is valid until terminated", "Отгрузка со склада Victoria Logistics Group", "Версия Windows Server, пакет Office Pro",
    "Terms and Conditions apply to every Order", "iPhone Pro Max, цвет Rose Gold"])
def test_not_people(text):
    assert left(text) == text


@pytest.mark.parametrize("text, hidden", [("supplier in Shenzhen Kevin Fu, call him", "Kevin Fu"), ("On 12 May Farrukh wrote:", "Farrukh")])
def test_neighbours(text, hidden):
    assert hidden not in left(text)


def test_places_are_not_people():
    t = "The shipment is at Jebel Ali, then Bandar Abbas"
    assert left(t) == t
