"""Суммы и проценты: найти, привести к числу, назвать связи между ними без самих чисел.

Валюта, даты, сроки, количество и номера остаются видны. Связи считаются по настоящим числам на компьютере человека,
ИИ получает только «[СУММА_1001] = [СУММА_1002] + [СУММА_1003]».
"""
import re
from collections import OrderedDict
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations

from . import sides
from .rules import Span, carve
from .vault import MARK

S = r"[ \t\u00a0\u202f]"
_ONE = {"ноль|нол[яь]": 0, "один|одна|одно|одну|одного|одной": 1, "два|две|двух|двум": 2, "три|тр[её]х|тр[её]м": 3, "четыре|четыр[её]х": 4, "пят[ьи]": 5, "шест[ьи]": 6, "сем[ьи]": 7, "восемь|восьми": 8, "девят[ьи]": 9,
        "десят[ьи]": 10, "одиннадцат[ьи]": 11, "двенадцат[ьи]": 12, "тринадцат[ьи]": 13, "четырнадцат[ьи]": 14, "пятнадцат[ьи]": 15, "шестнадцат[ьи]": 16, "семнадцат[ьи]": 17, "восемнадцат[ьи]": 18, "девятнадцат[ьи]": 19,
        "двадцат[ьи]": 20, "тридцат[ьи]": 30, "сорока?": 40, "пятьдесят|пятидесяти": 50, "шестьдесят|шестидесяти": 60, "семьдесят|семидесяти": 70, "восемьдесят|восьмидесяти": 80, "девяност[оа]": 90,
        "сто|ста": 100, "двести|двухсот": 200, "триста|тр[её]хсот": 300, "четыреста|четыр[её]хсот": 400, "пятьсот|пятисот": 500, "шестьсот|шестисот": 600, "семьсот|семисот": 700, "восемьсот|восьмисот": 800, "девятьсот|девятисот": 900,
        "полтор[аы]": Decimal("1.5"),
        "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
        "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_BIG = {"тысяч[аиу]?|тысячами": 1000, "миллион(?:а|ов|у)?": 10 ** 6, "миллиард(?:а|ов|у)?": 10 ** 9, "hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9}
