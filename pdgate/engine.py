"""Сборка: куски документа -> найденные места -> метки."""
import re
from bisect import bisect_right
from collections import Counter

from . import chat, context, east, latin, names, nearby, nick, regions, rules
from .morph import CASES, analyze, info, word_forms, yo
from .vault import MARK, TYPES

BR = "\n\n"
HEAD = "шапка таблицы"   # в заголовках колонок людей не ищем


def load_dict(path):
    """Словарь клиента: слово на строку, необязательно «слово;ТИП»."""
    out = []
    for ln in open(path, encoding="utf-8-sig"):
        ln = ln.split("\t")[0].strip()   # после табуляции страница пишет, откуда отметка
        if ln and ln[0] not in "#=@~" and not ln.startswith("-="):
            if ln[0] in "-–—" and len(ln) > 2:   # «-Territory»: не прятать
                out.append((ln[1:].strip(), "НЕТ"))
                continue
            w, _, t = ln.partition(";")
            out.append((w.strip(), t.strip().upper() or "СЛОВАРЬ"))
    return out


def load_same(path):
    """Строки «=ФИО;ФИО_1001 Кравцов Илья;КОМПАНИЯ_1002 Kravtsov»: человек сказал, что это одно лицо."""
    out = []
    for ln in open(path, encoding="utf-8-sig"):
        kind, *rest = ln.strip().split(";")
        if kind in ("=ФИО", "=КОМПАНИЯ"):
            out.append((kind[1:], [(m[1], m[2], m[3]) for x in rest if (m := re.fullmatch(r"([А-ЯA-Z_]+)_(\d+) (.+)", x.strip()))]))
    return out


def scoped(ln):
    """Строка «~ДОКУМЕНТ;файл;ТИП;;;;слово» или «~ЗДЕСЬ;файл;ТИП;2/3;до;после;слово» -> части или None."""
    p = ln.strip().split("\t")[0].split(";", 6)
    if len(p) != 7 or p[0] not in ("~ДОКУМЕНТ", "~ЗДЕСЬ") or not p[6].strip():
        return None
    n = re.fullmatch(r"(\d+)/(\d+)", p[3])
    return {"here": p[0] == "~ЗДЕСЬ", "file": p[1].replace("%3B", ";"), "type": p[2] or "СЛОВАРЬ", "n": (int(n[1]), int(n[2])) if n else (0, 0), "left": p[4], "right": p[5], "word": p[6].strip()}


def load_scoped(path):
    return [x for ln in open(path, encoding="utf-8-sig") if ln.startswith("~") and (x := scoped(ln))]


_LETTER = re.compile(r"[A-Za-zА-Яа-яЁё0-9]")


def squash(s):
    return "".join(_LETTER.findall(s)).lower().replace("ё", "е")


def _place(segs, bounds, r):
    """Одно место по соседним буквам: они не сдвигаются при новом распознавании. Не нашли или мест стало другое число: None."""
    w, pat, hits = squash(r["word"]), r["left"] + squash(r["word"]) + r["right"], []
    if not w:
        return None
    for (s, h), (at, *_) in zip(segs, bounds):
        if getattr(h, "col", None) or h == HEAD:
            continue
        pos = [m.start() for m in _LETTER.finditer(s)]
        flat = "".join(s[i] for i in pos).lower().replace("ё", "е")
        i = flat.find(pat)
        while i >= 0:
            a = i + len(r["left"])
            hits.append((at + pos[a], at + pos[a + len(w) - 1] + 1))
            i = flat.find(pat, i + 1)
    n, total = r["n"]
    return hits[n - 1] if 0 < n <= total == len(hits) else None


