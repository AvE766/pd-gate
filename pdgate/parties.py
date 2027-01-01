"""Чья это метка по устройству нового документа: блок отправителя, «на наш счёт», одно лицо с двух сторон, знакомые слова вокруг.

Дополняет sides.py, работает с теми же метками, настоящих данных не видит. Всё, что здесь найдено, человек видит жёлтым.
"""
import re
from collections import Counter, defaultdict

from . import sides
from .vault import MARK

WHO = sides.ENTITY
OWN = ("ИНН", "ОГРН", "ПАСПОРТ", "СНИЛС", "СЧЕТ", "КАРТА", "ДАТА_РОЖД")   # у двух разных лиц такие данные совпасть не могут
PLACE = ("СЧЕТ", "КАРТА", "EMAIL", "АДРЕС", "ТЕЛЕФОН")
FROM = re.compile(r"(?i)^\W*(?:от(?: кого)?|from|отправитель|sender)\s*:")
TO = re.compile(r"(?i)^\W*(?:(?:кому|to|адресат|получатель письма)\s*:|в(?:о)?\s+\[|уважаем\w+\s|dear\s|(?:генеральн\w+\s+)?(?:директору|руководителю|предпринимателю)\s|индивидуальному предпринимателю\s)")
LABEL = re.compile(r"(?i)^\W*[a-zа-яё][\w .-]{0,40}[:—–]\s*[_\s]*(?=\[|$)")
HELLO = re.compile(r"(?i)^\W*(?:уважаем|dear|(?:добр\w+|здравствуйте|привет|hello)\W[^.]{0,15}\[\]|\[\]\s*(?:!|,\s*(?:добр|здравств|привет|hello|good)))")
# слова реквизитов: строка из них и меток остаётся реквизитами, сколько бы их ни было
FORM = re.compile(r"(?i)(?<!\w)(?:адрес\w*|регистрац\w+|юридическ\w+|почтов\w+|паспорт\w*|инн|кпп|огрн\w*|снилс|р/с|сч[её]т\w*|расч[её]тн\w+|карт\w+|тел\w*|моб\w*|почта|e-?mail|ип|индивидуальн\w+|предпринимател\w+|генеральн\w+|коммерческ\w+|директор\w*|руководител\w+|по доверенности|от|в лице|действующ\w+|address|tax|id|reg(?:istration)?|no|number|account|passport|phone|director|attn|represented|by)(?!\w)")
I_AM = re.compile(r"(?i)^\W*(?:я|мы|we|i)\s*[,—–-]?\s*\[")
ASK = re.compile(r"(?i)(?<!\w)(?:прош[уе]\w*|просим|жд[уё]\w*|ожида\w+|верните|перечислите|переведите|пришлите|направ\w+те|оплатите|please|kindly)(?!\w)")
ME = re.compile(r"(?i)(?<!\w)(?:мо(?:й|я|[её]|ю|и|ему|ей|их)|наш\w{0,3}|нам|мне|my|our|us|me)(?!\w)")
YOU = re.compile(r"(?i)(?<!\w)(?:ваш\w{0,3}|вам|тво\w{1,3}|тебе|your|you)(?!\w)")
COMMON = {"адрес", "счету", "расче", "почту", "телеф", "карту", "улица", "номер", "догов", "сторо", "рубле", "дней", "течен", "accou", "addre", "email", "agree", "напра", "перечи", "состав", "лице", "дирек", "дейст", "основ", "подпи", "докум", "сумма", "договор"[:5], "месту"}


def _stems(s):
    s = sides.ROLE.sub(" ", MARK.sub(" ", s))
    return {w[:5] for w in re.findall(r"[a-zа-я]{4,}", s.lower().replace("ё", "е"))} - COMMON


def _around(s, ms, j):
    """Слова рядом с меткой: слева до предыдущей метки или конца фразы, справа совсем немного."""
    a = ms[j - 1].end() if j else 0
    left = re.split(r"[.;]\s", s[a:ms[j].start()])[-1]
    b = ms[j + 1].start() if j + 1 < len(ms) else len(s)
    right = re.split(r"[.;,]\s", s[ms[j].end():b])[0]
    return _stems(left) | _stems(" ".join(right.split()[:5]))