_ONES, _BIGS = [(re.compile(k, re.I), v) for k, v in _ONE.items()], [(re.compile(k, re.I), v) for k, v in _BIG.items()]
WORD = "(?:" + "|".join([*_ONE, *_BIG]) + ")"
WORDS = rf"(?<!\w){WORD}(?:(?:{S}+|-|{S}+and{S}+){WORD})*(?!\w)"
NUM = rf"(?<![\w.,/№])(?:\d{{1,3}}(?:[ \u00a0\u202f'’.,]\d{{3}})+(?:[.,]\d{{1,2}})?|\d+(?:[.,]\d{{1,4}})?)(?![\d]|[.,]\d)"
_MULT = {r"тыс(?:яч[аиу]?|\.)?|thousand|[кk](?!\w)": 1000, r"млн\.?|миллион(?:а|ов)?|million|mln|mn|m(?!\w)": 10 ** 6, r"млрд\.?|миллиард(?:а|ов)?|billion|bn": 10 ** 9}
MULT = "(?:" + "|".join(_MULT) + ")"
NUMBER = rf"{NUM}(?:{S}?{MULT}(?!\w))?"
CODE = r"(?:AED|USD|EUR|RUB|RUR|GBP|CNY|KZT|BYN|CHF|TRY|SAR|QAR|Dhs?\.?|US\$|[$€£₽₸¥])"
CUR = rf"(?:{CODE}|руб(?:\.|л[а-я]{{1,3}})?(?!\w)|р(?:\.(?!\s?п)|(?![\w.]))|доллар\w*|евро(?!\w)|дирхам\w*|юан\w+|тенге(?!\w)|сум(?:ов)?(?!\w)|сом(?:ов|а)?(?!\w)|фунт\w*{S}стерл\w+|dirhams?|dollars?|euros?|pounds?|roubles?|rubles?)"
PAREN = rf"(?:{S}*\([^()\n]{{2,120}}\))?"
AFTER = re.compile(rf"{PAREN}{S}*(?:(?:российских|белорусских|казахстанских|полных|US|UAE){S}+)?{CUR}", re.I)
BEFORE = re.compile(rf"(?:{CODE}|(?<!\w)(?:dirhams?|dollars?|euros?|roubles?|rubles?)){S}*\(?{S}*$", re.I)
KOP = re.compile(rf"{S}*{CUR}{S}*(\d\d){S}*(?:коп|cent|fils)", re.I)
# после числа стоит мера: это не деньги
UNIT = re.compile(rf"{S}*(?:\([^()\n]{{1,40}}\){S}*)?(?:%|процент|percent|км(?!\w)|кг(?!\w)|гр?(?!\w)|тонн|т(?!\w)|л(?!\w)|мм(?!\w)|см(?!\w)|м(?!\w|лн)|м[²³2]|кв|куб|га(?!\w)|sq|шт|экз|ед(?!\w)|чел|дн|день|дня|дней|сут|недел|мес|год|лет|час|мин|сек|стр|лист|строк|раз(?!\w)|мест|комнат|этаж|жител|подписчик|просмотр|пользовател|человек|days?|months?|years?|hours?|persons?|units?|pages?|°|градус|л\.|кВт|Вт)", re.I)
NOT = re.compile(rf"(?:№|(?<!\w)(?:N|No\.?|номер\w*|п\.|пункт\w*|ст\.|стать\w+|приложени\w+|артикул|код|арт\.|ГОСТ|ISO|ext\.?|unit|clause|bay)){S}*$", re.I)
LABEL = re.compile(rf"(?:цен[аыуе]|стоимост\w*|сумм[аыуе]|итого|всего|вознаграждени\w*|предоплат\w*|аванс\w*|депозит\w*|задат\w*|залог\w*|остат\w*|оплат\w*|плат[аыуе]|плат[её]ж\w*|комисси\w*|бюджет\w*|оклад\w*|зарплат\w*|долг\w*|штраф\w*|скидк\w*|ндс|курс\w*|price|total|amount|fee|deposit|rent|balance|budget|vat|rate|cost)(?!\w)[^.;\n\d]{{0,30}}(?:\d+(?:[.,]\d+)?{S}?%[^.;\n\d]{{0,12}})?$", re.I)
RATE = re.compile(r"(?:курс\w*|exchange rate)[^.;\n\d]{0,40}$", re.I)
HEAD = re.compile(r"(?<!\w)(?:цен[аы]|расцен|стоимост|сумм|оплат|оплач|плат[её]ж|плат[аы]|итого|всего|долг|аванс|тариф|ндс|выручк|зарплат|оклад|бюджет|приход|расход|остаток|руб|price|amount|total|cost|fee|paid|budget|balance|salary|revenue)|₽|\$|€|(?<!\w)(?:AED|USD|EUR|RUB)(?!\w)", re.I)
TOTAL = re.compile(r"^\W*(?:итого|всего|total|итог)(?!\w)", re.I)
PERCENT = re.compile(rf"({NUM})({S}?\({S}*(?:{WORDS}){S}*\))?{S}?(?:%|процент\w*|per{S}?cent)", re.I)
PAID = r"скину|переве[дл]|отдам|плачу|заплач|верну|при получении|на руки"
SPENT = re.compile(r"(?<!\w)(?:за (?:него|не[её]|них)|плат[иеоа]\w*|заплати\w*|перевед\w+|перев[её]л\w*|скин\w+|остальн\w+|отда\w+|на руки|верн\w+|долж\w+|вн[её]с\w*|получ\w+|стоит|стоил\w*|выш\w+|paid|owes?|pay)(?!\w)[^.;\n\d]{0,14}$|(?<!\w)(?:плитк|товар|работ|доставк|ремонт)\w*\s+за\s+$", re.I)
INSTEAD = re.compile(rf"\d{S}*{CUR}[^.;\n\d]{{0,30}}(?:вместо|против|а не|instead of|down from|up from){S}+$", re.I)   # «108 500 рублей вместо 96 000»
SHORT = re.compile(r"(?<!\w)(?:за|давай(?:те)?|остальн\w+|минимум|максимум|уступ\w+ до|ладно,?|—|–)\s+$", re.I)
MONTH = re.compile(r"\s*(?:янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек|(?:-?го|числ))", re.I)
_num, _words, _whole = re.compile(NUMBER, re.I), re.compile(WORDS, re.I), re.compile(rf"\W{{0,3}}({NUMBER})\W{{0,3}}(?:{CUR})?\W{{0,2}}", re.I)
GROUPED = re.compile(r"\d[ \u00a0\u202f'’.,]\d{3}(?!\d)")


