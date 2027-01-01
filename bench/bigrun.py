"""Замер большого набора: два процесса, сводка по видам, форматам и типам.

python -m bench.bigrun bigclosed         только числа: закрытый набор до конца правок не читаем
python -m bench.bigrun bigwork -v        ещё и сами пропуски (файл bench/data/<набор>/leaks.txt)
"""
import json
import random
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
N = 2


def share(a, b):
    return f"{b} из {a} ({b / a:.1%})" if a else "нет"


def bootstrap(docs, rounds=2000):
    """Разброс доли, если бы документы набора попались другие: пересобираем набор из документов, а не из мест."""
    rng = random.Random(1)
    pairs = [(sum(d["мест"].values()), sum(d["поймано"].values())) for d in docs]
    got = []
    for _ in range(rounds):
        x = rng.choices(pairs, k=len(pairs))
        got.append(sum(b for _, b in x) / max(1, sum(a for a, _ in x)))
    got.sort()
    return [round(got[int(rounds * q)], 4) for q in (0.025, 0.975)]


def main(name, verbose):
    t = time.time()
    base = ROOT / "data" / name
    for k in range(1, N + 1):
        (base / f"part_{k}.json").unlink(missing_ok=True)
    code = "import sys;sys.stdout.reconfigure(encoding='utf-8');from bench import kit;kit.run(sys.argv[1],part=(int(sys.argv[2]),%d))" % N
    ps = [subprocess.Popen([sys.executable, "-c", code, name, str(k)], cwd=ROOT.parent) for k in range(1, N + 1)]
    if any([p.wait() for p in ps]):
        raise SystemExit("Часть замера упала, цифр нет.")
    raw = [json.loads((base / f"part_{k}.json").read_text("utf-8")) for k in range(1, N + 1)]
    docs = [d for r in raw for d in r["документы"]]
    tot, hit, kinds, kh, exts, eh = (Counter() for _ in range(6))
    for d in docs:
        a, b, e = sum(d["мест"].values()), sum(d["поймано"].values()), d["файл"].rsplit(".", 1)[1]
        tot.update(d["мест"])
        hit.update(d["поймано"])
        kinds[d["вид"]] += a
        kh[d["вид"]] += b
        exts[e] += a
        eh[e] += b
    n, h = sum(tot.values()), sum(hit.values())
    full = [d for d in docs if d["мест"]]
    res = {"файлов": len(docs), "мест": n, "поймано": h, "доля": round(h / n, 4), "разброс 95%": bootstrap(docs),
           "документов без пропусков": f"{sum(not d['пропуски'] for d in full)} из {len(full)}",
           "пропуски красным": f"{sum(x[3] == 'красное' for d in docs for x in d['пропуски'])} из {n - h}",
           "лишнее": sum(len(d["лишнее"]) for d in docs), "лишнее в пустых": sum(len(d["лишнее"]) for d in docs if not d["мест"]),
           "возврат не совпал": sum(len(r["возврат"]) for r in raw), "людей": sum(r["людей"] for r in raw),
           "один человек под разными номерами": sum(r["разные номера"] for r in raw), "разные люди под одним номером": sum(r["один номер"] for r in raw),
           "по видам": {k: share(kinds[k], kh[k]) for k in kinds}, "по форматам": {k: share(exts[k], eh[k]) for k in exts},
           "по типам": {k: share(tot[k], hit[k]) for k, _ in tot.most_common()}, "секунд": round(time.time() - t)}
    (base / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    for k, x in res.items():
        print(k, json.dumps(x, ensure_ascii=False), sep=": ")
    if verbose:
        rows = [" | ".join(["ПРОПУСК", *map(str, x)]) for d in docs for x in d["пропуски"]] + [" | ".join(["ЛИШНЕЕ", *map(str, x)]) for d in docs for x in d["лишнее"]]
        rows += [" | ".join(["НОМЕРА", *map(str, x)]) for r in raw for x in r["номера"]]
        (base / "leaks.txt").write_text("\n".join(rows), "utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1], "-v" in sys.argv)
