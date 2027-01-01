"""Проверка файла автора: python bench/big/check.py bench/big/<папка>/<файл>.txt [--quiet]. Программу маскирования не использует."""
import re
import sys
from collections import Counter
from pathlib import Path

KINDS = {"чат", "звонок", "письмо", "таблица", "документ", "заметка", "пусто"}
EXT = {"txt", "md", "eml", "csv", "xlsx", "docx", "pdf", "scan"}
FIRM = {"КОМПАНИЯ", "РЕГНОМЕР", "САЙТ"}
TAGS = {"ФИО", "ТЕЛЕФОН", "EMAIL", "АДРЕС", "ПАСПОРТ", "ИНН", "СНИЛС", "ОГРН", "КАРТА", "СЧЕТ", "ПОЛИС", "ГОСНОМЕР", "VIN", "ДАТА_РОЖД", "АККАУНТ"} | FIRM
MARK = re.compile(r"<<([A-ZА-Я_]+)(?:#([\w-]+))?\|([^<>]+?)>>")


def load(path):
    """-> [(вид, формат, название, текст)]"""
    text = Path(path).read_text("utf-8-sig").replace("\r\n", "\n")
    out = []
    for part in re.split(r"(?m)^=== ", text)[1:]:
        head, _, body = part.partition("\n")
        cells = [c.strip() for c in head.split("|")]
        out.append((*(cells + ["", "", ""])[:3], body.strip("\n")))
    return out


def problems(doc):
    kind, ext, title, body = doc
    err, warn = [], []
    if kind not in KINDS or ext not in EXT:
        err.append(f"вид или формат: {kind} | {ext}")
    if ext in ("csv", "xlsx") and "¦" not in body:
        err.append("в таблице нет разделителя ¦")
    if len(body) < 40:
        err.append("слишком короткий")
    marks = MARK.findall(body)
    rest = MARK.sub(" \x00 ", body)
    if "<<" in rest or ">>" in rest:
        err.append("битая разметка: " + rest[max(0, re.search("<<|>>", rest).start() - 20):][:70])
    for t, code, val in marks:
        if t not in TAGS:
            err.append(f"неизвестный тип {t}")
        if t == "ФИО" and not code:
            err.append(f"ФИО без кода: {val}")
        if t in FIRM and ext not in ("pdf", "scan"):
            err.append(f"{t} размечаем только в pdf и scan")
    if kind == "пусто" and marks:
        err.append("в документе «пусто» есть разметка")
    if kind != "пусто" and not marks:
        err.append("нет ни одной метки")
    words = {w for t, _, v in marks if t == "ФИО" for w in re.findall(r"[^\W\d_]{3,}", v)}
    for w in sorted(words):
        if re.search(rf"(?i)(?<!\w){re.escape(w)}(?!\w)", rest):
            warn.append(f"без метки: {w}")
    for m in re.finditer(r"[\w.+-]+@[\w-]+\.\w+|(?<!\d)(?:\+7|8)[ (-]*9\d\d[ )-]*\d{3}[ -]?\d\d[ -]?\d\d(?!\d)", rest):
        warn.append(f"без метки: {m[0]}")
    return err, warn


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    quiet, bad, soft, kinds, types, names, seen = "--quiet" in sys.argv, 0, 0, Counter(), Counter(), Counter(), Counter()
    docs = load(sys.argv[1])
    for i, d in enumerate(docs, 1):
        err, warn = problems(d)
        bad, soft = bad + len(err), soft + len(warn)
        kinds[f"{d[0]} {d[1]}"] += 1
        seen[re.sub(r"\W|\d", "", MARK.sub("", d[3]))[:200]] += 1
        types.update(t for t, *_ in MARK.findall(d[3]))
        names.update({w for t, _, v in MARK.findall(d[3]) if t == "ФИО" for w in re.findall(r"[^\W\d_]{4,}", v)})
        if not quiet:
            for x in err:
                print(f"ОШИБКА, документ {i} «{d[2]}»: {x}")
            for x in warn:
                print(f"предупреждение, документ {i} «{d[2]}»: {x}")
    if not quiet:
        print("Чаще всего повторяются имена:", ", ".join(f"{w} {n}" for w, n in names.most_common(12) if n > 3))
    print(f"ИТОГ: документов {len(docs)}, мест {sum(types.values())}, ошибок {bad}, предупреждений {soft}, одинаковых документов {sum(n - 1 for n in seen.values())}")
    print("Состав:", dict(kinds.most_common()))
    print("Типы:", dict(types.most_common()))