def _digits(s):
    s = re.sub(r"[ \t\u00a0\u202f'’]", "", s)
    seps = re.findall(r"[.,]", s)
    if len(set(seps)) == 2:
        s = s.replace(seps[0], "").replace(seps[-1], ".")
    elif len(seps) > 1:
        s = re.sub(r"[.,]", "", s)
    elif seps and re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", s):
        s = re.sub(r"[.,]", "", s)
    else:
        s = s.replace(",", ".")
    return Decimal(s)


def _said(s):
    total = part = Decimal(0)
    for w in re.findall(r"[^\W\d_]+", s):
        n = next((v for k, v in _ONES if k.fullmatch(w)), None)
        if n is not None:
            part += n
            continue
        n = next((v for k, v in _BIGS if k.fullmatch(w)), None)
        if n is None:
            continue
        if n == 100:
            part = (part or 1) * 100
        else:
            total, part = total + (part or 1) * n, Decimal(0)
    return total + part


def value(s):
    """«1 200 000», «1,2 млн», «двести тысяч», «1 500 рублей 50» -> число. Не разобрали: None."""
    s = s.strip()
    kop = re.fullmatch(rf"({NUM}){S}*{CUR}{S}*(\d\d)", s, re.I)
    if kop:
        return _digits(kop[1]) + Decimal(kop[2]) / 100
    m = re.match(NUM, s)
    if m:
        rest = s[m.end():].strip()
        k = next((v for p, v in _MULT.items() if re.fullmatch(p, rest, re.I)), 1)
        return _digits(m[0]) * k
    return _said(s) if _words.search(s) else None


def key(s):
    v = value(s)
    return None if v is None else f"{v.normalize():f}"


def _heads(segs):
    """Строки, похожие на шапку: без чисел, два названия денежных колонок. Над настоящей шапкой бывает строка с номером счёта."""
    rows = {}
    for k, off, s, _, _, cell in sides.units(segs):
        if cell:
            rows.setdefault(cell[0], {})[cell[1]] = s.strip()
    return {r: c for r, c in rows.items() if sum(bool(HEAD.search(x)) for x in c.values()) > 1 and not any(_num.search(x) for x in c.values())}


def _cells(segs):
    """Ячейки таблиц любого вида: (кусок, начало, текст, шапка, строка, колонка)."""
    heads, real, seen = _heads(segs), {}, None
    for k, off, s, top, _, cell in sides.units(segs):
        if cell and getattr(segs[k][1], "col", None) is None:
            if cell[0] in heads:
                real, seen = heads[cell[0]], k
            elif seen == k and cell[1] in real:
                top = real[cell[1]]
        elif not cell:
            real = {}
        h = segs[k][1]
        col = getattr(h, "col", None)
        if col is not None and h.row is not None:
            yield k, off, s, col.name or str(h), (id(col.table), h.row), (id(col.table), id(col))
        elif cell:
            row, j = cell
            yield k, off, s, top, row, (row[0], j)


