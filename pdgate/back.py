"""Обратная сборка: метки -> настоящие данные. Правило одно: сомнение важнее результата.

Файл попадает в 3_out, только если каждая метка известна, ни одной испорченной не осталось
и записанный файл прочитан заново и совпал с ожидаемым. Всё, что программа вставила не дословно, видно человеку в «Сверка.html».
На экран идут только метки и числа.
"""
import hashlib
import html
import json
import re
import shutil
from collections import Counter, OrderedDict
from difflib import SequenceMatcher
from pathlib import Path

from . import fname, formats, sides
from .vault import MARK, TYPES

e = html.escape
MONEY = ("СЧЕТ", "КАРТА")
PAGE = "Сверка.html"
ALIAS = ("COMPANY", "NAME", "PERSON", "PHONE", "ADDRESS", "ACCOUNT", "PASSPORT", "DICTIONARY", "CELL", "REGNUMBER", "BIRTHDATE", "FIO", "KOMPANIYA", "SLOVAR", "SCHET", "ADRES",
         "SUM", "SUMMA", "AMOUNT", "PERCENT", "ТЕЛ", "ФИ0", "ИМЯ", "АДР", "СЧЁТ", "КОМП", "ЛИЦО")
LOOK = str.maketrans("ABCEHKMOPTXYabceopxyё0", "АВСЕНКМОРТХУавсеорхуеО")
NEAR = re.compile(r"([A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0_\\ ]{0,24}?)[\s_\\\-–—№#:.]*(\d[\d ]{0,8})")


def _typeish(w):
    """Похоже ли слово на тип метки, пусть и с опечаткой."""
    w = re.sub(r"[\\_ ]+", "_", w.strip(" _\\")).upper()
    if not w:
        return False
    cyr = w.translate(LOOK).upper()
    for t in (*TYPES, *ALIAS):
        for x in (w, cyr):
            if x == t or len(x) > 2 and SequenceMatcher(None, x, t).ratio() >= (0.75 if len(t) > 3 else 0.8):
                return True
    return False


def broken(text, ids=frozenset()):
    """Остатки испорченных меток: «[КОМПАНИЯ_10002», «[COMPANY_10002]», «ФИО 10008», «[10008]»."""
    clean = MARK.sub(lambda m: "\x01" * len(m[0]), text)
    out = []
    for m in re.finditer(r"[\[{⟦［【<(]([^\[\]{}⟦⟧［］【】<>()\n]{0,40})[\]}⟧］】>)]?", clean):
        n = re.search(r"\d+", m[1])
        w = NEAR.search(m[1])
        if n and (w and _typeish(w[1]) or m[0][0] not in "(<" and (n[0] in ids or re.fullmatch(r"\s*[A-ZА-ЯЁ][A-ZА-ЯЁ_ ]{2,}[_ -]\d+.*", m[1]))):
            out.append((m.start(), m.end()))
    for m in re.finditer(r"(?<![\w])([A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0]*(?:[_ ][A-Za-zА-Яа-яЁё]+)?)([\\_\-–. ]{0,3})(\d{1,7})(?!\d)", clean):
        w = m[1].split(" ")[-1]
        plain = "_" not in m[2] and "\\" not in m[2]   # «марта 2026» похоже на «КАРТА 2026»: в обычном тексте метка пишется заглавными
        if plain and not w.isupper():
            continue
        if (m[3] in ids or "_" in m[2]) and (_typeish(m[1]) or _typeish(w)):
            out.append((m.start(), m.end()))
    for m in re.finditer(r"(?<!\d)(\d{4,7})(?!\d)", clean):   # голый номер метки со скобкой или чертой рядом
        if m[1] in ids and (re.search(r"(?:[\[\\{]|[A-Za-zА-Яа-яЁё]_)\s*$", clean[max(0, m.start() - 6):m.start()]) or re.match(r"\s?[\]}]", clean[m.end():m.end() + 2])):
            out.append((m.start(), m.end()))
    out.sort()
    res = []
    for a, b in out:
        if res and a < res[-1][1]:
            res[-1] = (res[-1][0], max(b, res[-1][1]))
        else:
            res.append((a, b))
    return res


def ids(v):
    return frozenset(i for d in v.items.values() for i in d)


