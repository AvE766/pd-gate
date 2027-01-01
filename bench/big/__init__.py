"""Большой набор: тексты авторов -> файлы разных форматов для стендов kit и pdfkit."""
import csv
import html
import io
import re
from pathlib import Path

from bench.big.check import FIRM, MARK, load

HERE = Path(__file__).parent


def docs(part):
    """part: папка или «папка:c1,c2», чтобы взять только этих авторов."""
    part, _, who = part.partition(":")
    out = []
    for f in sorted((HERE / part).glob("*.txt")):
        if who and f.stem not in who.split(","):
            continue
        out += [(f.stem, i, *d) for i, d in enumerate(load(f), 1)]
    return out


def _cells(line):
    return [c.strip() for c in line.strip().strip("¦").split("¦")]


def _csv(body):
    """Разметка живёт внутри ячеек и кавычки в ней не ломаются."""
    buf = io.StringIO()
    csv.writer(buf, delimiter=";", lineterminator="\n").writerows(_cells(x) for x in body.split("\n") if x.strip())
    return buf.getvalue()


def _xlsx(body, dates):
    def build(path, f):
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        for r, line in enumerate([x for x in body.split("\n") if x.strip()], 1):
            for c, v in enumerate(_cells(line), 1):
                if not v:
                    continue
                m = MARK.fullmatch(v)
                raw = m[3] if m else v
                if re.fullmatch(r"[1-9]\d{0,14}", raw):
                    x = f.n(v)
                elif m and m[1] == "ДАТА_РОЖД" and dates and re.fullmatch(r"\d\d\.\d\d\.\d{4}", raw):
                    x = f.d(v)
                else:
                    x = f(v)
                ws.cell(r, c, x)
        wb.save(path)
    return build


def _docx(body):
    def build(path, f):
        import docx
        d = docx.Document()
        rows = []

        def flush():
            if rows:
                t = d.add_table(len(rows), max(map(len, rows)))
                for i, row in enumerate(rows):
                    for j, v in enumerate(row):
                        t.cell(i, j).paragraphs[0].add_run(f(v))
                rows.clear()
        for n, line in enumerate(body.split("\n")):
            if line.lstrip().startswith("¦"):
                rows.append(_cells(line))
                continue
            flush()
            if n % 3:
                d.add_paragraph(f(line))
            else:
                f.runs(d.add_paragraph(), line)
        flush()
        d.save(path)
    return build


def office(part):
    """Тройки для bench.kit: всё, кроме PDF. Компании здесь не прячутся, их метки снимаем."""
    out = []
    for a, i, kind, ext, _, body in docs(part):
        if ext in ("pdf", "scan"):
            continue
        body = MARK.sub(lambda m: m[3] if m[1] in FIRM else m[0], body)
        what = _csv(body) if ext == "csv" else _xlsx(body, i % 2) if ext == "xlsx" else _docx(body) if ext == "docx" else body
        out.append((f"{kind}_{a}_{i:03}", ext, what))
    return out


def pdfs(part):
    """Словари для bench.pdfkit."""
    out = []
    for a, i, kind, ext, _, body in docs(part):
        if ext not in ("pdf", "scan"):
            continue
        box, table = [], []

        def flush():
            if table:
                box.append("<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in table) + "</table>")
                table.clear()
        for line in MARK.sub(lambda m: "\ue010" + (m[1] if m[1] != "САЙТ" else "АККАУНТ") + ("#" + m[2] if m[2] else "") + "\ue011" + m[3] + "\ue012", body).split("\n"):
            line = html.escape(line, quote=False).replace("\ue010", "<<").replace("\ue011", "|").replace("\ue012", ">>")
            if line.lstrip().startswith("¦"):
                table.append(_cells(line))
                continue
            flush()
            box.append(f"<p>{line}</p>")
        flush()
        out.append({"title": f"{kind}_{a}_{i:03}", "scan": "scan" if ext == "scan" else None, "html": "\n".join(box)})
    return out
