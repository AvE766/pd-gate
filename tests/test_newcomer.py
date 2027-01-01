"""Ошибки новичка: программа называет причину и не выдаёт пустую работу за успех. Все люди выдуманы."""
import openpyxl
import pytest

from pdgate import back, fname, gate

TEXT = "Кравцов Илья Петрович, тел. +7 916 123-45-67"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.main(["new", "novyj"])
    d = tmp_path / "clients" / "novyj"
    (d / "1_in" / "чат.txt").write_text(TEXT, "utf-8")
    return d


def ready(d):
    assert gate.main(["mask", "novyj"]) == 0 and gate.main(["approve", "novyj"]) == 0


@pytest.mark.parametrize("cmd", ["mask", "apply", "approve", "check", "status", "rename", "plain"])
def test_unknown_client_is_an_error(box, capsys, monkeypatch, cmd):
    monkeypatch.setattr(gate, "clipboard", lambda: ("", lambda: None))
    assert gate.main([cmd, "opechatka"]) == 2
    assert "Такого клиента нет" in capsys.readouterr().out
    assert not (box.parent / "opechatka").exists()


def test_restore_names_the_reason(box, tmp_path, capsys):
    ready(box)
    (tmp_path / "ответ.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    (tmp_path / "ответ.docx").write_bytes(b"not a zip")
    (tmp_path / "ответ.txt").write_text("Просто текст", "utf-8")
    for f, why in (("нет.txt", "такого файла нет"), ("ответ.doc", "сохраните файл как DOCX"), ("ответ.docx", "повреждён"), ("ответ.txt", "меток в нём нет")):
        capsys.readouterr()
        assert gate.main(["restore", "novyj", str(tmp_path / f)]) == 1
        assert why in capsys.readouterr().out
    assert not list((box / "3_out").iterdir())


def test_base_without_extension(box, capsys):
    ready(box)
    clean = next((box / "2_clean").iterdir())
    assert gate.main(["restore", "novyj", str(clean), "--base", clean.stem]) == 0
    assert gate.main(["restore", "novyj", str(clean), "--base", "другой"]) == 1
    assert "Чистой копии с таким именем нет" in capsys.readouterr().out


def test_mask_tells_which_file_failed(box, capsys):
    (box / "1_in" / "а старый.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    (box / "1_in" / "б битый.docx").write_bytes(b"not a zip")
    assert gate.main(["mask", "novyj"]) == 0
    out = capsys.readouterr().out
    assert "Файл 1: НЕ ОБРАБОТАН, формат .doc" in out and "Файл 2: НЕ ОБРАБОТАН, не открывается" in out and "Файл 3: ТЕЛЕФОН 1, ФИО 1" in out


def test_file_open_elsewhere(box, capsys, monkeypatch):
    ready(box)
    monkeypatch.setattr(back, "build", lambda *a: (_ for _ in ()).throw(PermissionError()))
    assert gate.main(["restore", "novyj", str(next((box / "2_clean").iterdir()))]) == 1
    assert "открыт в другой программе" in capsys.readouterr().out


def test_moved_program_explains_itself(box):
    text = (box / "СПРЯТАТЬ.cmd").read_text("utf-8")
    assert "if not exist" in text and "gate.py mask novyj" in text


def test_check_of_workbook_with_hidden_numbers(box, capsys):
    w = openpyxl.Workbook()
    for r in (["Клиент", "Телефон", "Сумма", "Дата"], ["Кравцов Илья Петрович", 79161234567, 1500, None], ["Лебедева Анна", "+7 903 555-01-02", 23.5, "12.03.2026"]):
        w.active.append(r)
    w.save(box / "1_in" / "клиенты.xlsx")
    ready(box)
    assert gate.main(["check", "novyj"]) == 0, capsys.readouterr().out


def test_usual_words_in_file_names():
    for w in ("чат", "Чат", "чат2", "звонок", "договор3", "Запись"):
        assert fname.familiar(w), w
    for w in ("Гончар", "гончар2", "Ракушка", "чатский"):
        assert not fname.familiar(w), w
