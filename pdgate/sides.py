"""Перепутанные стороны: стоит ли метка в новом документе у той же стороны, что в исходном договоре.

Работает только с метками и словами вокруг них, настоящих данных не видит. Два признака:
роль рядом с меткой («счёт Продавца», «именуемый Покупатель», колонка «Арендатор») и та же фраза исходного договора, где стоит другая метка.
Программа не решает, кто прав: расхождение видно человеку жёлтым.
"""
import re
from collections import defaultdict

from .vault import MARK, _type

_RU = {   # основа слова -> сторона; окончание любое
    "Продавец": r"продав(?:ец|ц)", "Поставщик": r"поставщик", "Покупатель": r"покупател", "Заказчик": r"заказчик", "Клиент": r"клиент", "Исполнитель": r"исполнител", "Подрядчик": r"подрядчик",
    "Арендодатель": r"арендодател", "Наймодатель": r"наймодател", "Арендатор": r"арендатор", "Наниматель": r"нанимател", "Агент": r"агент(?!ств|ск)", "Брокер": r"брокер", "Принципал": r"принципал",
    "Займодавец": r"за[йи]модав(?:ец|ц)", "Кредитор": r"кредитор", "Заёмщик": r"за[её]мщик", "Должник": r"должник", "Поручитель": r"поручител", "Работодатель": r"работодател", "Работник": r"работник",
    "Лицензиар": r"лицензиар", "Лицензиат": r"лицензиат", "Доверитель": r"доверител", "Поверенный": r"поверенн", "Застройщик": r"застройщик", "Комитент": r"комитент", "Комиссионер": r"комиссионер",
    "Цедент": r"цедент", "Цессионарий": r"цессионари", "Даритель": r"дарител", "Одаряемый": r"одаряем", "Перевозчик": r"перевозчик", "Экспедитор": r"экспедитор", "Грузополучатель": r"грузополучател", "Грузоотправитель": r"грузоотправител",
    "Правообладатель": r"правообладател", "Пользователь": r"пользовател", "Залогодатель": r"залогодател", "Залогодержатель": r"залогодержател", "Поклажедатель": r"поклажедател", "Хранитель": r"хранител(?!ьн)",
    "Первоначальный кредитор": r"(?:первоначальн|прежн)\w{1,3}\s+кредитор", "Новый кредитор": r"нов\w{1,3}\s+кредитор", "Сторона 1": r"сторон\w{1,2}\s*(?:№\s*)?1", "Сторона 2": r"сторон\w{1,2}\s*(?:№\s*)?2", "Сторона 3": r"сторон\w{1,2}\s*(?:№\s*)?3",
    "Ссудодатель": r"ссудодател", "Ссудополучатель": r"ссудополучател", "Страховщик": r"страховщик", "Страхователь": r"страховател", "Инвестор": r"инвестор", "Лизингодатель": r"лизингодател", "Лизингополучатель": r"лизингополучател",
    "Концедент": r"концедент", "Учредитель": r"учредител", "Рекламодатель": r"рекламодател", "Абонент": r"абонент", "Плательщик ренты": r"плательщик\w{0,2}\s+ренты", "Получатель ренты": r"получател\w{1,2}\s+ренты",
}
_EN = {
    "Продавец": r"sellers?|vendors?", "Поставщик": r"suppliers?", "Покупатель": r"buyers?|purchasers?", "Заказчик": r"customers?", "Клиент": r"clients?", "Исполнитель": r"service providers?|consultants?|providers?",
    "Подрядчик": r"contractors?", "Арендодатель": r"landlords?|lessors?", "Арендатор": r"tenants?|lessees?", "Агент": r"agents?", "Брокер": r"brokers?", "Принципал": r"principals?", "Займодавец": r"lenders?",
    "Заёмщик": r"borrowers?", "Поручитель": r"guarantors?", "Работодатель": r"employers?", "Работник": r"employees?", "Лицензиар": r"licensors?", "Лицензиат": r"licensees?", "Застройщик": r"developers?",
    "Франчайзер": r"franchisors?", "Франчайзи": r"franchisees?", "Комитент": r"consignors?", "Комиссионер": r"consignees?",
    "Правообладатель": r"right\s?holders?", "Залогодатель": r"pledgors?", "Залогодержатель": r"pledgees?", "Хранитель": r"custodians?|bailees?", "Экспедитор": r"freight forwarders?|forwarders?", "Перевозчик": r"carriers?", "Грузоотправитель": r"shippers?",
    "Сторона 1": r"party\s*(?:1|A(?!\w)|one)", "Сторона 2": r"party\s*(?:2|B(?!\w)|two)", "Цедент": r"assignors?", "Цессионарий": r"assignees?", "Инвестор": r"investors?",
}
# разные слова об одной стороне: в новом документе её могли назвать иначе
_SAME = {"Поставщик": "Продавец", "Клиент": "Заказчик", "Подрядчик": "Исполнитель", "Наймодатель": "Арендодатель", "Наниматель": "Арендатор", "Брокер": "Агент", "Кредитор": "Займодавец", "Должник": "Заёмщик", "Пользователь": "Лицензиат", "Правообладатель": "Лицензиар"}
_KEYS = [*_RU, *(k for k in _EN if k not in _RU)]
ROLE = re.compile("|".join(rf"(?P<g{i}>" + "|".join([*([rf"(?<!\w){_RU[k]}[а-яё]{{0,3}}(?!\w)"] if k in _RU else []), *([rf"(?<!\w)(?:{_EN[k]})(?!\w)"] if k in _EN else [])]) + ")" for i, k in enumerate(_KEYS)), re.I)
DEFINE = re.compile(r"(?:именуе\w+|далее|в дальнейшем|hereinafter|referred to as|\(\s*(?:the\s+)?[\"“«'])[^\n\[\].;]{0,45}$", re.I)
FOR = r"\s*(?:,\s*)?(?:за|for|on behalf of|со стороны|от имени|от лица)\s+(?:and on behalf of\s+)?(?:the\s+)?"
GETS = re.compile(r"сво[йеюяи]|получ|прин[ия]|receiv|collect|its own|their own", re.I)
PAYS = re.compile(r"(?<!\w)(?:на|to|into)(?!\w)", re.I)   # «Покупатель платит на счёт …»: счёт не его
SUBJECT = re.compile(r"(?:ец|щик|ик|тор|дор|ель|ент|ер|пал|ый|ий|айзи|[a-z])$", re.I)
OFFICE = re.compile("|".join(rf"(?P<{k}>(?<!\w)(?:{v})(?!\w))" for k, v in {
    "директор": r"(?:ген\w*\.?\s+)?директор[а-я]{0,2}|(?:managing\s+)?director", "управляющий": r"управляющ\w+", "менеджер": r"менеджер\w{0,2}|(?:\w+\s+)?manager", "прораб": r"прораб\w{0,2}|foreman",
    "бухгалтер": r"(?:гл\w*\.?\s+)?бухгалтер\w{0,2}|accountant", "руководитель": r"руководител\w+", "контакт": r"(?:контактн|ответственн)\w+(?:\s+лиц\w+)?|contact(?:\s+person)?|attention|attn",
    "подпись": r"в\s+лице|represented\s+by|signed(?:[^\n\[\]]{0,60}\sby)?|_{4,}"}.items()), re.I)
