"""Случаи, найденные сквозной проверкой. Все люди выдуманы."""
import re

import pytest

from pdgate import engine
from pdgate.vault import Vault


def mask(t, hint="", forms=()):
    v = Vault()
    out = engine.mask_segments([(t, hint)], v, (), forms)
    assert v.restore(out[0][0])[0] == t
    return out[0][0], out[2]


@pytest.mark.parametrize("text,gone", [
    ("запиши тетю Валю номер 8987\n5550214 она глуховата", ["5550214"]),
    ("номер 8987\r\n5550214 она", ["5550214"]),
    ("снежана какая, коваленко или та рыжая", ["коваленко", "снежана"]),
    ("фамилия у тети вали какая", ["вали"]),
    ("Исп. Пшеничная Н.Г., тел. (8452) 55-01-20", ["8452", "55-01-20", "Пшеничная"]),
    ("паспорт 63 09 № 418822 выдан Отделом 21.07.2009, код 640-002", ["418822", "640-002"]),
    ("пишите rimma точка chizh собака mail точка ru", ["rimma", "chizh"]),
    ("кто заберет краску? адрес тархова 29а домофон 77", ["тархова", "29а"]),
    ("Адрес: Саратов, 3-й Дачный проезд, д.14, кв.60", ["3-й", "Дачный", "14", "60"]),
    ("забирает сын, Дима Крылов, ул Чапаева 41 кв 7", ["Дима", "Крылов", "Чапаева", "41"]),
])
def test_hidden(text, gone):
    t, _ = mask(text)
    plain = re.sub(r"\[[^\]]+\]", "", t)
    assert not [x for x in gone if x in plain], t


def test_person_is_not_part_of_address():
    t, _ = mask("забирает сын, Дима Крылов, ул Чапаева 41 кв 7")
    assert "ФИО_1" in t and "АДРЕС_1" in t


@pytest.mark.parametrize("text,case,want", [
    ("Заявки принимает Глория.", "дат", "Глории"), ("Производство держит Кузнец Олег.", "тв", "Кузнецом Олегом"), ("Пришёл Шульц Олег.", "тв", "Шульцем Олегом"),
])
def test_restore_forms(text, case, want):
    v = Vault()
    engine.mask_segments([(text, "")], v)
    assert v.restore(f"[ФИО_1.{case}]")[0] == want


def test_city_phone_in_column():
    assert mask("8452550304", "Тел")[0] == "[ТЕЛЕФОН_1]"


def test_pickup_is_not_address():
    assert mask("самовывоз", "Адрес")[0] == "самовывоз"


def test_same_person_in_accusative():
    t, _ = mask("Верба Кристина Андреевна принята. Приказ: принять Вербу К.А. с марта.")
    assert set(re.findall(r"ФИО_(\d+)", t)) == {"1"}


def test_dictionary_beats_metro():
    forms = {"!" + f for f in engine.people_forms(["Дрозд"])}
    assert "Дрозда" not in mask("Он оказался его кумом. Дрозда я перевёл на склад.", forms=forms | {f[1:] for f in forms})[0]


def test_verb_and_role_stay():
    assert "жалуеца" in mask("Ефросинья Марковна жалуеца что ей пережгли волосы")[0]
    assert "Маникюр" in mask("Приходила Жанна Маникюр, взяла ключи")[0]


def test_company_type_and_no_empty_red():
    out, _, rev, _ = engine.mask_segments([("Счёт для ООО «Хлебный дом» готов", "")], Vault(), [("Хлебный дом", "КОМПАНИЯ")])
    assert out[0] == "Счёт для ООО «[КОМПАНИЯ_1]» готов" and not [r for r in rev if not r[1].strip()]


def test_company_is_flagged():
    _, rev = mask("Счёт для ООО «Хлебный дом» готов")
    assert ("НЕ ТРОНУТО", "Хлебный дом") in [r[:2] for r in rev]
