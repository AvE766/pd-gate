"""PDF: страницы -> строки (из текста или распознаванием) -> колонки, ячейки, абзацы -> чистый текст в MD.

Каждая буква помнит своё место на странице: по нему рисуется страница проверки и закрашенный PDF.
Наружу уходит только текст, который программа прочитала сама. Картинки, вложения, свойства файла и скрытые слои не переносятся.
"""
import ctypes
import re
import unicodedata
from dataclasses import dataclass, field

import numpy as np

DPI = 200
K = DPI / 72


class Locked(Exception):
    """PDF защищён паролем."""


@dataclass
class Line:
    text: str
    boxes: list          # (x0, y0, x1, y1) каждой буквы, в точках картинки
    conf: list = None    # уверенность распознавания

    def __post_init__(self):
        bs = [b for b, c in zip(self.boxes, self.text) if not c.isspace()] or self.boxes
        a = np.array(bs)
        self.x0, self.y0, self.x1, self.y1 = float(a[:, 0].min()), float(np.median(a[:, 1])), float(a[:, 2].max()), float(np.median(a[:, 3]))
        self.h = max(4.0, self.y1 - self.y0)

    def part(self, a, b):
        return Line(self.text[a:b], self.boxes[a:b], self.conf[a:b] if self.conf else None)


@dataclass
class Block:
    """Абзац или ячейка: текст и место каждой буквы."""
    text: str
    boxes: list
    page: int
    conf: list = None
    hint: str = ""
    lines: int = 1


@dataclass
class Page:
    n: int
    img: object
    kind: str            # «текст» или «скан»
    blocks: list = field(default_factory=list)
    plan: list = field(default_factory=list)   # номера блоков и разделители, из них собирается MD
    notes: list = field(default_factory=list)


# ---------- буквы из текстового слоя ----------
def _native(page):
    import pypdfium2.raw as c
    tp = page.get_textpage()
    n = tp.count_chars()
    w, h = page.get_size()
    W, H = int(round(w * K)), int(round(h * K))
    raw, r, m = tp.raw, c.FS_RECTF(), []
    X, Y = ctypes.c_int(), ctypes.c_int()

    def dev(x, y):
        c.FPDF_PageToDevice(page.raw, 0, 0, W * 16, H * 16, 0, x, y, X, Y)
        return X.value / 16, Y.value / 16
    for i in range(n):
        u = c.FPDFText_GetUnicode(raw, i)
        if not u:
            continue
        ch = chr(u)
        made = c.FPDFText_IsGenerated(raw, i) == 1   # пробел, которого нет в файле, но который виден по промежутку
        if made:
            if ch == " " and m and not m[-1][0].isspace():
                q = m[-1]
                m.append(("\u2003", q[3], q[2], q[3], q[4]))
            continue
        if ch in "\r\n\u00ad\u200b\ufeff\x02":
            if ch == "\x02" or ch == "\u00ad":
                ch = "-"
            else:
                continue
        if not c.FPDFText_GetLooseCharBox(raw, i, r):
            continue
        a, b = dev(r.left, r.top), dev(r.right, r.bottom)
        x0, x1, y0, y1 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        if x1 < 0 or y1 < 0 or x0 > W or y0 > H:
            continue
        for q in unicodedata.normalize("NFKC", ch) if ch in "ﬁﬂﬀﬃﬄ" else ch:
            m.append((q, x0, y0, x1, y1))
    tp.close()
    return m