NEXT = re.compile(r"(?<!\w)(?:а|на|от|to|from|для|и|and|между|between|with|перед|с|со|by|или|or|у|к|кому)(?!\w)|[;.]\s", re.I)   # между метками стоит слово: принадлежность не ясна
FROM = {"СЛОВАРЬ", "ЯЧЕЙКА", "АРАБСКИЙ", "СУММА", "ПРОЦЕНТ"}   # что это такое, программа не знает


def _roles(s):
    return [(m.start(), m.end(), _KEYS[int(m.lastgroup[1:])]) for m in ROLE.finditer(s)]


def units(segs):
    """Строки и ячейки документа: (кусок, начало, текст, шапка колонки, подпись слева, (строка таблицы, колонка) или None)."""
    for k, (s, h) in enumerate(segs):
        top, left = getattr(h, "top", ""), getattr(h, "left", "")
        head, pos = None, 0
        for line in s.split("\n"):
            cells = re.split(r"(?<!\\)\|", line)
            if len(cells) > 2 or len(cells) == 2 and line.strip():
                body = [c.strip() for c in cells]
                at, row = pos, []
                for c in cells:
                    row.append((at, c))
                    at += len(c) + 1
                if head is None or len(head) != len(cells):
                    head = body
                    tops = [""] * len(cells)
                else:
                    tops = head
                for j, (at, c) in enumerate(row):
                    if c.strip() and not re.fullmatch(r"[\s:\-]+", c):
                        yield k, at, c, tops[j], body[j - 1] if j else "", ((k, pos), j)
            else:
                if line.strip():
                    head = None
                    yield k, pos, line, top, left, getattr(h, "cell", None)
            pos += len(line) + 1


