"""Шлюз. Все люди выдуманы."""
import os

import pytest

from pdgate import gate

RAW = "Антон отправил меня к Гончар, телефон +7 916 123-45-67. Подпись белинского не та."


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.main(["new", "klinika-1"])
    return tmp_path / "clients" / "klinika-1"


def test_full_cycle(box, tmp_path, capsys):
    (box / "1_in" / "письмо Гончар.txt").write_text(RAW, "utf-8")
    (box / "1_in" / "второй.txt").write_text("Звонила Гончар Инна Леонидовна.", "utf-8")
    (box / "1_in" / "скан.pdf").write_bytes(b"%PDF")
    (box / "1_people" / "штат.csv").write_text("ФИО;Должность\nБелинский Степан;Мастер\n", "utf-8")
    assert gate.main(["mask", "klinika-1"]) == 0
    out = capsys.readouterr().out
    assert not list((box / "2_clean").iterdir()), "до «можно» чистая копия закрыта"
    assert "Не обработано файлов: " in out
    page = (box / "Проверка.html").read_text("utf-8")
    assert "<mark" in page and "123-45-67" in page
    assert gate.main(["approve", "klinika-1"]) == 0
    out += capsys.readouterr().out
    assert len(list((box / "2_clean").iterdir())) == 2, "лишняя копия первого прохода"
    clean = "\n".join(p.read_text("utf-8") for p in (box / "2_clean").iterdir())
    for s in ("Гончар", "елинск", "123-45-67", "Антон", "Инна"):
        assert s not in clean, s
        assert s not in out, "данные попали в вывод"
    answer = tmp_path / "answer.md"
    answer.write_text("Перезвонить [ФИО_1001.дат], тел. [ТЕЛЕФОН_1001]. Нет такого: [ФИО_99]", "utf-8")
    assert gate.main(["restore", "klinika-1", str(answer)]) == 1, "с неизвестной меткой файл не собирается"
    assert "неизвестная: [ФИО_99]" in capsys.readouterr().out and not list((box / "3_out").iterdir())
    answer.write_text("Перезвонить [ФИО_1001.дат], тел. [ТЕЛЕФОН_1001].", "utf-8")
    assert gate.main(["restore", "klinika-1", str(answer)]) == 0
    assert "+7 916 123-45-67" in (box / "3_out" / "answer.md").read_text("utf-8")


def test_approve_refuses_stale_check(box, capsys):
    f = box / "1_in" / "a.txt"
    f.write_text(RAW, "utf-8")
    gate.main(["mask", "klinika-1"])
    f.write_text(RAW + " Ещё Орлов Вадим.", "utf-8")
    os.utime(f, (f.stat().st_mtime + 5,) * 2)
    assert gate.main(["approve", "klinika-1"]) == 1
    assert not list((box / "2_clean").iterdir())


def test_wrong_client_key_does_not_substitute(box, tmp_path, capsys):
    gate.main(["new", "drugoi-2"])
    for c, who in (("klinika-1", "Орлов Вадим"), ("drugoi-2", "Чуб Геннадий")):
        (tmp_path / "clients" / c / "1_in" / "a.txt").write_text(f"Звонил {who}.", "utf-8")
        gate.main(["mask", c])
    f = tmp_path / "отчёт.md"
    f.write_text("Перезвонить [ФИО_1001.дат]", "utf-8")
    gate.main(["restore", "drugoi-2", str(f)])
    assert "тот ли клиент" in capsys.readouterr().out
    assert not list((tmp_path / "clients" / "drugoi-2" / "3_out").iterdir())
    gate.main(["restore", "klinika-1", str(f)])
    assert (tmp_path / "clients" / "klinika-1" / "3_out" / "отчёт.md").read_text("utf-8") == "Перезвонить Орлову Вадиму"


def test_numbers_survive_remask(box):
    f = box / "1_in" / "b.txt"
    f.write_text("Звонил Орлов Вадим.", "utf-8")
    gate.main(["mask", "klinika-1"])
    (box / "1_in" / "a.txt").write_text("Пришёл Чуб Геннадий, за ним Орлов Вадим.", "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    assert (box / "2_clean" / "a.masked.txt").read_text("utf-8") == "Пришёл [ФИО_1002], за ним [ФИО_1001]."


def test_dictionary_person(box):
    (box / "1_in" / "a.txt").write_text("Волка я возьму. Проект Альбатрос готов.", "utf-8")
    (box / "Словарь.txt").write_text("Волк;ФИО\nАльбатрос\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    assert next((box / "2_clean").iterdir()).read_text("utf-8") == "[ФИО_1001.род] я возьму. Проект [СЛОВАРЬ_1001] готов."


def test_dictionary_hides_lowercase_common_word(box):
    (box / "1_in" / "a.txt").write_text("Спросить дарью мельник. Слава богу.", "utf-8")
    (box / "Словарь.txt").write_text("мельник;ФИО\n", "utf-8")
    gate.main(["mask", "klinika-1"])
    gate.main(["approve", "klinika-1"])
    t = next((box / "2_clean").iterdir()).read_text("utf-8")
    assert "мельник" not in t and t.endswith("Слава богу.")
