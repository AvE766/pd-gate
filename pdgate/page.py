"""Страница проверки «Лист»: слева файлы, в центре документ, справа вопросы программы.

Все стили и код внутри, из интернета ничего не берётся. Открыта окном программы (live.py): «Готово» применяет ответы сразу.
Открыта с диска: ответы копируются, их забирает кнопка «СПРЯТАТЬ».
"""
import hashlib
import html
import json
import re
from collections import Counter
from pathlib import Path

from . import formats

e = html.escape
ROWS = 200      # столько строк таблицы показываем целиком
PART = 3500     # длинный текст режем на куски такого размера: их легче проверять по одному
UNIQUE = 3000   # столько разных значений колонки показываем в быстрой проверке

UI = Path(__file__).with_name("ui")
CSS, JS = ((UI / x).read_text("utf-8") for x in ("page.css", "page.js"))


def _bits(val):
    """Спрятанный кусок -> [(начало, конец, слово или None)]. Имя и название открываются по слову, номер только целиком."""
    ws = [(m.start(), m.end(), m[0]) for m in re.finditer(r"\S+", val)]
    if sum(bool(re.search(r"[^\W\d_]", w)) for *_, w in ws) < 2:
        return [(0, len(val), None)]
    return [(x, y, re.sub(r"^\W+|\W+$", "", w)) for x, y, w in ws]


def _step(cls, title, info, body, button="Прочитал, дальше", fill=("", "")):
    """Карточка проверки. Отпечаток нужен, чтобы после «СПРЯТАТЬ» не перечитывать то, что не изменилось."""
    # подсказка и построчная разметка к содержанию не относятся: их правка не должна сбрасывать галочки человека
    same = re.sub(r'<u data-p="[^"]*">(.*?)</u>', r"\1", body.replace("\0", fill[1]))
    body = body.replace("\0", fill[0])
    same = same.replace(" Фраза: первое слово, потом последнее с клавишей Shift.", "")
    same = same.replace("а фразу выделите мышкой или нажмите последнее её слово с клавишей Shift.", "а фразу выделите мышкой.")
    same = same.replace("Зелёное или жёлтое спрятано зря? Нажмите, и это слово останется видимым.", "Зелёное спрятано зря? Нажмите, и оно останется видимым.")
    same = same.replace("Зелёное или жёлтое спрятано зря? Нажмите, и это слово останется видимым", "Зелёное спрятано зря? Нажмите, и оно останется видимым.")
    h = hashlib.sha1((title + same).encode("utf-8")).hexdigest()[:16]
    return (f"<article class='step{cls}' data-h={h}><header><b>{e(title)}</b>" + (f"<span class='soft small'>{e(info)}</span>" if info else "") + "<span class=state></span></header>"
            f"<div class=body>{body}<div class=row><button class='main next'>{button}</button></div></div></article>")


def _links(s):
    """Каждое видимое слово нажимается."""
    res, last = "", 0
    for m in WORDS.finditer(s):
        res += e(s[last:m.start()]) + f"<a>{e(m[0])}</a>"
        last = m.end()
    return res + e(s[last:])


def _title(name):
    """Название чистой копии: метки как есть, видимые слова нажимаются и прячутся как в тексте."""
    from .fname import BARE
    res, last = "", 0
    for m in [*BARE.finditer(name), None]:
        res += "".join(x if x.startswith("_") else _links(x) for x in re.split(r"(_+)", name[last:m.start() if m else len(name)]))
        if m:
            res += e(m[0])
            last = m.end()
    return res


def _unsure(good):
    """Сомнительное со всех документов. -> ({видимое: документы}, {спрятанное: документы}, {значение: соседние слова})."""
    see, hid, near = {}, {}, {}
    for i, (*_, rev, box) in enumerate(good):
        if any(getattr(h, "col", None) for _, h in box["segs"]):   # у таблиц своя очередь по колонкам
            continue
        marks = {}
        for k, ps in box["pieces"].items() if isinstance(box["pieces"], dict) else enumerate(box["pieces"]):
            for a, b, m in ps:
                marks.setdefault(m, set()).add(" ".join(box["segs"][k][0][a:b].split()))
        for mark, val, text, *_ in rev:
            if mark == "НЕ ТРОНУТО":
                see.setdefault(" ".join(val.split()), set()).add(i)
                near.setdefault(" ".join(val.split()), text)
            else:
                for v in marks.get(mark, ()):
                    hid.setdefault(v, set()).add(i)
                    near.setdefault(v, text)
    return see, hid, near


