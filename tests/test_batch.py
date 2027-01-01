"""Пачка документов: кнопка «СПРЯТАТЬ», общий список сомнительного, отпечатки проверенного. Все люди выдуманы."""
import re

import pytest

from pdgate import gate

TWO = {"а.txt": "Звонил Орлов Вадим. Зюзюка подтвердила.", "б.txt": "Счёт для ООО «Хлебный дом» готов. Зюзюка молчит."}


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.main(["new", "pack-1"])
    d = tmp_path / "clients" / "pack-1"
    for n, t in TWO.items():
        (d / "1_in" / n).write_text(t, "utf-8")
    return d


def press(monkeypatch, text):
    gone = []
    monkeypatch.setattr(gate, "clipboard", lambda: (text, lambda: gone.append(1)))
    return gate.main(["apply", "pack-1"]), gone


def clean(box):
    gate.main(["approve", "pack-1"])
    return "\n".join(p.read_text("utf-8") for p in gate.files(box / "2_clean"))


def test_button_takes_marks_from_clipboard(box, monkeypatch, capsys):
    assert (box / gate.BUTTON).exists()
    code, gone = press(monkeypatch, "# PD-GATE pack-1 словарь\r\nЗюзюка;ФИО\r\n")
    out = capsys.readouterr().out
    assert code == 0 and gone and "Зюзюка" not in out, "буфер очищен, данные не напечатаны"
    press(monkeypatch, "# PD-GATE pack-1 словарь\nЗюзюка;ФИО\n")
    assert (box / "Словарь.txt").read_text("utf-8").count("Зюзюка;ФИО") == 1
    assert "Зюзюка" not in clean(box)


def test_last_decision_wins(box, monkeypatch):
    press(monkeypatch, "# PD-GATE pack-1 словарь\nЗюзюка;ФИО\n")
    press(monkeypatch, "# PD-GATE pack-1 словарь\n-Зюзюка\n")
    assert "Зюзюка;ФИО" not in (box / "Словарь.txt").read_text("utf-8")
    assert "Зюзюка" in clean(box)


def test_foreign_clipboard_is_ignored(box, monkeypatch):
    before = (box / "Словарь.txt").read_text("utf-8")
    code, gone = press(monkeypatch, "просто скопированный текст")
    assert code == 0 and not gone and (box / "Словарь.txt").read_text("utf-8") == before
    with pytest.raises(SystemExit):
        press(monkeypatch, "# PD-GATE drugoi-2 словарь\nЗюзюка\n")
    assert (box / "Словарь.txt").read_text("utf-8") == before


def test_columns_from_clipboard(box, monkeypatch):
    (box / "1_in" / "т.csv").write_text("Клиент;Статус\nОрлов Вадим;новый\n", "utf-8")
    press(monkeypatch, "")
    marks = (box / "Колонки.txt").read_text("utf-8").replace("- Статус", "+ Статус")
    press(monkeypatch, "# PD-GATE pack-1 колонки\n" + marks)
    assert "новый" in clean(box)


def test_page_lists_doubts_of_all_files_and_keeps_fingerprints(box, monkeypatch):
    prints = lambda: re.findall(r"data-h=(\w+)", (box / "Проверка.html").read_text("utf-8"))
    press(monkeypatch, "")
    page = (box / "Проверка.html").read_text("utf-8")
    assert "Начните отсюда" in page and "<a class=no>Хлебный дом</a>" in page and page.count("class='file fold'") == 2
    one = prints()
    press(monkeypatch, "# PD-GATE pack-1 словарь\nХлебный дом;КОМПАНИЯ\n")
    two = prints()
    assert one[1] == two[1] and one[2] != two[2], "нетронутый файл остаётся проверенным, изменённый смотрим снова"