def _only(text, bounds, segs, spans, rules_, warn):
    """Отметки «только здесь» и «в этом документе»: частное сильнее общего, сомнение решается в пользу «спрятать»."""
    new = []
    for r in rules_:
        if r["here"]:
            at = _place(segs, bounds, r)
            if r["type"] == "НЕТ":
                if not at:
                    warn.append("место одной отметки «открыть только здесь» не найдено: оно осталось спрятанным")
                    continue
                spans = rules.carve(text, spans, *at)
                continue
            if at:
                new.append(rules.Span(*at, r["type"] if r["type"] in TYPES else "СЛОВАРЬ", 99))
                continue
            warn.append("место одной отметки «только здесь» не найдено: слово спрятано во всём документе")
        if r["type"] != "НЕТ":
            new += [s for s in _dict_spans(text, [(r["word"], r["type"])]) if any(a <= s.start and s.stop <= b for a, b, _ in bounds)]
    for n in new:
        hit = [s for s in spans if s.start < n.stop and n.start < s.stop]
        if any(s.start <= n.start and n.stop <= s.stop for s in hit):
            continue
        n.own = True
        spans = rules.carve(text, spans, n.start, n.stop) + [n]
    return sorted(spans, key=lambda s: s.start)


def _dict_spans(text, words):
    out = []
    for w, t in words:
        toks = []
        for x in re.findall(r"\w+|[^\w\s]+", w):
            if re.fullmatch(r"[А-Яа-яЁё-]{4,}", x):   # любые падежи: общая основа + короткое окончание
                stem = re.sub(r"[аеёиоуыэюяйь]+$", "", x) if len(x) > 4 else x
                toks.append(re.escape(stem) + r"[а-яё]{0,3}")
            else:
                toks.append(re.escape(x))
        for m in re.finditer(r"(?<!\w)" + r"\W{0,3}".join(toks) + r"(?!\w)", text, re.I):
            out.append(rules.Span(m.start(), m.end(), t if t in TYPES else "СЛОВАРЬ", 98))
    return out


def people_forms(people):
    """Список людей («Гончар Антон», «Белинский») -> все падежные формы для поиска по документам."""
    out = set()
    for s in people:
        ws = [w for w in names.split_tokens(s)[0] if len(w) > 2 and re.match("[А-Яа-яЁё]", w)]
        if not ws:
            continue
        _, _, parts = analyze(ws)
        for k, nom in parts:
            for g in "mf":
                out.update(yo(f) for f in word_forms(nom, g, k).values())
            out.add(yo(nom))
    return out


CITY = r"[А-ЯЁ][а-яё]+(?:-[А-ЯЁа-яё]+)*"
LEFT = re.compile(rf"(?:(?<!\w)(?:\d{{6}}|AZ ?\d{{4}})|(?<!\w)(?:КБР|КЧР|РСО(?:-Алания)?|РД|РТ|РБ|РК|РМЭ|УР|ЧР|ДНР|ЛНР|ХМАО|ЯНАО|ЕАО|НСО|МО|ЛО|СК|КК)|(?<![\w-])(?:{CITY} (?:Республика|область|обл\.|край|район|р-н)|(?:Республика|Респ\.) {CITY}(?: {CITY})?|(?:г|с|п|пос|ст|дер|х|аул|пгт)\.? ?{CITY}(?: {CITY})?)),? ?$")
RIGHT = re.compile(rf"(?:, (?:дом |вход )?(?:во дворе|со двора))?,? \d{{1,2}}(?:-?й)? (?:под[ъь]езд|этаж)(?:,? кв\.? ?\d{{1,4}})?(?![\w-])|,? ?(?:г\.|город|пос\.|с\.) ?{CITY}(?: {CITY})?(?![\w-])|, ?{CITY} (?:область|обл\.|край|район|р-н)(?![\w-])|,? {rules.ORDW} (?:под[ъь]езд|этаж)(?![\w-])")


