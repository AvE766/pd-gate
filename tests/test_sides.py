"""Перепутанные стороны при возврате. Все люди, фирмы и номера выдуманы."""
import re

import docx
import pytest

from bench import sidesrun
from pdgate import back, gate, sides

BASE = """[ФИО_1001], паспорт [ПАСПОРТ_1002], именуемый в дальнейшем «Продавец», и [ФИО_1003], паспорт [ПАСПОРТ_1004], именуемый в дальнейшем «Покупатель», заключили договор.
Цена перечисляется на счёт Продавца [СЧЕТ_1005]. Возврат идёт на счёт Покупателя [СЧЕТ_1006].
Продавец: ____________ [ФИО_1001]
Покупатель: ____________ [ФИО_1003]"""


def look(new, base=BASE):
    f = sides.compare(sides.facts([(new, "")]), sides.Index([sides.facts([(base, "")])]))
    return {new[at:].split("]")[0] + "]": v[0] for (_, at), v in f.items()}


def test_same_document_has_no_alarms():
    assert look(BASE) == {}


@pytest.mark.parametrize("new,mark", [
    ("Продавец: [ФИО_1003]", "[ФИО_1003]"),
    ("Акт подписали [ФИО_1003] (Продавец) и [ФИО_1001] (Покупатель).", "[ФИО_1001]"),
    ("Оплата на счёт Продавца [СЧЕТ_1006].", "[СЧЕТ_1006]"),
    ("Покупатель переводит деньги на счёт [СЧЕТ_1006].", "[СЧЕТ_1006]"),
    ("Buyer: [ФИО_1001], passport [ПАСПОРТ_1002]", "[ФИО_1001]"),
    ("Получил деньги [ФИО_1001], паспорт [ПАСПОРТ_1004].", "[ПАСПОРТ_1004]"),
    ("| Продавец | Покупатель |\n| [ФИО_1003] | [ФИО_1001] |", "[ФИО_1003]"),
    (BASE.split("\n")[0] + " Счёт Продавца [СЧЕТ_1006].", "[СЧЕТ_1006]"),
    ("Signed for the Seller by [ФИО_1003]", "[ФИО_1003]"),
    ("**Покупатель**\n[ФИО_1001]\nр/с [СЧЕТ_1005]", "[СЧЕТ_1005]"),
])
def test_swap_is_seen(new, mark):
    assert mark in look(new)


@pytest.mark.parametrize("new", [
    "Покупатель переводит деньги на счёт [СЧЕТ_1005].",
    "Продавец передал ключи Покупателю [ФИО_1003.дат].",
    "Подписи: [ФИО_1001] / Продавец, [ФИО_1003] / Покупатель",
    "| | Продавец | Покупатель |\n| Паспорт | [ПАСПОРТ_1002] | [ПАСПОРТ_1004] |",
    "The Seller, [ФИО_1001], returns the money to the Buyer's account [СЧЕТ_1006].",
    "Поставщик [ФИО_1001], Арендатор [ФИО_1003]",   # стороны названы иначе: сравнивать не с чем
    "Представитель [ФИО_1099] без роли в исходном договоре, Продавец [ФИО_1098]",
])
def test_right_text_is_quiet(new):
    assert look(new) == {}


def test_working_pairs_do_not_get_worse(capsys):
    sidesrun.main("work", False)
    out = capsys.readouterr().out
    assert "ложных тревог 0" in out
    assert int(re.search(r"место показано: (\d+)", out)[1]) >= 47


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    monkeypatch.setenv("PDGATE_DEBUG", "1")
    gate.main(["new", "firma-2", "--strict"])
    d = tmp_path / "clients" / "firma-2"
    x = docx.Document()
    x.add_paragraph("Кравцов Илья Петрович, именуемый в дальнейшем «Продавец», и Лебедева Анна Сергеевна, именуемая в дальнейшем «Покупатель», заключили договор.")
    t = x.add_table(rows=2, cols=2)
    for c, s in zip([c for r in t.rows for c in r.cells], ("Продавец", "Покупатель", "р/с 40817810400000012345", "р/с 40817810900000067890")):
        c.text = s
    x.save(d / "1_in" / "договор.docx")
    gate.main(["mask", "firma-2"])
    gate.main(["approve", "firma-2"])
    return d


def test_docx_table_and_report(box, tmp_path, capsys):
    clean = next(p for p in (box / "2_clean").iterdir() if p.suffix == ".docx")
    accounts = re.findall(r"\[СЧЕТ_\d+\]", "\n".join(back.texts(clean)))
    assert len(accounts) == 2
    for order, alarm in ((accounts, False), (accounts[::-1], True)):
        x = docx.Document(clean)
        for c, m in zip(x.tables[0].rows[1].cells, order):
            c.text = "р/с " + m
        new = tmp_path / f"новый{alarm}.docx"
        x.save(new)
        capsys.readouterr()
        for extra in ([], ["--base", clean.name]):
            assert gate.main(["restore", "firma-2", str(new), *extra]) == 0
            out = capsys.readouterr().out
            page = (box / "Сверка.html").read_text("utf-8")
            assert ("та ли сторона" in out) is alarm and ("Та ли это сторона?" in page) is alarm
            assert "Кравцов" not in out and "408178" not in out, "данные попали на экран"
            assert "Проверьте, кому уйдёт платёж" in page or alarm