def _to_lines(chars):
    """Буквы в порядке файла -> куски строк. Большой промежуток значит другую ячейку."""
    runs, cur = [], []
    for ch in chars:
        q, x0, y0, x1, y1 = ch
        if cur:
            p = cur[-1]
            h = max(y1 - y0, p[4] - p[2], 4)
            same = min(y1, p[4]) - max(y0, p[2]) > 0.45 * min(y1 - y0, p[4] - p[2]) if min(y1 - y0, p[4] - p[2]) > 0 else abs(y0 - p[2]) < h
            if not same or x0 - p[3] > 1.3 * h or x0 < p[1] - 0.4 * h:
                runs.append(cur)
                cur = []
        cur.append(ch)
    if cur:
        runs.append(cur)
    runs = [r for r in runs if any(not c[0].isspace() for c in r)]
    # один и тот же ряд, записанный в файле кусками
    runs.sort(key=lambda r: (round(np.median([c[2] for c in r]) / 6), r[0][1]))
    out = []
    for r in runs:
        y0, y1, h = (float(np.median([c[k] for c in r])) for k in (2, 4, 4))
        h = max(4.0, y1 - y0)
        for o in reversed(out[-12:]):
            p = o[-1]
            oy0, oy1 = float(np.median([c[2] for c in o])), float(np.median([c[4] for c in o]))
            if min(y1, oy1) - max(y0, oy0) > 0.6 * min(h, oy1 - oy0) and -0.3 * h < r[0][1] - p[3] < 0.9 * h:
                o.extend(r)
                break
        else:
            out.append(list(r))
    res = []
    for r in out:
        h = max(4.0, float(np.median([c[4] - c[2] for c in r])))
        k = [c for c in r if c[0] != "\u2003"]
        gaps = [b[1] - a[3] for a, b in zip(k, k[1:]) if not a[0].isspace() and not b[0].isspace()]
        base = max(0.0, float(np.median(gaps))) if len(gaps) > 3 else 0.0   # разрядка
        wide = base > 0.08 * h
        t, bs = "", []
        r = r if not wide else k
        for a, b in zip([None] + r, r):
            gap = b[1] - a[3] if a else 0
            if a and not b[0].isspace() and t and not t[-1].isspace() and gap > base + 0.2 * h:
                t += " "
                bs.append((a[3], b[2], b[1], b[4]))
            if b[0].isspace():
                if b[0] == "\u2003" and wide:
                    continue
                if t and not t[-1].isspace():
                    t += " "
                    bs.append(b[1:])
                continue
            t += b[0]
            bs.append(b[1:])
        if t.strip():
            res.append(_unspace(Line(t.rstrip(), bs[:len(t.rstrip())])) if not wide else Line(t.rstrip(), bs[:len(t.rstrip())]))
    return res


def _unspace(ln):
    """«I V A N   P E T R O V» с настоящими пробелами: собираем слова."""
    toks = ln.text.split(" ")
    if len(toks) < 5 or sum(len(t) == 1 for t in toks) < 0.8 * len(toks):
        return ln
    gaps = [(ln.boxes[i + 1][0] - ln.boxes[i - 1][2]) for i, c in enumerate(ln.text) if c == " " and 0 < i < len(ln.text) - 1]
    lim = float(np.median(gaps)) * 1.6
    t, bs = "", []
    for i, c in enumerate(ln.text):
        if c == " " and 0 < i < len(ln.text) - 1 and ln.boxes[i + 1][0] - ln.boxes[i - 1][2] < lim:
            continue
        t += c
        bs.append(ln.boxes[i])
    return Line(t, bs)


def _broken(chars):
    """Текстовый слой есть, но прочитать его нельзя: чужая кодировка или шрифт без таблицы букв."""
    t = "".join(c[0] for c in chars if not c[0].isspace())
    if len(t) < 12:
        return True
    bad = sum(unicodedata.category(c) in ("Co", "Cn", "Cc", "Cs") or c == "\ufffd" for c in t)
    let = [c for c in t if c.isalpha()]
    moj = sum("\u00c0" <= c <= "\u00ff" for c in let)
    return bad > 0.03 * len(t) or len(let) > 20 and moj > 0.45 * len(let)


def _lies(img, lines):
    """Сверяем слой с картинкой: три строки читаем глазами. Не сошлось, значит слою верить нельзя."""
    from rapidfuzz import fuzz
    from . import ocr
    top = sorted((l for l in lines if 15 <= len(l.text) and not re.search("[\u0600-\u06ff\u4e00-\u9fff]", l.text)), key=lambda l: -len(l.text))[:3]
    cs = []
    for l in top:
        c = img[max(0, int(min(b[1] for b in l.boxes))):int(max(b[3] for b in l.boxes)) + 1, max(0, int(l.x0) - 3):int(l.x1) + 4]
        if c.shape[0] > 6 and c.shape[1] > 20:
            cs.append((l, np.ascontiguousarray(c)))
    if not cs or not ocr.ready():
        return False
    a, b = ocr.read([c for _, c in cs], "eslav"), ocr.read([c for _, c in cs], "latin")
    val = [fuzz.ratio(re.sub(r"\W", "", l.text).lower(), re.sub(r"\W", "", ocr.unmix(ocr.pick(x, y)[0])).lower()) for (l, _), x, y in zip(cs, a, b)]
    return float(np.median(val)) < 55


# ---------- раскладка ----------
def _rules(img):
    """Линии таблиц: [(y, x0, x1)], [(x, y0, y1)]."""
    import cv2
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    b = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 12)
    out = []
    for size, flip in (((90, 1), False), ((1, 60), True)):
        m = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, size))
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_RECT, (25, 5) if not flip else (5, 25)))
        _, _, st, _ = cv2.connectedComponentsWithStats(m)
        out.append([(y + h / 2, x, x + w) if not flip else (x + w / 2, y, y + h) for x, y, w, h, _ in st[1:] if (h if not flip else w) < 30])
    return out


