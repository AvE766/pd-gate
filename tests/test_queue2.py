"""Одно лицо, отметки одного файла, счёт правок, возврат кнопкой. Все люди выдуманы."""
import json
import re

import pytest

from pdgate import engine, gate
from pdgate.vault import MARK, Vault

ONE = "Продавец: Кравцов Илья Петрович. Buyer: Ilmar Tammsaar, паспорт 4510 123456. Акт подписал Кравцов И.П."
TWO = "Передать Кравцову Илье Петровичу и Лебедевой Анне. Ракушка закрыта, смета у Ракушки."


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.main(["new", "novyj"])
    d = tmp_path / "clients" / "novyj"
    (d / "1_in" / "один.txt").write_text(ONE, "utf-8")
    (d / "1_in" / "папка").mkdir()
    (d / "1_in" / "папка" / "чат.txt").write_text(TWO, "utf-8")
    return d


def say(d, *lines):
    return gate.accept(d, "novyj", f"{gate.TAG} novyj словарь\n" + "\n".join(lines) + "\n")


def clean(d):
    assert gate.main(["mask", "novyj"]) == 0 and gate.main(["approve", "novyj"]) == 0
    return {p.name.split(".")[0]: p.read_text("utf-8") for p in gate.files(d / "2_clean")}


def number(d, text):
    v = Vault(d / "9_vault" / "key.json")
    flat = " ".join(text.lower().replace("ё", "е").split())
    return [f"{t}_{i}" for t in v.items for i in v.items[t] if flat in v.surfaces(t, i)]


def test_one_person_gets_one_mark_and_comes_back(box, tmp_path):
    before = clean(box)
    a, b = number(box, "Кравцов Илья Петрович")[0], number(box, "Лебедевой Анне")[0]
    assert a != b
    assert say(box, f"=ФИО;{a} Кравцов Илья Петрович;{b} Лебедевой Анне") == 1
    after = clean(box)
    main, gone = sorted((a, b), key=lambda x: int(x.split("_")[1]))
    assert gone not in after["чат"] and after["чат"].count(main) == 2
    assert gate.main(["check", "novyj"]) == 0
    # ответ, написанный до соединения, тоже собирается дословно
    v = Vault(box / "9_vault" / "key.json")
    assert v.restore(before["чат"])[0] == TWO and v.restore(after["чат"])[0] == TWO
    assert clean(box) == after, "повторный запуск номера не меняет"
    # разъединили: всё как было
    assert say(box, f"-=ФИО;{a} Кравцов Илья Петрович;{b} Лебедевой Анне") == 1
    assert clean(box) == before


@pytest.mark.parametrize("kind,other", [("ФИО", "КОМПАНИЯ"), ("КОМПАНИЯ", "ФИО")])
def test_company_and_person_join(box, kind, other):
    say(box, "Ракушка;КОМПАНИЯ")
    clean(box)
    a, firm = number(box, "Кравцов Илья Петрович")[0], number(box, "Ракушка")[0]
    assert firm.startswith("КОМПАНИЯ")
    say(box, f"={kind};{firm} Ракушка;{a} Кравцов Илья Петрович")
    text = "\n".join(clean(box).values())
    main = a if kind == "ФИО" else firm
    assert main in text and (firm if main == a else a) not in text
    assert gate.main(["check", "novyj"]) == 0


def test_type_of_one_mark(box):
    say(box, "Ракушка;КОМПАНИЯ")
    clean(box)
    one, two = number(box, "Ракушка")[0], number(box, "Ракушки")[0]   # у компании в другом падеже свой номер
    say(box, f"=ФИО;{one} Ракушка;{two} Ракушки")
    first = clean(box)
    assert "КОМПАНИЯ" not in first["чат"] and gate.main(["check", "novyj"]) == 0
    assert clean(box) == first


def test_foreign_key_does_not_join(box, capsys):
    clean(box)
    a = number(box, "Кравцов Илья Петрович")[0]
    say(box, f"=ФИО;{a} Кравцов Илья Петрович;{a} Совсем Другой;ФИО_9999 Кто-то")
    before = capsys.readouterr()
    assert gate.main(["mask", "novyj"]) == 0
    assert "больше не подходят к ключу: 2" in capsys.readouterr().out and before


