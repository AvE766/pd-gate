"""Команды mask и unmask. На экран выводятся только числа, самих данных там нет."""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from . import engine, fname, formats
from .vault import MARK, Vault


def _files(paths):
    for p in map(Path, paths):
        if p.is_dir():
            yield from sorted(f for f in p.rglob("*") if f.suffix.lower() in formats.SUPPORTED and not f.name.startswith("~$"))
        else:
            yield p


def _free(p, used):
    n, q = 2, p
    while q in used:
        q = p.with_name(f"{p.stem}_{n}{p.suffix}")
        n += 1
    used.add(q)
    return q


def mask_file(src, out_dir, vault, words=(), used=None, forms=(), box=None, cols=None, firms=False, deep=False, strict=False, extra=None):
    """-> (путь результата, статистика, предупреждения, сомнительное)."""
    box = {} if box is None else box

    src, out_dir = Path(src), Path(out_dir)
    pdf = src.suffix.lower() in formats.PHOTO | {".pdf"}
    deep = deep or pdf or firms or strict

    def fn(segs):
        out, st, rev, pieces = engine.mask_segments(segs, vault, words, forms, deep, firms, strict, extra)
        box.update(st=st, rev=rev, segs=segs, pieces=pieces)
        return out, [pieces[i] for i in range(len(segs))]

    out_dir.mkdir(parents=True, exist_ok=True)
    # в самом имени файла тоже бывает фамилия
    stem = fname.stem(src.stem, vault, words, forms, deep, firms, strict)
    dst = _free(out_dir / f"{stem}.masked{'.md' if pdf else src.suffix.lower()}", used if used is not None else set())
    warn = formats.process(src, dst, fn, cols, box)
    return dst, box["st"], warn + list((extra or {}).get("warn", ())), box["rev"]


def unmask_file(src, dst, vault):
    total = Counter()

    def fn(segs):
        out, hits = [], []
        for s, _ in segs:
            hs = []
            for m in MARK.finditer(s):
                left = s[max(0, m.start() - 20):m.start()]
                new, st = vault.restore(left + m[0])
                total.update(st)
                # в left тоже могли попасть метки: считаем только свою
                if MARK.search(left):
                    new2, st2 = vault.restore(left)
                    total.subtract(st2)
                    new = new[len(new2):]
                else:
                    new = new[len(left):]
                hs.append((m.start(), m.end(), new))
            res = s
            for a, b, new in reversed(hs):
                res = res[:a] + new + res[b:]
            out.append(res)
            hits.append(hs)
        return out, hits

    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    warn = formats.process(src, dst, fn)
    return total, warn


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="pdgate", description="Маскирование персональных данных перед отправкой в ИИ. Работает локально.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mask", help="спрятать данные")
    m.add_argument("files", nargs="+")
    m.add_argument("--out", default="clean", help="куда сложить чистые файлы")
    m.add_argument("--vault", default="vault/key.json", help="файл-ключ (хранить отдельно, в ИИ не давать)")
    m.add_argument("--dict", help="словарь: по слову на строку")
    u = sub.add_parser("unmask", help="вернуть данные в ответ модели")
    u.add_argument("files", nargs="+")
    u.add_argument("--out", default="out")
    u.add_argument("--vault", default="vault/key.json")
    a = ap.parse_args(argv)

    try:
        if a.cmd == "unmask" and not Path(a.vault).exists():
            print("Файл-ключ не найден.", file=sys.stderr)
            return 2
        vault = Vault(a.vault)
        words = engine.load_dict(a.dict) if getattr(a, "dict", None) else ()
    except Exception as e:
        print(f"Ошибка при чтении ключа или словаря: {type(e).__name__}", file=sys.stderr)
        return 2

    bad, used, review = 0, set(), []
    for n, f in enumerate(_files(a.files), 1):
        try:
            if a.cmd == "mask":
                dst, st, warn, rev = mask_file(f, a.out, vault, words, used)
                vault.save()
                review += [(dst.name, *r) for r in rev]
                info = ", ".join(f"{k} {v}" for k, v in sorted(st.items())) or "ничего не найдено"
                print(f"{n}. {dst.name}: {info}; сомнительных {len(rev)}")
            else:
                dst = _free(Path(a.out) / f.name.replace(".masked", ""), used)
                st, warn = unmask_file(f, dst, vault)
                print(f"{n}. готово: " + ", ".join(f"{k} {v}" for k, v in st.items()))
            for w in warn:
                print(f"   внимание: {w}")
        except formats.Unsupported as e:
            bad += 1
            print(f"{n}. пропущен: формат {e} не поддерживается", file=sys.stderr)
        except Exception as e:   # текст ошибки может содержать данные: показываем только тип
            bad += 1
            print(f"{n}. ошибка {type(e).__name__}, файл не обработан", file=sys.stderr)
    if a.cmd == "mask" and review:
        rp = Path(a.vault).with_name("review.txt")
        with open(rp, "a", encoding="utf-8") as fh:
            for name, mark, val, around in review:
                fh.write(f"{name}\t{mark}\t{val}\t…{around}…\n")
        print(f"Сомнительные места: {len(review)}, список рядом с ключом (review.txt). Посмотрите его сами, в ИИ не отправляйте.")
    return 1 if bad else 0