def _split_wide(lines, vr):
    """Распознавание иногда ведёт строку сквозь границу таблицы: режем по вертикальной линии."""
    out = []
    for l in lines:
        parts, last = [], 0
        for x, y0, y1 in sorted(vr):
            if y0 - 5 < (l.y0 + l.y1) / 2 < y1 + 5 and y1 - y0 > 1.5 * l.h and l.x0 + 0.6 * l.h < x < l.x1 - 0.6 * l.h:
                i = next((i for i, b in enumerate(l.boxes) if (b[0] + b[2]) / 2 > x), None)
                if i and i > last:
                    parts.append((last, i))
                    last = i
        parts.append((last, len(l.text)))
        for a, b in parts:
            while a < b and l.text[a].isspace():
                a += 1
            while b > a and l.text[b - 1].isspace():
                b -= 1
            if b > a:
                out.append(l.part(a, b))
    return out


def _cut(vals):
    """[(начало, конец)] -> промежутки, которые никто не пересекает."""
    vals = sorted(vals)
    out, hi = [], vals[0][1]
    for a, b in vals[1:]:
        if a > hi:
            out.append((hi, a))
        hi = max(hi, b)
    return out


def _tree(ls, hr, vr, depth=0):
    """-> ("leaf", [строки]) | ("rows", [...]) | ("cols", [...])"""
    if len(ls) < 2 or depth > 14:
        return "leaf", ls
    x0, x1, y0, y1 = min(l.x0 for l in ls), max(l.x1 for l in ls), min(l.y0 for l in ls), max(l.y1 for l in ls)
    h = float(np.median([l.h for l in ls]))
    ygap = _cut([(l.y0 + 0.12 * l.h, l.y1 - 0.12 * l.h) for l in ls])
    # линия таблицы во всю ширину
    lines = [r for r in hr if y0 < r[0] < y1 and min(r[2], x1) - max(r[1], x0) > 0.6 * (x1 - x0)]
    cuts = [(a + b) / 2 for a, b in ygap if any(a - 0.35 * h <= r[0] <= b + 0.35 * h for r in lines)]
    if cuts:
        return _parts("rows", ls, cuts, 1, hr, vr, depth)
    xgap = []
    for a, b in _cut([(l.x0, l.x1) for l in ls]):
        ruled = any(a - 6 <= v[0] <= b + 6 and min(v[2], y1) - max(v[1], y0) > 0.6 * (y1 - y0) for v in vr)
        left = [l for l in ls if l.x1 <= a + 1]
        right = [l for l in ls if l.x0 >= b - 1]
        beside = any(abs(p.y0 - q.y0) < 0.6 * h for p in left[:40] for q in right[:40])
        if ruled or b - a > 1.0 * h and beside or b - a > 2.5 * h:
            xgap.append((a + b) / 2)
    if xgap:
        return _parts("cols", ls, xgap, 0, hr, vr, depth)
    gaps = [b - a for a, b in ygap]   # большой межстрочный интервал это ещё не новый абзац
    lim = max(0.75 * h, 1.4 * min(gaps)) if len(gaps) > 1 else 1.2 * h
    big = [(a + b) / 2 for a, b in ygap if b - a > lim]
    if big:
        return _parts("rows", ls, big, 1, hr, vr, depth)
    # широкая строка сверху или снизу мешает увидеть колонки
    ls = sorted(ls, key=lambda l: (l.y0 + l.y1) / 2)
    rows = []
    for l in ls:
        if rows and abs((l.y0 + l.y1) / 2 - np.mean([(q.y0 + q.y1) / 2 for q in rows[-1]])) < 0.5 * h:
            rows[-1].append(l)
        else:
            rows.append([l])
    if any(len(r) > 1 for r in rows) and any(len(r) == 1 for r in rows):
        cuts, prev = [], len(rows[0]) > 1
        for a, b in zip(rows, rows[1:]):
            now = len(b) > 1
            if now != prev:
                cuts.append((max(l.y1 for l in a) + min(l.y0 for l in b)) / 2)
            prev = now
        if cuts:
            return _parts("rows", ls, cuts, 1, hr, vr, depth)
    if any(len(r) > 1 for r in rows) and len(rows) > 1:
        return "rows", [("cols", [("leaf", [l]) for l in sorted(r, key=lambda l: l.x0)]) if len(r) > 1 else ("leaf", r) for r in rows]
    if len(rows) == 1:
        return "cols", [("leaf", [l]) for l in sorted(ls, key=lambda l: l.x0)]
    return "leaf", ls