def mark_id(kind, word):
    """Отпечаток ответа на вопрос: запоминаем его, а не само слово."""
    return hashlib.sha1(f"{kind}:{word}".encode("utf-8")).hexdigest()[:16]


def _questions(good):
    """Вопросы программы справа от листа. see: видно, а похоже на данные; hid: спрятано, но программа сомневалась."""
    see, hid, near = _unsure(good)
    out = []
    for kind, words, why in (("see", see, "Видно. Похоже на личные данные"), ("hid", hid, "Спрятано. Программа сомневалась")):
        for v, docs in sorted(words.items(), key=lambda x: (min(x[1]), -len(x[1]), x[0].lower())):
            text = " ".join(re.sub(r"\[[А-ЯA-Z_]+_\d[^\]]*\]|^[^\[\]]{0,14}\]|\[[^\]]{0,14}$", "▒", near.get(v, "")).split())
            word = f"<a class=no>{e(v)}</a>" if kind == "see" else f"<mark class=un data-w=\"{e(v)}\">{e(v)}</mark>"
            out.append(f"<div class=q2 data-i={mark_id(kind, v)} data-o={mark_id('see', v)} data-f=\"{','.join(map(str, sorted(docs)))}\"><div class=t>{word}</div><div class='soft small'>{why}{f' · файлов {len(docs)}' if len(docs) > 1 else ''}</div>"
                       + (f"<div class=ctx>…{e(text)}…</div>" if text and text != v else "") + "<div class=b><button data-a=hide>Спрятать</button><button data-a=open>Оставить видимым</button></div><button data-a=see>Показать</button></div>")
    return "".join(out)


def _doubts(good):
    """Прежняя общая карточка сомнительного. На экране её заменили вопросы справа, отпечаток нужен, чтобы не сбросить старые галочки."""
    see, hid, _ = _unsure(good)
    if not see and not hid:
        return ""
    many = lambda s: f" <i class='soft small'>в {len(s)} док.</i>" if len(s) > 1 else ""
    order = lambda q: sorted(q.items(), key=lambda x: (-len(x[1]), x[0].lower()))[:500]
    body = "<p class=soft>Здесь собрано сомнительное из всех документов. Одно нажатие действует везде.</p>"
    if see:
        body += "<h3>Видно и похоже на данные: нажмите на то, что надо спрятать</h3><div class=q>" + "".join(f"<span><a class=no>{e(v)}</a>{many(s)}</span>" for v, s in order(see)) + "</div>"
    if hid:
        body += "<h3>Спрятано, но программа сомневалась: нажмите на то, что прятать не нужно</h3><div class=q>" + "".join(f"<span><mark class=un data-w=\"{e(v)}\">{e(v)}</mark>{many(s)}</span>" for v, s in order(hid)) + "</div>"
    return _step(" hot doubts", "Начните отсюда: слова под вопросом", f"видно {len(see)} · спрятано {len(hid)}", body)


def _people(good):
    """Люди и компании всех документов: метка, написания, похоже ли компания на человека."""
    who, hint = {}, set()
    for *_, box in good:
        for k, ps in box["pieces"].items() if isinstance(box["pieces"], dict) else enumerate(box["pieces"]):
            ps = sorted(ps)
            s = box["segs"][k][0]
            for j, (a, b, mark) in enumerate(ps):
                m = re.match(r"\[(ФИО|КОМПАНИЯ)_(\d+)", mark)
                if not m:
                    continue
                who.setdefault((m[1], m[2]), Counter())[" ".join(s[a:b].split())] += 1
                near = ps[j + 1] if j + 1 < len(ps) else None
                if m[1] == "КОМПАНИЯ" and near and near[0] - b < 80 and re.match(r"\[(?:ПАСПОРТ|ДАТА_РОЖД)_", near[2]):
                    hint.add((m[1], m[2]))
    return who, hint


def _sums(good):
    """Связи сумм: человек видит то же, что получит ИИ."""
    docs = [(src.name, box["links"]) for src, *_, box in good if box.get("links")]
    if not docs:
        return ""
    body = "".join((f"<h3>{e(n)}</h3>" if len(docs) > 1 else "") + "<ul class=sums>" + "".join(f"<li{' class=bad' if x.startswith('ПРОВЕРИТЬ') else ''}>{e(x)}</li>" for x in links) + "</ul>" for n, links in docs)
    return f"<section id=sums><h2>Связи сумм</h2><p class=soft>Суммы спрятаны. Чтобы ИИ мог проверить расчёты, он получит эти строки без самих чисел. Красным отмечено то, что не сходится.</p>{body}</section>"