def _only_role(s):
    """Строка-заголовок стороны: «Продавец:», «**Покупатель**», «Signed for the Seller»."""
    s = MARK.sub(" [] ", s)
    r = _roles(s)
    if "[]" in s or len({x[2] for x in r}) != 1:
        return None
    rest = re.sub(r"[\W\d_]+", " ", s[:r[0][0]] + " " + s[r[-1][1]:]).split()
    return r[0][2] if len(rest) <= 3 else None


def _office(s, m, t):
    """Кем подписан человек: директор, прораб, контактное лицо, подпись."""
    if t != "ФИО":
        return ""
    near = MARK.sub("[]", s[max(0, m.start() - 60):m.start()])
    near = re.split(r"\[\]|[.;:]\s+(?=[А-ЯA-Z].{12})", near)[-1]
    got = [x.lastgroup for x in OFFICE.finditer(near) if len(re.findall(r"\w+", ROLE.sub("", near[x.end():]))) <= 2]
    if not got:
        after = OFFICE.match(re.sub(r"^\s*,\s*", "", s[m.end():m.end() + 40]))
        got = [after.lastgroup] if after and after.lastgroup != "подпись" else []
    got = [x for x in got if x != "подпись"] or got
    return "подпись" if got and got[-1] == "директор" else got[-1] if got else ""


def _links(segs):
    """Соседние метки без слов вроде «на», «от», «и» между ними: «директор [КОМПАНИЯ] [ФИО]», «счёт [СЧЕТ], получатель [КОМПАНИЯ]»."""
    for k, off, s, *_ in units(segs):
        ms = list(MARK.finditer(s))
        for a, b in zip(ms, ms[1:]):
            gap = s[a.end():b.start()]
            if len(gap) <= 28 and len(re.findall(r"\w+", gap)) <= 2 and not NEXT.search(gap) and not ROLE.search(gap) and not re.search(r"\s{4,}|_{3,}|\n", gap):
                x, y = _id(a), _id(b)
                if {x[0], y[0]} & THINGS or re.search(r"\)\W*\w", gap):
                    continue
                if y[0] in ENTITY and x[0] not in ENTITY and re.search(r"\w", gap) and not HOLDER.search(gap):   # «ИНН …, grants [КОМПАНИЯ]»: уже другое лицо
                    continue
                if x[0] in ENTITY and y[0] in ENTITY and not re.search(r"\w", gap) and re.match(r"\s*,?\s*(?:в\s+лице|represented)", s[b.end():], re.I):   # перечень сторон через запятую
                    continue
                if x[0] != y[0] and {x[0], y[0]} & {"ФИО", "КОМПАНИЯ"}:
                    yield k, off + a.start(), x, off + b.start(), y


def _owners(segs):
    """Чьи это данные: метка документа, телефона, счёта -> человек или фирма перед ней в той же фразе, строке таблицы или карточке."""
    row, mine, cards = None, None, {}
    for k, off, s, _, _, cell in units(segs):
        r, col = cell or (None, 0)
        if r is None or r != row:
            mine = None
        row = r
        ms = list(MARK.finditer(s))
        if not ms:
            if r is None and (len(s) > 60 or not re.search(r":\s*$", s)):
                cards.clear()
            continue
        who, end = None, 0
        for m in ms:
            x = _id(m)
            if x[0] in ENTITY:
                who, end = (x, (k, off + m.start())), m.end()
                continue
            got = None
            if x[0] in THINGS:
                continue
            if who:
                gap = s[end:m.start()]
                words = len(re.findall(r"\w+", MARK.sub("", gap)))
                if words <= 14 and not ROLE.search(gap) and not re.search(r"[;]|\.\s+[А-ЯA-Z][а-яa-z]{3}|(?<!\w)(?:и|and|от|from|to|для|for|между|with)(?!\w)|\w{3,}(?:ет|ит|ют|ят|ает|ys|pays?|will|shall)(?!\w)", MARK.sub("", gap)):
                    got = who
            elif r is not None and mine:
                got = mine
            elif len(s) < 120 and not ROLE.search(s) and len(re.findall(r"[^\W\d_]", MARK.sub("", s))) <= 40 and not re.search(r"(?i)(?<!\w)(?:на|to|into)\s*$", s[:m.start()]):   # строка реквизитов, а не предложение
                got = cards.get(col)
            left = s[max(0, m.start() - 70):m.start()]
            if got and not MY.search(left) and not YOUR.search(left):   # «наш счёт»: хозяина называет само слово, а не строка выше
                yield k, off + m.start(), x, *got
        ents = [(_id(m), (k, off + m.start())) for m in ms if _id(m)[0] in ENTITY]
        if r is not None and len({x for x, _ in ents}) == 1:
            mine = ents[0]
        if len({x for x, _ in ents}) == 1 and len(s) < 120:
            cards[col] = ents[0]
        elif ents or len(s) >= 120:
            cards.pop(col, None)


