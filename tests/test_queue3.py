"""Отметки «только здесь» и «в этом документе», группа слов, суммы и их связи. Все люди выдуманы."""
import re

import docx
import openpyxl
import pytest

from pdgate import engine, gate, money
from pdgate.engine import squash

ONE = "Лодка Гончар стоит. Лодка Гончар плывёт.\nЛодка Гончар стоит. Лодка у пирса, Гончаров нет."
TWO = "Лодка Гончар в ремонте."


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.main(["new", "novyj"])
    d = tmp_path / "clients" / "novyj"
    (d / "1_in" / "чат.txt").write_text(ONE, "utf-8")
    (d / "1_in" / "звонок.txt").write_text(TWO, "utf-8")
    return d


def say(d, *lines):
    return gate.accept(d, "novyj", f"{gate.TAG} novyj словарь\n" + "\n".join(lines) + "\n")


def clean(d, ok=True):
    assert gate.main(["mask", "novyj"]) == 0 and gate.main(["approve", "novyj"]) == 0
    out = {p.name.split(".")[0]: p.read_text("utf-8") for p in gate.files(d / "2_clean") if p.suffix == ".txt"}
    if ok:
        assert gate.main(["check", "novyj"]) == 0
    return out


def here(text, word, k, kind="СЛОВАРЬ", file="чат.txt", reach=40):
    """Та же строка, что пишет страница: k-е по счёту место слова."""
    at = [m.start() for m in re.finditer(re.escape(word), text)][k]
    flat, w = squash(text), squash(word)
    i = len(squash(text[:at]))
    left, right = flat[max(0, i - reach):i], flat[i + len(w):i + len(w) + reach]
    pat, hits, q = left + w + right, [], flat.find(left + w + right)
    while q >= 0:
        hits.append(q)
        q = flat.find(pat, q + 1)
    return f"~ЗДЕСЬ;{file};{kind};{hits.index(i - len(left)) + 1}/{len(hits)};{left};{right};{word}"


@pytest.mark.parametrize("k", [0, 1, 2, 3])
@pytest.mark.parametrize("reach", [40, 3])
def test_only_here(box, k, reach):
    base = clean(box)
    say(box, here(ONE, "Лодка", k, reach=reach))
    got = clean(box)
    assert got["звонок"] == base["звонок"] and got["чат"].count("[СЛОВАРЬ_") == base["чат"].count("[СЛОВАРЬ_") + 1
    before = base["чат"].split("Лодка")
    assert re.sub(r"\[СЛОВАРЬ_\d+\]", "@", got["чат"]) == re.sub(r"\[СЛОВАРЬ_\d+\]", "@", "Лодка".join(before[:k + 1]) + "@" + "Лодка".join(before[k + 1:]))
    assert clean(box) == got


def test_name_hidden_here_does_not_spread(box):
    (box / "1_in" / "чат.txt").write_text("Верба цветёт. Приехал верба с женой. Верба опала.", "utf-8")
    (box / "1_in" / "звонок.txt").write_text("Верба зацвела, приедет верба.", "utf-8")
    base = clean(box)
    say(box, here("Верба цветёт. Приехал верба с женой. Верба опала.", "верба", 0, "ФИО"))
    got = clean(box)
    assert got["звонок"] == base["звонок"] and "Приехал [ФИО_" in got["чат"]
    assert clean(box) == got, "отметка места не расползается со второго запуска"


def test_only_this_document(box):
    say(box, "~ДОКУМЕНТ;чат.txt;СЛОВАРЬ;;;;Лодка")
    got = clean(box)
    assert "Лодка" not in got["чат"] and "Лодка" in got["звонок"]


def test_open_here_while_hidden_everywhere(box):
    say(box, "Лодка")
    say(box, here(ONE, "Лодка", 1, "НЕТ"))
    got = clean(box)
    assert got["чат"].count("Лодка") == 1 and "Лодка [ФИО" in got["чат"].split(". ")[1] + " [ФИО" and "Лодка" not in got["звонок"]
    say(box, "~ДОКУМЕНТ;звонок.txt;НЕТ;;;;Лодка")
    got = clean(box)
    assert "Лодка" in got["звонок"] and got["чат"].count("Лодка") == 1