def _more(good, marks, ties, opts):
    """Соединить метки одного лица, разъединить, снять отметки одного файла."""
    who, hint = _people(good)
    rows = []
    for (t, i), c in who.items():
        names = [x for x in sorted(c, key=lambda x: (-len(x), x)) if ";" not in x]
        if names:
            rows.append(((t, i) not in hint, names[0].lower(), t, i, names, sum(c.values())))
    out = []
    if len(rows) > 1 or hint:
        body = "".join(f"<label{'' if calm else ' class=hint'}><input type=checkbox data-s=\"{e(n[0])}\" data-m=\"{e(f'{t}_{i} {n[0]}')}\"><span><b>{e(n[0])}</b>{e(' · ' + ' · '.join(n[1:4])) if n[1:] else ''}"
                       f"{'' if calm else '<br><span class=small>Рядом паспорт или дата рождения: похоже, это человек, а не компания.</span>'}</span><span class='soft small'>{t}_{i}, мест {k}</span></label>" for calm, _, t, i, n, k in sorted(rows))
        out.append(f"<details{' open' if hint else ''}><summary>Один человек или компания под разными метками</summary><p class=soft>Если программа дала одному лицу несколько меток или приняла человека за компанию, отметьте строки и нажмите кнопку. ИИ увидит одну метку, при возврате каждое написание встанет на своё место.</p>"
                   f"<input class=find id=wf placeholder='Найти по имени или метке'><div class=who>{body}</div><div class=row><button id=w1>Это один человек</button><button id=w2>Это одна компания</button><span class=soft id=wn></span></div></details>")
    local = [x for x in ties if x.startswith("~")]
    ties = [x for x in ties if x.startswith("=")]
    if ties:
        show = lambda ln: " = ".join(re.sub(r"^[А-ЯA-Z_]+_\d+ ", "", x) for x in ln.split(";")[1:])
        out.append("<details><summary>Соединено вами</summary>" + "".join(f"<div class=old><span>{e(show(x))}</span><button data-k=\"{e('разъединить: ' + show(x))}\" data-l=\"{e('-' + x)}\">Разъединить</button></div>" for x in ties) + "</details>")
    if local:
        from .engine import scoped
        rows = [(x, r) for x in local if (r := scoped(x))]
        show = lambda r: ("открыто " if r["type"] == "НЕТ" else "спрятано ") + ("только в одном месте" if r["here"] else "в одном документе") + ": " + r["word"].partition(";ИЗ;")[0]
        out.append("<details><summary>Отметки для одного места или документа</summary>" + "".join(f"<div class=old><span>{e(show(r))} <span class='soft small'>{e(r['file'])}</span></span><button data-k=\"{e('снять: ' + show(r) + ' · ' + r['file'] + ' ' + str(r['n'][0] or ''))}\" data-l=\"{e('-' + x)}\">Снять</button></div>" for x, r in rows) + "</details>")
    on, pc = opts.get("prices"), opts.get("percents")
    row = lambda text, k, ln: f"<div class=old><span>{text}</span><button data-k=\"{k}\" data-l=\"{ln}\">{'Не прятать' if ln.endswith('нет') else 'Прятать'}</button></div>"
    out.append("<details><summary>Суммы и проценты</summary><p class=soft>Если спрятать суммы, ИИ получит метки и связи между ними: что с чем складывается, совпадает ли пропись с цифрами. Проценты прячьте, если по ним и одной известной сумме можно вычислить остальные.</p>"
               + row("Суммы сейчас " + ("спрятаны" if on else "видны"), "суммы: " + ("не прятать" if on else "прятать"), "@цены\t" + ("нет" if on else "да"))
               + (row("Проценты сейчас " + ("спрятаны" if pc else "видны"), "проценты: " + ("не прятать" if pc else "прятать"), "@проценты\t" + ("нет" if pc else "да")) if on else "") + "</details>")
    if marks:
        out.append("<details><summary>Снять все отметки, сделанные в одном файле</summary><p class=soft>Пригодится, если лишний файл отметили целиком. Слова из этих отметок снова станут видны во всех документах, где программа не прячет их сама, и такие страницы нужно будет просмотреть ещё раз.</p>"
                   + "".join(f"<div class=old><span>{e(f)} <span class='soft small'>отметок {n}</span></span><button data-k=\"{e('снять отметки: ' + f)}\" data-l=\"{e('@снять' + chr(9) + f)}\">Снять</button></div>" for f, n in sorted(marks.items())) + "</details>")
    return "<section id=more><h2>Если нужно поправить</h2>" + "".join(out) + "</section>" if out else ""


