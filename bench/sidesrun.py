"""Защита от перепутанных сторон: сколько подмен видно и сколько ложных тревог на верных документах.

python -m bench.sidesrun work -v     рабочие пары, с пропусками
python -m bench.sidesrun closed      закрытые пары, только числа
python -m bench.sidesrun pdf_closed       договоры из набора pdf_closed (писали другие), подмены внутри самого договора, только числа
"""
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from pdgate import sides
from pdgate.vault import MARK, _type

HERE = Path(__file__).parent / "sides"


def pairs(name):
    base, out = {}, []
    for block in re.split(r"^=== ", (HERE / f"{name}.txt").read_text("utf-8"), flags=re.M)[1:]:
        head, text = block.split("\n", 1)
        kind, key, title = head.split(" ", 2)
        if kind == "base":
            base[key] = text
        else:
            out.append((f"{key} {title}", text, base[key]))
    return out


def pdf_docs(part="pdf_closed"):
    """HTML чужих договоров -> текст с метками: ячейки через |, абзацы строками."""
    import importlib
    from bench import pdfkit
    for d in importlib.import_module("bench.pdfdocs_" + part.removeprefix("pdf_")).DOCS:
        ids = {}

        def sub(m):
            key = (m[1], m[2] or pdfkit.plain(m[3]).strip())
            return f"[{m[1]}_{ids.setdefault(key, 5001 + len(ids))}]"
        s = pdfkit.SRC.sub(sub, d["html"])
        s = re.sub(r"\s*\n\s*", " ", s)
        s = re.sub(r"(?i)</t[dh]>\s*<t[dh][^>]*>", " | ", re.sub(r"(?i)<br[^>]*>", " ", s))
        s = re.sub(r"(?i)</(p|div|tr|h\d|li|table)>", "\n", s)
        yield d["title"], "\n".join(re.sub(r"[ \t]+", " ", x).strip() for x in pdfkit.plain(s.replace("\n", "\x00")).replace("\x00", "\n").split("\n") if x.strip())


def ident(m):
    return _type(m[1] or m[6]), m[2] or m[7]


def main(name, verbose):
    data = [(t, x, x) for t, x in pdf_docs(name)] if name.startswith("pdf") else pairs(name)
    alarms = marks = 0
    step = 9 if name.startswith("pdf") else 1   # в чужих договорах подмен тысячи, берём каждую девятую метку
    one, both, kinds = Counter(), Counter(), defaultdict(Counter)

    def turned(text, turn, only=None):
        """Подмена в самом тексте: номера одной длины, поэтому места не сдвигаются."""
        go = lambda m: m[0].replace(ident(m)[1], turn.get(ident(m), ident(m)[1]), 1) if only is None or m.start() == only else m[0]
        return sides.facts([(MARK.sub(go, text), "")])

    for title, new, base in data:
        f, B = sides.facts([(new, "")]), sides.Index([sides.facts([(base, "")])])
        found = sides.compare(f, B)
        marks += len(f[0])
        alarms += len(found)
        if verbose:
            for (_, at), why in found.items():
                print("ЛОЖНАЯ", title, why, new[max(0, at - 50):at + 40].replace("\n", " ⏎ "))
        pool = defaultdict(set)
        for m in MARK.finditer(base):
            pool[ident(m)[0]].add(ident(m)[1])
        for k, at, t, i, *_ in f[0][::step]:   # одна метка заменена на другую того же вида из исходного договора
            for j in sorted(pool[t] - {i}):
                ok = (k, at) in sides.compare(turned(new, {(t, i): j}, at), B)
                one["всего"] += 1
                one["видно"] += ok
                kinds[t]["всего"] += 1
                kinds[t]["видно"] += ok
                if verbose and not ok:
                    print("ПРОПУСК", title, t, i, "->", j, "|", new[max(0, at - 60):at + 60].replace("\n", " ⏎ "))
        here = {(t, i) for _, _, t, i, *_ in f[0]}
        for t, xs in pool.items():   # две метки поменялись местами во всём документе
            for a, b in combinations(sorted(xs), 2):
                if {(t, a), (t, b)} & here:
                    both["всего"] += 1
                    both["видно"] += bool(sides.compare(turned(new, {(t, a): b, (t, b): a}), B))
    pc = lambda c: f"{c['видно']} из {c['всего']} ({c['видно'] / max(1, c['всего']):.1%})"
    print(f"{name}: документов {len(data)}, меток {marks}, ложных тревог {alarms}")
    print("одна метка подменена, место показано:", pc(one))
    print("двое поменялись местами во всём документе:", pc(both))
    print("по видам: " + "; ".join(f"{t} {pc(c)}" for t, c in sorted(kinds.items(), key=lambda x: -x[1]["всего"])))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1], "-v" in sys.argv)
