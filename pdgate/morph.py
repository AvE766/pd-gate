"""Склонение и разбор ФИО: pymorphy3 для имён и отчеств, свои правила для фамилий."""
import re
from functools import lru_cache

import pymorphy3

from . import nick

M = pymorphy3.MorphAnalyzer()
CASES = ("им", "род", "дат", "вин", "тв", "пр")
TAG = dict(zip(CASES, ("nomn", "gent", "datv", "accs", "ablt", "loct")))
BACK = {v: k for k, v in TAG.items()} | {"gen2": "род", "loc2": "пр"}
SURN_END = re.compile(
    r"(?:[оеё]в|[иы]н|ск(?:ий|ой)|цк(?:ий|ой)|[оеё]в(?:а|у|ым|е|ой)|[иы]н(?:а|у|ым|е|ой)|[сц]к(?:ая|ую|ого|ому|им|ом)|"
    r"енко|юк|ук|чук|як|ян|дзе|швили|[иы]х|ич|ко|уллин|оглы)$")
PATR_END = re.compile(r"(?:[оеё]вич|ич|[оеё]вн|ичн|инични)(?:а|у|ем|е|ы|ой|ою)?$")


# Глория, Ритуля, Мишаня, Танюша: сами по себе именительный падеж
DIM_END = re.compile(r"(?:ия|[уюа][лшснч]+[яа]|[еёо][нчк]+ка)$")


def yo(s):
    return s.lower().replace("ё", "е")


@lru_cache(None)
def parses(w):
    return M.parse(w.lower())


def _dimin():
    a = ("саш паш маш даш наташ алёш лёш миш гош тош ксюш катюш андрюш илюш ванюш танюш настюш гриш тимош кирюш любаш "
         "вань тань кать мить петь кость коль оль юль надь люд лид лен ален алён вик ник влад дим тём рит лар жень вов "
         "жор гал зин нин ин ир кир паш вит сен ген лизк антош стас").split()
    out = set()
    for x in a:
        soft = x.endswith("ь")
        b = x[:-1] if soft else x
        out |= {b + e for e in (("я", "и", "е", "ю", "ей") if soft else ("а", "и", "ы", "е", "у", "ой", "ей"))}
    out |= {b + e for b in ("серёж", "сереж", "серёг", "серег", "лёх", "лех", "ол", "вас", "фед", "сон", "ас", "ан", "настен", "аленк", "юр", "бор", "ром", "сим", "том")
            for e in ("ка", "ке", "ку", "ки")} | {b + e for b in ("серёж", "сереж", "серёг", "серег", "лёх", "лех") for e in "аиеу"}
    # формы, которые чаще обычные слова
    return out - set("лене лену лену ины ире вите вику нике кире лиде тома том кате аску анке сонку сонка сонке сонки борка борке боку ромка олке ники сене сены гене гены генами ине ину ини "
                     "жене жени сережки серёжки сережек сережку серёжку дима диме людей люди людям люде гали гале галку галка лары ларе ларей нины паши маши сушка пети коли коле колю оле вани тани васке каши никой никей геной".split())


DIMIN = _dimin()


@lru_cache(None)
def info(w):
    """Признаки слова: имя / отчество / фамилия / обычное слово."""
    lw = w.lower()
    ps, share = parses(lw), 0.0
    known = M.word_is_known(lw)
    k = {"name": False, "patr": False, "surn": False, "common": False, "known": known, "geo": False, "fam": False, "listed": False}
    for p in ps:
        t = p.tag
        if "Name" in t and known:
            if t.number != "plur":
                k["name"] = True
        elif "Patr" in t and (known or PATR_END.search(lw)):
            k["patr"] = True
        elif "Surn" in t and known:
            k["surn"] = True
        elif known and not ({"Name", "Patr", "Surn", "Abbr", "Init"} & set(t.grammemes)):
            if "Geox" in t:
                k["geo"] = True
            else:
                share += p.score
    if lw in DIMIN:
        k["name"], share = True, 0.0
    elif nick.is_nick(lw) or nick.vocative(lw):   # Ритуля, Жанкина, «Марин!»
        k["name"] = True
    elif not known and len(lw) > 3 and nick.first_name(lw) >= 10:   # Зарина, Фирдавс: словарь не знает, список имён знает
        k["name"] = k["listed"] = True
    k["common"] = share > 0.12   # «маша» как «маш» не в счёт, «роза» и «вера» в счёт
    if len(lw) > 6 and re.search(r"(?:[оеё]вич|[оеё]вн|ичн)(?:а|у|ем|е|ы|ой)?$", lw) and not k["common"]:
        k["patr"] = True
    if not known and re.search(r"(?:[а-я]{3}(?:ыч|лич|вич)|[а-я]{2}(?:альна|авна|ивна|ална|санна|андревна))(?:а|у|ем|е|ы|ой)?$", lw):   # Саныч, Витальна, Николавна
        k["patr"], k["common"] = True, False
    if "-" in lw:
        parts = [info(x) for x in lw.split("-") if x]
        if any(x["surn"] or x["name"] for x in parts) and not k["common"]:
            k["surn"] = True
    # Зайцев, Волков, Орлова: форма слова «заяц», но с большой буквы почти всегда фамилия
    k["fam"] = k["surn"] and not k["geo"] and len(lw) > 4 and bool(re.search(r"(?:[оеё]в|[иы]н)(?:а|у|ым|е|ой)?$", lw))
    k["sure"] = not k["common"] and len(lw) > 5 and bool(re.search(r"(?:енко|швили|дзе)$", lw))   # бывают только фамилиями
    k["fam"] = k["fam"] or k["sure"]
    k["surnlike"] = k["surn"] or (len(lw) > 4 and bool(SURN_END.search(lw)) and not k["common"])
    return k