def _marked(s, pieces, unsure, plain):
    res, last = "", 0
    for a, b, m in pieces:
        val, bits, at, inner = s[a:b], _bits(s[a:b]), 0, ""
        for x, y, w in bits:
            inner += e(val[at:x]) + (f"<u data-p=\"{e(w)}\">{e(val[x:y])}</u>" if w else e(val[x:y]))
            at = y
        res += plain(s[last:a]) + f"<mark class={'un' if m in unsure else 'ok'} data-w=\"{e(' '.join(val.split()))}\">{inner}{e(val[at:])} <small>{e(m)}</small></mark>"
        last = b
    return res + plain(s[last:])


def _rest(s, pieces):
    """Что от ячейки осталось видно."""
    res, last = "", 0
    for a, b, _ in pieces:
        res += s[last:a] + "▒"
        last = b
    return re.sub(r"\s+", " ", res + s[last:]).strip()


def _sheets(box, unsure, red):
    """Страницы PDF картинками: поверх лежат зелёные, жёлтые и красные отметки, каждое видимое слово нажимается."""
    import base64
    import cv2
    from . import pdf
    where = {}
    for k, (pn, bn) in enumerate(box["at"]):
        where.setdefault(pn, []).append((k, bn))
    out = []
    for p in box["pages"]:
        h, w = p.img.shape[:2]
        im = cv2.resize(cv2.cvtColor(p.img, cv2.COLOR_BGR2GRAY), (1000, round(1000 * h / w)), interpolation=cv2.INTER_AREA)
        src = base64.b64encode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 62])[1].tobytes()).decode()
        at = lambda r: f"left:{100 * r[0] / w:.2f}%;top:{100 * r[1] / h:.2f}%;width:{100 * (r[2] - r[0]) / w:.2f}%;height:{100 * (r[3] - r[1]) / h:.2f}%"
        els, same, notes, n_red, n_un = [], [], [], 0, 0
        for k, bn in where.get(p.n, []):
            text, ps = box["segs"][k][0], box["pieces"][k]
            if bn < 0:
                notes.append(f"<pre><b>Примечание в файле:</b> {_marked(text, ps, unsure, e)}</pre>")
                continue
            b = p.blocks[bn]
            for x, y, m in ps:
                val = " ".join(text[x:y].split())
                here = lambda i: f" data-k={k} data-x={i}"
                n_un += m in unsure
                cls = "un" if m in unsure else "ok"
                tag = lambda r, p="": f"<mark class={cls} style='{at(r)}' data-w=\"{e(val)}\"{p} title=\"спрятано: {e(m)}\"></mark>"
                same += [tag(r) for r in pdf.places(b, x, y)]
                for i, j, word in _bits(text[x:y]):
                    if word != "":   # одинокая скобка или тире не нажимается
                        els += [tag(r, (f" data-p=\"{e(word)}\"" if word else "") + here(x + i)) for r in pdf.places(b, x + i, x + j)]
            hidden = lambda i: any(x <= i < y for x, y, _ in ps)
            for m in WORDS.finditer(text):
                if hidden(m.start()):
                    continue
                bad = bool(red and any(r.start() < m.end() and m.start() < r.end() for r in red.finditer(text)))
                n_red += bad
                got = [f"<a{' class=no' if bad else ''} style='{at(r)}'>{e(m[0])}</a>" for r in pdf.places(b, m.start(), m.end())]
                els += [g.replace("<a", f"<a data-k={k} data-x={m.start()}", 1) for g in got]
                same += got
        info = [x for x in ("скан, читала программа: смотрите внимательнее" if p.kind == "скан" else "", f"красных слов {n_red}" if n_red else "", f"жёлтых {n_un}" if n_un else "") if x]
        body = f"<div class=pg><img alt='Страница {p.n + 1}' src='data:image/jpeg;base64,{src}'>\0</div>{''.join(notes)}"
        if p.kind == "скан":
            body += "<p class='soft small'>Подпись, печать и всё, что программа не прочитала, к ИИ не попадёт: он получает только текст.</p>"
        out.append(_step(" hot" if n_red else "", f"Страница {p.n + 1}", " · ".join(info),
                   "<div class=leg><span><i style='background:#7fcf9b'></i>спрятано</span><span><i style='background:#f5d36b'></i>спрятано, программа сомневалась</span><span><i style='background:#f0aaa4;outline:2px solid #c4382c'></i>видно и похоже на данные</span></div>"
                   f"<p class=ask>Видите имя, компанию или номер без цвета? <b>Нажмите на слово.</b> Фраза: первое слово, потом последнее с клавишей Shift. Зелёное или жёлтое спрятано зря? Нажмите, и это слово останется видимым.</p>{body}", fill=("".join(els), "".join(same))))
    return "".join(out)


