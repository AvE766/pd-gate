"""TXT/MD, CSV, XLSX, DOCX, PDF. Каждый формат отдаёт куски текста и принимает их обратно."""
import csv
import io
import json
import re
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

TEXT = {".txt", ".md", ".log", ".json", ".html", ".eml"}
SUPPORTED = TEXT | {".csv", ".tsv", ".xlsx", ".docx", ".pdf"} | (PHOTO := {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"})


HEAD = "шапка таблицы"


class Unsupported(Exception):
    pass


class Column:
    """Колонка таблицы: название, образец для человека, закрыта ли, сколько ячеек с данными нашла программа."""

    def __init__(self, name, values):
        self.name, self.values, self.hide, self.found, self.table, self.label = name, values, False, 0, None, None
        full = [v for v in values if v]
        self.sample = full[0][:60] if full else ""
        self.safe = _safe(name, full)


# названия колонок, которые безопасными не считаем, даже если внутри одни числа
NOT_SAFE = re.compile(r"рожд|birth|\bdob\b|\bд\.?\s?р\b|паспорт|passport|снилс|\bинн\b|\binn\b|карт|card|сч[её]т\b|account|полис|телефон|phone|\bтел\b|\bмоб|mail|почт|адрес|address|индекс|zip|postal|"
                      r"улиц|street|\bдом\b|квартир|логин|login|user|ник\b|nick|ссылк|link|url|\bip\b|парол|password|token|коммент|comment|примеч|замет|note|описан|descr|сообщен|messag|текст|отзыв", re.I)


def _safe(name, full):
    """Осторожная оценка: короткие числа, даты или немного повторяющихся значений. Сомнение значит «нет»."""
    from .names import FIO_HEAD, NOT_HEAD
    if not full or NOT_SAFE.search(name) or FIO_HEAD.search(name) and not NOT_HEAD.search(name):
        return False
    if all(re.fullmatch(r"-?\d{1,3}(?:[ \u00a0]?\d{3})*(?:[.,]\d+)?\s?(?:%|₽|р\.?|руб\.?)?|-?\d{1,6}(?:[.,]\d+)?", v) and len(re.sub(r"[.,]\d+$|\D", "", v)) < 10 for v in full):
        return True
    if all(re.fullmatch(r"\d{4}-\d\d-\d\d(?:[ T][\d:.]+)?|\d{1,2}[./]\d{1,2}[./]\d{2,4}(?: \d{1,2}:\d\d(?::\d\d)?)?|\d{1,2}:\d\d", v) for v in full):
        return True
    kinds = set(full)
    return len(full) > 9 and len(kinds) <= min(40, len(full) // 3) and max(map(len, kinds)) < 50 and not any(re.search(r"\d{5}|@", v) for v in kinds)


class Hint(str):
    """Подпись ячейки, которая помнит свою колонку."""
    col = row = None
    top = left = ""   # шапка колонки и соседняя ячейка целиком: нужны, чтобы понять, чья это колонка
    cell = None       # (строка таблицы, номер колонки)


def _hint(s, col, row=None):
    h = Hint(s)
    h.col, h.row = col, row
    return h


def _columns(hdr, rows, sheet, cols):
    """Колонки таблицы. cols(имя листа, [Column]) отмечает закрытые."""
    out, seen = [], {}
    for c in range(max(map(len, rows), default=0)):
        name = re.sub(r"\s+", " ", str(hdr[c] if c < len(hdr) and hdr[c] else "")).strip()
        name = name or "Колонка " + (chr(65 + c) if c < 26 else str(c + 1))
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            name += f" ({seen[name]})"
        out.append(Column(name, [str(r[c]).strip() if c < len(r) and r[c] is not None else "" for r in rows]))
        out[-1].table = out
    if cols:
        cols(sheet, out)
    return out


def _money(v, h):
    from .money import HEAD as MONEY_HEAD
    return isinstance(v, (int, float)) and not isinstance(v, bool) and bool(MONEY_HEAD.search(getattr(getattr(h, "col", None), "name", "") or h))


def _value(s):
    """Спрятанная целиком ячейка возвращается числом или датой, если была ими."""
    if re.fullmatch(r"-?(?:0|[1-9]\d{0,14})", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+(?:e-?\d+)?", s):
        return float(s)
    if re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", s):
        return datetime.fromisoformat(s)
    return s


def read_text(p):
    raw = Path(p).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    try:
        return raw.decode("utf-8-sig"), "utf-8-sig" if raw[:3] == b"\xef\xbb\xbf" else "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1251"), "cp1251"


def process(src, dst, fn, cols=None, box=None, keep=False, original=None):
    """fn([(текст, подсказка)]) -> (новые тексты, замены по кускам или None). -> предупреждения.
    keep: обратная сборка, картинки и ссылки остаются; original: исходный DOCX, откуда вернуть спрятанные картинки."""
    ext = Path(src).suffix.lower()
    if ext in TEXT:
        s, enc = read_text(src)
        if ext == ".eml" and re.search(r"^Content-Transfer-Encoding:\s*(?:base64|quoted)|=\?[\w-]+\?[bq]\?", s, re.I | re.M):
            s, enc = _eml(src), "utf-8"
        elif ext == ".json" and re.search(r"\\u04[0-9a-f]{2}", s, re.I):   # русский текст записан кодами
            s = json.dumps(json.loads(s), ensure_ascii=False, indent=1)
        out, _ = fn([(s, "")])
        Path(dst).write_bytes(out[0].encode(enc))
        return []
    if ext in (".csv", ".tsv"):
        return _csv(src, dst, fn, cols)
    if ext == ".xlsx":
        return _xlsx(src, dst, fn, cols)
    if ext == ".docx":
        return _docx(src, dst, fn, keep, original)
    if ext == ".pdf" or ext in PHOTO:
        return _pdf(src, dst, fn, box)
    raise Unsupported(ext)


CACHE = None   # папка внутри закрытой зоны клиента: повторный запуск не распознаёт сканы заново
USED = set()


def _load(src):
    """Страницы PDF: из кеша, если файл и код чтения не менялись."""
    import cv2
    import hashlib
    import pickle
    from . import ocr, pdf
    if CACHE is None:
        return pdf.load(src)
    code = b"".join(Path(m.__file__).read_bytes() for m in (pdf, ocr))
    f = Path(CACHE) / (hashlib.sha1(code + Path(src).read_bytes()).hexdigest() + ".pages")
    USED.add(f.name)
    if f.exists():
        try:
            pages = pickle.loads(f.read_bytes())
            for p in pages:
                p.img = cv2.imdecode(p.img, cv2.IMREAD_COLOR)
            return pages
        except Exception:   # недописанный кеш: читаем заново
            pass
    pages = pdf.load(src)
    imgs = [p.img for p in pages]
    try:
        for p in pages:
            p.img = cv2.imencode(".jpg", p.img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1]
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".part")
        tmp.write_bytes(pickle.dumps(pages))
        tmp.replace(f)
        # показываем ту же картинку, что придёт из кеша: иначе второй запуск сбросит галочки «проверено»
        imgs = [cv2.imdecode(p.img, cv2.IMREAD_COLOR) for p in pages]
    finally:
        for p, im in zip(pages, imgs):
            p.img = im
    return pages


MONEY = False   # прятать суммы: тогда числа из денежных колонок Excel тоже идут на проверку
READ = {}   # один и тот же PDF читаем один раз: проходов два, а распознавание долгое


def _pdf(src, dst, fn, box=None):
    from . import pdf
    st = Path(src).stat()
    key = (str(Path(src).resolve()), st.st_size, st.st_mtime_ns)
    if key not in READ:
        READ[key] = _load(src)
    pages = READ[key]
    segs, at = pdf.segments(pages)
    out, _ = fn(segs or [("", "")])   # пустой файл тоже проходит весь путь
    Path(dst).write_text(pdf.assemble(pages, out, at), "utf-8")
    if box is not None:
        box.update(pages=pages, at=at)
    warn = []
    scan = sum(p.kind == "скан" for p in pages)
    if scan:
        warn.append(f"страниц распознано со скана {scan} из {len(pages)}: проверить внимательнее")
    empty = [p for p in pages if not p.blocks]
    if empty:
        warn.append(f"страниц без текста {len(empty)}")
    return warn


def _eml(src):
    """Письмо в кодировке base64 или quoted-printable: раскрываем в обычный текст, вложения не берём."""
    from email import message_from_bytes, policy
    m = message_from_bytes(Path(src).read_bytes(), policy=policy.default)
    head = "\n".join(f"{k}: {m[k]}" for k in ("From", "To", "Cc", "Date", "Subject") if m[k])
    body = m.get_body(preferencelist=("plain", "html"))
    t = body.get_content() if body else ""
    if body and body.get_content_type() == "text/html":
        import html
        t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script).*?</\1>", " ", t)))
    names = [a.get_filename() or "" for a in m.iter_attachments()]
    return head + "\n\n" + t + ("\n\nВложения не показаны: " + str(len(names)) if names else "") + "\n"


def _headers(rows):
    """Первая строка — заголовки, если в ней нет цифр и @."""
    if not rows:
        return []
    h = [str(c or "") for c in rows[0]]
    ok = sum(bool(c.strip()) for c in h) >= max(1, len(h) // 2) and not any(re.search(r"\d{4}|@", c) for c in h)
    from .names import person_cell
    return h if ok and len(rows) > 1 and not any(map(person_cell, h)) else []


def _delimiter(s):
    """Разделитель, при котором больше всего строк распадается на одинаковое число ячеек. Первая строка бывает пояснением."""
    best, top = ";", (0, 0)
    head = s.split("\n", 1)[0]
    for d in sorted(";,\t|", key=head.count, reverse=True):
        ns = Counter(len(r) for r in csv.reader(io.StringIO(s, newline=""), delimiter=d) if len(r) > 1)
        if ns:
            n, k = ns.most_common(1)[0]
            if (k, n) > top:
                best, top = d, (k, n)
    return best


def _csv_head(rows, delim):
    """-> (номер строки заголовков, заголовки). Над ними может стоять строка-пояснение."""
    wide = Counter(map(len, rows)).most_common(1)[0][0] if rows else 0
    if rows and len(rows[0]) == 1 and delim in rows[0][0] and len(rows) > 1:   # весь заголовок взят в кавычки
        h = _headers([rows[0][0].split(delim), *rows[1:]])
        if len(h) > 1 and sum(bool(c.strip()) for c in h) >= .6 * wide:
            return 0, h
    for i in range(min(4, len(rows))):
        h = _headers(rows[i:])
        if h and (not i and sum(bool(c.strip()) for c in h) >= min(2, wide) or sum(bool(c.strip()) for c in h) >= max(2, .6 * wide)):
            return i, h
    return 0, []


def _csv(src, dst, fn, cols=None):
    s, enc = read_text(src)
    delim = _delimiter(s)
    rows = list(csv.reader(io.StringIO(s, newline=""), delimiter=delim))
    top, hdr = _csv_head(rows, delim)
    segs, at = [], []
    table = _columns(hdr, rows[top + 1:] if hdr else rows, "таблица", cols)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            if v.strip():
                segs.append((v, HEAD if hdr and r == top and c < len(hdr) else _hint(hdr[c] if c < len(hdr) and r > top else "", table[c] if c < len(table) else None, r - top - 1 if hdr else r)))
                at.append((r, c))
    out, _ = fn(segs)
    for (r, c), v in zip(at, out):
        rows[r][c] = v
    buf = io.StringIO(newline="")
    csv.writer(buf, delimiter=delim, lineterminator="\r\n" if "\r\n" in s else "\n").writerows(rows)
    Path(dst).write_bytes(buf.getvalue().encode(enc))
    return []


def _xlsx(src, dst, fn, cols=None):
    import openpyxl
    from openpyxl.packaging.core import DocumentProperties
    wb = openpyxl.load_workbook(src)
    warn, segs, put = [], [], []
    for ws in wb.worksheets:
        if getattr(ws, "_pivots", None):
            ws._pivots = []
            warn.append("сводные таблицы удалены (в них копия исходных строк)")
        if getattr(ws, "_images", None):
            ws._images = []
            warn.append("картинки удалены")
        rows = [[c.value for c in row] for row in ws.iter_rows()]
        top = next((i for i, r in enumerate(rows[:10]) if sum(isinstance(v, str) and bool(v.strip()) for v in r) >= 2), 0)
        hdr = _headers(rows[top:])
        table = _columns(hdr, rows[top + 1:] if hdr else rows, ws.title, cols)
        for r, row in enumerate(ws.iter_rows()):
            for c, cell in enumerate(row):
                v = cell.value
                left = row[c - 1].value if c else None
                h = "" if not hdr or r < top or c >= len(hdr) else hdr[c] if r > top else HEAD
                if not h and isinstance(left, str) and len(left) < 60:
                    h = left
                if h != HEAD and (not hdr or r > top):
                    h = _hint(h, table[c], r - top - 1 if hdr else r)
                if isinstance(v, str) and v.strip():
                    segs.append((v, h))
                    put.append((cell, "s"))
                elif isinstance(v, int) and not isinstance(v, bool) and abs(v) > 9999999:
                    segs.append((str(v), h))
                    put.append((cell, "n"))
                elif hasattr(v, "strftime") and hasattr(v, "year") and (re.search(r"рожд|\bд\.?\s?р\b|birth|\bdob\b|\bb-?day", h, re.I) or v.year < 2013):
                    segs.append((v.strftime("%d.%m.%Y"), h))
                    put.append((cell, "d"))
                elif v is not None and (getattr(getattr(h, "col", None), "hide", False) or MONEY and _money(v, h)):
                    segs.append((str(v), h))
                    put.append((cell, "x"))
                if cell.comment:
                    segs.append((cell.comment.text, _hint("", h.col) if getattr(h, "col", None) and h.col.hide else "примечание"))
                    put.append((cell, "c"))
                if cell.hyperlink and (cell.hyperlink.target or cell.hyperlink.location):
                    cell.hyperlink = None
        segs.append((ws.title, HEAD if re.match(r"(?:Лист|Sheet)\d*$", ws.title) else ""))
        put.append((ws, "t"))
        for dv in ws.data_validations.dataValidation:
            for a in ("formula1", "prompt", "error"):
                if isinstance(getattr(dv, a, None), str):
                    segs.append((getattr(dv, a), ""))
                    put.append((dv, a))
        for part in (ws.oddHeader, ws.oddFooter):
            for side in (part.left, part.center, part.right):
                if side.text:
                    segs.append((side.text, ""))
                    put.append((side, "text"))
    out, hit = fn(segs)
    for (o, k), (old, _), new in zip(put, segs, out):
        if new == old:
            continue
        if k == "x" or k == "s" and re.fullmatch(r"\[(?:ЯЧЕЙКА|СУММА)_\d+(?:-\d+)?\]", old):
            o.value = _value(new)
            if k == "x":
                o.number_format = "General"
        elif k in "sn":
            # одно число, спрятанное целиком, при возврате снова станет числом
            o.value = int(new) if k == "s" and re.fullmatch(r"[1-9]\d{7,14}", new) and old.startswith("[") else new
        elif k == "d":
            o.value = new
            o.number_format = "General"
        elif k == "c":
            from openpyxl.comments import Comment
            o.comment = Comment(new, "")
        elif k == "t":
            o.title = re.sub(r"[:*?/\\]", "", new.replace("[", "(").replace("]", ")"))[:31]
        else:
            setattr(o, k, new)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.comment:
                    cell.comment.author = ""
    wb.properties = DocumentProperties()
    try:
        wb.custom_doc_props.props.clear()
    except AttributeError:
        pass
    wb.save(dst)
    return sorted(set(warn))


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c020000000b4944415478da6364f80f00010501012718e3660000000049454e44ae426082")


def _docx(src, dst, fn, keep=False, original=None):
    from lxml import etree
    warn = []
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    with zipfile.ZipFile(src) as z:
        files = [(i, z.read(i.filename)) for i in z.infolist()]
    trees, segs, paras = {}, [], []
    for info, raw in files:
        n = info.filename
        if not n.startswith("word/") or not n.endswith(".xml"):
            continue
        try:
            root = etree.fromstring(raw, parser)
        except etree.XMLSyntaxError:
            continue
        trees[n] = root
        for tag, leaf in ((W + "p", (W + "t", W + "delText", W + "instrText")), (A + "p", (A + "t",))):
            for p in root.iter(tag):
                ts = []
                for t in p.iter(*leaf, W + "tab", W + "br"):
                    q = t.getparent()
                    while q is not None and q.tag != tag:
                        q = q.getparent()
                    if q is p and t.tag in leaf and t.text:
                        ts.append(t)
                    elif q is p and t.tag in (W + "tab", W + "br") and t.getparent().tag == W + "r":
                        ts.append(None)
                if any(t is not None for t in ts):
                    paras.append(ts)
                    segs.append(("".join("\t" if t is None else t.text for t in ts), _cell_hint(p)))
        for el in root.iter():
            for a in list(el.attrib):
                # авторы правок и примечаний
                if keep:
                    continue
                if a in (W + "author", W + "initials"):
                    el.set(a, "")
                elif a in ("descr", "title") and el.tag.endswith("docPr"):
                    el.set(a, "")
    _, hits = fn(segs)
    if hits is not None:
        for ts, hs in zip(paras, hits):
            _apply(ts, hs)
    first = {}
    if keep and original:
        with zipfile.ZipFile(original) as z:
            first = {i.filename: z.read(i.filename) for i in z.infolist()}
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for info, raw in files:
            n = info.filename
            if n in trees:
                raw = etree.tostring(trees[n], xml_declaration=True, encoding="UTF-8", standalone=True)
            elif keep:
                if n.startswith("word/media/") and raw == PNG:
                    raw = first.get(n, raw)
                    if raw == PNG:
                        warn.append("в документе есть пустые картинки: логотип или печать нужно вставить вручную")
                elif n.endswith(".rels") and b"https://example.invalid/" in raw:
                    raw = _links_back(raw, first.get(n))
                    if b"https://example.invalid/" in raw:
                        warn.append("в документе есть ссылки, адрес которых был спрятан: проверьте их")
            elif n.endswith(".rels"):
                raw = re.sub(rb'Target="(?:mailto|tel|https?):[^"]*"', b'Target="https://example.invalid/"', raw)
            elif n.startswith("docProps/") and n.endswith(".xml") or n.startswith("customXml/item") and "Props" not in n and n.endswith(".xml"):
                try:
                    r = etree.fromstring(raw, parser)
                    for el in r.iter():
                        if el.text and not el.tag.endswith(("created", "modified")):
                            el.text = "" if not el.text.strip().isdigit() else "0"
                    raw = etree.tostring(r, xml_declaration=True, encoding="UTF-8", standalone=True)
                except etree.XMLSyntaxError:
                    pass
            elif n.startswith(("word/media/", "docProps/thumbnail")):
                raw = PNG
                if "media" in n:
                    warn.append("картинки заменены пустыми")
            elif n.startswith("word/embeddings/"):
                raw = b""
                warn.append("вложенные файлы очищены")
            z.writestr(n, raw)
    return sorted(set(warn))


def _links_back(raw, was):
    """Спрятанные адреса ссылок возвращаем по их номерам из исходного файла."""
    if not was:
        return raw
    real = {m["Id"]: m["Target"] for m in (dict(re.findall(r'(\w+)="([^"]*)"', x)) for x in re.findall(r"<Relationship [^>]*>", was.decode("utf-8"))) if "Id" in m}

    def sub(m):
        i = re.search(r'\bId="([^"]*)"', m[0])
        return m[0].replace("https://example.invalid/", real[i[1]]) if i and i[1] in real else m[0]
    return re.sub(r"<Relationship [^>]*>", sub, raw.decode("utf-8")).encode("utf-8")


def _cell_hint(p):
    """Подпись из соседней ячейки слева и из шапки таблицы."""
    tc = p.getparent()
    if tc is None or tc.tag != W + "tc":
        return ""
    tr = tc.getparent()
    cells = [x for x in tr if x.tag == W + "tc"]
    if tc not in cells:
        return ""
    i = cells.index(tc)
    txt = lambda e: "".join(t.text or "" for t in e.iter(W + "t")).strip()
    rows = [x for x in tr.getparent() if x.tag == W + "tr"]
    top = [x for x in rows[0] if x.tag == W + "tc"] if rows and rows[0] is not tr else []
    h = txt(top[i]) if i < len(top) and len(top) > 2 else ""
    if re.search(r"\d{4}|@", h) or len(h) > 60:
        h = ""
    if not h and i:
        h = txt(cells[i - 1])
    h = Hint(h if len(h) < 60 else "")
    first = [x for x in rows[0] if x.tag == W + "tc"] if rows and rows[0] is not tr else []
    h.top, h.left = txt(first[i])[:80] if i < len(first) else "", txt(cells[i - 1])[:80] if i else ""
    h.cell = (tr.getroottree().getpath(tr), i)
    return h


def _apply(ts, hits):
    """Замены по позициям абзаца раскладываем по фрагментам, форматирование сохраняется."""
    pos, where = 0, []
    for t in ts:
        n = 1 if t is None else len(t.text)
        where.append((pos, pos + n, t))
        pos += n
    for a, b, new in sorted(hits, reverse=True):
        first = True
        for x, y, t in where:
            if t is None or y <= a or x >= b:
                continue
            s = t.text
            # длина куска могла измениться только правее: идём с конца, левая часть цела
            l, r = max(a, x) - x, min(b, y) - x
            t.text = s[:l] + (new if first else "") + s[r:]
            first = False
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