def _om(n):
    """Кузнецом, но Шульцем: ударение берём у обычного слова."""
    return M.word_is_known(n) and any((q := p.inflect({"sing", "ablt"})) and q.word.endswith("ом") for p in parses(n) if p.tag.POS == "NOUN" and "Surn" not in p.tag)


def surn_forms(n, g):
    """Формы фамилии по именительному падежу (нижний регистр)."""
    if not n:   # «-то»: пустая часть слова с дефисом
        return dict.fromkeys(CASES, n)
    if "-" in n:
        a = [surn_forms(x, g) for x in n.split("-")]
        return {c: "-".join(x[c] for x in a) for c in CASES}
    f = lambda *x: dict(zip(CASES, x))
    if g == "f":
        if re.search(r"(?:[оеё]в|[иы]н)а$", n):
            b = n[:-1]
            return f(n, b + "ой", b + "ой", b + "у", b + "ой", b + "ой")
        if n.endswith("ая"):
            b = n[:-2]
            return f(n, b + "ой", b + "ой", b + "ую", b + "ой", b + "ой")
        if n.endswith("яя"):
            b = n[:-2]
            return f(n, b + "ей", b + "ей", b + "юю", b + "ей", b + "ей")
    else:
        if re.search(r"(?:[оеё]в|[иы]н)$", n) and len(n) > 3:
            return f(n, n + "а", n + "у", n + "а", n + "ым", n + "е")
        if re.search(r"(?:[сц]к|н|т|в|р|л|д|б)(?:ий|ый|ой)$", n) and not re.search(r"(?:[оеё]в|[иы]н)ой$", n) and len(n) > 4:
            b = n[:-2]
            i = "им" if b[-1] in "кгх" or n.endswith("ний") else "ым"
            o = ("его", "ему", "ем") if n.endswith("ний") else ("ого", "ому", "ом")
            return f(n, b + o[0], b + o[1], b + o[0], b + i, b + o[2])
    if re.search(r"(?:[оуыиэюе]|[иы]х)$", n):
        return f(*[n] * 6)
    if n.endswith("а") and n[-2:-1] not in "оуыиэюе":
        b, s = n[:-1], n[-2:-1] in "гкхжчшщ"
        o = "ей" if n[-2:-1] in "жчшщц" else "ой"
        return f(n, b + ("и" if s else "ы"), b + "е", b + "у", b + o, b + "е")
    if n.endswith("я"):
        b = n[:-1]
        e = "и" if b.endswith("и") else "е"
        return f(n, b + "и", b + e, b + "ю", b + "ей", b + e)
    if g == "f" or n.endswith("а"):
        return f(*[n] * 6)
    if n[-1] in "йь":
        b = n[:-1]
        return f(n, b + "я", b + "ю", b + "я", b + "ем", b + "е")
    return f(n, n + "а", n + "у", n + "а", n + ("ем" if n[-1] in "жчшщц" and not _om(n) else "ом"), n + "е")


@lru_cache(None)
def word_forms(n, g, kind):
    """kind: Ф | И | О. Возвращает {падеж: форма}."""
    n = n.lower()
    if kind != "Ф":
        want = "Name" if kind == "И" else "Patr"
        gg = "masc" if g == "m" else "femn"
        for p in parses(n):
            if want in p.tag and gg in p.tag and "nomn" in p.tag and "sing" in p.tag:
                r = {}
                for c in CASES:
                    q = p.inflect({TAG[c], "sing"})
                    r[c] = q.word if q else n
                r["им"] = n
                return r
        if kind == "О" and g == "f" and n.endswith("на"):
            b = n[:-1]
            return dict(zip(CASES, (n, b + "ы", b + "е", b + "у", b + "ой", b + "е")))
        if g == "f" and n[-1] not in "аяь":
            return dict.fromkeys(CASES, n)
        if g == "f" and n[-1] == "ь":
            b = n[:-1]
            return dict(zip(CASES, (n, b + "и", b + "и", n, n + "ю", b + "и")))
    return surn_forms(n, g)