def _reach(text, spans, seg):
    """Регион и населённый пункт вплотную к адресу входят в него: «КБР, г. Нальчик, ул. …», «ул. …, г. Краснодар», «Хасавюрт ул …»."""
    for s in spans:
        if s.type != "АДРЕС" or not any(c.isdigit() for c in text[s.start:s.stop]) and not re.search(r"(?i)дом|квартир", text[s.start:s.stop]):
            continue
        lo, hi = seg(s.start)
        while lo < s.start and text[s.start - 1].isalpha() and text[s.start].isalpha():   # не с середины слова
            s.start -= 1
        m = re.search(r"(?<![\w-])(?:[А-ЯЁа-яё][а-яё-]+(?:[сц]кий|[сц]кая|ный|ная|ой|ый|вая) $)", text[max(lo, s.start - 30):s.start]) if re.match(r"(?i)(?:проспект|улица|шоссе|бульвар|переулок|республика|область|край)\b", text[s.start:s.stop]) else None
        m = m or (re.search(r"(?<![\w-])(?:г|с|п|пос|ст|дер|х|аул|пгт)\. ?$", text[max(lo, s.start - 6):s.start]) if text[s.start].isupper() else None)
        if m:
            s.start -= m.end() - m.start()
        for _ in range(4):
            m = LEFT.search(text[max(lo, s.start - 60):s.start])
            if not m:
                break
            s.start = max(lo, s.start - 60) + m.start()
        m = RIGHT.match(text, s.stop, hi)
        if m:
            s.stop = m.end()
        m = re.compile(r", ?\d{1,4}(?=[,.;)]?(?:\s*$|\n|[,;)] ))", re.M).match(text, s.stop, hi) if re.search(r"\d", text[s.start:s.stop]) else None   # «ул. Мира, 61а, 45»: вторым числом квартира
        if m:
            s.stop = m.end()
        m = re.compile(rf", ?{regions.CITY.pattern}(?![\w-])").match(text, s.stop, hi)   # «…, кв 7, Аланья»
        if m:
            s.stop = m.end()
        m = re.search(rf"(?<![\w-]){regions.CITY.pattern},? $", text[max(lo, s.start - 20):s.start])
        if m:
            s.start = max(lo, s.start - 20) + m.start()
        m = re.search(r"(?<![\w-])([А-ЯЁа-яё][а-яё-]{3,})(?:,? |\.\.\. ?|, на )$", text[max(lo, s.start - 30):s.start])
        if m and info(m[1])["geo"] and not info(m[1])["name"] and (", на " in m[0] or re.match(r"(?i)(?:ул|пр|пер|бул|б-р|наб|ш\.|шоссе|мкр|микро)|[а-яё-]+(?:ский|ая) (?:просп|ул|шос|буль|пер)", text[s.start:s.stop])):
            s.start = max(lo, s.start - 30) + m.start(1)