def _script(s):
    ru, la = len(re.findall(r"[А-Яа-яЁё]", s)), len(re.findall(r"[A-Za-z]", s))
    return "ru" if ru > 4 * la and ru > 2 else "la" if la > 4 * ru and la > 2 else ""


def _other_script(v, m, want):
    """Метка того же человека или фирмы на нужном языке."""
    t, i = m
    for n, x in v.items.get(t, {}).get(i, {}).get("variants", {}).items():
        s = x.get("s") or next(iter(x.get("forms", {}).values()), "")
        if _script(s) == want:
            return f"[{t}_{i}{'' if n == '1' else '-' + n}]"


def fill(segs, v):
    """[(текст, подсказка)] -> (новые тексты, замены, журнал, проблемы)."""
    out, hits, log, bad = [], [], [], []
    known = ids(v)
    for s, _ in segs:
        hs = []
        for m in MARK.finditer(s):
            if m[6]:   # метка без своих скобок: могла потерять и хвост, гадать нельзя
                bad.append(("испорчена", s[max(0, m.start() - 1):m.end() + 3].replace("\n", " ")))
                continue
            val, how, t, i = v.value(m, s)
            if how in ("неизвестная", "нет варианта"):
                bad.append((how, m[0]))
                continue
            around = MARK.sub(" ", s[max(0, m.start() - 90):m.start()]) + " " + MARK.sub(" ", s[m.end():m.end() + 90])
            mine, near = _script(val), _script(around)
            swap = _other_script(v, (t, i), near) if mine and near and mine != near and t in ("ФИО", "КОМПАНИЯ", "АДРЕС") else None
            log.append({"mark": m[0], "type": t, "id": i, "value": val, "how": how, "swap": swap, "seg": len(out), "at": m.start(), "left": s[max(0, m.start() - 70):m.start()], "right": s[m.end():m.end() + 70]})
            hs.append((m.start(), m.end(), val))
        bad += [("испорчена", s[a:b]) for a, b in broken(s, known)]
        res = s
        for a, b, val in reversed(hs):
            res = res[:a] + val + res[b:]
        out.append(res)
        hits.append(hs)
    return out, hits, log, bad


def texts(path):
    """Все тексты файла по кускам, ничего не меняя."""
    return [s for s, _ in segments(path)]


def flat(path):
    """Текст для чтения по порядку: строка таблицы Word остаётся строкой, иначе не видно, чья это колонка."""
    if Path(path).suffix.lower() != ".docx":
        return "\n".join(texts(path)).splitlines()
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc, out = docx.Document(path), []
    for x in doc.element.body.iterchildren():
        if x.tag.endswith("}p"):
            out += Paragraph(x, doc).text.splitlines()
        elif x.tag.endswith("}tbl"):
            for row in Table(x, doc).rows:
                cells = [c.text.replace("\n", " / ").strip() for i, c in enumerate(row.cells) if not i or c._tc is not row.cells[i - 1]._tc]
                out.append(" | ".join(cells))
    seen = {m[0] for m in MARK.finditer("\n".join(out))}   # колонтитулы, надписи, примечания
    out += [ln for s in texts(path) for ln in s.splitlines() if any(m[0] not in seen for m in MARK.finditer(ln))]
    return [x for x in out if x.strip()]


def segments(path):
    """То же с подписями ячеек."""
    box = []

    def fn(segs):
        box.extend(segs)
        return [s for s, _ in segs], [[] for _ in segs]
    tmp = Path(path).with_name("_read.tmp")
    try:
        formats.process(path, tmp, fn, keep=True)
    finally:
        tmp.unlink(missing_ok=True)
    return box


def marks_of(path):
    return Counter(_canon(m) for s in texts(path) for m in MARK.finditer(s))


def _canon(m):
    """Метка без падежа и варианта: кто или что, а не в какой форме."""
    from .vault import _type
    return f"[{_type(m[1] or m[6])}_{m[2] or m[7]}]"


def compare_with(paths):
    """Чистые копии исходных документов -> где в них стоит каждая метка."""
    return sides.Index([sides.facts(segments(p)) for p in paths])


def _sides(segs, log, index):
    """Отметить в журнале метки, которые в исходном договоре стоят у другой стороны."""
    found = sides.compare(sides.facts(segs), index)
    for r in log:
        r["was"] = ", ".join(sorted(index.have.get((sides.canon(r["type"]), r["id"]), ())))
        r["side"] = found.get((r["seg"], r["at"]))
        r["top"] = getattr(segs[r["seg"]][1], "top", "")