ENTITY = ("ФИО", "КОМПАНИЯ")
THINGS = {"VIN", "ГОСНОМЕР"}   # вещь бывает в тексте рядом с кем угодно
HOLDER = re.compile(r"(?i)получател|владел|держател|директор|beneficiar|holder|director|name")
ACTS = re.compile(r"(?i)(?<!\w)(?:grants?|gives?|pays?|provides?|sells?|leases?|transfers?|delivers?|shall|will|[а-яё]{3,}(?:ает|яет|ует|ёт|ет|ит|ют|ят|ал|ил|ел))(?!\w)")
MY = re.compile(r"(?i)(?<!\w)(?:мо(?:й|я|[её]|ю|и|ему|ей|их)|наш\w{0,3}|my|our|(?:нам|мне|нас)\s+на)(?!\w)[^\[\].;\n]{0,40}$")
YOUR = re.compile(r"(?i)(?<!\w)(?:ваш\w{0,3}|тво\w{1,3}|your|(?:вам|тебе)\s+на)(?!\w)[^\[\].;\n]{0,40}$")
ME = re.compile(r"(?i)(?:(?<!\w)(?:я|мы|we|I)\s*,?\s*(?:[—–-]\s*)?|(?<!\w)(?:от|от кого|from|отправитель)\s*:\s*)$")
YOU = re.compile(r"(?i)(?:^\s*(?:в|кому|to|получатель)\s*:?\s*|уважаем\w+\s+|dear\s+)$")
VOICE = re.compile(r"(?i)\s*,?\s*(?:действу\w+\s+)?(?:от имени|от лица|по доверенности от|по доверенности|on behalf of|for and on behalf of)\s*")


def _voices(segs):
    """Кто пишет и кому: «Я, [ФИО]», «От: …», «В [КОМПАНИЯ]», подпись в конце. -> (метки, чьи «мой» и «наш»; метки, чьи «ваш»)."""
    me, you, last = [], [], []
    for k, off, s, *_ in units(segs):
        ms = [m for m in MARK.finditer(s) if _id(m)[0] in ENTITY]
        for m in ms:
            left = MARK.sub("[]", s[:m.start()])
            (me if ME.search(left) else you if YOU.search(left) else []).append((_id(m), (k, off + m.start())))
        if ms:
            last = [(_id(m), (k, off + m.start())) for m in ms] if len(ms) < 3 and len(MARK.sub("", s)) < 60 else []
        elif len(s) > 60:
            last = []
    return me or [x for x in last if x[0] not in {y for y, _ in you}], you


def _said(segs):
    """«на наш счёт [СЧЕТ]» -> счёт и тот, кто пишет; «[ФИО] от имени [КОМПАНИЯ]» -> человек и фирма."""
    me, you = _voices(segs)
    for k, off, s, *_ in units(segs):
        ms = list(MARK.finditer(s))
        for m in ms:
            if _id(m)[0] in ENTITY:
                continue
            left = s[max(0, m.start() - 70):m.start()]
            who = me if MY.search(left) else you if YOUR.search(left) else []
            if len({x for x, _ in who}) == 1:
                yield k, off + m.start(), _id(m), *who[0]
        for a, b in zip(ms, ms[1:]):
            if _id(a)[0] == "ФИО" and _id(b)[0] == "КОМПАНИЯ" and VOICE.fullmatch(s[a.end():b.start()]):
                yield k, off + a.start(), _id(a), _id(b), (k, off + b.start())