def detect(segs, words=(), forms=(), deep=False, firms=False, strict=False):
    """segs: [(текст, подсказка)] -> (общий текст, границы, найденное)."""
    text, bounds = "", []
    parts = []
    pos = 0
    for s, h in segs:
        bounds.append((pos, pos + len(s), h or ""))
        parts.append(s)
        pos += len(s) + len(BR)
    real = BR.join(parts)
    text = real.translate(context.ALIKE)   # длина та же, места совпадают
    starts = [b[0] for b in bounds]
    seg_at = lambda i: bounds[max(0, bisect_right(starts, i) - 1)]
    hint_at = lambda i: seg_at(i)[2]

    if not text.strip():
        return real, bounds, []
    spans = rules._joined(rules.find(text, hint_at, lambda i: seg_at(i)[0]) + regions.find(text, hint_at, lambda i: seg_at(i)[0]))
    # кусок номера из словаря не должен разрывать номер, найденный целиком
    whole = [s for s in spans if s.prio >= 78]
    spans += [d for d in _dict_spans(text, words) if not any(s.start <= d.start and d.stop <= s.stop for s in whole)]
    for a, b, h in bounds:   # колонки «Адрес», «Дата рождения»
        cell = text[a:b]
        if h and cell.strip() and len(cell) < 160:
            if re.search(r"адрес|прописк|место жительства|address", h, re.I) and re.search(r"[а-яёa-z]", cell, re.I) and "@" not in cell and "." not in h \
                    and (re.search(r"\d|[А-ЯЁ][а-яё]{3}", cell)):
                spans.append(rules.Span(a, b, "АДРЕС", 75))
    for s in spans:   # «Владимир Александрович Гусь, наб.»: до запятой конец ФИО, а не город
        m = re.match(r"(?!Аль |Эль )[А-ЯЁ][а-яё]+(?: [А-ЯЁ][а-яё]+){0,2},[ ]*", text[s.start:s.stop]) if s.type == "АДРЕС" else None
        w = re.search(r"([А-ЯЁ][а-яё]+)[ ]$", text[max(0, s.start - 25):s.start])
        if m and s.start + m.end() < s.stop and (w and info(w[1])["name"] and not info(w[1])["geo"] or any(info(x)["patr"] for x in m[0].strip(", ").split())):
            s.start += m.end()
    for s in spans:   # «Дима Крылов, ул. Чапаева»: перед улицей не город, а человек
        m = re.match(r"(?!Аль |Эль )([А-ЯЁ][а-яё]+(?: [А-ЯЁ][а-яё]+)?)[ ,]+(?=\S)", text[s.start:s.stop]) if s.type == "АДРЕС" and s.prio >= 65 and s.prio < 75 else None
        if m and "," in m[0] and any(info(w)["name"] and not info(w)["geo"] for w in m[1].split()):
            s.start += m.end()
    _reach(text, spans, lambda i: seg_at(i)[:2])
    who, talk = chat.authors(text)
    who += [rules.Span(a, a + len(text[a:b].strip()), "ФИО", 52, False) for a, b, _ in bounds if b - a < 24 and context.CELL.fullmatch(text[a:b].strip()) and context.usable(text[a:b].split()[0])]
    if talk:
        spans += chat.split_phones(text)
    who = who + names.column_people(text, [(a, b, getattr(h, "col", None)) for (a, b, _), (_, h) in zip(bounds, segs)], names.find(text, bounds)) if any(getattr(h, "col", None) for _, h in segs) else who
    ppl = [s for s in who + names.find(text, bounds) + context.find(text, talk) + latin.find(text) + east.find(text) + nearby.people(text, hint_at, lambda i: seg_at(i)[0]) if hint_at(s.start) != HEAD]
    places = [(m.start(), m.end()) for m in latin.PLACES.finditer(text)]   # Jebel Ali: порт, а не Али
    ppl = [s for s in ppl if not any(a <= s.start and s.stop <= b for a, b in places)]
    ppl = context.joined(text, context.widen(text, context.drop(text, ppl), lambda i: seg_at(i)[:2]))
    # абзац или ячейка — жёсткая граница
    cut = []
    for s in spans + ppl:
        i = s.start
        while i < s.stop:
            a, b, _ = seg_at(i)
            e = min(s.stop, b)
            piece = text[i:e]
            if piece.strip():
                l = len(piece) - len(piece.lstrip())
                r = len(piece.rstrip())
                cut.append(rules.Span(i + l, i + r, s.type, s.prio, s.sure))
            nxt = b + len(BR)
            i = nxt if nxt > i else s.stop
    marks = [(m.start(), m.end()) for m in MARK.finditer(text)]
    cut = [s for s in cut if not any(a < s.stop and s.start < b for a, b in marks)]
    got = rules.resolve(cut)

    known = {}
    for s in got:
        if s.type != "ФИО" or not (s.sure or s.prio >= 46):
            continue
        ws, _ = names.split_tokens(text[s.start:s.stop])
        ws = [w for w in ws if len(w) > 2 and re.match("[А-Яа-яЁё]", w)]
        if not ws:
            continue
        g, _, parts_ = analyze(ws)
        for k, nom in parts_:
            if k != "*":
                known.setdefault((yo(nom), g, k), None)
    found = set(forms)
    for nom, g, k in known:
        found.update(yo(f) for f in word_forms(nom, g, k).values())
    got += [s for s in names.propagate(text, got, found, forms) if hint_at(s.start) != HEAD]
    if talk:
        got += names.quiet(text, got, {n for nom, _, k in known if k == "И" for n in nick.canon(nom)})
    lat = {w for s in got if s.type == "ФИО" for w in re.findall(r"[A-Z][a-z]{3,}", text[s.start:s.stop])} - {"From"}
    if lat:
        got += [rules.Span(m.start(), m.end(), "ФИО", 42, True) for m in re.finditer(r"(?<![\w@./-])[A-Z][a-z]{3,}(?![\w@])", text) if m[0] in lat]
    got = names.absorb(text, _merge(text, rules.resolve(got)), lambda i: seg_at(i)[:2])
    more = names.listing(text, got, lambda i: seg_at(i)[:2])
    got = _merge(text, rules.resolve(got + [s for s in more if hint_at(s.start) != HEAD]))
    for s, n in zip(got, got[1:] + [None]):   # «Ильнур Ф.», «Лена К.»: буква фамилии после имени
        m = re.match(r"[ \u00a0][А-ЯЁA-Z]\.(?:[ \u00a0]?[А-ЯЁA-Z]\.)?(?!\w)", text[s.stop:seg_at(s.start)[1]]) if s.type == "ФИО" and "." not in text[s.start:s.stop] else None
        if not m and s.type == "ФИО" and re.search(r"(?:ович|евич|ич|вн|чн)[а-яё]{0,2}$", text[s.start:s.stop]):   # банк пишет «Ия Сергеевна Ф»
            m = re.match(r"[ \u00a0][А-БГ-ЗЙ-ЮЁ](?=[\s,.;)]|$)", text[s.stop:seg_at(s.start)[1]])
        if m and (not n or s.stop + m.end() <= n.start):
            s.stop += m.end()
    # «Амир Халиуллин 3.11.2013»: старая дата сразу после человека
    births = []
    for s in got:
        m = re.compile(r"[ ,(–-]{1,3}").match(text, s.stop) if s.type in ("ФИО", "ПАСПОРТ") else None
        d = rules.DATE.match(text, m.end()) if m else None
        kid = d and re.search(r"(?:201\d|202\d)$", d[0]) and re.search(r"(?i)дет(?:и|ей|ям|ск)|реб[её]н|сын|доч|внук|внуч|малыш|декрет|рожд|родил", text[max(0, s.start - 200):s.start])
        short = d and s.type == "ФИО" and " " in text[s.start:s.stop] and re.search(r"[./](?:[4-9]\d|0\d)$", d[0]) and not re.search(r"[./](?:19|20)\d\d$", d[0])   # «Валеев Карим Рустамович, 03.04.88»
        if d and (short or re.match(r"(?:19[3-9]\d|200\d|201\d|2020)-", d[0]) or re.search(r"(?:19[3-9]\d|200\d|201[0-8])$", d[0]) or kid):
            births.append(rules.Span(d.start(), d.end(), "ДАТА_РОЖД", 60, False))
    full = {(s.start, s.stop) for s in got if s.type == "ФИО"}
    for (a, b, h), (x, y, g) in zip(bounds, bounds[1:]):   # таблица без шапки: за ячейкой с человеком ячейка со старой датой
        if not h and not g and (a, b) in full and re.fullmatch(r"\d{1,2}[./]\d{1,2}[./](?:19[3-9]\d|200\d|201\d)|(?:19[3-9]\d|200\d|201\d)-\d\d-\d\d", text[x:y].strip()):
            births.append(rules.Span(x, y, "ДАТА_РОЖД", 60, False))
    got = rules.resolve(got + births)
    return real, bounds, got if not deep else _deep(real, bounds, got, cut, words, firms, strict)