def _parts(kind, ls, cuts, axis, hr, vr, depth):
    cuts = sorted(cuts)
    box = [[] for _ in range(len(cuts) + 1)]
    for l in ls:
        c = (l.y0 + l.y1) / 2 if axis else (l.x0 + l.x1) / 2
        box[sum(c > k for k in cuts)].append(l)
    box = [b for b in box if b]
    if len(box) < 2:
        return "leaf", ls
    return kind, [_tree(b, hr, vr, depth + 1) for b in box]


def _paragraph(ls, n, right=None):
    """Строки абзаца -> один текст. Перенос по ширине убираем, намеренный конец строки оставляем."""
    ls = sorted(ls, key=lambda l: (l.y0, l.x0))
    x1 = max([l.x1 for l in ls] + ([right] if right else []))
    t, bs, cf = "", [], []
    for i, l in enumerate(ls):
        s, a = l.text, 0
        if t:
            p = ls[i - 1]
            word = re.match(r"\S+", s)
            need = l.boxes[word.end() - 1][2] - l.boxes[0][0] if word else 0
            soft = p.x1 + 0.3 * p.h + need > x1 - 0.5 * p.h and not re.match(r"[•\-–—]\s|\(?[a-zа-я\d]{1,3}[).]\s|\d+\.\d", s)
            if re.search(r"[^\W\d_]{2,}[-‐]$", t) and re.match(r"[a-zà-žа-яё]", s):
                t, bs, cf = t[:-1], bs[:-1], cf[:-1]   # перенос слова
            elif re.search(r"\w[-‐/]$", t) and soft:   # «DMCC-» + «884213»
                pass
            else:
                t += " " if soft else "\n"
                bs.append((p.x1, p.y0, p.x1, p.y1))
                cf.append(1.0)
        t += s
        bs += l.boxes
        cf += l.conf or [1.0] * len(s)
    return Block(t, bs, n, cf, lines=len(ls))


def _leaves(node, page, right=None):
    kind, kids = node
    if kind == "leaf":
        page.blocks.append(_paragraph(kids, page.n, right))
        page.plan.append(len(page.blocks) - 1)
        return
    if kind == "rows":
        top = None
        for i, k in enumerate(kids):
            if i:
                page.plan.append("\n\n" if not (k[0] == "cols" and kids[i - 1][0] == "cols") else "\n")
            a = len(page.blocks)
            _leaves(k, page, right)
            mine = page.blocks[a:]
            if k[0] == "cols" and all(c[0] == "leaf" for c in k[1]):
                # шапка таблицы и подпись слева помогают понять, что в ячейке
                if top and len(top) == len(mine) and len(mine) > 2:
                    for b, hd in zip(mine, top):
                        b.hint = hd if not re.search(r"\d{4}|@", hd) and len(hd) < 60 else ""
                elif len(mine) == 2 and len(mine[0].text) < 60:
                    mine[1].hint = mine[0].text.replace("\n", " ")
                else:
                    top = [b.text.replace("\n", " ") for b in mine]
            else:
                top = None
        return
    tall = min(sum(1 for _ in _walk(k)) for k in kids) > 8 and len(kids) < 4
    for i, k in enumerate(kids):
        if i:
            page.plan.append("\n\n" if tall else " | ")
        ls = list(_walk(k))
        _leaves(k, page, max(l.x1 for l in ls))


def _walk(node):
    if node[0] == "leaf":
        yield from node[1]
    else:
        for k in node[1]:
            yield from _walk(k)


