"""PDF и фото в шлюзе. Все люди и компании выдуманные."""
import re
import subprocess

import pytest

from pdgate import engine, gate, intl, pii

pdfium = pytest.importorskip("pypdfium2")
need = pytest.mark.skipif(not pii.ready(), reason="нет папки models")

BODY = """<h2>Service Agreement No. 77/2026</h2>
<p>This Agreement is made on 3 March 2026 between Tarnholm Marine FZCO (“Tarnholm”), licence No. TMF-448120, represented by Mr Edvin Sørgaard, passport No. K7742190,
and OOO «Бирюзовый Ветер», в лице директора Кравцова Ильи Петровича. The fee is AED 125,000.00.</p>
<table><tr><td>IBAN</td><td>AE07 0331 2345 6789 0123 456</td></tr><tr><td>E-mail</td><td>e.sorgaard@tarnholm-marine.com</td></tr></table>"""
SECRET = ["Tarnholm", "Sørgaard", "K7742190", "TMF-448120", "Бирюзовый", "Кравцов", "6789 0123", "sorgaard@"]


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    from bench import pdfkit
    d = tmp_path_factory.mktemp("pdf")
    (d / "a.html").write_text("<!doctype html><meta charset=utf-8>" + pdfkit.CSS + BODY, "utf-8")
    subprocess.run([pdfkit.EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={d / 'p'}", f"--print-to-pdf={d / 'a.pdf'}", (d / "a.html").as_uri()], capture_output=True, timeout=90)
    if not (d / "a.pdf").exists():
        pytest.skip("нет Edge")
    return d / "a.pdf"


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.new("firma-1", True, True)
    return tmp_path / "clients" / "firma-1"


def clean_of(box):
    return "\n".join(p.read_text("utf-8") for p in gate.files(box / "2_clean"))


@need
def test_digital_pdf_full_cycle(box, made, capsys):
    (box / "1_in" / "договор Кравцова.pdf").write_bytes(made.read_bytes())
    assert gate.main(["mask", "firma-1"]) == 0
    page = (box / "Проверка.html").read_text("utf-8")
    assert "data:image/jpeg" in page and "class=pg" in page and "Страница 1" in page
    assert gate.main(["approve", "firma-1"]) == 0
    out = capsys.readouterr().out
    text = clean_of(box)
    for s in SECRET:
        assert s not in text and s not in out
    assert "125,000.00" in text and "3 March 2026" in text and "77/2026" in text
    # одна компания, один номер
    assert len(set(re.findall(r"\[КОМПАНИЯ_(\d+)", text))) == 2
    answer = box.parent.parent / "answer.md"
    answer.write_text(text, "utf-8")
    gate.main(["restore", "firma-1", str(answer)])
    back = (box / "3_out" / "answer.md").read_text("utf-8")
    assert "Edvin Sørgaard" in back and "AE07 0331 2345 6789 0123 456" in back


@need
def test_scan_and_photo(box, made):
    from bench import pdfkit
    scan = box / "1_in" / "scan.pdf"
    scan.write_bytes(made.read_bytes())
    pdfkit.degrade(scan, "scan", 3)
    pdfium.PdfDocument(made)[0].render(scale=2.2).to_pil().rotate(90, expand=True).save(box / "1_in" / "photo.jpg")
    assert gate.main(["mask", "firma-1"]) == 0
    gate.main(["approve", "firma-1"])
    text = clean_of(box)
    assert text.count("Service Agreement") == 2 and "распознано" in text
    for s in ("Tarnholm", "7742190", "448120", "Кравцов", "6789", "rgaard"):
        assert s not in text


@need
def test_locked_and_empty_and_broken(box, capsys):
    (box / "1_in" / "bad.pdf").write_bytes(b"%PDF-1.4 nothing")
    empty = pdfium.PdfDocument.new()
    empty.new_page(300, 300)
    empty.save(box / "1_in" / "empty.pdf")
    assert gate.main(["mask", "firma-1"]) == 0
    out = capsys.readouterr().out
    assert "страниц без текста 1" in out and "Не обработано файлов: 1" in out


@need
def test_word_kept_visible_by_human(box, made):
    (box / "1_in" / "a.pdf").write_bytes(made.read_bytes())
    with open(box / "Словарь.txt", "a", encoding="utf-8") as f:
        f.write("-Tarnholm\nAgreement;КОМПАНИЯ\n")
    gate.main(["mask", "firma-1"])
    gate.main(["approve", "firma-1"])
    text = clean_of(box)
    assert "Tarnholm" in text and "Sørgaard" not in text and "Agreement" not in text


@pytest.mark.parametrize("text,gone", [
    ("licence number DMCC-884213, Tax Registration Number 100384756200003", ["884213", "100384756200003"]),
    ("having its registered office at 14 Quayside Walk, Aberdeen AB11 5BQ, United Kingdom, represented by", ["Quayside", "AB11"]),
    ("JSC Kedrovy Bereg and ООО«ТрансВектор Логистик» agree", ["Kedrovy", "ТрансВектор", "Логистик"]),
    ("WILL YOUNG and Mark Stone signed. Mr Young will pay. Initials: WY", ["WILL", "YOUNG", "Stone", "WY"]),
    ('"Fee" and "Term". Tern Hill Media Limited, of 5 Park Road, London N1 4AA ("Tern Hill"). Tern Hill shall keep the data', ["Tern Hill"]),
    ("О00 «Нива Плюс» и АО «Торговая сеть „Василёк“» (далее — Заказчик, «Василёк»). Василёк обязуется", ["Нива", "Василёк"]),
    ("Emirates ID 784-1985-1234567-1, isikukood 48505120234, personnummer 850512-1234", ["784-", "48505120234", "850512"]),
])
@need
def test_contract_phrases(text, gone):
    from pdgate.vault import Vault
    out = engine.mask_segments([(text, "")], Vault(), deep=True, firms=True)[0][0]
    for g in gone:
        assert g not in out, out


def test_take_moves_file_silently(box, tmp_path, capsys):
    f = tmp_path / "Секретов договор.pdf"
    f.write_bytes(b"%PDF-1.4")
    capsys.readouterr()
    assert gate.main(["take", "firma-1", str(f)]) == 0
    assert not f.exists() and (box / "1_in" / f.name).exists() and "Секретов" not in capsys.readouterr().out


def test_iban_and_cover():
    assert intl.iban_ok("GB82 WEST 1234 5698 7654 32") and not intl.iban_ok("GB82 WEST 1234 5698 7654 33")
    from pdgate.rules import Span
    got = intl.cover("Anna Berg Holding AB", [Span(0, 9, "ФИО", 50), Span(5, 20, "КОМПАНИЯ", 76)])
    assert [(s.start, s.stop) for s in got] == [(0, 4), (5, 20)]