@lru_cache(None)
def _noun(c):
    """«Волк», «Рыбак»: фамилия совпадает с существительным."""
    return M.word_is_known(c) and any(p.tag.POS == "NOUN" and p.tag.case == "nomn" and "anim" in p.tag for p in parses(c))


@lru_cache(None)
def readings(w, g, kind):
    """Возможные (именительный, падеж) для словоформы, лучшие первыми."""
    lw = w.lower()
    out = []
    if kind in "ИО":
        want = "Name" if kind == "И" else "Patr"
        gg = "masc" if g == "m" else "femn"
        ps = [p for p in parses(lw) if want in p.tag]
        ps = [p for p in ps if "Fixd" not in p.tag] or ps   # «Анне» — это Анна, а не несклоняемое имя
        for p in ps:
            if "sing" in p.tag and (gg in p.tag or "ms-f" in p.tag) and p.tag.case in BACK:
                q = p.inflect({"nomn", "sing"})
                if q:
                    out.append((q.word, BACK[p.tag.case]))
        if not out and any(want in p.tag and "sing" in p.tag for p in parses(lw)) and M.word_is_known(lw):
            if g == "f" and kind == "И" and lw.endswith("ия"):
                return ((lw, "им"),)   # Глория: словарь знает только мужского «Глория»
            return ()   # словарь знает имя, но другого рода
    if kind == "Ф" or not out:
        cands = {}
        for cut in range(0, 4):
            stem = lw[:len(lw) - cut] if cut else lw
            if len(stem) < 2:
                break
            for add in ("", "а", "я", "й", "ь", "ий", "ой", "ый", "ая"):
                cand = stem + add
                if cand in cands or (add == "й" and stem[-1] not in "аоуеия") or abs(len(cand) - len(lw)) > 3:
                    continue
                fs = word_forms(cand, g, kind)
                hit = [c for c in CASES if fs[c] == lw]
                if hit:
                    cands[cand] = hit
        # «Мельнику» как несклоняемая фамилия — только если других объяснений нет
        odd = {c for c in cands if len(set(word_forms(c, g, kind).values())) == 1
               and re.search(r"(?:[уюеыая]|[оеи]м|[оеё]й|ым)$", c) and not re.search(r"дзе$|(?<![аеиоуыюя])[её]?[ки]им$", c) and c not in ("ким",)}
        odd |= {c for c in cands if g == "m" and re.search(r"(?:[оеё]в|[иы]н)(?:ой|а)$|[цс]кая$", c)}
        if g == "m" and cands and all(re.search(r"(?:[оеё]в|[иы]н)(?:ой|а)$", c) for c in cands):
            return ()
        odd -= {c for c in cands if len(c) <= 4 and c.endswith("й")}
        if set(cands) - odd:
            cands = {c: v for c, v in cands.items() if c not in odd}
        dic = set()
        if M.word_is_known(lw):
            gg = "masc" if g == "m" else "femn"
            sp = [p for p in parses(lw) if "Surn" in p.tag and "sing" in p.tag]
            for p in sp:
                q = p.inflect({"nomn", "sing"}) if (gg in p.tag or "ms-f" in p.tag) else None
                if q:
                    dic.add(q.word)
            if dic & set(cands):
                cands = {c: v for c, v in cands.items() if c in dic}
            elif g == "f" and any(p.normal_form == lw for p in sp) and not re.search(r"(?:[оеё]в|[иы]н|[цс]кий|[цс]кой|[аяоиеуы])$", lw):
                cands = {lw: list(CASES)}   # женские Цой, Гайдай, Коваль не склоняются
            elif sp and any("ms-f" not in p.tag for p in sp):
                return ()

        if DIM_END.search(lw) and lw in cands and not dic and not any(_noun(c) for c in cands):
            cands = {lw: cands[lw]}

        def rank(c):
            fem_ok = g == "f" and re.search(r"(?:[оеё]ва|[иы]на|[цс]кая)$", c)
            typ = fem_ok or (g == "m" and re.search(r"(?:[оеё]в|[иы]н|[цс]кий|[цс]кой|ук|юк|як|ик|ич|ян|ко|[иы]х|берг|ман|ец|[дт]зе)$", c))
            typ = typ or (g == "m" and re.search(r"(?:[аеоу]ль|[аеио]рь|[аоуе]й)$", c))
            return (c not in dic, not _noun(c), not typ, c != lw, len(c))
        for c in sorted(cands, key=rank)[:5]:
            out += [(c, x) for x in cands[c]]
    return tuple(dict.fromkeys(out))