# ---------- файл ----------
def load(path, progress=None):
    """-> [Page]. Страницы с хорошим текстовым слоем читаем из него, остальные распознаём."""
    import pypdfium2 as pdfium
    from . import ocr
    if not str(path).lower().endswith(".pdf"):
        return _photos(path)
    try:
        doc = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as e:
        if "assword" in str(e):
            raise Locked() from None
        raise
    try:
        doc.init_forms()
    except Exception:   # битая форма не мешает прочитать страницы
        pass
    pages = []
    for i in range(len(doc)):
        page = doc[i]
        notes = _notes(page)
        img = np.ascontiguousarray(np.array(page.render(scale=K, may_draw_forms=True).to_pil().convert("RGB"))[:, :, ::-1])
        try:   # заполненные поля формы и надписи становятся частью страницы
            if page.flatten() == 1:
                page.close()
                page = doc[i]
        except Exception:
            pass
        chars = _native(page)
        area = 0.0
        for o in page.get_objects(max_depth=3):
            if o.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE:
                l, b, r, t = o.get_bounds() if hasattr(o, "get_bounds") else o.get_pos()
                area = max(area, abs((r - l) * (t - b)) / (page.get_width() * page.get_height()))
        lines = [] if _broken(chars) or area > 0.6 else _to_lines(chars)
        kind = "текст"
        if not lines or _lies(img, lines):
            if not ocr.ready():
                raise RuntimeError("нет моделей распознавания")
            kind = "скан"
            img, got = ocr.lines(img)
            lines = [Line(t, b, c) for t, c, b in got]
        pages.append(_compose(i, img, kind, lines, notes))
        page.close()
        if progress:
            progress(i + 1, len(doc))
    doc.close()
    return pages


def _compose(i, img, kind, lines, notes=()):
    p = Page(i, img, kind, notes=list(notes))
    if lines:
        hr, vr = _rules(img)
        _leaves(_tree(_split_wide(lines, vr), hr, vr), p)
    return p


def _photos(path):
    """Фото или скан картинкой: каждый кадр это страница."""
    from PIL import Image, ImageOps, ImageSequence
    from . import ocr
    out = []
    with Image.open(path) as im:
        for i, fr in enumerate(ImageSequence.Iterator(im)):
            a = ImageOps.exif_transpose(fr).convert("RGB")
            k = min(1.0, 2600 / max(a.size))
            a = a.resize((round(a.width * k), round(a.height * k))) if k < 1 else a
            img, got = ocr.lines(np.ascontiguousarray(np.array(a)[:, :, ::-1]))
            out.append(_compose(i, img, "скан", [Line(t, b, c) for t, c, b in got]))
    return out


def _notes(page):
    """Текст всплывающих примечаний: на самой странице его не видно."""
    import pypdfium2.raw as c
    out = []
    for i in range(c.FPDFPage_GetAnnotCount(page.raw)):
        a = c.FPDFPage_GetAnnot(page.raw, i)
        if not a:
            continue
        if c.FPDFAnnot_GetSubtype(a) in (c.FPDF_ANNOT_TEXT, c.FPDF_ANNOT_HIGHLIGHT, c.FPDF_ANNOT_UNDERLINE, c.FPDF_ANNOT_STRIKEOUT, c.FPDF_ANNOT_CARET, c.FPDF_ANNOT_SQUARE):
            n = c.FPDFAnnot_GetStringValue(a, b"Contents", None, 0)
            if n > 2:
                buf = ctypes.create_string_buffer(n)
                c.FPDFAnnot_GetStringValue(a, b"Contents", ctypes.cast(buf, ctypes.POINTER(c.FPDF_WCHAR)), n)
                s = buf.raw[:n - 2].decode("utf-16-le", "replace").strip()
                if s:
                    out.append(s)
        c.FPDFPage_CloseAnnot(a)
    return out


def segments(pages):
    """Куски для движка: блоки по порядку, потом примечания страницы."""
    segs, at = [], []
    for p in pages:
        for k, b in enumerate(p.blocks):
            segs.append((b.text, b.hint))
            at.append((p.n, k))
        for k, s in enumerate(p.notes):
            segs.append((s, ""))
            at.append((p.n, -1 - k))
    return segs, at


def assemble(pages, out, at):
    """Чистый текст: страницы, абзацы, ячейки через |."""
    by = dict(zip(at, out))
    res = []
    for p in pages:
        head = f"## Страница {p.n + 1}" + (" (скан, распознано программой)" if p.kind == "скан" else "")
        body = "".join(x if isinstance(x, str) else by[p.n, x].replace("\n", "\n") for x in p.plan)
        notes = [f"> Примечание: {by[p.n, -1 - k]}" for k in range(len(p.notes))]
        res.append("\n\n".join([head, body or "(на странице нет текста)", *notes]))
    return "\n\n".join(res) + "\n"


def places(block, a, b):
    """Прямоугольники строк, которые занимает кусок [a, b) блока."""
    out = []
    for i in range(a, b):
        if block.text[i].isspace():
            continue
        x0, y0, x1, y1 = block.boxes[i]
        if out and abs(out[-1][1] - y0) < 0.6 * (y1 - y0 + 1) and x0 >= out[-1][0] - 2:
            o = out[-1]
            out[-1] = [o[0], min(o[1], y0), max(o[2], x1), max(o[3], y1)]
        else:
            out.append([x0, y0, x1, y1])
    return out
