"""Задание второму ИИ: только метки, папки с настоящими данными не читаем. Все люди выдуманы."""
import pytest

from pdgate import gate

DEAL = "Продавец Орлов Вадим Петрович, счёт 40817810854400005678, и покупатель Лебедева Анна Сергеевна заключили договор."


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path / "data"))
    gate.main(["new", "para"])
    d = tmp_path / "data" / "clients" / "para"
    (d / "1_in" / "договор.txt").write_text(DEAL, "utf-8")
    gate.main(["mask", "para"])
    gate.main(["approve", "para"])
    return d


def test_task_has_marks_only(box, tmp_path, capsys):
    new = tmp_path / "акт.txt"
    new.write_text("Акт.\nПродавец [ФИО_1001] деньги получил.", "utf-8")
    assert gate.main(["sides", "para", str(new)]) == 0
    t = (tmp_path / "акт.стороны.md").read_text("utf-8")
    assert "2| Продавец [ФИО_1001]" in t and "[СЧЕТ_" in t and "не перепутаны ли стороны" in t
    assert not any(x in t for x in ("Орлов", "Лебедев", "40817"))


def test_task_refuses_real_data_and_unclear_base(box, tmp_path, capsys):
    assert gate.main(["sides", "para", str(box / "1_in" / "договор.txt")]) == 2 and not list((box / "1_in").glob("*.md"))
    new = tmp_path / "акт.txt"
    new.write_text("Без меток.", "utf-8")
    assert gate.main(["sides", "para", str(new)]) == 1
    new.write_text("[ФИО_1001]", "utf-8")
    assert gate.main(["sides", "para", str(new), "--base", "нет.txt"]) == 1
    assert gate.main(["sides", "para", str(tmp_path / "нет.txt")]) == 2


def test_restore_tells_agent_where_to_look_without_data(box, tmp_path, capsys):
    new = tmp_path / "акт.txt"
    clean = (box / "2_clean" / "договор.masked.txt").read_text("utf-8")
    new.write_text(clean + "\n" + clean, "utf-8")
    capsys.readouterr()
    assert gate.main(["restore", "para", str(new), "--base", "договор.masked.txt"]) == 0
    out = capsys.readouterr().out
    assert "название: акт.txt" in out and "другое число раз" in out and "есть в новом, нет в исходном: нет" in out
    assert "строка 1: [СЧЕТ_" in out and not any(x in out for x in ("Орлов", "Лебедев", "40817"))
    page = (box / "Сверка.html").read_text("utf-8")
    assert "class=top" in page and "<span class=src>40817810854400005678</span>" in page


def test_name_of_ready_file_with_data_is_not_shown(box, tmp_path, capsys):
    import re
    mark = re.search(r"\[ФИО_\d+\]", (box / "2_clean" / "договор.masked.txt").read_text("utf-8"))[0]
    new = tmp_path / f"акт {mark}.txt"
    new.write_text(f"Принял {mark}.", "utf-8")
    capsys.readouterr()
    assert gate.main(["restore", "para", str(new)]) == 0
    out = capsys.readouterr().out
    assert "не показано" in out and "Орлов" not in out and "Лебедев" not in out


def test_table_row_stays_a_row(tmp_path):
    import docx
    from pdgate import back
    x = docx.Document()
    x.add_paragraph("Подписи")
    t = x.add_table(1, 2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Продавец [ФИО_1001]", "Покупатель [ФИО_1002]"
    x.sections[0].header.paragraphs[0].text = "Договор [РЕГНОМЕР_1003]"
    x.save(tmp_path / "a.docx")
    assert back.flat(tmp_path / "a.docx") == ["Подписи", "Продавец [ФИО_1001] | Покупатель [ФИО_1002]", "Договор [РЕГНОМЕР_1003]"]
