"""Стенд варианта А: документы с ручной разметкой прогоняются тем же путём, что и в шлюзе (два прохода).

python -m bench.kit check work     проверить, что набор собирается, и посчитать разметку (программу не запускает)
python -m bench.kit run work [-v]  замер
"""
import datetime as dt
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

if os.environ.get("PDGATE_SRC"):   # папка с другой версией программы: сравнить старую и новую
    sys.path.insert(0, os.environ["PDGATE_SRC"])

L, S, R = "\ue000", "\ue001", "\ue002"
TAGS = {"ФИО", "ТЕЛЕФОН", "EMAIL", "АДРЕС", "ПАСПОРТ", "ИНН", "СНИЛС", "ОГРН", "КАРТА", "СЧЕТ", "ПОЛИС", "ГОСНОМЕР", "VIN", "ДАТА_РОЖД", "АККАУНТ"}
SRC = re.compile(r"<<([A-ZА-Я_]+)(?:#([\w-]+))?\|(.+?)>>", re.S)
RX = re.compile(f"{L}([^{S}]*){S}([^{R}]*){R}")
ROOT = Path(__file__).parent


class F:
    """f("текст <<ФИО#анна|Анна>>") -> текст; f.n -> число в ячейке; f.d -> дата в ячейке; f.runs -> текст, раздробленный как в Word."""

    def __init__(self, marked):
        self.marked = marked

    def __call__(self, s):
        def sub(m):
            assert m[1] in TAGS, f"неизвестный тип {m[1]}"
            return f"{L}{m[1]}#{m[2] or ''}{S}{m[3]}{R}" if self.marked else m[3]
        out = SRC.sub(sub, s)
        assert "<<" not in out, "незакрытая разметка: " + out[:80]
        return out

    def n(self, s):
        return self(s) if self.marked else int(self(s))

    def d(self, s):
        return self(s) if self.marked else dt.datetime.strptime(self(s), "%d.%m.%Y")

    def runs(self, p, s, step=7):
        t, k = self(s), 10 ** 6 if self.marked else step
        for i in range(0, len(t), k):
            p.add_run(t[i:i + k]).bold = bool(i // k % 2)
        return p


# автор разметки часто захватывает в метку должность или родство: «Регина Админ», «дядя Костя». Само это слово никого не выдаёт
ROLEW = re.compile(r"(?:админ|логист|бухгалт|сварщик|заказчик|регистрат|психолог|секретар|ассистент|менеджер|технолог|склад|агент|юрист|грузчик|диспетчер|электрик|сантехник|"
                   r"курьер|мастер|тренер|доктор|водител|директор|депутат|повар|официант|врач|прораб|хирург|снабжен|кассир|мам|пап|дяд|т[её]т|баб|дед|муж|жен|брат|сестр|сын|доч)[а-яё]{0,8}|др|it|ака|ип|ip", re.I)


def left_of(val, a, ps, typ):
    """Что от значения осталось видно (только значимое)."""
    cov = lambda i: any(x <= a + i < y for x, y, _ in ps)
    out = ""
    for m in re.finditer(r"\w+", val):
        w = "".join(ch for i, ch in enumerate(m[0], m.start()) if not cov(i))
        if not w or typ == "ФИО" and w == m[0] and ROLEW.fullmatch(w):
            continue
        # «вход со двора», «кв», «дом» без номера ничего не выдают, если улица и номер закрыты
        if typ == "АДРЕС" and (re.fullmatch(r"(?:г|д|кв|ул|дом|вход|въезд|во|со|двор\w*|налево|направо|сторон\w|второй|первый)", w) and w == m[0]):
            continue
        # «г.», «г.р.», «родился» вокруг спрятанной даты никого не выдают
        if typ == "ДАТА_РОЖД" and w == m[0] and re.fullmatch(r"(?i)г|р|гр|год[ау]?|рожд\w*|родил\w*|день|в", w):
            continue
        out += w
    return out


def strip(s):
    return re.sub(f"{L}[^{S}]*{S}|{R}", "", s)


def build(name, part=(1, 1)):
    mod = importlib.import_module(f"bench.docs_{name}")
    base = ROOT / "data" / name
    man = []
    for i, (title, ext, body) in list(enumerate(mod.DOCS, 1))[part[0] - 1::part[1]]:
        for sub, marked in (("clean", False), ("marked", True)):
            p = base / sub / f"{i:02}_{title}.{ext}"
            p.parent.mkdir(parents=True, exist_ok=True)
            if callable(body):
                body(p, F(marked))
            else:
                p.write_bytes(F(marked)(body.strip("\n") + "\n").encode("utf-8"))
        man.append((title, p.name))
    return base, man


def capture(path, tmp):
    from pdgate import formats
    box = []

    def fn(segs):
        box.extend(t for t, _ in segs)
        return [t for t, _ in segs], [[] for _ in segs]
    formats.process(path, tmp, fn)
    return box


def truth(seg):
    out, pos, last = [], 0, 0
    for m in RX.finditer(seg):
        pos += m.start() - last
        t, _, who = m[1].partition("#")
        out.append((pos, pos + len(m[2]), t, who, m[2]))
        pos += len(m[2])
        last = m.end()
    return out


def check(name):
    base, man = build(name)
    tot, small = Counter(), []
    tmp = Path(tempfile.mkdtemp())
    for _, f in man:
        segs = capture(base / "marked" / f, tmp / ("m" + Path(f).suffix))
        capture(base / "clean" / f, tmp / ("c" + Path(f).suffix))
        c = Counter(t for s in segs for *_, t, _, _ in [x for x in truth(s)])
        tot.update(c)
        small.append(f"{f}: мест {sum(c.values())}, ФИО {c['ФИО']}")
    shutil.rmtree(tmp)
    print("\n".join(small))
    print(f"Всего файлов {len(man)}, мест {sum(tot.values())}:", dict(tot))


def run(name, verbose=False, part=(1, 1)):
    os.environ["PDGATE_ROOT"] = tempfile.mkdtemp()
    from pdgate import cli, formats, gate
    base, man = build(name, part)
    per = []   # по документам: для сводки большого набора
    tot, hit, group, leaks, extra, seen, broken, links = Counter(), Counter(), defaultdict(lambda: [0, 0]), [], [], Counter(), [], []
    split = merged = people = clean_docs = 0
    for n, (title, f) in enumerate(man, 1):
        code = f"t-{n}"
        d = gate.client_dir(code)
        with open(os.devnull, "w") as null:
            old, sys.stdout = sys.stdout, null
            try:
                gate.new(code)
                if os.environ.get("DEEP"):   # вторая нейросеть и для обычных файлов
                    gate.save_settings(d, {"deep": True})
                shutil.copy(base / "clean" / f, d / gate.IN / f"file{Path(f).suffix}")
                good, v = gate.process_all(d, open_all=True)[:2]
            finally:
                sys.stdout = old
        assert good, f"{f}: программа не открыла файл"
        _, dst, _, _, rev, box = good[0]
        src = [t for t, _ in box["segs"]]
        red = [r[1] for r in rev if r[0] == "НЕ ТРОНУТО"]
        was = Counter(tot), Counter(hit), len(leaks), len(extra)
        marked, j, bad = capture(base / "marked" / f, d / ("m" + Path(f).suffix)), 0, 0
        kind, nums, who = title.split("_")[0], defaultdict(set), defaultdict(set)
        forms = defaultdict(set)
        for m in marked:
            tr = truth(m)
            same = j < len(src) and src[j] == strip(m)
            ps = box["pieces"][j] if same else []
            j += same
            for a, b, t, w, val in tr:
                tot[t] += 1
                group[kind][0] += 1
                if not left_of(val, a, ps, t):
                    hit[t] += 1
                    group[kind][1] += 1
                    for x, y, mk in ps:
                        if t == "ФИО" and w and x < b and y > a and mk.startswith("[ФИО_"):
                            nums[w].add(re.search(r"\d+", mk)[0])
                            forms[w, re.search(r"\d+", mk)[0]].add(val)
                            who[re.search(r"\d+", mk)[0]].add(w)
                else:
                    bad += 1
                    red_ = any(val in r or r in val for r in red)
                    seen["красным" if red_ else "без цвета"] += 1
                    c = strip(m)
                    leaks.append((f, t, val, "красное" if red_ else "", c[max(0, a - 30):b + 30].replace("\n", " ⏎ "), left_of(val, a, ps, t)))
            for x, y, mk in ps:
                if not any(x < b and y > a for a, b, *_ in tr):
                    c = strip(m)
                    extra.append((f, mk, c[x:y], c[max(0, x - 25):y + 25].replace("\n", " ⏎ ")))
        assert j == len(src), f"{f}: куски разметки и файла разошлись на {j}: {src[j][:60]!r}"
        clean_docs += not bad
        per.append({"файл": f, "вид": kind, "мест": dict(tot - was[0]), "поймано": dict(hit - was[1]), "пропуски": leaks[was[2]:], "лишнее": extra[was[3]:]})
        people += len(nums)
        split += sum(len(x) > 1 for x in nums.values())
        links += [(f, w, {n: sorted(forms[w, n])[:4] for n in x}) for w, x in nums.items() if len(x) > 1] + [(f, 'СКЛЕЕНЫ', {w: sorted(forms[w, n])[:4] for w in x}) for n, x in who.items() if len(x) > 1]
        merged += sum(len(x) > 1 for x in who.values())
        back = d / ("back" + Path(f).suffix)
        cli.unmask_file(dst, back, v)
        if capture(back, d / ("z" + Path(f).suffix)) != src:
            broken.append(f)
    N, H = sum(tot.values()), sum(hit.values())
    res = {"файлов": len(man), "мест": N, "поймано": H, "доля": round(H / N, 4), "файлов без пропусков": clean_docs,
           "пропуски": dict(seen), "лишнее": len(extra), "возврат не совпал": broken,
           "людей": people, "один человек под разными номерами": split, "разные люди под одним номером": merged,
           "по видам": {k: f"{b} из {a}" for k, (a, b) in group.items()}, "по типам": {t: f"{hit[t]} из {tot[t]}" for t in tot}}
    if part != (1, 1):
        raw = {"документы": per, "возврат": broken, "людей": people, "разные номера": split, "один номер": merged, "номера": links}
        (base / f"part_{part[0]}.json").write_text(json.dumps(raw, ensure_ascii=False), "utf-8")
        return raw
    (base / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    for k, x in res.items():
        print(k, json.dumps(x, ensure_ascii=False), sep=": ")
    if verbose:
        for tag, rows in (("ПРОПУСК", leaks), ("ЛИШНЕЕ", extra), ("НОМЕРА", links)):
            for x in rows:
                print(tag, *x, sep=" | ")
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"check": lambda n: check(n), "run": lambda n: run(n, "-v" in sys.argv)}[sys.argv[1]](sys.argv[2])