def build(src, tmp_dir, v, original=None, index=None):
    """Собрать файл во временной папке. -> (путь или None, журнал, проблемы, предупреждения)."""
    state = {}

    def fn(segs):
        out, hits, log, bad = fill(segs, v)
        if index:
            _sides(segs, log, index)
        state.update(want=out, log=log, bad=bad)
        return out, hits

    src, tmp_dir = Path(src), Path(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    name, _, _, bad = fill([(fname.marked(src.stem.replace(".masked", "")), "")], v)
    stem = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", name[0]).strip(" .") or "файл"
    dst = tmp_dir / f"{stem}{src.suffix.lower()}"
    warn = formats.process(src, dst, fn, keep=True, original=original)
    bad = state["bad"] + bad
    if not bad:
        got = texts(dst)
        squash = lambda q: [re.sub(r"\s+", " ", x).strip() for x in q if x.strip()]
        want, got = squash(state["want"]), squash(got)
        if dst.suffix == ".xlsx":   # числа и даты вернулись числами и датами, сравниваем только текст
            num = re.compile(r"[-+\d.,:/ TZ]+")
            lost = Counter(x for x in want if not num.fullmatch(x)) - Counter(got)
            same = not lost
        else:
            same = want == got
        if not same:
            bad.append(("файл записан не так, как ожидалось", ""))
    if bad:
        dst.unlink(missing_ok=True)
        return None, state["log"], bad, warn
    return dst, state["log"], [], warn


# ---------- откуда взялось значение ----------
class Sources:
    """Исходники клиента: ищем, где в них дословно стоит вставленное значение."""

    def __init__(self, paths):
        self.docs = []
        for p in paths:
            box = {}

            def fn(segs, box=box):
                box["segs"] = segs
                return [s for s, _ in segs], [[] for _ in segs]
            tmp = Path(p).parent.parent / "9_vault" / "_src.tmp"
            try:
                formats.process(p, tmp, fn, box=box)
            except Exception:
                continue
            finally:
                tmp.unlink(missing_ok=True)
            self.docs.append((Path(p).name, box))

    def find(self, value):
        rx = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, value.split())) + r"(?!\w)") if value.split() else None
        best = None
        for name, box in self.docs if rx else ():
            for k, (s, h) in enumerate(box["segs"]):
                m = rx.search(s)
                if not m:
                    continue
                if not box.get("pages"):
                    return {"file": name, "kind": "текст", "top": getattr(h, "top", ""), "text": _words(s, m.start(), m.end())}
                pn, bn = box["at"][k]
                page = next(p for p in box["pages"] if p.n == pn)
                hit = {"file": name, "kind": page.kind, "page": pn + 1, "text": _words(s, m.start(), m.end()), "img": _crop(page, bn, m) if bn >= 0 else ""}
                if page.kind == "текст":
                    return hit
                best = best or hit
        return best


def _crop(page, bn, m):
    import base64
    import cv2
    from . import pdf
    rs = pdf.places(page.blocks[bn], m.start(), m.end())
    if not rs:
        return ""
    h, w = page.img.shape[:2]
    x0, y0 = max(0, int(min(r[0] for r in rs)) - 60), max(0, int(min(r[1] for r in rs)) - 14)
    x1, y1 = min(w, int(max(r[2] for r in rs)) + 60), min(h, int(max(r[3] for r in rs)) + 14)
    im = page.img[y0:y1, x0:x1].copy()
    for r in rs:
        cv2.rectangle(im, (int(r[0]) - x0 - 3, int(r[1]) - y0 - 3), (int(r[2]) - x0 + 3, int(r[3]) - y0 + 3), (197, 88, 36), 2)
    return base64.b64encode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()).decode()


# ---------- страница сверки ----------
CSS = """
main{max-width:1180px;margin:0 auto;padding:24px 24px 80px}.src{background:var(--ok);border-radius:4px;padding:0 3px;font-weight:600}.top p{margin:0}
.v{font-size:19px;font-weight:600;overflow-wrap:anywhere}.it{border-top:1px solid var(--line);padding:16px 0;display:grid;grid-template-columns:1fr 1fr 120px;gap:18px;align-items:start}
.it.warn{background:var(--un);margin:0 -14px;padding:16px 14px;border-radius:8px}.it.ok2{opacity:.5}.it img{max-width:100%;border:1px solid var(--line);border-radius:6px;background:#fff}.say{margin-top:10px;padding:4px 10px;font-size:14px}.it label{cursor:pointer;user-select:none}
.it input{width:20px;height:20px;vertical-align:-4px}.it b.in{background:var(--ok);border-radius:4px;padding:0 3px}.why{font-weight:600;margin:6px 0}@media(max-width:760px){.it{grid-template-columns:1fr}}
"""