def find(segs, known=(), percents=False):
    """-> [(кусок, начало, конец, тип, уверена ли)]. known: уже известные суммы, их повторы прячем и без валюты."""
    out = {}

    def add(k, a, b, t="СУММА", sure=True):
        if not any(k == x[0] and a < x[2] and x[1] < b for x in out):
            out[k, a, b] = (t, sure)

    for k, (s, h) in enumerate(segs):
        if percents:
            for m in PERCENT.finditer(s):
                add(k, *m.span(1), "ПРОЦЕНТ")
                w = _words.search(s, *m.span(2)) if m[2] else None
                if w:
                    add(k, *w.span(), "ПРОЦЕНТ")
        ms = list(_num.finditer(s))
        for j, m in enumerate(ms):
            a, b = m.span()
            left, right = s[max(0, a - 60):a], s[b:b + 150]
            pre = BEFORE.search(left)
            if pre and re.search(r"\d\s*$", left[:pre.start()]):   # «2 000 ₽ 3 дня»: знак относится к числу слева
                pre = None
            post = AFTER.match(right)
            span = ms[j + 1] if j + 1 < len(ms) and re.fullmatch(rf"{S}?[-–—]{S}?", s[b:ms[j + 1].start()]) else None
            if not (pre or post) and span and AFTER.match(s[span.end():span.end() + 150]):   # «1000–1500 руб.»
                post = True
            if pre or post:
                kop = KOP.match(right)
                add(k, a, b + kop.end(1) if kop and kop[1] != "00" else b)
            elif not NOT.search(left) and not UNIT.match(right):
                plain = re.fullmatch(r"\d+", m[0])
                mult = not re.fullmatch(NUM, m[0]) and not re.search(r"[KM]$", m[0])
                if mult:
                    add(k, a, b, sure=bool(LABEL.search(left)))
                elif plain and len(m[0]) > 9:   # номер счёта, а не сумма
                    continue
                elif RATE.search(left) or LABEL.search(left) and value(m[0]) >= 1000 and not (plain and 2015 <= int(m[0]) <= 2035):
                    add(k, a, b)
                elif GROUPED.search(m[0]) and value(m[0]) >= 1000 and (INSTEAD.search(left) or SPENT.search(left) or re.match(rf"{S}*(?:{PAID})", right, re.I)):
                    add(k, a, b, sure=False)
        for m in _words.finditer(s):
            a, b = m.span()
            left, right = s[max(0, a - 60):a], s[b:b + 40]
            pair = re.search(rf"\({S}*(?:(?:UAE|US){S}+)?(?:{CUR}{S}+)?$", left, re.I) and any(k == x and y <= a and a - y < 40 and re.fullmatch(rf"{S}*(?:{CUR})?{S}*\({S}*(?:(?:UAE|US){S}+)?(?:{CUR}{S}+)?", s[y:a], re.I) for x, _, y in out)
            if pair or re.match(rf"{S}*\)?{S}*(?:(?:US|UAE|российских|белорусских){S}+)?{CUR}", right, re.I) or BEFORE.search(left):
                add(k, a, b)
            elif len(m[0].split()) > 1 and re.search(r"(?i)тысяч|миллион|миллиард|thousand|million", m[0]) and not UNIT.match(right):
                add(k, a, b, sure=False)
    for k, off, s, head, *_ in _cells(segs):
        m = _whole.fullmatch(s)
        if m and head and HEAD.search(head) and not re.search(r"%|кол-?во|колич|дата|date|№|номер|qty", head, re.I):
            add(k, off + m.start(1), off + m.end(1))
    if any(re.search(rf"\d{S}?(?:[кk]|тыс\w*\.?)$", segs[k][0][a:b], re.I) for k, a, b in out):   # торг тысячами: «за 62к», потом «за 57»
        for k, (s, _) in enumerate(segs):
            for m in re.finditer(r"(?<![\w.,:/№-])\d{2,3}(?![\w:/%-]|[.,]\d)", s):
                if SHORT.search(s[max(0, m.start() - 40):m.start()]) and not UNIT.match(s[m.end():m.end() + 40]) and not MONTH.match(s[m.end():m.end() + 20]):
                    add(k, *m.span(), sure=False)
    have = set(known) | {key(segs[k][0][a:b]) for (k, a, b), (t, _) in out.items() if t == "СУММА"}
    for k, (s, _) in enumerate(segs):   # та же сумма без валюты в другом месте
        for m in _num.finditer(s):
            if (GROUPED.search(m[0]) or re.search(r"\d{5}", m[0])) and key(m[0]) in have and value(m[0]) >= 1000 and not NOT.search(s[max(0, m.start() - 60):m.start()]) and not UNIT.match(s[m.end():m.end() + 60]):
                add(k, *m.span())
    return [(k, a, b, t, sure) for (k, a, b), (t, sure) in out.items()]