PREP = {
    "к": ("дат",), "ко": ("дат",), "по": ("дат",), "благодаря": ("дат",), "согласно": ("дат",),
    "от": ("род",), "у": ("род",), "для": ("род",), "без": ("род",), "до": ("род",), "из": ("род",),
    "около": ("род",), "против": ("род",), "вместо": ("род",), "после": ("род",), "кроме": ("род",),
    "с": ("тв", "род"), "со": ("тв", "род"), "над": ("тв",), "перед": ("тв",), "между": ("тв",),
    "о": ("пр",), "об": ("пр",), "обо": ("пр",), "при": ("пр",), "про": ("вин",), "через": ("вин",),
    "на": ("вин", "пр"), "за": ("тв", "вин"), "в": ("пр", "вин"),
}


def prep_before(text, i):
    m = re.search(r"([А-Яа-яЁё]+)[ \t\u00a0]+$", text[max(0, i - 14):i])
    return PREP.get(m[1].lower()) if m else None


def recase(word, like):
    if like.isupper() and len(like) > 1:
        return word.upper()
    if like[:1].isupper():
        return "-".join(x[:1].upper() + x[1:] for x in word.split("-"))
    return word


def _solid(c, g):
    """Похоже ли восстановленное начало на настоящую фамилию этого рода."""
    if g == "f":
        return _noun(c) or bool(DIM_END.search(c)) or bool(re.search(r"(?:[оеё]ва|[иы]на|[цс]кая|[бвгджзйклмнпрстфхцчшщьоиеэ]|[иы]х)$", c))
    return _noun(c) or bool(DIM_END.search(c)) or not re.search(r"(?:[оеё]ва|[иы]на|[цс]кая|[уюы]|[оеё]вой|[иы]ной)$", c)


def _kinds(tokens):
    """Ф, И, О или * (инициал) для каждого слова."""
    ks = [info(t) for t in tokens]
    out = ["*" if len(t) <= 1 else "" for t in tokens]
    p = next((i for i, k in enumerate(ks) if k["patr"] and not out[i] and not (k["name"] and len(tokens) < 2)), None)
    if p is not None:
        out[p] = "О"
    names = [i for i, k in enumerate(ks) if k["name"] and not out[i]]
    if "*" in out:
        names = [] if len(tokens) - out.count("*") == 1 else names
    if p is not None and p - 1 >= 0 and not out[p - 1] and (p - 1 in names or not names):
        names = [p - 1]
    elif len(names) > 1:   # «Ким Наталья»: имя то, которое не бывает фамилией
        names = [i for i in names if not ks[i]["surn"]] or names
    if names:
        out[names[0]] = "И"
    return [x or "Ф" for x in out]


def analyze(tokens, preps=None):
    """Список слов ФИО -> (род, падеж, [(вид, именительный)])."""
    kinds = _kinds(tokens)
    best = None
    sex = {nick.gender(t) for t, k in zip(tokens, kinds) if k == "И"} - {None}
    for gi, g in enumerate("mf"):
        rs = []
        for t, k in zip(tokens, kinds):
            rs.append(() if k == "*" else readings(t, g, k))
        real = [r for r in rs if r]
        miss = sum(1 for r, k in zip(rs, kinds) if k != "*" and not r)
        for ci, c in enumerate(CASES):
            n = sum(any(x[1] == c for x in r) for r in real)
            pref = (-1 if c == "пр" else 0) if not preps else (len(preps) - preps.index(c) if c in preps else -1)
            # типичная женская фамилия в им. падеже важнее мужской в род.
            fem = any(k == "Ф" and re.search(r"(?:[оеё]ва|[иы]на|[сц]кая)$", t.lower()) for t, k in zip(tokens, kinds))
            top = sum(1 for r in real if r[0][1] == c)
            # лучший кандидат в именительный падеж важнее: «Мельника» от «Мельник»
            rank = -sum(1 for r in real if any(x[1] == c for x in r) and not any(x[1] == c and x[0] == r[0][0] for x in r))
            good = sum(1 for r, k in zip(rs, kinds) if k == "Ф" and r and _solid(r[0][0], g))
            score = (not sex or g in sex, n - miss, good, rank, pref, (g == "f") if fem and c == "им" else 0, top, -ci, -gi)
            if best is None or score > best[0]:
                best = (score, g, c, rs)
    _, g, c, rs = best
    parts = []
    for t, k, r in zip(tokens, kinds, rs):
        nom = next((x[0] for x in r if x[1] == c), r[0][0] if r else t.lower())
        parts.append((k, t if k == "*" else recase(nom, t)))
    return g, c, parts


def render(parts, seps, g, case):
    out = ""
    for i, (k, nom) in enumerate(parts):
        w = nom if k == "*" else recase(word_forms(nom.lower(), g, k)[case], nom)
        out += w + (seps[i] if i < len(seps) else "")
    return out