def _deep(text, bounds, got, cut, words, firms, strict):
    """Тщательный режим: слои 3 и 4, распространение по документу, ничего найденного не теряем."""
    from . import intl
    # из первых слоёв берём и проигравшие находки; хвосты закроет cover
    for s in got:   # «Agreement», принятое за имя латиницей
        if s.type == "ФИО" and not re.search("[А-Яа-яЁё]", text[s.start:s.stop]):
            ws = [intl.fold(w) for w in re.findall(r"[^\W\d_]+", text[s.start:s.stop])]
            if ws and all(intl.usual(w) or w in intl.ROLES or w in intl.LEFT for w in ws):
                s.prio = -1
    got = [s for s in got if s.prio >= 0]
    new = intl.find(text, firms)
    if not firms:
        new = [s for s in new if s.type != "КОМПАНИЯ"]
    more, good = intl.people(text, got + new)
    new += more
    new += intl.listed(text, got + new)
    new += intl.initials(text, bounds, got + new)
    pool = {k: "ФИО" for k in good}
    if firms:
        for s in new:
            if s.type == "КОМПАНИЯ":
                pool.update({intl.fold(w): "КОМПАНИЯ" for w in intl.WORD.findall(text[s.start:s.stop]) if len(w) > 4 and not intl.usual(w) and intl.fold(w) not in intl.GEO | intl.ROLES | intl.LEFT})
    new += intl.fuzzy(text, pool, [(s.start, s.stop) for s in got + new])
    new += intl.said(text, [s for s in got + new if s.type != "АДРЕС" and s.prio >= 56])
    new = intl.grow(text, new + [rules.Span(s.start, s.stop, s.type, s.prio, s.sure) for s in got if s.type == "АДРЕС"], [s for s in got + new if s.type != "АДРЕС" and s.prio >= 56])
    if strict:
        new += intl.numbers(text) + intl.unknown(text, got + new)
    else:
        new += intl.numbers(text)
    out = []
    for s in new:   # граница абзаца или ячейки жёсткая
        for a, b, _ in bounds:
            x, y = max(a, s.start), min(b, s.stop)
            if x < y:
                out.append(rules.Span(x, y, s.type, s.prio, s.sure))
    marks = [(m.start(), m.end()) for m in MARK.finditer(text)]
    out = [s for s in out if not any(a < s.stop and s.start < b for a, b in marks)]
    return intl.cover(text, intl.tidy(text, got + out, intl.terms(text)))