def _words(s, a, b, n=60):
    """Кусок текста вокруг места: слова на краях целиком."""
    x, y = max(0, a - n), min(len(s), b + n)
    while 0 < x < a and not s[x - 1].isspace():
        x += 1
    while b < y < len(s) and not s[y].isspace():
        y -= 1
    return s[x:y].strip()


def _around(left, right):
    """Слова вокруг вставленного места; чужие метки и их обрезки закрыты."""
    cut = len(left) >= 70, len(right) >= 70   # журнал хранит по 70 знаков: у длинного куска край случайный
    left, right = MARK.sub("▒", re.sub(r"^[^\[\]]*\]", "▒", left)), MARK.sub("▒", re.sub(r"\[[^\[\]]*$", "▒", right))
    # слово на краю целиком или никак: обрезок похож на опечатку в документе
    if cut[0] or len(left) > 60:
        left = re.sub(r"^[^\s▒]*\s+(?=\S)", "", left[-60:])
    if cut[1] or len(right) > 60:
        right = re.sub(r"(?<=\S)\s+[^\s▒]*$", "", right[:60])
    return left, right


def _found(text, val):
    """Кусок исходника, где вставленное значение выделено."""
    m = re.search(r"\s+".join(map(re.escape, val.split())), text) if val.strip() else None
    return e(text) if not m else e(text[:m.start()]) + f"<span class=src>{e(m[0])}</span>" + e(text[m.end():])


def side_text(x):
    """Расхождение со стороной словами. Настоящих данных в тексте нет, можно показывать на экране."""
    kind, was, now = x
    return {"сторона": f"в исходном договоре стоит у стороны «{was}», здесь у стороны «{now}»",
            "пара": f"рядом стоят данные разных сторон: «{was}» и «{now}»",
            "фраза": "в исходном договоре в этой же фразе стоит другая метка",
            "должность": f"в исходном договоре это «{was}», здесь «{now}»",
            "плательщик": f"счёт или адрес принадлежит стороне «{was}», и она же по тексту на него отправляет",
            "повтор": "одно и то же стоит здесь дважды, похоже, что с обеих сторон",
            "блок": "рядом данные одной стороны, а это в договоре относится к другой" + (f": «{was}»" if was else ""),
            "слова": "в исходном договоре рядом с такими словами стоит другая метка",
            "подписант": "в начале документа и в подписи разные люди или фирмы",
            "владелец": "в исходном договоре эти данные записаны за другим человеком или фирмой"}[kind]