def over(text, spans, segs, bounds, known, percents):
    """Добавить суммы к найденному. Телефон, счёт или дата важнее суммы, слабая догадка строгого режима нет."""
    new = []
    for k, a, b, t, sure in find(segs, known, percents):
        a, b = a + bounds[k][0], b + bounds[k][0]
        hit = [s for s in spans if s.start < b and a < s.stop]
        # имя, фирма или адрес, захватившие число с валютой, уступают ему место; номера и даты нет
        if any(s.prio >= 98 or s.type not in ("СЛОВАРЬ", "РЕГНОМЕР") and not (sure and s.type in ("АДРЕС", "ФИО", "КОМПАНИЯ")) for s in hit):
            continue
        spans = carve(text, spans, a, b)
        new.append(Span(a, b, t, 72, sure))
    return sorted(spans + new, key=lambda s: s.start)


# ---------- связи ----------
PERIOD = [(re.compile(r"(?i)(?:по|еже)квартал|quarterly"), 4), (re.compile(r"(?i)ежемесячн|помесячн|monthly"), 12), (re.compile(r"(?i)полугод|semi-?annual"), 2)]
RATES = (5, 7, 8, 9, 10, 12, 15, 16, 18, 19, 20, 22)   # ставки НДС в России и соседних странах, нынешние и прежние
CENT = Decimal("0.01")
LIMIT = 40


def _eq(a, b):
    """Равны до копейки, а целая сумма ещё и после округления до целого."""
    return a == b or a == b.quantize(CENT, ROUND_HALF_UP) or a == a.to_integral_value() and a >= 1000 and a == b.quantize(Decimal(1), ROUND_HALF_UP)