def test_cache_lives_in_vault_and_forgets_removed_files(box, monkeypatch):
    pdfium = pytest.importorskip("pypdfium2")
    doc = pdfium.PdfDocument.new()
    doc.new_page(200, 200)
    doc.save(box / "1_in" / "x.pdf")
    from pdgate import formats
    press(monkeypatch, "")
    if not (box / "9_vault" / "cache").exists():
        pytest.skip("нет моделей распознавания")
    assert len(list((box / "9_vault" / "cache").iterdir())) == 1
    formats.READ.clear()
    press(monkeypatch, "")   # второй раз страницы берутся из кеша
    (box / "1_in" / "x.pdf").unlink()
    press(monkeypatch, "")
    assert not list((box / "9_vault" / "cache").iterdir())


def test_part_of_hidden_piece_opens_and_rest_stays(box, monkeypatch):
    from pdgate import engine, rules
    from pdgate.vault import Vault
    text = "Берёза\nСклад\nООО Кедр"
    monkeypatch.setattr(engine, "detect", lambda segs, *a: (text, [(0, len(text), "")], [rules.Span(0, len(text), "КОМПАНИЯ", 70)]))
    run = lambda *w: engine.mask_segments([(text, "")], Vault(), list(w))[0][0]
    assert run() == "[КОМПАНИЯ_1]"
    one = ("Склад;ИЗ;Берёза Склад ООО Кедр", "НЕТ")
    assert re.fullmatch(r"\[КОМПАНИЯ_\d\]\nСклад\n\[КОМПАНИЯ_\d\]", run(one))
    two = run(one, ("Берёза;ИЗ;Берёза Склад ООО Кедр", "НЕТ"))
    assert two.startswith("Берёза\nСклад\n[") and "Кедр" not in two
    assert run(("Склад;ИЗ;другой кусок Склад", "НЕТ")) == "[КОМПАНИЯ_1]", "в других местах ничего не открывается"


def test_hiding_word_again_closes_opened_part(box):
    line = "-Директор Орлов;ИЗ;ООО Директор Орлов"
    gate.accept(box, "pack-1", f"# PD-GATE pack-1 словарь\n{line}\n")
    assert line in (box / "Словарь.txt").read_text("utf-8")
    from pdgate import engine
    assert ("Директор Орлов;ИЗ;ООО Директор Орлов", "НЕТ") in engine.load_dict(box / "Словарь.txt")
    gate.accept(box, "pack-1", "# PD-GATE pack-1 словарь\nОрлов;ФИО\n")
    assert line not in (box / "Словарь.txt").read_text("utf-8")


def test_hidden_piece_is_clickable_by_word():
    from pdgate import page
    h = page._marked("а ООО\nКедр б", [(2, 10, "[КОМПАНИЯ_1]")], set(), str)
    assert h.count("<mark") == 1 and '<u data-p="Кедр">' in h and 'data-w="ООО Кедр"' in h
    assert "<u" not in page._marked("+7 916 123-45-67", [(0, 16, "[ТЕЛЕФОН_1]")], set(), str), "номер открывается только целиком"


@pytest.mark.parametrize("text,want", [
    ("BUYER ILYA KRAVTSOV", "BUYER [КОМПАНИЯ_1]"), ("Sorgaard\nBUYER ILYA KRAVTSOV\nSELLER: KEDR LLC", "[КОМПАНИЯ_1]\nBUYER [КОМПАНИЯ_2]\nSELLER: [КОМПАНИЯ_3]"), ("BUYER", "[КОМПАНИЯ_1]"), ("KEDR BUYER", "[КОМПАНИЯ_1]"),
])
def test_party_role_is_not_glued_to_name(monkeypatch, text, want):
    from pdgate import engine, rules
    from pdgate.vault import Vault
    monkeypatch.setattr(engine, "detect", lambda segs, *a: (text, [(0, len(text), "")], [rules.Span(0, len(text), "КОМПАНИЯ", 70)]))
    assert re.sub(r"_(\d)-\d", r"_\1", engine.mask_segments([(text, "")], Vault())[0][0]) == want