def report(name, files, sources, look=None):
    from .page import CSS as BASE
    out = [f"<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Сверка {e(name)}</title><style>{BASE}{CSS}</style>"
           f"<header class=top><h1>Сверка: {e(name)}</h1><div class=bar><i id=pb></i></div><p class='soft small' id=pt></p></header><main><p class=soft>Слева то, что программа вставила в документ. Справа это же место в исходном файле. Сравните и отметьте: сверенное запомнится. Кнопка «В чат» копирует номер строки и метку без личных данных, после неё допишите, что не так. Страница лежит только на вашем компьютере.</p>"
           ]
    stat = Counter()
    for nd, (fname, log, warn) in enumerate(files, 1):
        groups = OrderedDict()
        for r in log:
            groups.setdefault((r["type"], r["value"]), []).append(r)
        items = []
        for (t, val), rs in groups.items():
            src = sources.find(val)
            why = []
            if any(r["how"] == "склонено" for r in rs):
                why.append("Такой формы в исходниках нет: падеж поставила программа. Проверьте окончание.")
            if any(r["how"] == "падеж по предлогу" for r in rs):
                why.append("Падеж выбран по предлогу перед именем. Проверьте, подходит ли он.")
            if any(r["swap"] for r in rs):
                why.append("Русское написание стоит в английском тексте или наоборот.")
            if src and src["kind"] == "скан":
                why.append("Значение прочитано программой со скана: сверьте каждую букву и цифру.")
            if not src and not why:
                why.append("Дословно в исходных файлах не нашлось: файл удалён или запись была разорвана. Сверьте сами.")
            for x in dict.fromkeys(r["side"] for r in rs if r.get("side")):
                why.insert(0, f"Та ли это сторона? {side_text(x)[0].upper()}{side_text(x)[1:]}.")
            if t in MONEY and not any(r.get("side") for r in rs):
                own = next((r["was"] for r in rs if r.get("was")), "")
                why.append("Деньги. " + (f"В исходном договоре это счёт стороны «{own}». " if own else "Программа не поняла, чей это счёт. ") + "Проверьте, кому уйдёт платёж.")
            rs.sort(key=lambda r: not r.get("side"))   # спорные места видны первыми
            stat["стороны"] += any(r.get("side") for r in rs)
            stat["всего"] += 1
            stat["внимание"] += bool(why)
            places = "".join("<p class='small'>" + (f"Колонка «{e(MARK.sub('▒', r['top']))}»: " if r.get("top") else "") + "…{}<b class=in>{}</b>{}…</p>".format(*map(e, (lambda a, b: (a, r["value"], b))(*_around(r["left"], r["right"])))) for r in rs[:4])
            more = f"<p class='soft small'>и ещё мест: {len(rs) - 4}</p>" if len(rs) > 4 else ""
            right = "<p class=soft>нет источника</p>"
            if src:
                right = f"<p class='soft small'>{e(src['file'])}{', страница ' + str(src['page']) if src.get('page') else ''}{', скан' if src['kind'] == 'скан' else ''}</p>"
                right += f"<img alt='место в исходнике' src='data:image/jpeg;base64,{src['img']}'>" if src.get("img") else "<p>" + (f"Колонка «{e(src['top'])}»: " if src.get("top") else "") + f"…{_found(src['text'], val)}…</p>"
            # помним отпечаток строки, а не данные: изменилось место или замечание, сверять заново
            print_ = hashlib.sha1("\0".join([re.sub(r" \(\d+\)$", "", Path(fname).stem), t, val, *why, *(r["left"] + "|" + r["right"] for r in rs)]).encode("utf-8")).hexdigest()[:16]
            items.append((0 if any(r.get("side") for r in rs) else 1 if why else 2, f"<div class='it{' warn' if why else ''}' data-h={print_} data-m=\"{e(rs[0]['mark'])}\"><div><div class='soft small'>строка @@N@@</div><div class=v>{e(val)}</div>{''.join(f'<p class=why>{e(x)}</p>' for x in why)}{places}{more}</div><div>{right}</div><div><label><input type=checkbox> сверено</label><button class=say title='Скопировать номер строки для чата, без личных данных'>В чат</button></div></div>"))
        items.sort(key=lambda x: x[0])
        for n, (k, x) in enumerate(items, 1):   # для агента: номер строки, метка и повод, без данных
            if look is not None and k < 2:
                look.append((nd, n, re.search(r'data-m="([^"]*)"', x)[1], "та ли сторона" if not k else "деньги: кому уйдёт платёж" if "Деньги." in x else "скан: сверить каждый знак" if "со скана" in x else "падеж" if "адеж" in x else "сверить написание"))
        out.append(f"<section data-n={nd}><h2>{nd}. {e(fname)}</h2>" + "".join(f"<p><b>Внимание:</b> {e(w)}</p>" for w in warn) + f"<p class=soft>Вставлено значений: {len(groups)}, мест в тексте: {len(log)}. Жёлтые идут первыми.</p>" + "".join(x.replace("строка @@N@@", f"строка {n}", 1).replace("<div class='it", f"<div data-r={n} class='it", 1) for n, (_, x) in enumerate(items, 1)) + "</section>")
    out.append("<section id=fin><h2>Перед отправкой</h2><p>Всё сверено? Откройте сам документ из папки <b>3_out</b> и прочитайте его целиком: программа проверяет вставленные данные, а не смысл и не юридическую точность.</p></section></main>"
               "<script>const NAME=" + json.dumps(name) + r""",KEY='pdgate-back:'+NAME,q=[...document.querySelectorAll('.it input')],row=x=>x.closest('.it');
let was=[];try{was=JSON.parse(localStorage.getItem(KEY)||'[]')}catch(e){}
q.forEach(x=>x.checked=was.includes(row(x).dataset.h));
const f=()=>{const n=q.filter(x=>x.checked).length;q.forEach(x=>row(x).classList.toggle('ok2',x.checked));document.getElementById('pb').style.width=(q.length?100*n/q.length:100)+'%';document.getElementById('pt').textContent='Сверено '+n+' из '+q.length;};
const keep=()=>{const here=q.map(x=>row(x).dataset.h);was=[...was.filter(h=>!here.includes(h)),...q.filter(x=>x.checked).map(x=>row(x).dataset.h)].slice(-5000);try{localStorage.setItem(KEY,JSON.stringify(was))}catch(e){}};
q.forEach(x=>x.onchange=()=>{f();keep();});f();
document.querySelectorAll('.say').forEach(b=>b.onclick=()=>{const i=b.closest('.it'),a=document.createElement('textarea');a.value='Сверка '+NAME+': документ '+i.closest('section').dataset.n+', строка '+i.dataset.r+', метка '+i.dataset.m+': ';a.style.position='fixed';a.style.opacity='0';document.body.append(a);a.select();const ok=document.execCommand('copy');a.remove();b.textContent=ok?'Скопировано':'Не вышло';setTimeout(()=>b.textContent='В чат',1500);});
</script></html>""")
    return "\n".join(out), stat