canon = _type


def t_of(m):
    return _type(m[1] or m[6])


def _id(m):
    return _type(m[1] or m[6]), m[2] or m[7]


def attribute(segs):
    """-> [(кусок, начало метки, тип, номер, сторона или '', слова вокруг)]"""
    out, section, cols = [], None, None
    for k, off, s, top, left, _ in units(segs):
        ms = list(MARK.finditer(s))
        roles = _roles(s)
        alone = _only_role(s)
        table = bool(top or left)
        if not ms:
            if table:
                continue
            two = [r[2] for r in roles]
            if len(set(two)) == 2 and len(two) == 2 and not re.search(r"\w", ROLE.sub("", s)):
                cols, section = two, None   # подписи в две колонки пробелами
            elif alone:
                section, cols = alone, None
            elif re.match(r"\s*(?:#|\*\*|\d+[.)]\s)", s) or len(s) > 60:
                section = cols = None
            continue
        defs = [r for r in roles if DEFINE.search(s[:r[0]])]
        role_at, pays = {}, {}
        # «1) [КОМПАНИЯ] — «Новый кредитор», ИНН …», «[ФИО], паспорт …, — Займодавец»: вся строка об одной стороне
        if not defs and len({r[2] for r in roles}) == 1 and re.match(r"\W*(?:\d+[.)]\s*)?\[\][^.;]*[—–]\s*[«\"“]?$", MARK.sub("[]", s[:roles[0][0]])):
            for m in ms:
                role_at[m.start()] = roles[0][2]
            ms, whole = [], ms
        else:
            whole = ms
        if defs:   # «Иванов, паспорт …, именуемый Продавец»: всё до определения относится к нему
            a = 0
            for r in defs:
                for m in ms:
                    if a <= m.start() < r[0]:
                        role_at[m.start()] = r[2]
                a = r[1]
        rest = [m for m in ms if not defs or m.start() > defs[-1][1]]   # после определений идёт обычный текст: «Счёт Продавца …»
        if rest:
            head = None if defs else next((r for r in roles if not MARK.search(s[:r[0]]) and len(re.findall(r"\w+", s[:r[0]])) <= 4), None)
            label = head and re.match(r"[^\w\[]{0,3}[:—–\-_]|\s*_+|\s*,?\s*(?=\[)", s[head[1]:])
            th = _roles(top)
            col = th[0][2] if len({x[2] for x in th}) == 1 else None
            for j, m in enumerate(rest):
                before = [r for r in roles if r[1] <= m.start() and (not defs or r[0] > defs[-1][0])]
                after = next((r for r in roles if r[0] >= m.end()), None)
                got = None
                if after:   # «Иванов (Продавец)», «Иванов / Продавец»
                    gap = s[m.end():after[0]]
                    nxt = re.match(r"\s*[/)]|\s*(?:$|[,;.])", s[after[1]:])
                    if re.fullmatch(r"\s*/?\s*(?:[(/,—–-]|,\s*за|за|for)\s*(?:the\s+|за\s+)?", gap, re.I) and nxt and (gap.strip()[:1] in "/(" and gap.strip() or not (before and re.fullmatch(r"\W{0,3}\s*", s[before[-1][1]:m.start()]))):
                        got = after[2]
                    elif re.fullmatch(FOR, gap, re.I):
                        got = after[2]
                if not got and before:
                    r = before[-1]
                    gap = s[r[1]:m.start()]
                    if len(MARK.sub("", gap)) <= 70 and not re.search(r"[.;]\s+[А-ЯA-Z]", MARK.sub("", gap)):
                        if ACTS.search(MARK.sub("", gap)) and SUBJECT.search(s[r[0]:r[1]]) and (t_of(m) in (*ENTITY, "АДРЕС") or any(t_of(x) in ENTITY for x in MARK.finditer(gap))):
                            pass   # «Подрядчик выполняет ремонт по адресу …»: адрес не его
                        elif not (PAYS.search(MARK.sub("", gap)) and SUBJECT.search(s[r[0]:r[1]])):
                            got = r[2]
                        elif t_of(m) in ("СЧЕТ", "КАРТА", "EMAIL") and not GETS.search(gap):
                            pays[m.start()] = _SAME.get(r[2], r[2])
                if not got and head and label and len({r[2] for r in roles}) == 1:
                    got = head[2]
                if not got and col:
                    got = col
                if not got and not defs and cols and len(ms) == len(cols):
                    got = cols[j]
                if not got and not defs and section and len(s) < 160:
                    got = section
                if got:
                    role_at[m.start()] = got
            if not table and len(s) > 160:
                section = None
        for m in whole:
            got = role_at.get(m.start(), "")
            left_w = [w.lower() for w in re.findall(r"\w+", MARK.sub(" ▒ ", s[:m.start()]))][-5:]
            right_w = [w.lower() for w in re.findall(r"\w+", MARK.sub(" ▒ ", s[m.end():]))][:4]
            t = _type(m[1] or m[6])
            out.append((k, off + m.start(), t, m[2] or m[7], _SAME.get(got, got), got, _office(s, m, t), pays.get(m.start(), ""), (t, " ".join(left_w), " ".join(right_w))))
    return out