def _merge(text, spans):
    """Соседние куски одного ФИО («Иванову» + «Петру») и одного адреса склеиваем."""
    out = []
    for s in spans:
        p = out[-1] if out else None
        gap = text[p.stop:s.start] if p else ""
        if p and p.type == s.type == "ФИО" and re.fullmatch(r"[ \u00a0]", gap) and _joinable(text[p.start:p.stop], text[s.start:s.stop]):
            p.stop, p.sure = s.stop, p.sure or s.sure
        elif p and p.type == s.type == "АДРЕС" and re.fullmatch(r"[ ,\u00a0]{1,3}", gap):
            p.stop = s.stop
        else:
            out.append(s)
    return out


def _joinable(a, b):
    ws = re.findall(r"[А-Яа-яЁё]+", a + " " + b)
    ks = [info(w) for w in ws]
    return len(ws) <= 3 and sum(k["name"] and not k["surnlike"] for k in ks) <= 1 and sum(k["patr"] for k in ks) <= 1


ROLE = ((re.compile(r"\W*(?:фамилия|last[ _]?name|surname)\W*", re.I), "Ф"), (re.compile(r"\W*(?:имя|first[ _]?name)\W*", re.I), "И"),
        (re.compile(r"\W*(?:отчество|middle[ _]?name|patronymic)\W*", re.I), "О"))


def _row_people(segs, vault):
    """Ячейки «Фамилия», «Имя», «Отчество» одной строки -> {кусок: (номер человека, часть, род)}."""
    rows, out = {}, {}
    for i, (s, h) in enumerate(segs):
        col = getattr(h, "col", None)
        kind = next((k for rx, k in ROLE if col and h.row is not None and rx.fullmatch(col.name)), None)
        if kind and re.fullmatch(r"\s*[А-Яа-яЁё][А-Яа-яЁё' \u2010\u2011-]*\s*", s):
            rows.setdefault((id(col.table), h.row), {})[kind] = i
    for r in rows.values():
        if "Ф" in r and "И" in r:
            ks = [k for k in "ФИО" if k in r]
            words = [segs[r[k]][0].strip() for k in ks]
            g = analyze([w for w, k in zip(words, ks) if k != "Ф"])[0]
            n = vault.row_person({k: yo(w) for k, w in zip(ks, words)}, g)
            out.update({r[k]: (n, k, g) for k in ks})
    return out