def _columns(tables):
    out = ["<section><h2>Какие колонки таблиц можно видеть ИИ</h2>"
           "<p>Одна строка — одна колонка таблицы. Без галочки ИИ не увидит в ней ничего, только метки. С галочкой увидит содержимое, а найденные имена, телефоны и адреса всё равно будут спрятаны.</p>"
           "<div class=row><button id=safe>Выбрать безопасные</button><button id=every>Выбрать все</button><button id=none>Снять все</button><span class=soft id=n></span></div>"
           "<p class='soft small'>«Безопасные»: числа, даты и повторяющиеся значения вроде статуса или услуги, где программа не нашла личных данных. Она может ошибиться, поэтому просмотрите выбранное.</p>"]
    for t, cs in tables.items():
        out.append(f"<div data-t=\"{e(t)}\"><h3>{e(t)}</h3>")
        for c in cs:
            tag = (f"<em class='tag r'>личные данные: {c.found}</em>" if c.found else "<em class='tag g'>похоже, безопасна</em>" if c.safe
                   else "<em class='tag y'>посмотрите сами</em>")
            out.append(f"<label class=col><input type=checkbox data-c=\"{e(c.name)}\" data-safe={int(c.safe and not c.found)}{'' if c.hide else ' checked'}><b>{e(c.name)}</b>"
                       f"<span class='soft small'>{e(c.sample) or 'пусто'}</span>{tag}</label>")
        out.append("</div>")
    out.append("<div class=row><button class=main id=cc></button></div><p class='soft small'>Открытые колонки программа покажет ещё раз: их нужно просмотреть до того, как их увидит ИИ.</p></section>")
    return "".join(out)


WORDS = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+(?:[-._@+][A-Za-zА-Яа-яЁё0-9]+)*")


def _chip(rest, n, origins, red):
    """Видимое значение: спрятанное серой плашкой, слова нажимаются. В частично спрятанном нажатие прячет запись целиком."""
    broken = "▒" in rest and len(WORDS.findall(rest)) < 4
    out = []
    for part in re.split(r"(▒(?:[ ,.;]*▒)*)", rest):
        if part.startswith("▒"):
            out.append("<s>спрятано</s>")
            continue
        last = 0
        for m in WORDS.finditer(part):
            cls = " class=no" if red and red.fullmatch(m[0]) else ""
            out.append(e(part[last:m.start()]) + f"<a{cls}>{e(m[0])}</a>")
            last = m.end()
        out.append(e(part[last:]))
    whole = f" data-v=\"{e(json.dumps(sorted(origins)[:200], ensure_ascii=False))}\"" if broken else ""
    return f"<span class=v{whole}>{''.join(out)}{f'<i>×{n}</i>' if n > 1 else ''}</span>"


def _odd(rest, col, share, red):
    """Место, на которое человеку стоит посмотреть первым."""
    letters = len(re.findall(r"[A-Za-zА-Яа-яЁё]", rest))
    if red and any(red.fullmatch(m[0]) for m in WORDS.finditer(rest)) or "@" in rest or re.search(r"\d(?:[ -]?\d){8,}", rest):
        return True
    if "▒" in rest and re.search(r"[\w@.]▒|▒[\w@]", rest) and letters > 1:   # спрятан кусок слова
        return True
    return share > .5 and letters > 2 and len(WORDS.findall(rest)) < 6   # в колонке почти всё спрятано, а это осталось