def facts(segs):
    """Всё, что сказано о метках словами вокруг. От самих номеров не зависит."""
    return attribute(segs), list(_links(segs)), [*_owners(segs), *_said(segs)], parties.facts(segs)


class Index:
    """Кто где стоит в исходных договорах."""

    def __init__(self, bases):
        self.have, self.owner, self.office, self.holder, self.phrase = (defaultdict(set) for _ in range(5))
        self.of = defaultdict(set)
        for rows, _, own, _ in bases:
            for _, _, x, who, _ in own:
                self.of[x].add(who)
            for _, _, t, i, r, _, o, _, sig in rows:
                if r:
                    self.have[t, i].add(r)
                    self.owner[t, r].add(i)
                if o:
                    self.office[i].add(o)
                    self.holder[o].add(i)
                if len((sig[1] + " " + sig[2]).split()) >= 4:
                    self.phrase[sig].add(i)
        self.more = parties.Index([b[3] for b in bases], self.have, self.of)


def compare(new, base):
    """Новый документ (facts) против Index. -> {(кусок, место): (вид, где стоит в исходном, где здесь)}."""
    out, rows, links, own, more = {}, *new
    g = lambda d, k: d.get(k, ())
    for k, at, t, i, r, word, o, pay, sig in rows:
        if t in FROM:
            continue
        was, same = g(base.have, (t, i)), g(base.phrase, sig)
        if r and was and r not in was and set(g(base.owner, (t, r))) - {i}:
            out[k, at] = ("сторона", ", ".join(sorted(was)), word)
        elif same and i not in same and (not r or r not in was):
            out[k, at] = ("фраза", "", word)
        elif o and g(base.office, i) and o not in base.office[i] and g(base.holder, o):
            out[k, at] = ("должность", ", ".join(sorted(base.office[i])), o)
        elif pay and set(was) == {pay}:
            out[k, at] = ("плательщик", pay, pay)
    for k, a, x, b, y in links:
        p, q = g(base.have, x), g(base.have, y)
        if len(p) == len(q) == 1 and p != q and x[0] not in FROM and y[0] not in FROM and not ((k, a) in out or (k, b) in out):
            out[k, a] = out[k, b] = ("пара", ", ".join(p), ", ".join(q))
    for k, at, x, who, place in own:
        was = g(base.of, x)
        if (k, at) in out or x[0] in FROM or who in was:
            continue
        # чей это адрес или счёт в договоре: по соседнему имени, а если его там нет, по роли («счёт Кредитора»)
        p, q = set(g(base.have, who)), set(g(base.have, x)).union(*(g(base.have, w) for w in was))
        if not was and (len(p) != 1 or len(q) != 1 or x[0] == "АДРЕС" and k == place[0] and at < place[1]):
            continue   # роль без имени рядом слабее: берём, только когда она одна и у адреса, и у стороны
        if any(w[0] == who[0] for w in was) or p and q and not p & q:
            out[k, at] = ("владелец", "", "")
            out.setdefault(place, ("владелец", "", ""))   # ошибка может быть и в самом имени
    sure = {(k, at) for k, at, t, i, r, *_ in rows if r and r in g(base.have, (t, i))}   # сторона названа и верна: знакомые слова уже не довод
    for at, why in parties.compare(more, base.more).items():
        if why[0] != "слова" or at not in sure:
            out.setdefault(at, why)
    return out


from . import parties  # noqa: E402  (модули зовут друг друга)