# ---------- обратная проверка чистых копий ----------
def _cells(path):
    """Все ячейки книги одним видом: число остаётся числом, дата датой, даже если чистая копия хранила их текстом."""
    import openpyxl
    out = {}
    for n, ws in enumerate(openpyxl.load_workbook(path).worksheets):
        for row in ws.iter_rows():
            for c in row:
                x = c.value
                if x is None or isinstance(x, str) and not x.strip():
                    continue
                if hasattr(x, "strftime"):
                    x = x.strftime("%d.%m.%Y" if hasattr(x, "year") and not (getattr(x, "hour", 0) or getattr(x, "minute", 0)) else "%d.%m.%Y %H:%M" if hasattr(x, "year") else "%H:%M")
                elif isinstance(x, (int, float)) and not isinstance(x, bool):
                    x = f"{float(x):.10g}"
                out[n, c.coordinate] = str(x).replace("\r\n", "\n").strip()
    return out


def same_as_original(clean, src, v, scratch):
    """Вернуть имена в чистую копию и сравнить с исходником дословно. -> (мест, не совпало)."""
    if Path(clean).suffix.lower() == ".xlsx":
        dst, box = Path(scratch) / "_a.xlsx", {}

        def back_in(segs):
            out, hits, box["log"], box["bad"] = fill(segs, v)
            return out, hits
        try:
            formats.process(clean, dst, back_in, keep=True)
            x, y = _cells(src), _cells(dst)
        finally:
            dst.unlink(missing_ok=True)
        return len(box["log"]), sum(x.get(k) != y.get(k) for k in x.keys() | y.keys()) + len(box["bad"])
    want = {}

    def fn(segs):
        want["segs"] = [s for s, _ in segs]
        return want["segs"], [[] for _ in segs]
    box, a = {}, Path(scratch) / ("_a" + Path(clean).suffix)
    formats.process(src, a, fn, box=box)
    left = a.read_text("utf-8") if a.suffix == ".md" else None
    a.unlink(missing_ok=True)
    got, _, log, bad = fill([(s, "") for s in texts(clean)], v)
    want = [left] if left is not None else want["segs"]
    flat = lambda q: [x.replace("\r\n", "\n") for x in q if x.strip()]
    x, y = flat(want), flat(got)
    diff = abs(len(x) - len(y)) + sum(p != q for p, q in zip(x, y)) + len(bad)
    return len(log), diff


def keep_key(d, key):
    """Копия ключа рядом: без него документы обратно не собрать."""
    from datetime import datetime
    box = d / key / "keys"
    box.mkdir(parents=True, exist_ok=True)
    src = d / key / "key.json"
    old = sorted(box.glob("key-*.json"))
    if src.exists() and not (old and old[-1].read_bytes() == src.read_bytes()):
        shutil.copy2(src, box / f"key-{datetime.now():%Y%m%d-%H%M%S}.json")


def names(d, key):
    p = d / key / "names.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}
