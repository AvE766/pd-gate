"""Проверки рисков из брифа. Все люди выдуманы."""
import re
import zipfile

import docx
import openpyxl
import pytest

from pdgate import cli, engine, rules
from pdgate.vault import Vault

SECRET = ["Кузнецов", "кузнецов", "9161234567", "916 123", "500100732259", "Баумана"]
TXT = "Кузнецов Пётр Сергеевич, тел. +7 916 123-45-67, ИНН 500100732259, живёт: г. Казань, ул. Баумана, д. 5, кв. 12."


def mask(t, v=None, words=()):
    v = v or Vault()
    return engine.mask_segments([(t, "")], v, words)[0][0], v


def run(tmp_path, *a):
    return cli.main([*map(str, a), "--vault", str(tmp_path / "v" / "key.json")])


def test_checksums():
    assert rules.inn_ok("7707083893") and rules.inn_ok("500100732259") and not rules.inn_ok("7707083894")
    assert rules.ogrn_ok("1027700132195") and not rules.ogrn_ok("1027700132196")
    assert rules.snils_ok("11223344595") and not rules.snils_ok("11223344596")
    assert rules.luhn_ok("4111111111111111") and not rules.luhn_ok("4111111111111112")
    assert rules.words_to_digits("восемь девятьсот шестнадцать сто двадцать три сорок пять ноль семь") == "89161234507"


def test_cli_prints_no_data(tmp_path, capsys):
    f = tmp_path / "Кузнецов Пётр.txt"
    f.write_text(TXT, "utf-8")
    assert run(tmp_path, "mask", f, "--out", tmp_path / "clean") == 0
    out = "".join(capsys.readouterr())
    names = [p.name for p in (tmp_path / "clean").iterdir()]
    for s in SECRET:
        assert s not in out
        assert not any(s in n for n in names), "фамилия осталась в имени файла"
    clean = next((tmp_path / "clean").iterdir())
    assert not any(s in clean.read_text("utf-8") for s in SECRET)
    assert run(tmp_path, "unmask", clean, "--out", tmp_path / "back") == 0
    assert next((tmp_path / "back").iterdir()).read_text("utf-8") == TXT
    assert not any(s in "".join(capsys.readouterr()) for s in SECRET)


def test_errors_do_not_leak(tmp_path, capsys):
    f = tmp_path / "Кузнецов.docx"
    f.write_text(TXT, "utf-8")   # не настоящий docx
    assert run(tmp_path, "mask", f, "--out", tmp_path / "clean") == 1
    assert not any(s in "".join(capsys.readouterr()) for s in SECRET)


@pytest.mark.parametrize("mark,want", [
    ("[ФИО_1]", "Кузнецов Пётр Сергеевич"), ("[ФИО_1.дат]", "Кузнецову Петру Сергеевичу"), ("[фио_1.тв]", "Кузнецовым Петром Сергеевичем"),
    ("[ФИО 1]", "Кузнецов Пётр Сергеевич"), (r"\[ФИО\_1.род\]", "Кузнецова Петра Сергеевича"), ("ФИО_1", "Кузнецов Пётр Сергеевич"),
    ("[ФИО_1.дательный]", "Кузнецову Петру Сергеевичу"), ("[ФИО_1]у", "Кузнецову Петру Сергеевичу"), ("**[ФИО_1]**", "**Кузнецов Пётр Сергеевич**"),
])
def test_model_mangles_marks(mark, want):
    _, v = mask("Клиент Кузнецов Пётр Сергеевич оплатил.")
    assert v.restore(mark)[0] == want


def test_preposition_without_case():
    _, v = mask("Клиент Кузнецов Пётр Сергеевич оплатил.")
    assert v.restore("Письмо для [ФИО_1].")[0] == "Письмо для Кузнецова Петра Сергеевича."


def test_unknown_mark_is_kept_and_counted():
    _, v = mask(TXT)
    assert v.restore("[ФИО_99] и [ТЕЛЕФОН_7]") == ("[ФИО_99] и [ТЕЛЕФОН_7]", {"вставлено": 0, "просклонено": 0, "неизвестных": 2})