def test_lost_place_hides_more_not_less(box, capsys):
    say(box, here(ONE, "Лодка", 0))
    (box / "1_in" / "чат.txt").write_text("Новая вводная. " + ONE.replace("стоит", "утонула"), "utf-8")
    capsys.readouterr()
    got = clean(box)
    out = capsys.readouterr().out
    assert "Лодка" not in got["чат"] and "Лодка" in got["звонок"]
    assert "слово спрятано во всём документе" in out and "Лодка" not in out
    assert "слово спрятано во всём документе" in (box / gate.PAGE).read_text("utf-8")


def test_lost_open_place_stays_hidden(box, capsys):
    say(box, "Лодка", here(ONE, "Лодка", 0, "НЕТ"))
    (box / "1_in" / "чат.txt").write_text(ONE.replace("стоит", "утонула"), "utf-8")
    assert "Лодка" not in clean(box)["чат"] and "осталось спрятанным" in capsys.readouterr().out


def test_last_decision_wins(box):
    a, b = here(ONE, "Лодка", 0), here(ONE, "Лодка", 0, "НЕТ")
    lines = lambda: [x for x in (box / gate.DICT).read_text("utf-8").splitlines() if x[:1] not in ("#", "")]
    say(box, a)
    say(box, b)
    assert lines() == [b]
    say(box, "Лодка")
    assert lines() == ["Лодка"]
    say(box, a)
    say(box, "-Лодка")
    assert lines() == ["-Лодка"]
    say(box, a)
    say(box, "-" + a)
    assert lines() == ["-Лодка"]
    assert engine.load_dict(box / gate.DICT) == [("Лодка", "НЕТ")]


def test_group_of_words_is_one_mark(box):
    (box / "1_in" / "чат.txt").write_text("Клуб «Синий Кит на\nНабережной» открыт. Подпись: Гончар Олег Ильич", "utf-8")
    say(box, "Синий Кит на Набережной;КОМПАНИЯ")
    got = clean(box)["чат"]
    assert "Клуб «[КОМПАНИЯ_1001]» открыт." in got


# ---------- суммы ----------
DEAL = "Цена 1 200 000 (один миллион двести тысяч) рублей. Задаток 200 000 руб., остаток 1 000 000 руб. Комиссия 3%: 36 000 руб. Срок 30 дней, пункт 2.1, от 12.03.2026."


def test_values():
    for s, v in {"1 200 000": 1200000, "1,2 млн": 1200000, "120,000.00": 120000, "1.250.000,50": "1250000.5", "350к": 350000, "81,3340": "81.334", "7 350,40": "7350.4", "полтора миллиона": 1500000,
                 "Two Million Three Hundred Fifty Thousand": 2350000, "сто двадцать одна тысяча пятьсот": 121500, "1 500 рублей 50": "1500.5", "0,5": "0.5", "12.500": 12500}.items():
        assert money.value(s) == money.Decimal(str(v)), s


def test_sums_hidden_only_when_asked(box):
    (box / "1_in" / "чат.txt").write_text(DEAL, "utf-8")
    assert "1 200 000" in clean(box)["чат"] and not (box / "2_clean" / gate.SUMS).exists()
    assert say(box, "@цены\tда") == 1
    got = clean(box)
    t = got["чат"]
    assert not re.search(r"\d \d{3}|миллион", t) and "30 дней" in t and "2.1" in t and "12.03.2026" in t and "3%" in t and "рублей" in t
    main = re.findall(r"\[СУММА_(\d+)", t)
    assert main[0] == main[1], "цифры и пропись: один номер"
    sums = (box / "2_clean" / gate.SUMS).read_text("utf-8")
    assert "цифры и пропись совпадают" in sums and " + " in sums and "3% от" in sums
    assert not re.search(r"\d{3}", re.sub(r"\[СУММА_\d+\]", "", sums))
    say(box, "@проценты\tда")
    clean(box)
    assert "%" in clean(box)["чат"] and "3%" not in clean(box)["чат"] and "[ПРОЦЕНТ_1001]% от" in (box / "2_clean" / gate.SUMS).read_text("utf-8")
    say(box, "@цены\tнет")
    assert "1 200 000" in clean(box)["чат"]