def facts(segs):
    """-> [(кусок, место, метка, слова вокруг)], блоки одной стороны, повторы, разные имена у автора письма."""
    words, other, twice = [], [], []
    blocks, cur, side, last_line = [], None, "", None
    for k, off, s, top, left, cell in sides.units(segs):
        ms = list(MARK.finditer(s))
        ids = [(sides._id(m), (k, off + m.start())) for m in ms]
        for j, (x, at) in enumerate(ids):
            words.append((*at, x, _around(s, ms, j)))
        bare = MARK.sub("[]", s)
        # одно и то же лицо или счёт дважды в одной фразе: «[ФИО_1] передаёт, а [ФИО_1] принимает»
        start = 0
        for part in re.split(r"(?<=[.;!?])\s+(?=[А-ЯA-Z\d\[])", s):
            n = Counter(x for x, (_, at) in ids if start <= at - off < start + len(part))
            twice += [(x, at) for x, at in ids if n[x] > 1 and x[0] in WHO + PLACE + OWN and start <= at[1] - off < start + len(part)]
            start += len(part) + 1
        if cell or top or left:
            cur = last_line = None
            continue
        if not ms:
            cur = None if s.strip() else cur
            last_line = None
            continue
        text = len(re.sub(r"[\W_]+", "", MARK.sub("", s)))
        form = len(re.sub(r"[\W\d_]+", "", LABEL.sub("", FORM.sub("", TO.sub("[", MARK.sub("[", s))))))
        # «Сдал: [ФИО_1]», следующей строкой «Принял: [ФИО_1]»
        if last_line and text <= 40 and len(ids) == len(last_line[1]) == 1 and ids[0][0] == last_line[1][0][0] and ids[0][0][0] in WHO and re.sub(r"\W", "", bare) != re.sub(r"\W", "", last_line[0]):
            twice += [ids[0], last_line[1][0]]
        last_line = (bare, ids) if text <= 40 else None
        kinds = Counter(x[0] for x, _ in ids)
        who = "я" if FROM.search(s) or I_AM.search(s) else "вы" if TO.search(s) or HELLO.search(bare) else ""
        if I_AM.search(s) or HELLO.search(bare):
            first = next((i for i in ids if i[0][0] in WHO), None)
            if first:
                blocks.append(("я" if I_AM.search(s) else "вы", [first]))
            cur = None
            continue
        if form > 18 or max(kinds.values()) > 1 or len({r[2] for r in sides._roles(s)}) > 1:
            cur = None
            continue
        have = {x[0] for x, _ in cur[1]} if cur else set()
        if not cur or who and who != cur[0] or not who and LABEL.search(s) and not FORM.match(re.sub(r"^\W+", "", s)) or have & set(kinds):
            cur = (who, [])
            blocks.append(cur)
        cur[1].extend(ids)
    voice = {"я": [], "вы": []}
    for who, xs in blocks:
        if who:
            voice[who] += xs
    signed = next((b for b in blocks[::-1] if not b[0] and any(x[0] in WHO for x, _ in b[1])), None)
    if signed and voice["я"]:   # «Я, [ФИО_1] …», а внизу подпись «[ФИО_2]»
        for t in WHO:
            top, low = ([i for i in xs if i[0][0] == t] for xs in (voice["я"], signed[1]))
            if len({x for x, _ in top}) == len({x for x, _ in low}) == 1 and top[0][0] != low[0][0] and low[0][1] > top[0][1]:
                other += [top[0], low[0]]
    elif signed and voice["вы"]:   # письмо: внизу подпись отправителя
        voice["я"] = signed[1]
        blocks = [b for b in blocks if b is not signed]
    groups = [xs for who, xs in blocks if not who and len(xs) > 1] + [xs for xs in voice.values() if xs]
    for k, off, s, *_ in sides.units(segs):   # «перечислите на [СЧЕТ]», «вернёт вам на [СЧЕТ]»
        ms = list(MARK.finditer(s))
        for m in ms:
            if sides._id(m)[0] not in ("СЧЕТ", "КАРТА", "EMAIL"):
                continue
            left = re.split(r"[.;:]\s", s[:m.start()])[-1]
            left = MARK.sub(" ", left)[-110:]
            hits = [(h.start(), w) for w, rx in (("я", ME), ("вы", YOU), ("я", ASK)) for h in rx.finditer(left)]
            who = max(hits)[1] if hits else ""
            if who and voice[who]:
                groups.append([*voice[who], (sides._id(m), (k, off + m.start()))])
    both = {x for x, _ in voice["я"] if x[0] in WHO} & {x for x, _ in voice["вы"]}
    twice += [(x, at) for xs in voice.values() for x, at in xs if x in both]
    return words, groups, twice, other


class Index:
    def __init__(self, bases, have, of):
        """bases: facts исходных договоров; have: роли меток, of: чьи это данные (из sides.Index)."""
        self.words, self.kinds, self.twice = defaultdict(set), defaultdict(set), set()
        for words, _, twice, _ in bases:
            for *_, x, w in words:
                self.words[x] |= w
                self.kinds[x[0]].add(x)
            self.twice |= {x for x, _ in twice}
        self.party = {}
        for x in self.words:
            roles = set(have.get(x, ()))
            for who in of.get(x, ()):
                roles |= set(have.get(who, ()))
            self.party[x] = next(iter(roles)) if len(roles) == 1 else None


def compare(new, base):
    """-> {(кусок, место): (вид, было, стало)}"""
    out, (words, groups, twice, other) = {}, new
    for x, at in other:
        if x in base.words:
            out[at] = ("подписант", "", "")
    for x, at in twice:
        if x in base.words and x not in base.twice and len(base.kinds[x[0]]) > 1:
            out[at] = ("повтор", "", "")
    for xs in groups:   # в одном блоке стороны разные
        who = {base.party.get(x) for x, _ in xs if x[0] in WHO} - {None}   # судим по людям и фирмам блока
        for x, at in xs:
            p = base.party.get(x)
            if p and who and (len(who) > 1 if x[0] in WHO else p not in who):
                out.setdefault(at, ("блок", p, ""))
            elif not p and x in base.words and len(who) == 1 and x[0] in PLACE + OWN and any(base.party.get(y) in who for y in base.kinds[x[0]] - {x}):
                out.setdefault(at, ("блок", "", ""))   # у этой стороны в договоре свой адрес, а здесь стоит ничей
    for k, at, x, w in words:   # слова вокруг знакомы, но в договоре они стоят у другой метки
        rest = base.kinds[x[0]] - {x} if x in base.words else ()
        if not rest or (k, at) in out:
            continue
        mine = w & base.words[x]
        best = max((len(w & base.words[y] - set().union(*(base.words[z] for z in base.kinds[x[0]] if z != y))) for y in rest), default=0)
        if not mine and best >= (1 if x[0] in PLACE else 2):
            out[k, at] = ("слова", "", "")
    return out
