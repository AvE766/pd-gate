"""Файл-ключ: «метка -> значение». Это персональные данные: хранить отдельно, в ИИ не давать."""
import json
import os
import re
from datetime import date
from pathlib import Path

from . import nick
from .morph import analyze, prep_before, readings, recase, render, yo
from .names import lat_base, lat_kind, split_tokens, translit
from .rules import digits, words_to_digits

TYPES = ("ФИО", "ТЕЛЕФОН", "EMAIL", "АДРЕС", "ПАСПОРТ", "ИНН", "СНИЛС", "ОГРН", "КАРТА", "СЧЕТ", "ПОЛИС", "ГОСНОМЕР",
         "VIN", "ДАТА_РОЖД", "АККАУНТ", "КОМПАНИЯ", "РЕГНОМЕР", "АРАБСКИЙ", "СЛОВАРЬ", "ЯЧЕЙКА", "СУММА", "ПРОЦЕНТ")
ALT = "|".join(sorted(TYPES, key=len, reverse=True))
CASE_WORDS = {"им": "им", "именительный": "им", "род": "род", "родительный": "род", "дат": "дат", "дательный": "дат",
              "вин": "вин", "винительный": "вин", "тв": "тв", "твор": "тв", "творительный": "тв",
              "пр": "пр", "предл": "пр", "предложный": "пр"}
CW = "|".join(sorted(CASE_WORDS, key=len, reverse=True))
TYPE_RX = ALT.replace("_", r"\\?[_ ]")
# терпимо к тому, как модель портит метки: регистр, пробелы, экранирование, потерянные скобки
MARK = re.compile(
    rf"\\?\[[ ]?({TYPE_RX})[ ]?\\?[_ -][ ]?(\d+)(?:[-–](\d+))?(?:[ ]?[.:|,][ ]?({CW})\.?)?[ ]?\\?\](?:-?(а|у|ом|ым|е|ой|ы)\b)?"
    rf"|(?<![\w\[])({TYPE_RX})\\?_(\d+)(?:-(\d+))?(?:[.:]({CW})\b)?(?![\w\]])", re.I)
ENDS = {"а": "род", "ы": "род", "у": "дат", "ом": "тв", "ым": "тв", "ой": "тв", "е": "пр"}