def links(segs, pieces):
    """-> строки о связях сумм документа. Чисел из сумм в них нет."""
    items, rates = [], OrderedDict()
    order = lambda k: sorted(pieces[k])
    where = {}
    rows = set()
    for k, off, s, _, row, col in _cells(segs):
        where.setdefault(k, []).append((off, off + len(s), row, col))
        if TOTAL.search(s):
            rows.add(row)
    ints, percent = set(), OrderedDict()
    for k, (s, h) in enumerate(segs):
        free, last = "", 0
        for a, b, mark in order(k):
            m = MARK.match(mark)
            t = (m[1] or m[6]).upper()
            free += s[last:a] + " \x00 "
            last = b
            if t not in ("СУММА", "ПРОЦЕНТ"):
                continue
            v, name = value(s[a:b]), f"[{t}_{m[2]}]"
            if v is None:
                continue
            if t == "ПРОЦЕНТ":
                percent.setdefault(v, name + "%")
                continue
            row, col = next(((r, c) for x, y, r, c in where.get(k, ()) if x <= a < y), (None, None))
            word = not re.search(r"\d", s[a:b])
            items.append({"id": name, "v": v, "word": word, "k": k, "a": a, "b": b, "row": row, "col": col})
            if RATE.search(s[max(0, a - 60):a]):
                rates[v] = name
        free += s[last:]
        for m in PERCENT.finditer(free):
            percent.setdefault(value(m[1]), m[1] + "%")
        ints |= {n for rx, n in PERIOD if rx.search(free)}
        ints |= {int(m[0]) for m in re.finditer(r"(?<![\w.,№/-])\d{1,4}(?![\w/-]|[.,]\d|\s?%)", free) if 1 < int(m[0]) <= 1000}
    if not items:
        return []
    out, text = [], "\n".join(s for s, _ in segs)

    good, bad = 0, []
    for x, y in zip(items, items[1:]):
        if x["k"] == y["k"] and not x["word"] and y["word"] and y["a"] - x["b"] < 40 and "(" in segs[x["k"]][0][x["b"]:y["a"]]:
            good, bad = good + (x["v"] == y["v"]), bad + ([(x["id"], y["id"])] if x["v"] != y["v"] else [])
    if good:
        out.append(f"цифры и пропись совпадают, мест: {good}")
    out += [f"ПРОВЕРИТЬ: {a} цифрами и {b} прописью рядом, это разные суммы" for a, b in dict.fromkeys(bad)]

    said, sums = set(), []

    def say(x, line):
        if line not in said:
            said.add(line)
            sums.append(line)

    run = [x for x in items if not x["word"]] or items
    if any(x["word"] for x in items) and len(run) < 3:
        run = items
    columns = {}
    for x in run:
        if x["col"]:
            columns.setdefault(x["col"], []).append(x)
    done = set()
    for col in columns.values():   # итог таблицы: сумма всего, что выше
        start = 0
        for i, x in enumerate(col):
            if x["row"] in rows:
                part = col[start:i]
                if len(part) > 1 and _eq(x["v"], sum(p["v"] for p in part)):
                    say(x, f"{x['id']} = " + " + ".join(p["id"] for p in part) + " (итог колонки сходится)")
                    done.add(x["id"])
                elif len(part) > 1 and x["id"] not in done:
                    say(x, f"ПРОВЕРИТЬ: итог {x['id']} не равен сумме строк над ним: " + " + ".join(p["id"] for p in part))
                start = i + 1
    _totals(segs, run, columns, say, done)
    ids = {}
    for x in run:
        ids.setdefault(x["v"], x["id"])
    for x, y in zip(run, run[1:]):   # «скидка … , к оплате …»: две части стоят рядом, целое где угодно
        if x["v"] and y["v"] and x["v"] + y["v"] in ids and x["row"] == y["row"] is None:
            say(x, f"{ids[x['v'] + y['v']]} = {x['id']} + {y['id']}")
    for seq in [run, *columns.values()]:   # суммы, стоящие подряд
        if len(seq) > 300:
            continue
        for t in {x["id"]: x for x in seq}.values():
            if t["id"] in done:
                continue
            for i in range(len(seq)):
                total, got = Decimal(0), []
                for x in seq[i:i + 40]:
                    if x["id"] == t["id"]:
                        break
                    total += x["v"]
                    got.append(x["id"])
                    if len(got) > 1 and _eq(t["v"], total):
                        say(t, f"{t['id']} = " + " + ".join(got))
                        done.add(t["id"])
                        break
                    if total > t["v"]:
                        break
                if t["id"] in done:
                    break
    uniq = OrderedDict((x["v"], x["id"]) for x in items)
    if len(uniq) <= 14:
        for t in uniq:
            for n in (2, 3):
                hit = next((c for c in combinations([v for v in uniq if v < t and v], n) if _eq(t, sum(c))), None) if uniq[t] not in done else None
                if hit:
                    say(t, f"{uniq[t]} = " + " + ".join(uniq[v] for v in hit))
                    break
    vat = {f"{r}/{100 + r}": Decimal(r) / (100 + r) for r in RATES} if re.search(r"(?i)(?<!\w)(?:ндс|vat)(?!\w)", text) else {}
    less = re.search(r"(?i)скидк|discount", text)
    if vat and len(uniq) <= 14:   # «в нём НДС 48 400», ставка не названа
        for t in uniq:
            for b in uniq:
                r = next((r for r in (22, 20, 16, 12) if t < b and _eq(t, b * vat[f"{r}/{100 + r}"])), None)
                if r and not any(p == r for p in percent):
                    say(t, f"{uniq[t]} = налог {r}% внутри {uniq[b]}")
    for t in list(uniq)[:80]:
        for b in list(uniq)[:80]:
            if t == b or not b:
                continue
            for p, name in percent.items():
                if p and _eq(t, b * p / 100):
                    say(t, f"{uniq[t]} = {name} от {uniq[b]}")
                elif less and p and p < 100 and _eq(t, b * (100 - p) / 100):
                    say(t, f"{uniq[t]} = {uniq[b]} минус {name}")
                elif p == p.to_integral_value() and (r := f"{int(p)}/{int(100 + p)}") in vat and _eq(t, b * vat[r]):
                    say(t, f"{uniq[t]} = налог {name} внутри {uniq[b]}")
            for r, name in rates.items():
                if r not in (t, b) and _eq(t, b * r):
                    say(t, f"{uniq[t]} = {uniq[b]} × курс {name}")
    byrow, lines = {}, {}
    for k, cells in where.items():
        for a, b, r, _ in cells:
            byrow.setdefault(r, []).append((k, a, b))
    for x in items:
        lines.setdefault(x["row"], OrderedDict())[x["v"]] = x["id"]
    for row, vs in list(lines.items())[:500]:   # в таблице множитель берём только из той же строки
        near = ints if row is None else _row_ints(segs, pieces, byrow, row)
        for t in vs:
            for b in vs:
                n = t / b if b else 0
                if n > 1 and n == int(n) and int(n) in near:
                    say(t, f"{vs[t]} = {int(n)} × {vs[b]}")
    if len(sums) > LIMIT:
        sums = [*sums[:LIMIT], f"и ещё связей: {len(sums) - LIMIT}"]
    return out + sorted(sums, key=lambda x: not x.startswith("ПРОВЕРИТЬ"))