def _queue(sheets, titles, cells, red):
    """-> (подозрительные, карточки колонок, колонки без проверки)."""
    odd, cards, skip = [], [], []
    for cols in sheets.values():
        where = titles.get(id(cols), "")
        for c in cols:
            if c.hide:
                continue
            left, src = Counter(), {}
            for r, val in enumerate(c.values):
                seg = cells.get((id(c), r))
                v = _rest(*seg) if seg else val
                left[v] += 1
                src.setdefault(v, set()).add(seg[0].strip() if seg else val)
            left = {v: n for v, n in left.items() if re.search(r"\w", v)}
            words = {v: n for v, n in left.items() if re.search(r"[A-Za-zА-Яа-яЁё]", v) or len(re.sub(r"\D", "", v)) > 6 and not re.match(r"\d{4}-\d\d-\d\d", v)}
            name = f"{c.name} · {where}" if where else c.name
            if not words:
                skip.append((name, "спрятано всё" if not left else "только короткие числа и даты"))
                continue
            share = c.found / max(1, sum(bool(v) for v in c.values))
            strange = [v for v in words if _odd(v, c, share, red)]
            if len(strange) <= 40:   # десятки одинаковых тревог внимание только рассеивают
                odd += [(name, v, words[v], src[v]) for v in sorted(strange)]
                words = {v: n for v, n in words.items() if v not in strange}
            groups = {}
            for v in words:
                groups.setdefault(re.sub(r"\d+", "#", v) if re.search(r"\d", v) else v, []).append(v)
            chips = []
            for vs in sorted(groups.values(), key=lambda g: g[0].lower()):
                if len(vs) > 4:   # rec_001 … rec_850: одинаковый вид, меняются только цифры
                    chips.append(f"<span class=v>{e(vs[0])} … {e(vs[-1])}<i>{len(vs)} похожих</i></span>")
                else:
                    chips += [_chip(v, words[v], src[v], red) for v in vs]
            if chips:
                cards.append((name, chips))
    return odd, cards, skip


def _review(odd, cards, skip):
    steps = []
    if odd:
        steps.append(("Посмотрите сюда в первую очередь", "Здесь скрипт, возможно, что-то пропустил.",
                      "<div class=odd>" + "".join(f"<div><small>{e(n)}</small>{_chip(v, k, o, None)}</div>" for n, v, k, o in odd) + "</div>", "hot"))
    for name, chips in cards:
        steps.append((name, "", "<div class=vals>" + "".join(chips[:UNIQUE]) + "</div>" + (f"<p class=soft>Показаны первые {UNIQUE}. Такую длинную колонку лучше закрыть.</p>" if len(chips) > UNIQUE else ""), ""))
    out = []
    for i, (name, note, body, cls) in enumerate(steps, 1):
        out.append(_step(f" {cls}" if cls else "", name, "",
                   f"<p class=ask>Видите здесь чьё-то имя, телефон, адрес или почту? <b>Нажмите на него.</b></p>{f'<p class=soft>{note}</p>' if note else ''}{body}"))
    if skip:
        out.append("<p class='soft small'>Проверять не нужно: " + "; ".join(f"{e(n)} ({w})" for n, w in skip) + ".</p>")
    return "".join(out)


def _rows(title, cols, cells, unsure, plain):
    shown = [c for c in cols if not c.hide]
    if not shown:
        return ""
    n = max(len(c.values) for c in shown)
    out = [f"<details class=raw><summary>Таблица построчно{f', лист «{e(title)}»' if title else ''}{f' (первые {ROWS} из {n})' if n > ROWS else ''}</summary><div class=grid><table><tr>" + "".join(f"<th>{e(c.name)}</th>" for c in shown) + "</tr>"]
    for r in range(min(n, ROWS)):
        out.append("<tr>" + "".join(("<td class=long>" if r < len(c.values) and len(c.values[r]) > 60 else "<td>") + (_marked(*cells[id(c), r], unsure, plain) if (id(c), r) in cells else e(c.values[r]) if r < len(c.values) else "") + "</td>" for c in shown) + "</tr>")
    return "".join(out) + "</table></div></details>"


def visible(good):
    """Что в каждом документе осталось видно: {файл: {слово: сколько раз}}. По этому решаем, открылось ли новое после ответов человека."""
    out = {}
    for src, dst, *_, box in good:
        c = Counter(w.lower() for w in WORDS.findall(re.sub(r"\[[^\]]*\]", " ", dst.stem.replace("_", " "))))
        for k, ps in box["pieces"].items() if isinstance(box["pieces"], dict) else enumerate(box["pieces"]):
            c.update(w.lower() for w in WORDS.findall(_rest(box["segs"][k][0], sorted(ps))))
        out[src.as_posix()] = c
    return out


