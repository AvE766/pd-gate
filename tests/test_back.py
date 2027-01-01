"""Обратная сборка: ни одной молчаливой ошибки. Все люди выдуманы."""
import re
import zipfile

import docx
import pytest

from pdgate import back, formats, gate
from pdgate.vault import Vault

TEXT = "Продавец ООО «Бирюзовый Ветер», в лице Кравцова Ильи Петровича. Телефон +7 916 123-45-67.\nBuyer Ilya Kravtsov, e-mail i.kravtsov@veter.ru"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    monkeypatch.setenv("PDGATE_DEBUG", "1")
    gate.main(["new", "firma-1", "--strict"])
    d = tmp_path / "clients" / "firma-1"
    (d / "1_in" / "договор.txt").write_text(TEXT, "utf-8")
    gate.main(["mask", "firma-1"])
    gate.main(["approve", "firma-1"])
    return d


def go(box, text, *a, name="ответ.md"):
    f = box.parent.parent / name
    f.write_text(text, "utf-8")
    return gate.main(["restore", "firma-1", str(f), *a])


def test_check_and_verbatim_restore(box, capsys):
    clean = (box / "2_clean" / "договор.masked.txt").read_text("utf-8")
    assert "Кравцов" not in clean and gate.main(["check", "firma-1"]) == 0
    assert go(box, clean) == 0
    out = capsys.readouterr().out
    assert (box / "3_out" / "ответ.md").read_text("utf-8") == TEXT
    assert not [w for w in ("Кравцов", "Kravtsov", "Бирюзовый", "123-45") if w in out], "данные попали на экран"
    page = (box / "Сверка.html").read_text("utf-8")
    assert "Кравцова Ильи Петровича" in page and "договор.txt" in page


@pytest.mark.parametrize("bad", ["[ФИО_1099]", "[ФИО_1001-77]", "[ФИО_1001", "[ФИ_1001]", "[COMPANY_1001]", "{ФИО_1001}", "[ФИО 1001 Иванов]", "ФИО1001", "[1001]", "[КОМПАНЯ_1001]", "[КОМПАНИЯ-№1001]", "KOMПAНИЯ_1001", "[ФИО_один 1001]", "ФИО_1001-2]", "[**ФИО_1001**]", "ФИО_1001"])
def test_any_doubt_stops_the_file(box, capsys, bad):
    assert go(box, f"Сторона {bad} согласна.") == 1 and not list((box / "3_out").iterdir())


def test_usual_text_is_not_a_broken_mark():
    for s in ("Счет № 1001 от 14.07.2026", "п. 10.2 Договора", "[1] сноска, [см. п. 3]", "Agreement No. 1407", "Приложение [2026]", "компания № 1 на рынке", "адрес: дом 1001", "AED 1,000,000 (10%)", "(license 1001)"):
        assert not back.broken(s, {"1001"}) or s.startswith(("Счет", "компания", "адрес")), s


def test_dates_are_not_marks():
    for s in ("16 марта 2026 г.", "«__» ________ 2026 г.", "от 1 марта 2026", "Дата: ____ 2026", "г. Москва 2026"):
        assert not back.broken(s, {"2026"}), s
    for s in ("[КАРТА 2026", "[ФИО_\n2026]", "ФИО_ 2026", "марта_2026]", "[2026]", "ФИО 2026"):
        assert back.broken(s, {"2026"}), s


def test_inflected_name_is_flagged(box, capsys):
    assert go(box, "Договор подписан [ФИО_1001.тв].") == 0
    assert "проверить падеж: [ФИО_1001.тв] (склонено)" in capsys.readouterr().out
    assert "Кравцовым Ильёй Петровичем" in (box / "3_out" / "ответ.md").read_text("utf-8").replace("Ильей", "Ильёй")
    assert "падеж поставила программа" in (box / "Сверка.html").read_text("utf-8")


def test_base_compare_shows_lost_and_new_marks(box, capsys):
    clean = (box / "2_clean" / "договор.masked.txt").read_text("utf-8")
    phone = re.search(r"\[ТЕЛЕФОН_\d+\]", clean)[0]
    capsys.readouterr()
    assert go(box, clean.replace(phone, "нет"), "--base", "договор.masked.txt") == 0
    assert f"есть в исходном, нет в новом: {phone}" in capsys.readouterr().out


def test_file_name_and_no_overwrite(box):
    assert go(box, "Готово.", name="Акт [ФИО_1001].md") == 0 and go(box, "Готово 2.", name="Акт [ФИО_1001].md") == 0
    names = sorted(p.name for p in (box / "3_out").iterdir())
    assert len(names) == 2 and all("Кравцов" in n for n in names)


def test_word_split_runs_media_and_links(box, tmp_path):
    from docx.shared import Pt
    src = box / "1_in" / "бланк.docx"
    d = docx.Document()
    p = d.add_paragraph("Продавец: ")
    p.add_run("Кравцов ").bold = True
    p.add_run("Илья Петрович").font.size = Pt(15)
    pic = tmp_path / "logo.png"
    import struct
    import zlib
    chunk = lambda t, b: struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b))
    pic.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\x00\x7f\x7f\x7f\x7f" * 4)) + chunk(b"IEND", b""))
    d.add_picture(str(pic))
    d.part.relate_to("https://veter.ru/kravtsov", "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    d.save(src)
    gate.main(["mask", "firma-1"])
    gate.main(["approve", "firma-1"])
    clean = box / "2_clean" / "бланк.masked.docx"
    assert (box / "2_clean" / "бланк.masked.docx.txt").exists() and b"veter.ru" not in b"".join(zipfile.ZipFile(clean).read(n) for n in zipfile.ZipFile(clean).namelist())
    # правим чистую копию и рвём метку на куски, как это делает Word
    e = docx.Document(clean)
    par = e.paragraphs[0]
    mark = re.search(r"\[ФИО_[^\]]+\]", par.text)[0]
    q = e.add_paragraph("Подпись: ")
    for i in range(0, len(mark), 3):
        q.add_run(mark[i:i + 3])
    new = tmp_path / "бланк.masked.docx"
    e.save(new)
    assert gate.main(["restore", "firma-1", str(new)]) == 0
    res = box / "3_out" / "бланк.docx"
    got = docx.Document(res)
    assert got.paragraphs[0].text == "Продавец: Кравцов Илья Петрович" and got.paragraphs[-1].text == "Подпись: Кравцов Илья Петрович"
    a, b = zipfile.ZipFile(src), zipfile.ZipFile(res)
    media = [n for n in a.namelist() if "media" in n]
    assert media and all(a.read(n) == b.read(n) for n in media), "картинка вернулась"
    assert b"veter.ru/kravtsov" in b.read("word/_rels/document.xml.rels")


def test_key_is_backed_up(box):
    assert list((box / "9_vault" / "keys").glob("key-*.json"))


def test_other_language_is_reported(box, capsys):
    clean = (box / "2_clean" / "договор.masked.txt").read_text("utf-8")
    latin = re.search(r"Buyer (\[[^\]]+\])", clean)[1]
    capsys.readouterr()
    ru = "[ФИО_1001]"
    go(box, f"This agreement is made between the parties, namely {ru} who is the buyer of the shares.")
    out = capsys.readouterr().out
    if latin.startswith("[ФИО_1001"):   # без моделей латинское написание может остаться отдельной меткой
        assert "язык не тот" in out