class Vault:
    def __init__(self, path=None, base=0):
        self.base = base   # с какого номера начинаются метки этого ключа
        self.path = Path(path) if path else None
        self.items = {}    # тип -> {"1": {"key":…, "variants": {"1": {...}}}}
        self.index = {}
        self.link = {}     # (тип, номер) -> (тип, номер): человек сказал, что это одно лицо
        if self.path and self.path.exists():
            data = json.loads(self.path.read_text("utf-8"))
            if data.get("format") != 1:
                raise ValueError("неизвестный формат файла-ключа")
            self.items = data["items"]
            self.base = data.get("base", 0)
        for t, d in self.items.items():
            for i, it in d.items():
                for k in it["keys"]:
                    self.index[t, k] = i

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"format": 1, "base": self.base, "updated": date.today().isoformat(), "items": self.items},
                                  ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, self.path)

    def reserve(self, text):
        """В документе уже есть похожие метки: начинаем нумерацию после них."""
        for m in MARK.finditer(text):
            t = _type(m[1] or m[6])
            n = int(m[2] or m[7])
            d = self.items.setdefault(t, {})
            if str(n) not in d and n < 100000:
                self.floor = getattr(self, "floor", {})
                self.floor[t] = max(self.floor.get(t, 0), n)

    def _new(self, t, keys, **extra):
        d = self.items.setdefault(t, {})
        n = max([int(x) for x in d] + [getattr(self, "floor", {}).get(t, 0), self.base]) + 1
        d[str(n)] = {"keys": [], "variants": {}, **extra}
        self._keys(t, str(n), keys)
        return str(n)

    def _keys(self, t, i, keys):
        for k in keys:
            if (t, k) not in self.index:
                self.index[t, k] = i
                self.items[t][i]["keys"].append(k)

    # --- одно лицо под разными метками ---
    def root(self, t, i):
        while (t, i) in self.link:
            t, i = self.link[t, i]
        return t, i

    def surfaces(self, t, i):
        vs = self.items.get(t, {}).get(i, {}).get("variants", {}).values()
        return {" ".join(yo(x).split()) for v in vs for x in (v["forms"].values() if "forms" in v else [v["s"]])}

    def join(self, groups):
        """[(тип, [(тип, номер, написание)])]: дальше всем один номер. -> сколько меток не нашлось.

        Прежние записи остаются в ключе: документы со старыми метками тоже нужно уметь собрать."""
        lost = 0
        for kind, members in groups:
            have = []
            for t, i, s in members:
                if " ".join(yo(s).split()) in self.surfaces(t, i):   # номер без своего написания: ключ уже другой
                    have.append(self.root(t, i))
                else:
                    lost += 1
            have = list(dict.fromkeys(have))
            if not have:
                continue
            mine = sorted((x for x in have if x[0] == kind), key=lambda x: int(x[1]))
            key = "={}_{}".format(*have[0])
            main = mine[0] if mine else (kind, self.index.get((kind, key)) or self._new(kind, [key], **({"who": {}} if kind == "ФИО" else {})))
            self.link.update({x: main for x in have if x != main})
        return lost

    def put(self, t, surface, text="", pos=0):
        return self._person(surface, text, pos) if t == "ФИО" else self._plain(t, surface)

    def _plain(self, t, s):
        d = digits(s)
        if t == "ТЕЛЕФОН":
            d = d or words_to_digits(s)
            key = d[-10:]
        elif t in ("ИНН", "СНИЛС", "ОГРН", "КАРТА", "СЧЕТ", "ПОЛИС", "ПАСПОРТ") and d:
            key = d
        else:
            if t in ("СУММА", "ПРОЦЕНТ"):   # цифрами, прописью и по-английски: одно число, один номер
                from .money import key as number
                key = number(s) or " ".join(s.split())
            else:
                key = re.sub(r"[\s,.]+", " ", yo(s)).strip()
            if t == "КОМПАНИЯ":
                key = self._firm(key)
        t, i = self.root(t, self.index.get((t, key)) or self._new(t, [key]))
        if t == "ФИО":
            return self._variant(i, s, None, None, "им", False)
        return self._spelling(t, i, s)

    def put_plain(self, t, s):
        """Метка для места, которое человек отметил только здесь: в других местах это слово не ищем."""
        if t != "ФИО":
            return self._plain(t, s)
        key = "@" + " ".join(yo(s).split())
        i = self.index.get(("ФИО", key)) or self._new("ФИО", [key], who={})
        return self._variant(i, s, None, None, "им", False)

    def _spelling(self, t, i, s):
        vs = self.items[t][i]["variants"]
        for n, v in vs.items():
            if v["s"] == s:
                break
        else:
            n = str(len(vs) + 1)
            vs[n] = {"s": s}
        return f"[{t}_{i}{'' if n == '1' else '-' + n}]"

    def _firm(self, key):
        """«Nordvik Trading DMCC», «Nordvik» и «ООО „Норд“», «Норд»: одна компания, один номер."""
        from .intl import FORMS, RUFORM, fold
        k = re.sub(r"[«»\"“”„()]", " ", key)
        k = re.sub(rf"(?i)^\s*(?:{RUFORM})\s+|(?i:[\s,]+(?:{FORMS}|dmcc))+\s*$".replace("(?i)^", "^").replace("(?i:", "(?:"), " ", k, flags=re.I)
        ws = re.findall(r"\w+", fold(k))
        if not ws:
            return key
        core = " ".join(ws)
        if ("КОМПАНИЯ", core) in self.index:
            return core
        old = [(i, x.split()) for i, it in self.items.get("КОМПАНИЯ", {}).items() for x in it["keys"]]
        same = {i for i, x in old if x[:len(ws)] == ws or ws[:len(x)] == x or len(ws) == 1 and len(x) > 1 and ws[0] == "".join(w[0] for w in x)}
        if len(same) == 1:
            self._keys("КОМПАНИЯ", same.pop(), [core])
        return core

    # --- люди ---
    def _person(self, s, text, pos):
        words, seps = split_tokens(s)
        lead = s[:s.index(words[0])] if words else ""
        if not words or lead or re.search(r"[A-Za-z]", s):
            key = " ".join(sorted(translit(w) for w in words)) or s
            i = self.index.get(("ФИО", key))
            if i is None:
                who = self._latin(words)
                i = who and (self._match(who, [], "m") or self._match(who, [], "f")) or self._foreign(s)
                if i:
                    self._keys("ФИО", i, [key])
                else:
                    i = self._new("ФИО", [key], who=who or {})
            return self._variant(i, s, None, None, "им", False)
        preps = prep_before(text, pos)
        g, case, parts = analyze(words, preps)
        g, case, parts = self._familiar(words, g, case, parts, preps)
        parts = self._as_name(parts)
        who = {k: yo(n) for k, n in parts if k != "*"}
        ini = [yo(n) for k, n in parts if k == "*"]
        i = self._match(who, ini, g)
        if i is None:
            i = self._new("ФИО", [], who={})
        cur = self._fill(i, who)
        for k, v in zip(("И", "О"), ini):
            cur.setdefault("и" + k, v)
        cur.setdefault("g", g) if len(who) > 1 or "И" in who or "О" in who else None
        if cur.get("g") and "И" not in who and "О" not in who:
            g = cur["g"]   # «Бондарчук Р.В.»: род знаем по полному имени
        return self._variant(i, s, parts, seps, case, bool(preps) and case not in preps, g)

    def _foreign(self, s):
        """«Kask», «T. Kask», «TÕNU KASK»: тот же человек, если подходит ровно один."""
        from .intl import PARTS, fold
        cut = lambda x: [w for w in re.findall(r"[^\W\d_]+", fold(x)) if w not in PARTS]
        mine, hits = cut(s), set()
        if not any(len(w) > 2 for w in mine):
            return None
        for i, it in self.items.get("ФИО", {}).items():
            for v in it["variants"].values():
                for x in v["forms"].values():
                    theirs = cut(x) if re.search("[A-Za-z]", x) else []
                    a, b = sorted((mine, theirs), key=len)
                    if any(len(w) > 2 and w in b for w in a) and all(w in b or len(w) == 1 and any(y[0] == w for y in b) for w in a):
                        hits.add(self.root("ФИО", i))
        t, i = hits.pop() if len(hits) == 1 else ("", None)
        return i if t == "ФИО" else None

    def _latin(self, words):
        """Olzhas Bekmukhambetov -> кто это по-русски, чтобы дать тот же номер."""
        who = {}
        for w in words:
            if len(w) < 2:
                continue
            w = w.capitalize()
            k = {"name": "И", "patr": "О"}.get(lat_kind(w), "Ф")
            who.setdefault(k, yo(lat_base(w) if k == "И" else translit(w)))
        return who if "И" in who or "О" in who else None

    def _as_name(self, parts):
        """Одно слово, которое не похоже на имя, но в этом ключе уже встречалось именем: «Нуриддин»."""
        if len(parts) == 1 and parts[0][0] == "Ф":
            x, ws = yo(parts[0][1]), [it.get("who") or {} for it in self.items.get("ФИО", {}).values()]
            if any(w.get("И") == x for w in ws) and not any(w.get("Ф") == x and len(w) > 1 for w in ws):
                return [("И", parts[0][1])]
        return parts

    def _familiar(self, words, g, case, parts, preps):
        """«Вербу К.А.»: если Верба уже встречалась, читаем как её, а не как нового «Верба»."""
        seen = {(it.get("who") or {}).get("Ф") for it in self.items.get("ФИО", {}).values()}
        mine = [n for k, n in parts if k == "Ф"]
        if len(mine) != 1 or yo(mine[0]) in seen:
            return g, case, parts
        for gg in "fm" if g == "f" else "mf":
            for w, (k, _) in zip(words, parts):
                if k != "Ф":
                    continue
                for nom, c in readings(w, gg, "Ф"):
                    if yo(nom) not in seen or (preps and c not in preps):
                        continue
                    new = []
                    for w2, (k2, n2) in zip(words, parts):
                        fit = [n for n, c2 in readings(w2, gg, k2) if c2 == c] if k2 != "*" else [w2]
                        if k2 == "Ф":
                            fit = [nom]
                        if not fit:
                            break
                        new.append((k2, n2 if k2 == "*" else recase(fit[0], w2)))
                    else:
                        return gg, c, new
        return g, case, parts

    def _match(self, who, ini, g):
        """Тот же человек? Совпали все общие части ФИО, и кандидат ровно один."""
        hits = []
        for i, it in self.items.get("ФИО", {}).items():
            w = it.get("who") or {}
            if not w:
                continue
            common = [k for k in who if k in w]
            if not common or any(not _same(k, who[k], w[k]) for k in common):
                continue
            if w.get("g") and w["g"] != g and "Ф" not in common and not _either(who.get("И")) and not _either(w.get("И")):
                continue
            bad = False
            for k, v in zip(("И", "О"), ini):
                full = w.get(k) or w.get("и" + k)
                bad |= bool(full and full[0] != v[0])
            for k in "ИО":
                if k in who and "и" + k in w:
                    bad |= who[k][0] != w["и" + k][0]
            # одно имя «Анна» не склеиваем с «Анной Петровой» и наоборот, если фамилии нет у обоих
            if not bad:
                hits.append(((len(common), sum(who[k] == w[k] for k in common)), i))
        if not hits:
            return None
        top = max(h[0] for h in hits)
        best = [i for n, i in hits if n == top]
        return best[0] if len({self.root("ФИО", i) for i in best}) == 1 else self._exact(best, who)

    def _fill(self, i, who):
        """Дополняем человека; полное имя вытесняет уменьшительное, если сужает выбор (Саша -> Александр)."""
        cur = self.items["ФИО"][i]["who"]
        for k, v in who.items():
            cur.setdefault(k, v)
            if k == "И" and nick.canon(v) < nick.canon(cur[k]):
                cur[k] = v
        return cur

    def seed(self, people):
        """Люди с первого прохода: сначала самые полные записи, чтобы «Рита» потом нашла «Маргариту Соболь»."""
        for w in sorted(people, key=lambda w: -sum(k in w for k in "ФИО")):
            who = {k: w[k] for k in "ФИО" if k in w}
            ini = [w[k] for k in ("иИ", "иО") if k in w]
            if not who:
                continue
            i = self._match(who, ini, w.get("g", "m")) or self._new("ФИО", [], who={})
            cur = self._fill(i, who)
            for k in ("иИ", "иО", "g"):
                if k in w:
                    cur.setdefault(k, w[k])

    def row_person(self, who, g):
        """Фамилия, имя и отчество в соседних колонках одной строки: один человек, один номер."""
        i = self._match(who, [], g) or self._new("ФИО", [], who={})
        self._fill(i, who).setdefault("g", g)
        return i

    def part(self, i, kind, s, g):
        return self._variant(i, s, [(kind, s)], [""], "им", False, g)

    def _exact(self, ids, who):
        same = [i for i in ids if {k: v for k, v in self.items["ФИО"][i]["who"].items() if k in "ФИО"} == who]
        return same[0] if same else None

    def _variant(self, i, s, parts, seps, case, odd, g=None):
        t, i = self.root("ФИО", i)
        if t != "ФИО":
            return self._spelling(t, i, s)
        vs = self.items["ФИО"][i]["variants"]
        for n, v in vs.items():
            if v.get("parts") == ([list(p) for p in parts] if parts else None) and v.get("seps") == seps \
                    and v.get("g") == g and v["forms"].get(case, s) == s:
                break
        else:
            n = str(len(vs) + 1)
            v = vs[n] = {"parts": [list(p) for p in parts] if parts else None, "seps": seps, "g": g, "forms": {}}
        v["forms"][case] = s
        tail = f".{case}" if case != "им" or odd else ""
        return f"[ФИО_{i}{'' if n == '1' else '-' + n}{tail}]"

    # --- обратно ---
    def value(self, m, text):
        """Одна метка -> (значение, как получено, тип, номер). Всё, кроме «дословно», должен увидеть человек."""
        t = _type(m[1] or m[6])
        i, n = m[2] or m[7], m[3] or m[8] or "1"
        case = CASE_WORDS.get((m[4] or m[9] or "").lower())
        end = (m[5] or "").lower()
        it = self.items.get(t, {}).get(i)
        if not it:
            return None, "неизвестная", t, i
        v, how = it["variants"].get(n), "дословно"
        if not v:
            v, how = it["variants"].get("1"), "нет варианта"
            if not v:
                return None, "неизвестная", t, i
        if t != "ФИО":
            return v["s"] + (m[0][m[0].rindex("]") + 1:] if m[5] else ""), how, t, i   # «44» + «-а»: дефис не терять
        if not v["parts"]:
            return next(iter(v["forms"].values())), how, t, i
        if not case and end:
            case = ENDS[end]
        if not case:
            preps = prep_before(text, m.start())
            case = preps[0] if preps else "им"
            if case != "им" and how == "дословно":
                how = "падеж по предлогу"
        if case in v["forms"]:
            return v["forms"][case], how, t, i
        return render(v["parts"], v["seps"], v["g"], case), "склонено" if how != "нет варианта" else how, t, i

    def restore(self, text):
        """-> (текст, статистика)."""
        st = {"вставлено": 0, "просклонено": 0, "неизвестных": 0}

        def sub(m):
            val, how, *_ = self.value(m, text)
            if val is None:
                st["неизвестных"] += 1
                return m[0]
            st["вставлено"] += 1
            st["просклонено"] += how == "склонено"
            return val

        return MARK.sub(sub, text), st


def _same(k, a, b):
    return a == b or (k == "О" and _father(a) == _father(b)) or (k == "И" and bool(nick.canon(a) & nick.canon(b)))


def _father(p):
    """Викторыч, Викторович -> виктор; Саныч -> александр."""
    b = re.sub(r"(?:[ое]вич|ич|ыч|[оеа]вна|ична|ивна|анна)$", "", p) + ("|ж" if p.endswith("на") else "|м")
    for x, y in (("сан", "александр"), ("пал", "павл"), ("михал", "михайл"), ("никола", "никол")):
        if b[:-2] == x:
            return y + b[-2:]
    return b


def _either(name):
    """Саша, Женя, Валя: имя не говорит о поле."""
    c = nick.canon(name) if name else ()
    return len(c) > 1 and len({x[-1] in "ая" for x in c}) > 1


def _type(s):
    s = re.sub(r"\\?[_ ]+", "_", s.upper()).replace("Ё", "Е")
    return s