ALL = re.compile(r"(?i)^\W*(?:итого|всего|total|общая|общий итог|в сумме)(?!\w)")
ITEM = re.compile(r"\s*(?:\d{1,2}[.)]|[-–—•*])\s")


def _totals(segs, run, columns, say, done):
    """Итог отдельной строкой: под таблицей («Итого: …») и под списком («Общая стоимость …»)."""
    at = {}
    for x in run:
        s = segs[x["k"]][0]
        a, b = s.rfind("\n", 0, x["a"]) + 1, s.find("\n", x["b"])
        at.setdefault((x["k"], a), (s[a:b if b > 0 else len(s)], []))[1].append(x)
    keys = sorted(at)
    for i, p in enumerate(keys):
        line, xs = at[p]
        if xs[0]["row"] is not None or not ALL.search(line) or xs[0]["id"] in done:
            continue
        t, part = xs[0], []
        for q in reversed(keys[:i]):   # пункты списка прямо над итогом, в каждом одна сумма
            if at[q][1][0]["row"] is not None or len(at[q][1]) != 1 or not ITEM.match(at[q][0]):
                break
            part.insert(0, at[q][1][0])
        if len(part) > 1:
            ok = _eq(t["v"], sum(x["v"] for x in part))
        else:
            cols = [c for c in columns.values() if c[-1]["k"] == t["k"] and c[-1]["a"] < t["a"] or c[-1]["k"] < t["k"]] if i and at[keys[i - 1]][1][0]["row"] is not None else []
            part = next((c for c in cols if len(c) > 1 and _eq(t["v"], sum(x["v"] for x in c))), None)
            ok = bool(part)
            if not ok:
                last = max(cols, key=lambda c: c[-1]["a"], default=[])
                if len(last) < 2 or any(x["id"] in done for x in last):
                    continue
                part = last
        names = " + ".join(x["id"] for x in part)
        say(t, f"{t['id']} = {names} (итог сходится)" if ok else f"ПРОВЕРИТЬ: итог {t['id']} не равен сумме строк над ним: {names}")
        done.add(t["id"])


def _row_ints(segs, pieces, byrow, row):
    """Видимые целые числа строки таблицы: количество."""
    out, table = set(), None
    for k, a, b in byrow.get(row, ()):
        if not any(x < b and a < y for x, y, _ in pieces[k]) and re.fullmatch(r"\s*\d{1,4}\s*", segs[k][0][a:b]):
            out.add(int(segs[k][0][a:b]))
        table = table or getattr(getattr(segs[k][1], "col", None), "table", None)
    for c in table or ():   # в Excel число остаётся числом и отдельным куском не приходит
        v = "" if c.hide or row[1] >= len(c.values) or HEAD.search(c.name) else str(c.values[row[1]] or "")
        if re.fullmatch(r"\d{1,4}", v):
            out.add(int(v))
    return out