def page(name, good, missed, tables, dict_file, cols_head, base=None, marks=None, ties=(), opts=None, seen=(), stamp=""):
    rel = lambda p: e(p.relative_to(base).as_posix() if base else p.name)
    sums, more = _sums(good), _more(good, marks or {}, ties, opts or {})
    nav = "".join(f"<button data-go=f{i}><span>{e(src.name)}</span><span class=st></span></button>" for i, (src, *_) in enumerate(good))
    nav += "<hr>" + ("<button data-go=p-cols><span>Колонки таблиц</span></button>" if tables else "") + ("<button data-go=p-sums><span>Связи сумм</span></button>" if sums else "") + ("<button data-go=p-more><span>Если нужно поправить</span></button>" if more else "")
    out = [f"<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><link rel=icon href='data:,'><title>Проверка {e(name)}</title><style>{CSS}</style>",
           f"<header class=top><h1>Проверка: {e(name)}</h1><div class=bar><i id=pb></i></div><span class='soft small' id=pt></span>"
           "<div class=seg role=group aria-label='Вид'><button id=va aria-pressed=true>Как в файле</button><button id=vb aria-pressed=false>Глазами ИИ</button></div>"
           "<div class=end><button id=undo title='Ctrl+Z'>Отменить</button><button id=go></button></div></header>",
           f"<div class=desk id=d><nav aria-label='Файлы'>{nav}</nav><main><div class=note id=note role=status hidden></div>"]
    if missed:
        out.append("<details class=note open><summary>Эти файлы не обработаны, ИИ их не увидит</summary><ul>" + "".join(f"<li>{e(n)}: {why}</li>" for n, why in missed)
                   + "</ul><p class=small>DOC и XLS можно пересохранить как DOCX и XLSX. PDF с паролем сохраните без пароля. Голосовые пока перепечатываем в текст или обходимся без них.</p></details>")
    if tables:
        out.append(f"<div class=pane id=p-cols>{_columns(tables)}</div>")
    if sums:
        out.append(f"<div class=pane id=p-sums>{sums}</div>")
    if more:
        out.append(f"<div class=pane id=p-more>{more}</div>")
    if len(good) > 1:
        out.append(_doubts(good))
    for i, (src, dst, _, warn, rev, box) in enumerate(good):
        out.append(f"<div class='file fold' id=f{i} data-f=\"{rel(src)}\"><div class=fh><h2>{e(src.name)}</h2></div>"
                   + f"<p class='soft small fname'>Название, которое увидит ИИ (лишнее слово нажмите): {_title(dst.name)}</p>" + "".join(f"<p class=note><b>Внимание:</b> {e(w)}</p>" for w in warn))
        unsure = {r[0] for r in rev}
        left = sorted({r[1] for r in rev if r[0] == "НЕ ТРОНУТО"}, key=len, reverse=True)
        red = re.compile("|".join(map(re.escape, left))) if left else None

        def plain(s, red=red):
            if not red:
                return e(s)
            res, last = "", 0
            for m in red.finditer(s):
                res += e(s[last:m.start()]) + f"<mark class=no>{e(m[0])}</mark>"
                last = m.end()
            return res + e(s[last:])

        if box.get("pages"):
            out.append(_sheets(box, unsure, red) + "</div>")
            continue
        def linked(s, red=red):
            res, last = "", 0
            for m in red.finditer(s) if red else ():
                res += _links(s[last:m.start()]) + f"<mark class=no>{e(m[0])}</mark>"
                last = m.end()
            return res + _links(s[last:])

        cells, sheets, shut, heads, body = {}, {}, 0, [], []
        for k, (s, h) in enumerate(box["segs"]):
            col = getattr(h, "col", None)
            if col:
                sheets.setdefault(id(col.table), col.table)
                shut += col.hide
                if h.row is not None and not col.hide:
                    cells[id(col), h.row] = (s, box["pieces"][k])
                    continue
                if col.hide:   # закрытую ячейку проверять незачем
                    continue
            if h == formats.HEAD:
                heads.append(_marked(s, box["pieces"][k], unsure, plain))
                continue
            label = f"<span class='soft small'>{e(h)}: </span>" if h and h != formats.HEAD and len(h) < 41 and not re.search(r"\d|[«\"_]", h) else ""
            body.append(f"<pre>{label}{_marked(s, box['pieces'][k], unsure, linked)}</pre>")
        titles = {id(cs): t.rsplit(" / ", 1)[-1] for t, cs in (tables or {}).items()}
        titles = {k: "" if t == "таблица" or len(sheets) == 1 else t for k, t in titles.items()}
        if body:   # обычный текст: читаем целиком, спрятанное подсвечено
            parts, size = [[]], 0
            for x in body:
                if size > PART:
                    parts.append([])
                    size = 0
                parts[-1].append(x)
                size += len(re.sub(r"<[^>]+>", "", x))
            what = "Текст вокруг таблицы" if sheets else "Текст файла"
            for n, x in enumerate(parts, 1):
                txt = "".join(x)
                out.append(_step(" hot" if "<mark class=no" in txt else "", what + (f", часть {n} из {len(parts)}" if len(parts) > 1 else ""), "",
                                 "<p class=ask>Видите чьё-то имя, телефон, адрес или почту <b>без зелёного и жёлтого</b>? <b>Нажмите на слово</b>, а фразу выделите мышкой или нажмите последнее её слово с клавишей Shift. Зелёное или жёлтое спрятано зря? Нажмите, и это слово останется видимым.</p>" + txt))
        out.append(_review(*_queue(sheets, titles, cells, red)))
        if heads:
            out.append("<p class='soft small'>Названия колонок ИИ видит всегда: " + " · ".join(heads) + "</p>")
        out += [_rows(titles.get(id(cols), ""), cols, cells, unsure, plain) for cols in sheets.values()]
        if shut:
            out.append(f"<div class='note row'><span>Закрытых ячеек: {shut}. ИИ увидит вместо них метки.</span><button data-go=p-cols>Выбрать колонки</button></div>")
        out.append("</div>")
    out.append("</main><aside><h4 id=qh></h4>" + _questions(good) + "<button id=rest>Остальные верны, оставить как есть</button><p class='soft small' id=qo></p>"
               "<p class='soft small' id=tip>Нашли в тексте ещё что-то? <b>Нажмите прямо на слово</b>, а фразу выделите мышью. Лишнее спрятано? Нажмите на него, и оно станет видимым. Ошиблись? Нажмите ещё раз.</p>"
               "<p class='soft small aionly'>Тёмные метки ИИ получит вместо данных. PDF и сканы он получит текстом, без картинки.</p>"
               "<div class=box id=got><h4>Ваши правки: <span id=gn></span></h4><div id=list></div><button id=now></button></div></aside></div>")
    out.append("<div id=pop role=dialog aria-label='Что сделать со словом' hidden><b id=sw></b><span class='soft small' id=ps></span>"
               "<div id=sel hidden><div class=o id=so><button id=v class=wide>Да, оставить видимым</button></div><div class=o id=sh><button id=p>Человек</button><button id=k>Компания</button><button id=m>Сумма</button><button id=o>Другое</button></div></div>"
               "<div id=ed><div class=o id=ty><span class=h>Что это</span><button id=tp>Человек</button><button id=tk>Компания</button><button id=tm>Сумма</button><button id=to>Другое</button></div>"
               "<div class=o><span class=h>Где действует</span><button id=s1 class=wide>Везде</button><button id=s2b>В этом документе</button><button id=s3>Только здесь</button></div><div class='o end'><button id=all class=wide hidden></button><button id=po class=wide>Убрать отметку</button></div><span class='soft small' id=sn></span></div></div>"
               "<div id=toast role=status hidden><span id=tt></span><button id=tu>Отменить</button></div>")
    tell = f"<p>Напишите агенту в чат: <b>«можно {e(name)}»</b></p>"
    out.append("<div id=veil role=dialog aria-modal=true hidden><div>"
               "<div id=busy hidden><div class=spin></div><h2>Применяю ответы</h2><p>Обычно это несколько секунд, для сканов дольше. Окно программы не закрывайте.</p></div>"
               f"<div id=fin hidden><h2>Готово: чистая копия открыта для ИИ</h2><p>Файлов: <b id=fn></b>. Спрятанное осталось на этом компьютере.</p><p>Напишите агенту в чат: <b>«{e(name)} проверен, можно работать»</b></p><p class='soft small'>Эту вкладку можно закрыть.</p></div>"
               f"<div id=byhand hidden><div id=clean>{'<h2>Всё проверено</h2>' + tell}</div><div id=dirty><h2>Ответы скопированы</h2><ol><li>Откройте папку клиента и дважды нажмите файл <b>«СПРЯТАТЬ»</b>. Он сам заберёт ответы.</li><li>Откроется обновлённая страница. Прочитанное и не изменившееся останется с галочкой.</li></ol>"
               f"<textarea id=hand hidden readonly aria-label='Ответы'></textarea><p class='soft small'>Не сработало? Вставьте отметки в конец файла «{dict_file}» и напишите агенту «спрячь заново {e(name)}».</p></div><button class='main shut'>Понятно</button></div>"
               "<div id=fail hidden><h2>Ответы не применены</h2><p id=why></p><p>Они остались на этой странице. Скопируйте их и дважды нажмите «СПРЯТАТЬ» в папке клиента.</p><div class=row><button class=main id=again>Скопировать ответы</button><button class=shut>Вернуться</button></div></div>"
               "</div></div>")
    js = lambda x: json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")
    out.append(f"<script>const HEAD={js(cols_head)},NAME={js(name)},TAG='# PD-GATE '+NAME+' ',STAMP={js(stamp)};\nconst SEEN={js(sorted(seen))};\n{JS}</script></html>")
    return "\n".join(out)