def test_same_person_same_number():
    t, _ = mask("Кузнецов Пётр Сергеевич пришёл. Кузнецову П.С. выдали договор. Позвоните Петру Сергеевичу.")
    assert set(re.findall(r"ФИО_(\d+)", t)) == {"1"}


def test_source_already_has_marks():
    src = "Шаблон [ФИО_1] и настоящий Кузнецов Пётр Сергеевич"
    t, v = mask(src)
    assert "[ФИО_2]" in t and v.restore(t)[0] == src


def test_vault_shared_between_files(tmp_path):
    for n in "ab":
        (tmp_path / f"{n}.txt").write_text("Звонил Кузнецов Пётр Сергеевич", "utf-8")
        assert run(tmp_path, "mask", tmp_path / f"{n}.txt", "--out", tmp_path / "c") == 0
    assert (tmp_path / "c" / "a.masked.txt").read_text("utf-8") == (tmp_path / "c" / "b.masked.txt").read_text("utf-8") == "Звонил [ФИО_1]"


def test_dictionary():
    t, _ = mask("Работаем с Северным Ветром и проектом Альбатрос-7.", words=[("Северный Ветер", "СЛОВАРЬ"), ("Альбатрос-7", "СЛОВАРЬ")])
    assert "Альбатрос" not in t


def test_docx_hidden_places(tmp_path):
    d = docx.Document()
    d.core_properties.author = "Кузнецов Пётр"
    d.sections[0].header.paragraphs[0].text = "Исполнитель Кузнецов Пётр Сергеевич"
    d.sections[0].footer.paragraphs[0].text = "тел. +7 916 123-45-67"
    p = d.add_paragraph("Договор с ")
    for part in ("Кузне", "цовым Пет", "ром Серге", "евичем"):
        p.add_run(part).bold = True
    p.add_run(" подписан.")
    src = tmp_path / "d.docx"
    d.save(src)
    assert run(tmp_path, "mask", src, "--out", tmp_path / "c") == 0
    dst = tmp_path / "c" / "d.masked.docx"
    with zipfile.ZipFile(dst) as z:
        whole = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith((".xml", ".rels")))
    text = re.sub(r"<[^>]+>", "", whole)
    assert "узнецов" not in text and "123-45-67" not in text and "цовым" not in text
    assert docx.Document(dst).paragraphs[0].text == "Договор с [ФИО_1-2.тв] подписан." or "ФИО_1" in docx.Document(dst).paragraphs[0].text
    assert run(tmp_path, "unmask", dst, "--out", tmp_path / "b") == 0
    assert docx.Document(tmp_path / "b" / "d.docx").paragraphs[0].text == "Договор с Кузнецовым Петром Сергеевичем подписан."


def test_xlsx_numbers_comments_hidden(tmp_path):
    from openpyxl.comments import Comment
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Клиент", "Телефон", "ИНН", "Сумма"])
    ws.append(["Кузнецов Пётр", 79161234567, 500100732259, 125000])
    ws["A2"].comment = Comment("Кузнецов Пётр просил скидку", "Кузнецов")
    h = wb.create_sheet("Кузнецов Пётр")
    h.sheet_state = "hidden"
    h["A1"] = "Кузнецову Петру перезвонить 8 916 123-45-67"
    wb.properties.creator = "Кузнецов Пётр"
    src = tmp_path / "t.xlsx"
    wb.save(src)
    assert run(tmp_path, "mask", src, "--out", tmp_path / "c") == 0
    dst = tmp_path / "c" / "t.masked.xlsx"
    with zipfile.ZipFile(dst) as z:
        whole = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist())
    for s in ("Кузнецов", "79161234567", "500100732259", "123-45-67"):
        assert s not in whole
    assert openpyxl.load_workbook(dst).worksheets[0]["D2"].value == 125000
    assert run(tmp_path, "unmask", dst, "--out", tmp_path / "b") == 0
    back = openpyxl.load_workbook(tmp_path / "b" / "t.xlsx").worksheets[0]
    assert [c.value for c in back[2]] == ["Кузнецов Пётр", 79161234567, 500100732259, 125000]


def test_plain_business_text_untouched():
    t = "Выручка 12 450 300 руб., рост 14,5%. Договор № 45 от 12.01.2026, срок 30 дней, НДС 20%."
    assert mask(t)[0] == t