def _is_label(cell, col):
    """Повторяющееся рабочее значение («Премиум», «Абонемент»), которое скрипт принял за фамилию.
    Прятать его вредно, но и молчать нельзя: оставляем и показываем человеку красным."""
    if col.label is None:
        full = [v for v in col.values if v]
        kinds = Counter(full)
        col.label = len(full) > 29 and len(kinds) <= 40 and not (names.FIO_HEAD.search(col.name) and not names.NOT_HEAD.search(col.name)) and kinds
    if not col.label or col.label.get(cell.strip(), 0) < 5:
        return False
    return not any(info(w)["patr"] or info(w)["name"] or info(w)["fam"] and not info(w)["common"] for w in names.WORD.findall(cell)) and not re.search(r"[A-ZА-ЯЁ]\.", cell)


def _whole(cell, ps, vault):
    """Закрытая колонка: если после меток остались буквы или цифры, прячем ячейку целиком."""
    if ps and not any(ch.isalnum() for i, ch in enumerate(cell) if not any(a <= i < b for a, b, _ in ps)):
        return ps
    val = cell.strip()
    if not any(ch.isalnum() for ch in val):
        return []
    a = cell.index(val)
    return [(a, a + len(val), vault.put("ЯЧЕЙКА", val))]


PARTY = re.compile(r"(?im)^[ \t]*((?:for and on behalf of |on behalf of |the )?(?:seller|buyer|purchaser|vendor|supplier|customer|client|contractor|lender|borrower|landlord|tenant|lessor|lessee|agent|principal|licensor|licensee|employer|employee|owner|signature|signed by|name|title|director|date"
                   r"|продавец|покупатель|заказчик|исполнитель|подрядчик|поставщик|арендодатель|арендатор|займодавец|за[её]мщик|принципал|агент|директор|генеральный директор|подпись|дата))\b[ \t]*:?")


def _drop_roles(text, spans):
    """«BUYER ILYA KRAVTSOV» в блоке подписей: роль стороны не личные данные, от имени её отделяем."""
    out = []
    for s in spans:
        val = text[s.start:s.stop]
        hits = [m for m in PARTY.finditer(val)] if s.type in ("ФИО", "КОМПАНИЯ") and s.prio < 98 else []
        if not hits or not PARTY.sub("", val).strip():   # одно слово-роль мог спрятать сам человек
            out.append(s)
            continue
        last = 0
        for a, b in [(m.start(), m.end()) for m in hits] + [(len(val), len(val))]:
            x, y = last, a
            while x < y and not val[x].isalnum():
                x += 1
            while y > x and val[y - 1].isspace():
                y -= 1
            if x < y:
                out.append(rules.Span(s.start + x, s.start + y, s.type, s.prio, s.sure))
            last = b
    return out


def _open_parts(text, spans, words):
    """«-Директор;ИЗ;Заказчик Директор ООО»: человек открыл часть куска, остальное остаётся спрятанным."""
    flat = lambda x: " ".join(yo(x).split())
    parts = {}
    for w, t in words:
        a, sep, b = w.partition(";ИЗ;")
        if t == "НЕТ" and sep and a.strip():
            parts.setdefault(flat(b), []).append(a.split())
    todo, out = list(reversed(spans)), []
    while parts and todo:
        s = todo.pop()
        val = text[s.start:s.stop]
        rx = parts.get(flat(val))
        hit = rx and re.search("|".join(r"(?<!\w)" + r"\s+".join(map(re.escape, p)) + r"(?!\w)" for p in sorted(rx, key=lambda p: -len(" ".join(p)))), val, re.I)
        if not hit:
            out.append(s)
            continue
        rest = []
        last = 0
        for m in [*re.finditer(hit.re, val), None]:
            a, b = last, m.start() if m else len(val)
            while a < b and not val[a].isalnum():
                a += 1
            while b > a and not val[b - 1].isalnum():
                b -= 1
            if a < b:
                rest.append(rules.Span(s.start + a, s.start + b, s.type, s.prio, s.sure))
            last = m.end() if m else 0
        todo += reversed(rest)
    return out if parts else spans


