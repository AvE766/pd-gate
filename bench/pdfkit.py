"""Стенд для PDF: HTML с разметкой -> PDF (цифровой или «скан») -> шлюз -> сколько размеченного осталось видно.

python -m bench.pdfkit check <набор>        собрать PDF и посчитать разметку (программу не запускает)
python -m bench.pdfkit run <набор> [-v] [часть названия]
"""
import html
import importlib
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
TAGS = {"ФИО", "ТЕЛЕФОН", "EMAIL", "АДРЕС", "ПАСПОРТ", "ИНН", "СНИЛС", "ОГРН", "КАРТА", "СЧЕТ", "ДАТА_РОЖД", "АККАУНТ", "КОМПАНИЯ", "РЕГНОМЕР", "ПОЛИС", "ГОСНОМЕР", "VIN"}
SRC = re.compile(r"<<([A-ZА-Я_]+)(?:#([\w-]+))?\|(.+?)>>", re.S)
SCANS = {None, "scan", "photo", "fax"}
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CSS = "<style>@page{size:A4;margin:18mm 16mm}body{font:11pt/1.4 'Times New Roman',serif}table{border-collapse:collapse;width:100%}td,th{border:1px solid #444;padding:4px 6px;vertical-align:top}</style>"


def plain(s):
    s = re.sub(r"(?is)<(style|script).*?</\1>", " ", s)
    s = re.sub(r"(?i)</?(?:b|i|u|em|strong|span|sup|sub|small|font)\b[^>]*>", "", s)
    return html.unescape(re.sub(r"<[^>]+>", " ", s))


def truth(doc):
    """-> (размеченные места, остальной текст)."""
    marks = []
    for m in SRC.finditer(doc["html"]):
        assert m[1] in TAGS, f"{doc['title']}: неизвестный тип {m[1]}"
        marks.append((m[1], m[2] or "", " ".join(plain(m[3]).split())))
    rest = plain(SRC.sub(" \ue000 ", doc["html"]))
    assert "<<" not in rest and ">>" not in rest, f"{doc['title']}: незакрытая разметка"
    return marks, rest


def degrade(pdf, mode, seed):
    import io
    import cv2
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image
    rng = np.random.default_rng(seed)
    pages = []
    src = pdfium.PdfDocument(pdf)
    dpi = {"scan": 200, "photo": 170, "fax": 200}[mode]
    for page in src:
        a = np.array(page.render(scale=dpi / 72).to_pil().convert("L"))
        h, w = a.shape
        M = cv2.getRotationMatrix2D((w / 2, h / 2), float(rng.uniform(-1.2, 1.2)), 1)
        a = cv2.warpAffine(a, M, (w, h), borderValue=255)
        if mode == "photo":
            d = rng.uniform(0, 0.025, 8) * w
            p = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
            q = np.float32([[d[0], d[1]], [w - d[2], d[3]], [w - d[4], h - d[5]], [d[6], h - d[7]]])
            a = cv2.warpPerspective(a, cv2.getPerspectiveTransform(p, q), (w, h), borderValue=120)
            shade = np.linspace(0.72, 1.0, w)[None, :] * np.linspace(1.0, 0.85, h)[:, None]
            a = np.clip(a * shade, 0, 255)
        a = cv2.GaussianBlur(a.astype(np.float32), (0, 0), 0.8 if mode != "fax" else 0.5)
        a = np.clip(a + rng.normal(0, 7, a.shape), 0, 255).astype(np.uint8)
        if mode == "fax":
            a = ((a > 150) * 255).astype(np.uint8)
        buf = io.BytesIO()
        Image.fromarray(a).save(buf, "JPEG", quality=60 if mode != "fax" else 85)
        pages.append(Image.open(io.BytesIO(buf.getvalue())))
    src.close()
    pages[0].save(pdf, "PDF", save_all=True, append_images=pages[1:], resolution=dpi)


def build(name, only=""):
    mod = importlib.import_module(f"bench.pdfdocs_{name}")
    base = ROOT / "data" / f"pdf_{name}"
    work = base / "_build"
    work.mkdir(parents=True, exist_ok=True)
    out = []
    for i, doc in enumerate(mod.DOCS, 1):
        assert doc.get("scan") in SCANS, doc["title"]
        if only and only not in doc["title"]:
            continue
        marks, rest = truth(doc)
        pdf, src = base / f"{i:02}_{doc['title']}.pdf", work / f"{i:02}.html"
        page = "<!doctype html><meta charset=utf-8>" + CSS + SRC.sub(lambda m: m[3], doc["html"])
        stamp = page + f"<!-- {doc.get('scan')} -->"
        if not pdf.exists() or not src.exists() or src.read_text("utf-8") != stamp:
            src.write_text(stamp, "utf-8")
            raw = work / f"{i:02}.pdf"
            subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={work / 'profile'}",
                            f"--print-to-pdf={raw}", src.as_uri()], capture_output=True, timeout=90)
            assert raw.exists(), f"{doc['title']}: PDF не собрался"
            shutil.copy(raw, pdf)
            if doc.get("scan"):
                degrade(pdf, doc["scan"], i)
        out.append((doc, pdf, marks, rest))
    return out


def check(name):
    import pypdfium2 as pdfium
    tot = Counter()
    for doc, pdf, marks, rest in build(name):
        c = Counter(t for t, *_ in marks)
        tot.update(c)
        d = pdfium.PdfDocument(pdf)
        print(f"{pdf.name}: страниц {len(d)}, вид {doc.get('scan') or 'цифровой'}, мест {sum(c.values())}, ФИО {c['ФИО']}")
    print(f"Всего мест {sum(tot.values())}:", dict(tot))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "check":
        check(sys.argv[2])
    else:
        from bench.pdfrun import run
        rest = [a for a in sys.argv[3:] if a != "-v"]
        run(sys.argv[2], "-v" in sys.argv, next((a for a in rest if not re.fullmatch(r"\d/\d", a)), ""), next((a for a in rest if re.fullmatch(r"\d/\d", a)), ""))