def test_wrong_total_is_named(box):
    (box / "1_in" / "чат.txt").write_text("Товар | Сумма, руб.\nСтол | 12 000\nСтул | 3 500\nИтого | 16 500\n", "utf-8")
    say(box, "@цены\tда")
    clean(box)
    assert "ПРОВЕРИТЬ: итог" in (box / "2_clean" / gate.SUMS).read_text("utf-8")
    assert "ПРОВЕРИТЬ" in (box / gate.PAGE).read_text("utf-8")


def test_sums_in_word_and_excel(box):
    x = docx.Document()
    x.add_paragraph(DEAL)
    t = x.add_table(4, 3)
    for c, s in zip([c for r in t.rows for c in r.cells], ("Работа", "Кол-во", "Сумма", "Стены", "4", "8 000", "Полы", "2", "5 500", "Итого", "", "13 500")):
        c.text = s
    x.save(box / "1_in" / "договор.docx")
    w = openpyxl.Workbook()
    for r in (["Работа", "Кол-во", "Цена", "Сумма"], ["Стены", 4, 2000, 8000], ["Полы", 2, 2750.5, 5501], ["Итого", None, None, 13501]):
        w.active.append(r)
    w.save(box / "1_in" / "смета.xlsx")
    say(box, "@цены\tда")
    gate.main(["mask", "novyj"])
    p = box / gate.COLS
    p.write_text(p.read_text("utf-8").replace("\n- ", "\n+ "), "utf-8")
    clean(box)
    cells = [c.value for r in openpyxl.load_workbook(next((box / "2_clean").glob("*.xlsx"))).active.iter_rows() for c in r]
    assert 4 in cells and not {2000, 8000, 5501, 13501, 2750.5} & set(cells)
    sums = (box / "2_clean" / gate.SUMS).read_text("utf-8")
    assert sums.count("итог колонки сходится") == 2 and " = 4 × " in sums
    clean_x = next((box / "2_clean").glob("*.xlsx"))
    assert gate.main(["restore", "novyj", str(clean_x)]) == 0
    back = [c.value for r in openpyxl.load_workbook(next((box / "3_out").glob("*.xlsx"))).active.iter_rows() for c in r]
    assert {2000, 8000, 5501, 13501, 2750.5, 4} <= set(back), "числа вернулись числами"


def test_human_mark_of_sum(box):
    (box / "1_in" / "чат.txt").write_text("Отдал 777 монет и ещё 777.", "utf-8")
    say(box, "777;СУММА")
    assert clean(box)["чат"] == "Отдал [СУММА_1001] монет и ещё [СУММА_1001]."


def test_requisites_win_over_sums():
    segs = [("Оплата на счёт 40817810400000012345, ИНН 7701234567, тел. +7 916 123-45-67, сумма 5 000 руб.", "")]
    from pdgate.vault import Vault
    out, st, *_ = engine.mask_segments(segs, Vault(), extra={"prices": True})
    assert st["СУММА"] == 1 and st["СЧЕТ"] == 1 and st["ТЕЛЕФОН"] == 1 and "5 000" not in out[0]


def test_group_and_sum_have_exact_borders(box):
    """Программа приняла «Набережной принял задаток 200» за адрес: группа и сумма лишнего не поглощают."""
    t = "Клуб Синий Кит на Набережной принял задаток 200 000 (двести тысяч) рублей. Жильё в р.п. Ленино, дом 5."
    (box / "1_in" / "чат.txt").write_text(t, "utf-8")
    say(box, here(t, "Синий Кит на Набережной", 0, "КОМПАНИЯ"), "@цены\tда")
    got = clean(box)["чат"]
    assert got.startswith("Клуб [КОМПАНИЯ_1001] [") and "[СУММА_1001] ([СУММА_1001-2]) рублей" in got