def mask_segments(segs, vault, words=(), forms=(), deep=False, firms=False, strict=False, extra=None):
    """-> (новые тексты, статистика, сомнительное). extra: прятать ли суммы и проценты, отметки только для этого файла."""
    extra = extra or {}
    local = extra.get("local", ())
    for r in local:   # решение для этого документа сильнее общего
        if not r["here"]:
            w = " ".join(yo(r["word"].partition(";ИЗ;")[0]).split())
            words = [(x, t) for x, t in words if " ".join(yo(x.partition(";ИЗ;")[0]).split()) != w]
            words += [(r["word"], "НЕТ")] if r["type"] == "НЕТ" else []
    keep = {" ".join(yo(w).split()) for w, t in words if t == "НЕТ"}
    opened = [(w, t) for w, t in words if t == "НЕТ"]
    words = [(w, t) for w, t in words if t != "НЕТ"]
    text, bounds, spans = detect(segs, words, forms, deep, firms, strict)
    spans = _open_parts(text, _drop_roles(text, spans), opened)
    if extra.get("prices"):
        from . import money
        spans = money.over(text, spans, segs, bounds, set(vault.items.get("СУММА", {}) and {k for it in vault.items["СУММА"].values() for k in it["keys"]}), extra.get("percents", False))
    if local:
        spans = _only(text, bounds, segs, spans, local, extra.setdefault("warn", []))
    vault.reserve(text)
    stats, review = Counter(), []
    pieces = {i: [] for i in range(len(bounds))}
    starts = [b[0] for b in bounds]
    odd = {i: [] for i in pieces}
    people = _row_people(segs, vault)
    for i, (n, kind, g) in people.items():
        val = segs[i][0].strip()
        a = segs[i][0].index(val)
        pieces[i].append((a, a + len(val), vault.part(n, kind, val, g)))
    kept = set()
    for s in spans:
        i = bisect_right(starts, s.start) - 1
        val = text[s.start:s.stop]
        own = getattr(s, "own", False)
        if i in people or not own and keep and " ".join(yo(val).split()) in keep:
            continue
        col = getattr(segs[i][1], "col", None)
        if s.type == "ФИО" and col and not col.hide and "!" + yo(val) not in forms and _is_label(segs[i][0], col):
            kept.add(val)
            continue
        mark = vault.put_plain(s.type, val) if own else vault.put(s.type, val, text, s.start)
        pieces[i].append((s.start - starts[i], s.stop - starts[i], mark))
        if not s.sure:
            odd[i].append((mark, val, text[max(0, s.start - 30):s.stop + 30].replace("\n", " ")))
    for i, (_, h) in enumerate(segs):
        col = getattr(h, "col", None)
        if col:
            col.found += any(not m.startswith(("[СУММА", "[ПРОЦЕНТ")) for *_, m in pieces[i])
            if col.hide:
                pieces[i] = _whole(segs[i][0], pieces[i], vault)
                odd[i] = []
    for i in pieces:
        review += odd[i]
        stats.update(re.sub(r"_\d.*", "", m[1:]) for *_, m in pieces[i])
    if extra.get("prices"):
        extra["links"] = money.links(segs, pieces)
    out = []
    for i, (a, b, _) in enumerate(bounds):
        t, res, last = text[a:b], "", 0
        for x, y, mark in pieces[i]:
            res += t[last:x] + mark
            last = y
        out.append(res + t[last:])
    review += [("НЕ ТРОНУТО", val, val) for val in sorted(kept)]
    # не замаскировано, но похоже на данные: человеку на глаза
    for t in out:
        clean = MARK.sub(lambda m: " " * len(m[0]), t)
        for m in re.finditer(r"(?<![\d.,])\d(?:[ \-]?\d){8,}(?![\d.,]\d)", clean):
            review.append(("НЕ ТРОНУТО", m[0], t[max(0, m.start() - 30):m.end() + 30].replace("\n", " ")))
        for m in re.finditer(r"(?:\b(?:ООО|АО|ПАО|ОАО|ЗАО|НКО|АНО)|компани\w+|фирм\w+)[ \u00a0]*[«\"“](\S[^»\"”\n\[]{1,60})", clean):
            review.append(("НЕ ТРОНУТО", m[1], t[max(0, m.start() - 30):m.end() + 30].replace("\n", " ")))
        for m in names.suspects(clean):
            review.append(("НЕ ТРОНУТО", m[0], t[max(0, m.start() - 30):m.end() + 30].replace("\n", " ")))
    return out, stats, review, pieces