def test_marks_of_one_file_go_away_together(box):
    assert say(box, "Ракушка\tпапка/чат.txt\t2\tСЛОВАРЬ", "Передать\tпапка/чат.txt\t1\tСЛОВАРЬ", "Акт\tодин.txt\t1\tСЛОВАРЬ") == 3
    d = (box / gate.DICT).read_text("utf-8")
    assert "\t" not in d and "Ракушка\n" in d
    page = clean(box) and (box / gate.PAGE).read_text("utf-8")
    assert 'data-f="папка/чат.txt"' in page and "отметок 2" in page
    assert say(box, "@снять\tпапка/чат.txt") == 2
    d = (box / gate.DICT).read_text("utf-8")
    assert "Ракушка\n" not in d and "Передать" not in d and "Акт\n" in d and d.startswith("# СЛОВАРЬ")
    assert set(json.loads((box / "9_vault" / "edits.json").read_text("utf-8"))) == {"Акт"}
    assert "Ракушка" in clean(box)["чат"]


def test_last_word_wins_over_notes(box):
    say(box, "Ракушка\tодин.txt\t2\tСЛОВАРЬ")
    say(box, "-Ракушка\tпапка/чат.txt\t2\tСЛОВАРЬ")
    assert set(gate.edits(box)) == {"-Ракушка"}
    assert "Ракушка" in clean(box)["чат"]


def test_page_text_pasted_by_hand_still_works(box):
    p = box / gate.DICT
    p.write_text(p.read_text("utf-8") + "Ракушка\tпапка/чат.txt\t2\tСЛОВАРЬ\n@снять\tодин.txt\n-=ФИО;ФИО_1 А\n", "utf-8")
    assert [w for w, _ in engine.load_dict(p)] == ["Ракушка"]
    assert "Ракушк" not in clean(box)["чат"]


def test_numbers_of_human_edits(box, capsys):
    assert gate.main(["stats", "novyj"]) == 1
    say(box, "Ракушка\tпапка/чат.txt\t2\tСЛОВАРЬ", "-Лебедевой Анне\tпапка/чат.txt\t1\tФИО")
    clean(box)
    capsys.readouterr()
    assert gate.main(["stats", "novyj"]) == 0
    out = capsys.readouterr().out
    assert "спрятал сам: 2 (СЛОВАРЬ 2)" in out and "открыл лишнее: 1 (ФИО 1)" in out and "нашла сама примерно" in out
    assert "Ракушка" not in out and "Лебедев" not in out and "чат" not in out
    p = box / gate.DICT
    p.write_text(p.read_text("utf-8") + "Гончар;ФИО\n", "utf-8")
    gate.main(["stats", "novyj"])
    assert "Строк словаря без счёта" in capsys.readouterr().out


def test_hint_only_for_company_with_passport():
    from pdgate.page import _people
    s = "Tammsaar, паспорт 4510. ООО Ракушка, Кравцов, паспорт 4511"
    at = lambda w, m, k=0: (s.index(w, k), s.index(w, k) + len(w), m)
    ps = [at("Tammsaar", "[КОМПАНИЯ_1]"), at("4510", "[ПАСПОРТ_1]"), at("Ракушка", "[КОМПАНИЯ_2]"), at("Кравцов", "[ФИО_1]"), at("4511", "[ПАСПОРТ_2]")]
    _, hint = _people([({"segs": [(s, "")], "pieces": {0: ps}},)])
    assert hint == {("КОМПАНИЯ", "1")}


def test_restore_button_and_numbered_rows(box, monkeypatch, tmp_path, capsys):
    text = clean(box)["один"]
    f = tmp_path / "ответ.md"
    f.write_text(text, "utf-8")
    assert "restore novyj" in (box / gate.BACK).read_text("utf-8")
    monkeypatch.setattr(gate, "choose_files", lambda: [])
    assert gate.main(["restore", "novyj"]) == 1 and "не выбран" in capsys.readouterr().out
    monkeypatch.setattr(gate, "choose_files", lambda: [str(f)])
    marks = []
    for _ in range(2):
        assert gate.main(["restore", "novyj"]) == 0
        page = (box / "Сверка.html").read_text("utf-8")
        assert "@@N@@" not in page and re.findall(r"data-r=(\d+)", page) == [str(n + 1) for n in range(len(re.findall("data-r=", page)))]
        marks.append(re.findall(r"data-h=(\w+)", page))
        assert all(MARK.fullmatch(m) for m in re.findall(r'data-m="([^"]+)"', page))
    assert marks[0] == marks[1] and marks[0], "вторая сборка того же документа помнит сверенное"
