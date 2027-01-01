"""Шлюз данных клиента: папка приёма -> проверка человеком -> чистая копия для ИИ -> возврат имён.

На экран выводятся только числа: вывод читает ИИ. Имён файлов и данных в нём нет.
"""
import argparse
import copy
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from collections import Counter
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

from . import back, browser, cli, engine, fname, formats, live, lock, ocr, pii, safe
from .names import FIO_HEAD, NOT_HEAD
from .page import WORDS, page, visible
from .place import local, root, setup
from .morph import yo
from .vault import MARK, Vault

IN, PEOPLE, CLEAN, OUT, KEY = "1_in", "1_people", "2_clean", "3_out", "9_vault"
PAGE, DICT, COLS, LOG = "Проверка.html", "Словарь.txt", "Колонки.txt", "Журнал.txt"
BUTTON, BACK, COPY = "СПРЯТАТЬ.cmd", "ВЕРНУТЬ ИМЕНА.cmd", "СОХРАНИТЬ КОПИЮ.cmd"
LOCK = "lock"
SUMS = "Связи сумм.txt"   # какие суммы складываются в какие: чисел внутри нет
TAG = "# PD-GATE"   # первая строка того, что копирует страница проверки: «# PD-GATE <код> <словарь|колонки>»
DICT_HELP = """# СЛОВАРЬ: что ещё спрятать.
# Как пользоваться: на странице «Проверка.html» нажмите «Скопировать отметки»,
# потом дважды нажмите файл «СПРЯТАТЬ» в этой папке: он впишет всё сам.
# Можно писать и руками, по одному на строку:
#   Гончар;ФИО                  фамилия или имя, спрячутся все падежи
#   Северный ветер;КОМПАНИЯ     компания
#   Альбатрос-7                 проект, номер, адрес, любая фраза
# Строки со знаком = или ~ в начале пишет страница: «одно лицо под разными метками»
# и отметки только для одного места или документа. Руками их лучше не править.
# Строки с # это подсказка. Их можно оставить или удалить, на работу они не влияют.

"""
OLD_DICT = """# Что ещё спрятать, по одному на строку. Строки с # не читаются.
# Фамилия или имя (во всех падежах):   Гончар;ФИО
# Компания:   Северный ветер;КОМПАНИЯ
# Проект, номер, адрес, любая фраза:   Альбатрос-7
"""
COLS_HELP = """# КОЛОНКИ: что в таблицах можно видеть ИИ.
# Как пользоваться: на странице «Проверка.html» отметьте колонки и нажмите «Скопировать колонки».
# Здесь нажмите Ctrl+A, Ctrl+V, Ctrl+S. Весь старый текст заменится, так и надо.
# + колонка открыта (имена и телефоны внутри всё равно прячутся)
# - колонка закрыта, каждая ячейка спрятана целиком
# Строки с # это подсказка. Их можно оставить или удалить, на работу они не влияют.
"""
SUMS_HELP = """Связи между суммами. Их посчитала программа по настоящим числам, самих чисел здесь нет.
Валюта в расчёт не берётся. Равенство могло совпасть случайно, смысл сверяйте по документу.

"""
LOG_HELP = "Журнал: когда файлы приняли, спрятали и открыли. Заполняется сам, менять ничего не нужно.\n\n"


def client_dir(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", name):
        raise SystemExit("Код клиента: латиница, цифры, дефис. Например: klinika-1. Настоящее название не используем.")
    return root() / "clients" / name


def absent(d):
    """Опечатка в коде не должна выглядеть как успешная проверка пустой папки."""
    if d.exists():
        return False
    print("Такого клиента нет. Сначала: gate.py new <код>. Список: gate.py status")
    return True


def trouble(e):
    """Что случилось, человеческими словами и без данных из файла."""
    if isinstance(e, PermissionError):
        return "файл открыт в другой программе: закройте его и повторите"
    if isinstance(e, FileNotFoundError):
        return "такого файла нет, проверьте путь"
    if isinstance(e, formats.Unsupported):
        return f"формат {e} не поддерживается" + (", сохраните файл как DOCX" if str(e) in (".doc", ".rtf", ".odt") else ", сохраните файл как XLSX" if str(e) in (".xls", ".ods") else "")
    if type(e).__name__ == "Locked":
        return "защищён паролем"
    return f"не открывается, возможно, повреждён ({type(e).__name__})"


def log(d, line):
    fresh = not (d / LOG).exists()
    with open(d / LOG, "a", encoding="utf-8") as f:
        if fresh:
            f.write(LOG_HELP)
        f.write(f"{datetime.now():%d.%m.%Y %H:%M}  {line}\n")


def files(d):
    return sorted(p for p in d.rglob("*") if p.is_file() and not p.name.startswith(("~$", ".")) and p.name != "desktop.ini")


def copies(d):
    """Чистые копии документов без текстовых двойников Word и без связей сумм."""
    return [p for p in files(d / CLEAN) if not p.name.endswith(".docx.txt") and p.name != SUMS]


def settings(d):
    """Настройки клиента: firms — прятать названия компаний, prices и percents — суммы и проценты, deep — вторая нейросеть и для обычных файлов."""
    p = d / KEY / "settings.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def save_settings(d, new):
    (d / KEY).mkdir(parents=True, exist_ok=True)
    (d / KEY / "settings.json").write_text(json.dumps({**settings(d), **new}, ensure_ascii=False), "utf-8")


def new(name, firms=False, strict=False, prices=False):
    d = client_dir(name)
    for s in (IN, PEOPLE, CLEAN, OUT, KEY):
        (d / s).mkdir(parents=True, exist_ok=True)
    if not (d / DICT).exists():
        (d / DICT).write_text(DICT_HELP, "utf-8")
        log(d, "папка клиента создана")
    if firms:
        save_settings(d, {"firms": True})
    if strict:
        save_settings(d, {"firms": True, "strict": True})
    if prices:
        save_settings(d, {"prices": True})
    button(d, name)
    shortcut()
    print(f"Папка клиента {name} готова.")
    return 0


def take(name, paths):
    """Переложить файлы в папку приёма, не открывая и не показывая их."""
    d, n = client_dir(name), 0
    if not (d / IN).exists():
        print("Такого клиента нет. Сначала: gate.py new <код>")
        return 2
    for p in map(Path, paths):
        dst = d / IN / p.name
        if not p.is_file() or dst.exists():
            print("Файл не найден или такой в папке приёма уже есть, пропущен.")
            continue
        shutil.copy2(p, dst)
        if dst.stat().st_size == p.stat().st_size:
            p.unlink()
            n += 1
    log(d, f"принято файлов: {n}")
    print(f"Переложено в папку приёма: {n}.")
    return 0 if n == len(paths) else 1


def button(d, name):
    """Файлы для двойного щелчка: «СПРЯТАТЬ» забирает отметки, прячет и открывает страницу проверки, «ВЕРНУТЬ ИМЕНА» собирает готовый документ, «СОХРАНИТЬ КОПИЮ» делает зашифрованную копию."""
    exe, run = Path(sys.executable), Path(__file__).resolve().parent.parent / "gate.py"
    gone = "Папка программы перенесена или удалена. Откройте терминал в новой папке и выполните один раз: python gate.py mask " + name
    for file, cmd, end in ((BUTTON, "apply", "if errorlevel 1 pause"), (BACK, "restore", "pause"), (COPY, "backup", "pause")):
        text = f'@echo off\nchcp 65001 >nul\ntitle PD Gate {name}\nif not exist "{run}" (\n  echo {gone}\n  pause\n  exit /b 1\n)\n"{exe}" "{run}" {cmd} {name}\n{end}\n'
        if not (d / file).exists() or (d / file).read_text("utf-8") != text:
            (d / file).write_text(text, "utf-8", newline="\r\n")


def _window(kind, **how):
    """Системное окно выбора. Закрыли или окна нет: пусто."""
    import tkinter
    from tkinter import filedialog
    try:
        tk = tkinter.Tk()
    except tkinter.TclError:
        return ""
    tk.withdraw()
    tk.attributes("-topmost", True)
    try:
        return getattr(filedialog, kind)(parent=tk, **how)
    finally:
        tk.destroy()


def choose_folder():
    return _window("askdirectory", title="Куда сохранить копию: лучше флешка или внешний диск", mustexist=True)


def choose_files():
    return list(_window("askopenfilenames", title="Готовые документы с метками, в которые вернуть имена",
                        filetypes=[("Документы", "*.docx *.xlsx *.md *.txt *.csv"), ("Все файлы", "*.*")]))


def backup(name, folder=None):
    """Вся папка клиента одним зашифрованным файлом: исходники, ключ, словарь, готовые документы."""
    d = client_dir(name)
    if absent(d):
        return 2
    if not safe.human():
        raise safe.Refuse(f"Копию делает человек: двойной щелчок по «{COPY}» в папке клиента. Пароль ИИ видеть не должен.")
    folder = folder or choose_folder()
    if not folder:
        print("Папка не выбрана, копия не сделана.")
        return 1
    to = Path(folder).expanduser().resolve()
    if not to.is_dir():
        print("Такой папки нет, проверьте путь.")
        return 2
    if to == root().resolve() or root().resolve() in to.parents:
        print("Эта папка лежит внутри данных клиентов. Выберите другую, лучше на флешке или внешнем диске.")
        return 2
    if safe.same_disk(d, to):
        print("Внимание: это тот же диск, где лежат данные. Если он сломается, пропадёт и копия. Перенесите её потом на флешку.")
    password = safe.ask(True)
    print("Сохраняю и перечитываю для проверки.", flush=True)
    out, n = safe.save(d, to, password)
    log(d, f"сделана зашифрованная копия, файлов {n}")
    print(f"Готово: {out}\nФайлов внутри {n}, копия прочитана заново и совпала. Храните пароль отдельно от неё.")
    print("Вернуть на любом компьютере с PD Gate: python gate.py unpack <файл копии>")
    return 0


def unpack(path):
    """Вернуть клиента из копии. Уже существующего не трогаем."""
    p = Path(path)
    if not p.is_file():
        print("Такого файла нет, проверьте путь.")
        return 2
    name, n = safe.load(p, root() / "clients", safe.ask(False))
    d = client_dir(name)
    for s in (IN, PEOPLE, CLEAN, OUT, KEY):   # пустые папки в копию не входят
        (d / s).mkdir(exist_ok=True)
    button(d, name)
    log(d, f"клиент восстановлен из копии, файлов {n}")
    print(f"Клиент {name} восстановлен, файлов {n}. Проверка: python gate.py check {name}")
    return 0


def clipboard():
    """-> (текст буфера, как очистить). Нет текста или буфер занят: пустая строка."""
    import tkinter
    try:
        tk = tkinter.Tk()
        tk.withdraw()
    except tkinter.TclError:
        return "", lambda: None
    try:
        text = tk.clipboard_get()
    except tkinter.TclError:
        text = ""

    def clear():
        tk.clipboard_clear()
        tk.update()
    return text, clear


def accept(d, name, text):
    """Ответы страницы, колонки и отметки одним текстом. -> сколько строк принято, None: в буфере не ответы."""
    both = [x for x in re.split(r"(?m)^(?=" + re.escape(TAG) + r" \S+ (?:словарь|колонки)\s*$)", text.replace("\r\n", "\n")) if x.strip()]
    if len(both) > 1 and all(x.startswith(f"{TAG} {name} ") for x in both):   # чужое или постороннее не принимаем и по частям
        return sum(_accept(d, name, x) for x in both)
    return _accept(d, name, text)


def _accept(d, name, text):
    head, _, body = text.replace("\r\n", "\n").partition("\n")
    m = re.fullmatch(re.escape(TAG) + r" (\S+) (словарь|колонки)", head.strip())
    if not m:
        return None
    if m[1] != name:
        raise SystemExit(f"В буфере отметки другого клиента ({m[1]}). Ничего не изменено. Откройте «{PAGE}» из этой папки и скопируйте отметки заново.")
    if m[2] == "колонки":
        (d / COLS).write_text(body, "utf-8")
        return sum(ln.startswith("+") for ln in body.splitlines())
    old = (d / DICT).read_text("utf-8-sig") if (d / DICT).exists() else DICT_HELP
    was, notes = old, edits(d)
    drop, said, turned = set(), {}, 0
    for ln in body.splitlines():   # «строка <таб> файл <таб> сколько мест <таб> тип» или «@снять <таб> файл»
        ln, *about = ln.split("\t")
        ln = ln.strip()
        if ln in ("@цены", "@проценты"):
            save_settings(d, {"prices" if ln == "@цены" else "percents": bool(about) and about[0] == "да"})
            turned += 1
        elif ln == "@снять":
            drop |= {x for x, (f, *_) in notes.items() if about and f == about[0]}
        elif ln.startswith(("-=", "-~")):
            drop.add(ln[1:])
        elif ln:
            said[ln] = about
    # последнее решение главнее и для отметок «только здесь»: то же слово наоборот снимает прежнюю
    word = lambda x: " ".join(yo(x.partition(";ИЗ;")[0]).split())
    news = [(x, engine.scoped(x)) for x in said]
    for ln in old.splitlines():
        r = engine.scoped(ln) if ln.startswith("~") else None
        for x, q in news if r else ():
            if q and q["file"] == r["file"] and word(q["word"]) == word(r["word"]) and (q["type"] == "НЕТ") != (r["type"] == "НЕТ") and (not q["here"] or q["here"] == r["here"] and (q["left"], q["right"], q["n"]) == (r["left"], r["right"], r["n"])) \
                    or not q and x[0] not in "=~" and word(x.lstrip("-–—").partition(";")[0]) == word(r["word"]) and (x[0] in "-–—") != (r["type"] == "НЕТ"):
                drop.add(ln.strip())
    drop -= said.keys()
    old = "".join(ln for ln in old.splitlines(True) if ln.strip() not in drop)
    gone = sum(ln.strip() in drop for ln in was.splitlines())
    have = {ln.strip() for ln in old.splitlines()}
    fresh = [ln for ln in said if ln not in have]
    if fresh:
        # последнее решение человека главнее: «-слово» отменяет «слово;ТИП», и наоборот
        key = lambda ln: ln.lower() if ";ИЗ;" in ln or ln[0] in "=~" else ln.lstrip("-–—").partition(";")[0].strip().lower()
        new = {key(ln): ln[0] in "-–—" for ln in fresh}
        keep = [ln for ln in old.splitlines() if not ln.strip() or ln.startswith("#") or new.get(key(ln.strip()), ln.strip()[0] in "-–—") == (ln.strip()[0] in "-–—")]
        # слово снова прячут: открытая раньше часть, где оно стояло, закрывается
        hide = [re.compile(r"(?<!\w)" + re.escape(k) + r"(?!\w)") for k, shown in new.items() if not shown and k and k[0] not in "=~"]
        keep = [ln for ln in keep if ";ИЗ;" not in ln or not any(h.search(ln.partition(";ИЗ;")[0].lower()) for h in hide)]
        old = "\n".join([*keep, *fresh])
    if fresh or gone:
        (d / DICT).write_text(old.rstrip("\n") + "\n", "utf-8")
        left = {ln.strip() for ln in old.splitlines()}
        notes.update({ln: [about[0], int(about[1]) if about[1].isdigit() else 0, about[2]] for ln, about in said.items() if len(about) == 3 and ln in fresh})
        (d / KEY).mkdir(parents=True, exist_ok=True)
        (d / KEY / "edits.json").write_text(json.dumps({k: x for k, x in notes.items() if k in left}, ensure_ascii=False), "utf-8")
    return len(fresh) + gone + turned


def edits(d):
    """Правки человека: строка словаря -> [из какого файла, сколько мест, тип]. В строках имена, поэтому лежит в сейфе."""
    p = d / KEY / "edits.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def apply(name):
    """Кнопка «СПРЯТАТЬ»: всё, что человек раньше делал руками и через чат."""
    d = client_dir(name)
    if not d.exists():
        print("Такого клиента нет. Сначала: gate.py new <код>")
        return 2
    text, clear = clipboard()
    n = accept(d, name, text)
    if n is None:
        print("Новых отметок в буфере нет, прячу по тому, что уже записано.")
    else:
        clear()   # в отметках бывают имена: в буфере им оставаться незачем
        print(f"Отметки со страницы приняты, изменений: {n}.")
    return mask(name)


def seen(d, new=()):
    """Отпечатки прочитанных кусков и ответов: {отпечаток}. Слов там нет."""
    p = d / KEY / "seen.json"
    old = live.fingerprints(json.loads(p.read_text("utf-8"))) if p.exists() else set()
    if not set(new) <= old:
        old |= set(new)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(sorted(old)), "utf-8")
    return old


def lacks_models(d):
    return not pii.ready() and bool(settings(d).get("firms") or settings(d).get("deep") or any(p.suffix.lower() == ".pdf" or p.suffix.lower() in formats.PHOTO for p in files(d / IN)))


def files_or_none(d):
    return files(d) if d.exists() else []


def opened(text):
    """Слова, которые человек сам велел оставить видимыми."""
    out = set()
    for ln in text.splitlines():
        ln = ln.split("\t")[0].strip()
        r = engine.scoped(ln) if ln.startswith("~") else None
        if r and r["type"] == "НЕТ" or ln[:1] in ("-", "–", "—") and ln[1:2] not in ("=", "~"):
            out |= {w.lower() for w in WORDS.findall((r["word"] if r else ln[1:]).partition(";ИЗ;")[0])}
    return out


def appeared(before, after, opened):
    """Файлы, где стало видно то, чего человек не видел и сам не открывал."""
    return {f for f, c in after.items() if f not in before or any(n > before[f].get(w, 0) and w not in opened for w, n in c.items())}


def idle(before, after, text):
    """Отметки «спрятать», после которых ни одно их слово не спряталось: человек должен об этом узнать."""
    out = []
    for ln in text.splitlines():
        ln = ln.split("\t")[0].strip()
        r = engine.scoped(ln) if ln.startswith("~") else None
        if not ln or ln[0] in "#-–—=@[+" or ln[0] == "~" and (not r or r["type"] == "НЕТ"):
            continue
        word = r["word"] if r else ln.partition(";")[0]
        ws = {w.lower() for w in WORDS.findall(word)}
        seen_ = [(w, before[f].get(w, 0), after.get(f, {}).get(w, 0)) for f in before for w in ws if not r or f == r["file"]]
        if any(was for _, was, _ in seen_) and all(now >= was for _, was, now in seen_):
            out.append(word)
    return out


def parts(html):
    """Страница -> {файл: отпечатки его кусков}, {отпечаток вопроса: номера файлов}."""
    files = {}
    for m in re.finditer(r"<div class='file fold' id=f(\d+) data-f=\"[^\"]*\">(.*?)(?=<div class='file fold' id=f|<aside>)", html, re.S):
        files[int(m[1])] = set(re.findall(r"<article class='step[^']*' data-h=(\w+)>", m[2]))
    return files, {m[1]: {int(x) for x in m[2].split(",")} for m in re.finditer(r"<div class=q2 data-i=(\w+) data-o=\w+ data-f=\"([\d,]+)\">", html)}


def finish(name, text, marks, done, stamp):
    """Ответы со страницы: записать, спрятать заново и, если человек закончил и ничего нового не открылось, отдать копию ИИ."""
    d = client_dir(name)
    with lock.hold(d / KEY / LOCK):
        html = (d / PAGE).read_text("utf-8")
        if f"STAMP={json.dumps(stamp)};" not in html:
            return {"state": "again", "note": "Пока страница была открыта, документы спрятали заново. Ответы не записаны: посмотрите обновлённую страницу."}
        known = seen(d, marks)
        files, asks = parts(html)
        full = all(x <= known for x in files.values())
        before = json.loads((d / KEY / "visible.json").read_text("utf-8"))
        text = text if text and accept(d, name, text) else ""
        fresh, same = set(), ""
        if text or not files_or_none(d / KEY / "pending"):
            if mask(name):
                return {"state": "again", "note": "Не все файлы удалось обработать. Причина в окне программы."}
            after = json.loads((d / KEY / "visible.json").read_text("utf-8"))
            fresh = appeared(before, after, opened(text))
            if lost := idle(before, after, text):   # эту строку видит только человек: она уходит на страницу, в окно программы не печатается
                same = " Не получилось спрятать: " + ", ".join(f"«{x}»" for x in lost[:5]) + (f" и ещё {len(lost) - 5}" if len(lost) > 5 else "") + ". Отметьте эти слова по одному."
            files, asks = parts((d / PAGE).read_text("utf-8"))
            if done and full:   # где новое не открылось, человек уже видел всё, что видно сейчас
                calm = {i for i, f in enumerate(after) if f not in fresh}
                known = seen(d, set().union(*(files.get(i, set()) for i in calm)) | {q for q, where in asks.items() if where <= calm})
        rest = sum(len(x - known) for x in files.values())
        if not done:
            return {"state": "again", "note": "Ответы применены." + (f" Осталось прочитать: {rest}." if rest else "") + same}
        if same:
            return {"state": "again", "note": "Ответы применены." + same}
        if rest or asks.keys() - known:
            return {"state": "again", "note": "Ответы применены. Открылось то, чего вы ещё не видели: прочитайте отмеченное и нажмите «Готово»." if fresh else "Проверено не всё: прочитайте оставшееся и нажмите «Готово»."}
        if approve(name):
            mask(name)
            return {"state": "again", "note": "Файлы клиента изменились, пока вы читали. Посмотрите обновлённую страницу."}
        log(d, "проверку закончил человек на странице")
        return {"state": "ok", "files": len(copies(d))}


def review(name, opener=None):
    """Страница проверки с кнопкой «Готово». Запускает только человек: агент сам себе «можно» не скажет."""
    d = client_dir(name)
    if not (d / PAGE).exists() or not (d / KEY / "visible.json").exists():
        print("Страницы проверки ещё нет или её делала прежняя версия. Дважды нажмите «СПРЯТАТЬ» в папке клиента.")
        return 1
    if not safe.human():
        raise safe.Refuse(f"Проверяет человек: двойной щелчок по «{BUTTON}» в папке клиента.")

    def show():
        return re.sub(r"(?m)^const SEEN=\[.*\];$", lambda m: "const SEEN=" + json.dumps(sorted(seen(d))) + ";", (d / PAGE).read_text("utf-8"), count=1)
    res = live.run(name, d / KEY / "Открыть проверку.html", show, lambda x: seen(d, x), lambda *a: finish(name, *a), opener)
    print(f"Готово: чистая копия открыта для ИИ, файлов {res['files']}. Напишите агенту в чат: «{name} проверен, можно работать»." if res else "Проверка не закончена, для ИИ ничего не открыто. Прочитанное запомнилось.")
    return 0


def shortcut():
    """Ярлык «Данные клиентов» на рабочем столе."""
    link = Path.home() / "Desktop" / "Данные клиентов.lnk"
    if os.environ.get("PDGATE_ROOT") or link.exists() or os.name != "nt" or not local().get("shortcut"):
        return
    ps = f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{link}');$s.TargetPath='{root() / 'clients'}';$s.Save()"
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=30)


def read_people(d):
    """Списки сотрудников и клиентов: берём колонки с ФИО, а в простом списке каждую строку."""
    out = []

    def fn(segs):
        for s, h in segs:
            if h == formats.HEAD or (h and (NOT_HEAD.search(h) or not FIO_HEAD.search(h))):
                continue
            for ln in s.splitlines():
                ws = re.findall(r"[А-ЯЁ][А-Яа-яЁё-]+", ln)
                if 1 <= len(ws) <= 4 and not re.search(r"\d|@", ln):
                    out.append(" ".join(ws))
        return [s for s, _ in segs], [[] for _ in segs]

    bad = 0
    tmp = d / KEY / "_people.tmp"
    for f in files(d / PEOPLE):
        try:
            formats.process(f, tmp, fn)
        except Exception:
            bad += 1
    if tmp.exists():
        tmp.unlink()
    return out, bad


def next_base():
    """У каждого клиента своя тысяча номеров: с чужим ключом имена не подставятся."""
    used = [0]
    for k in (root() / "clients").glob(f"*/{KEY}/key.json"):
        used.append(json.loads(k.read_text("utf-8")).get("base", 0) + 1000 * (sum(map(len, json.loads(k.read_text("utf-8"))["items"].values())) // 1000))
    return max(used) + 1000


def vault_people(v):
    return [" ".join(x for x in (it["who"].get(k) for k in "ФИО") if x) for it in v.items.get("ФИО", {}).values() if it.get("who")]


def load_columns(path):
    """Колонки.txt -> {таблица: {колонка: открыта}}. Всё непонятное считается закрытым."""
    out, cur = {}, None
    for ln in path.read_text("utf-8-sig").splitlines() if path.exists() else []:
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        if ln.startswith("[") and ln.endswith("]"):
            cur = out.setdefault(ln[1:-1], {})
        elif cur is not None:
            cur[ln.lstrip("+-–— ").strip()] = ln.startswith("+")
    return out


def columns_text(marks):
    return COLS_HELP + "".join(f"\n[{t}]\n" + "".join(f"{'+' if on else '-'} {c}\n" for c, on in m.items()) for t, m in marks.items())


def process_all(d, open_all=False, pend=None):
    """Все файлы папки приёма. -> (готовое, ключ, сводка)."""
    words = engine.load_dict(d / DICT) if (d / DICT).exists() else []
    listed, bad_lists = read_people(d)
    chosen = [w for w, t in words if t == "ФИО"]
    listed += chosen
    # имя из нескольких слов, отмеченное вместе, прячем одной меткой
    words = [(w, t) for w, t in words if t != "ФИО" or len(w.split()) > 1]
    scoped = engine.load_scoped(d / DICT) if (d / DICT).exists() else []
    # слово из словаря выбрал человек: прячем и строчными, даже если оно обычное («мельник»)
    base = engine.people_forms(listed) | {"!" + f for f in engine.people_forms(chosen)}
    opt = settings(d)
    ocr.gentle()
    formats.MONEY = opt.get("prices", False)
    formats.CACHE = d / KEY / "cache"
    formats.USED.clear()
    pend = pend or d / KEY / "pending"
    pend.mkdir(parents=True, exist_ok=True)
    key = d / KEY / "key.json"
    if key.exists():
        v = Vault(key)
    else:   # два новых клиента сразу не должны получить одну тысячу номеров
        with lock.hold(root() / "clients" / ".lock", wait=True):
            v = Vault(key, next_base())
            v.save()
    lost = v.join(engine.load_same(d / DICT) if (d / DICT).exists() else [])
    marks = load_columns(d / COLS)
    # первый проход собирает людей со всех файлов, второй прячет их везде
    for turn in (1, 2):
        # черновой ключ: люди первого прохода попадут в настоящий сразу полными именами
        vault = v if turn == 2 else copy.deepcopy(v)
        if turn == 2:
            v.seed([it["who"] for it in draft.items.get("ФИО", {}).values() if it.get("who")])
        draft = vault
        forms = base | engine.people_forms(vault_people(v))
        used, good, skipped, failed, missed, tables, troubles = set(), [], Counter(), 0, [], {}, []
        for old in files(pend):   # копия первого прохода неполная, она не должна дожить до проверки
            old.unlink()
        todo = files(d / IN)
        for i, f in enumerate(todo, 1):
            if turn == 1 and len(todo) > 1:
                print(f"Читаю файл {i} из {len(todo)}", flush=True)
            if f.suffix.lower() not in formats.SUPPORTED:
                skipped[f.suffix.lower() or "без расширения"] += 1
                missed.append((f.name, "формат не поддерживается"))
                troubles.append((i, trouble(formats.Unsupported(f.suffix.lower()))))
                continue

            def cols(sheet, columns, f=f):
                if open_all:
                    return
                t = re.sub(r"[\[\]]", "", f"{f.relative_to(d / IN).as_posix()} / {sheet}")
                names = [c.name for c in columns]
                if t not in marks:   # новая выгрузка с теми же колонками наследует отметки
                    same = next((m for m in marks.values() if list(m) == names), {})
                    marks[t] = {n: same.get(n, False) for n in names}
                marks[t] = {n: marks[t].get(n, False) for n in names}
                for c in columns:
                    c.hide = not marks[t][c.name]
                tables[t] = columns

            box, rel = {}, f.relative_to(d / IN).as_posix()
            extra = {"prices": opt.get("prices", False), "percents": opt.get("percents", False), "local": [r for r in scoped if r["file"] == rel]}
            try:
                dst, st, warn, rev = cli.mask_file(f, pend, vault, words, used, forms, box, cols, opt.get("firms", False), opt.get("deep", False), opt.get("strict", False), extra)
                box["links"] = extra.get("links", [])
                good.append((f, dst, st, warn, rev, box))
            except Exception as e:
                if os.environ.get("PDGATE_DEBUG"):   # только для стенда на выдуманных данных
                    raise
                failed += 1
                missed.append((f.name, trouble(e)))
                troubles.append((i, trouble(e)))
        if turn == 1 and tables and load_columns(d / COLS) != marks:
            (d / COLS).write_text(columns_text(marks), "utf-8")
    sums = [f"{dst.name}\n" + "\n".join("  " + x for x in b["links"]) for _, dst, _, _, _, b in good if b["links"]]
    if sums:
        (pend / SUMS).write_text(SUMS_HELP + "\n\n".join(sums) + "\n", "utf-8")
    v.save()
    for old in formats.CACHE.glob("*") if formats.CACHE.exists() else []:   # файл убрали из приёма: его страницы тоже не храним
        if old.name not in formats.USED:
            old.unlink()
    (d / KEY / "names.json").write_text(json.dumps({dst.name: f.relative_to(d / IN).as_posix() for f, dst, *_ in good}, ensure_ascii=False), "utf-8")
    back.keep_key(d, KEY)
    return good, v, {"skipped": skipped, "failed": failed, "missed": missed, "tables": tables, "listed": len(listed), "bad_lists": bad_lists,
                     "number": {f: i for i, f in enumerate(todo, 1)}, "troubles": troubles, "lost": lost}


def mask(name):
    d = client_dir(name)
    if not d.exists():
        print("Такого клиента нет. Сначала: gate.py new <код>")
        return 2
    if not files(d / IN):
        print(f"Папка приёма пустая. Дальше человек: положить файлы в {d / IN}")
        return 1
    old = (d / DICT).read_text("utf-8-sig") if (d / DICT).exists() else ""
    if old.startswith(OLD_DICT):   # подсказка в начале файла стала понятнее, записи человека остаются
        (d / DICT).write_text(DICT_HELP + old[len(OLD_DICT):], "utf-8")
    button(d, name)
    good, _, info = process_all(d)
    total = Counter()
    n_rev = 0
    for f, _, st, warn, rev, _ in good:
        i = info["number"][f]
        total.update(st)
        n_rev += len(rev)
        print(f"Файл {i}: " + (", ".join(f"{k} {c}" for k, c in sorted(st.items())) or "данных не найдено") + f"; сомнительных {len(rev)}")
        for w in warn:
            print(f"   внимание: {w}")
    for i, why in info["troubles"]:
        print(f"Файл {i}: НЕ ОБРАБОТАН, {why}")
    (d / PAGE).write_text(page(name, good, info["missed"], info["tables"], DICT, COLS_HELP, d / IN, Counter(f for f, *_ in edits(d).values() if f),
                                 [ln.strip() for ln in (d / DICT).read_text("utf-8-sig").splitlines() if ln[:1] in ("=", "~")] if (d / DICT).exists() else [], settings(d), seen(d), secrets.token_hex(8)), "utf-8")
    (d / KEY / "visible.json").write_text(json.dumps(visible(good), ensure_ascii=False), "utf-8")
    (d / KEY / "count.json").write_text(json.dumps(total, ensure_ascii=False), "utf-8")
    log(d, f"спрятано: файлов {len(good)}, мест {sum(total.values())}, сомнительных {n_rev}")
    print(f"Итого: файлов {len(good)}, спрятано мест {sum(total.values())}, сомнительных {n_rev}, людей из списков {info['listed']}.")
    if info["tables"]:
        cs = [c for t in info["tables"].values() for c in t]
        print(f"Таблиц {len(info['tables'])}, колонок {len(cs)}: открыто {sum(not c.hide for c in cs)}, закрыто целиком {sum(c.hide for c in cs)}. "
              f"Открывает колонки человек: отмечает на странице проверки и сохраняет в «{COLS}».")
    if info["troubles"]:
        print(f"Не обработано файлов: {len(info['troubles'])} из {len(info['number'])}, номера и причины выше.")
    if info["lost"]:
        print(f"Связок «одно лицо», которые больше не подходят к ключу: {info['lost']}. Соедините метки на странице заново.")
    if info["bad_lists"]:
        print(f"Не удалось прочитать списков людей: {info['bad_lists']}. Имена из них не прячутся.")
    if files_or_none(d / CLEAN):
        print("Прежняя чистая копия остаётся открытой, пока человек не закончит новую проверку. Если в ней что-то пропущено, не читайте её.")
    if lacks_models(d):
        print("Модели не скачаны: PDF, сканы, фото и названия компаний обработаны хуже или пропущены. Выполните: python get_models.py")
    print("Чистая копия закрыта до проверки. Дальше человек открывает «Проверка.html», читает и пишет «можно " + name + "». Или дважды нажимает «СПРЯТАТЬ» и в конце «Готово»: тогда писать ничего не нужно.")
    return 0 if good else 1


def approve(name):
    d = client_dir(name)
    if absent(d):
        return 2
    pend = files(d / KEY / "pending") if (d / KEY / "pending").exists() else []
    if not pend:
        print("Нет файлов, ожидающих проверки. " + ("Чистые копии уже открыты." if files_or_none(d / CLEAN) else f"Сначала спрятать: python gate.py mask {name}"))
        return 1
    if max(p.stat().st_mtime for p in [*files(d / IN), d / DICT, *([d / COLS] if (d / COLS).exists() else []), *files(d / PEOPLE)]) > min(p.stat().st_mtime for p in pend):
        print("После проверки менялись файлы, списки, словарь или колонки. Нужно спрятать заново: gate.py mask " + name)
        return 1
    for old in files(d / CLEAN):
        old.unlink()
    for p in pend:
        os.replace(p, d / CLEAN / p.name)
        print(d / CLEAN / p.name)
    plain(name)
    log(d, f"открыто для ИИ после проверки: файлов {len(pend)}")
    return 0


def restore(name, paths, base=None):
    """Вернуть настоящие данные. Файл с любой неясной меткой в 3_out не попадает."""
    d = client_dir(name)
    key = d / KEY / "key.json"
    if absent(d):
        return 2
    if not key.exists():
        print("У этого клиента ещё нет ключа: данные ни разу не прятали.")
        return 1
    if not paths:
        paths = choose_files()
        if not paths:
            print("Файл не выбран, ничего не сделано.")
            return 1
    if base:
        base = Path(base).name
        near = [p.name for p in copies(d) if base in (p.name, p.stem, p.stem.removesuffix(".masked"))]
        if len(near) != 1:
            print("Чистой копии с таким именем нет. Имя для --base берётся из папки 2_clean целиком, вместе с расширением.")
            return 1
        base = near[0]
    back.keep_key(d, KEY)
    v, bad, done = Vault(key), 0, []
    known, tmp, seen = back.names(d, KEY), d / KEY / "build", {}
    formats.MONEY = settings(d).get("prices", False)
    formats.CACHE = d / KEY / "cache"
    ocr.gentle()
    for i, p in enumerate(map(Path, paths), 1):
        try:
            ref = Path(base).name if base else p.name
            src = d / IN / known[ref] if ref in known else None
            if base:
                was, now = back.marks_of(d / CLEAN / ref), back.marks_of(p)
                for title, x in (("есть в исходном, нет в новом", was.keys() - now.keys()), ("есть в новом, нет в исходном", now.keys() - was.keys())):
                    print(f"Файл {i}: {title}: " + (", ".join(sorted(x)) or "нет"))
                again = [f"{k} {was[k]} и {now[k]}" for k in sorted(was.keys() & now.keys()) if was[k] != now[k]]
                if again:
                    print(f"Файл {i}: встречается другое число раз (в исходном и в новом), само по себе не ошибка: " + ", ".join(again))
            if base not in seen:   # с чем сверять стороны: названный исходный договор или все чистые копии
                seen[base] = back.compare_with([d / CLEAN / ref] if base else [x for x in copies(d) if x.suffix in (".docx", ".md", ".txt")])
            dst, journal, wrong, warn = back.build(p, tmp, v, src if src and src.exists() and src.suffix.lower() == ".docx" else None, seen[base])
            if wrong:
                bad += 1
                print(f"Файл {i}: НЕ СОБРАН, в 3_out ничего не положено. Исправить в исходном файле с метками:")
                for (why, what), n in Counter(wrong).items():
                    print(f"   {why}: {what} ×{n}" if what else f"   {why}")
                    if why == "неизвестная":
                        print("      такой метки нет в ключе: проверьте номер и тот ли клиент")
                continue
            if not journal and not MARK.search(back.fname.marked(p.stem)):
                bad += 1
                dst.unlink(missing_ok=True)
                print(f"Файл {i}: меток в нём нет, вставлять нечего. Проверьте, тот ли это файл.")
                continue
            (d / OUT).mkdir(exist_ok=True)
            final, k = d / OUT / dst.name, 2
            while final.exists():   # прежнюю версию человек мог уже поправить
                final = d / OUT / f"{dst.stem} ({k}){dst.suffix}"
                k += 1
            shutil.move(str(dst), final)
            done.append((final.name, journal, warn))
            named = MARK.search(back.fname.marked(p.stem))   # в названии были метки: теперь там настоящие данные, не показываем
            print(f"Файл {i}: готовый документ лежит в {d / OUT}" + (", название содержит личные данные и здесь не показано." if named else f", название: {final.name}"))
            how = Counter(r["how"] for r in journal)
            print(f"Файл {i}: собран, вставлено {len(journal)}: " + ", ".join(f"{k} {c}" for k, c in how.items()) + ". Записанный файл прочитан заново, совпал.")
            for m, h in sorted({(r["mark"], r["how"]) for r in journal if r["how"] != "дословно"}):
                print(f"   проверить падеж: {m} ({h})")
            for m, s in sorted({(r["mark"], r["swap"]) for r in journal if r["swap"]}):
                print(f"   язык не тот: {m}, вместо неё подходит {s}")
            for m, x in dict.fromkeys((r["mark"], r["side"]) for r in journal if r["side"]):
                print(f"   та ли сторона: {m}, {back.side_text(x)}")
            for w in warn:
                print(f"   внимание: {w}")
            log(d, f"имена возвращены в готовый файл, мест {len(journal)}, не дословно {len(journal) - how['дословно']}")
        except Exception as e:
            if os.environ.get("PDGATE_DEBUG"):
                raise
            bad += 1
            print(f"Файл {i}: НЕ ОБРАБОТАН, {trouble(e)}")
    if done:
        look = []
        text, st = back.report(name, done, back.Sources(files(d / IN)), look)
        (d / back.PAGE).write_text(text, "utf-8")
        print(f"Значений для сверки {st['всего']}, из них требуют внимания {st['внимание']}, спорных по сторонам {st['стороны']}.")
        for nd, n, mark, why in look[:40]:
            print(f"   документ {nd}, строка {n}: {mark}, {why}")
        print(f"Дальше человек: сверить {d / back.PAGE}, потом прочитать сам документ.")
        if not os.environ.get("PDGATE_ROOT"):
            browser.open_page((d / back.PAGE).as_uri())
    return 1 if bad else 0


def second(name, path, base=None):
    """Задание второму ИИ: договор и новый документ с метками, чтобы свежий помощник поискал перепутанные стороны."""
    d, p = client_dir(name), Path(path)
    if absent(d):
        return 2
    if not p.is_file():
        print("Такого файла нет, проверьте путь.")
        return 2
    if root().resolve() in p.resolve().parents and (d / CLEAN).resolve() not in p.resolve().parents:
        print("В этой папке лежат настоящие данные. Нужен файл с метками, из которого документ ещё не собирали.")
        return 2
    near = [x for x in copies(d) if x.suffix in (".docx", ".md", ".txt") and (not base or Path(base).name in (x.name, x.stem, x.stem.removesuffix(".masked")))]
    if len(near) != 1:
        print("Укажите исходный договор: --base <имя чистой копии из папки 2_clean>." if near else "Чистой копии договора нет. Сначала спрятать и проверить, потом сверять стороны.")
        return 1
    lines = back.flat(p)
    if not any(MARK.search(x) for x in lines):
        print("В файле нет меток, сверять нечего.")
        return 1
    task = (Path(__file__).with_name("data") / "sides_task.md").read_text("utf-8")
    out = p.with_name(p.stem + ".стороны.md")
    out.write_text(f"{task}\n########## ДОГОВОР\n" + "\n".join(back.flat(near[0])) + "\n\n===== НОВЫЙ ДОКУМЕНТ Д1\n" + "\n".join(f"{i}| {x}" for i, x in enumerate(lines, 1)) + "\n", "utf-8")
    print(f"Задание готово: {out}\nДайте его свежему помощнику без этого разговора: «прочитай файл и выполни задание». Внутри только метки. Найденное проверьте по договору, решает человек.")
    return 0


def check(name):
    """Возвращаем имена в чистые копии и сравниваем с исходниками дословно. Чистые копии не меняются."""
    d = client_dir(name)
    if absent(d):
        return 2
    if not files(d / CLEAN):
        print("Открытых чистых копий нет, проверять нечего.")
        return 1
    ocr.gentle()
    formats.CACHE = d / KEY / "cache"
    tmp = d / KEY / "build"
    tmp.mkdir(parents=True, exist_ok=True)
    if not back.names(d, KEY):   # копии открыты прежней версией: узнаём, какая из какого файла
        process_all(d, pend=tmp / "names")
    v, known = Vault(d / KEY / "key.json"), back.names(d, KEY)
    ok = places = 0
    todo = copies(d)
    for i, p in enumerate(todo, 1):
        src = d / IN / known.get(p.name, "?")
        if not known.get(p.name) or not src.exists():
            print(f"Файл {i}: исходника нет, сверить не с чем.")
            continue
        n, diff = back.same_as_original(p, src, v, tmp)
        places += n
        ok += not diff
        print(f"Файл {i}: меток {n}, " + ("совпал с исходником дословно" if not diff else f"НЕ СОВПАЛ, расхождений {diff}"))
    print(f"Обратная сборка: дословно совпало {ok} из {len(todo)}, меток {places}.")
    return 0 if ok == len(todo) else 1


def rename(name):
    """Спрятать лишние слова в названиях уже открытых копий. Содержимое и ключ меток не меняются, видно становится только меньше."""
    d = client_dir(name)
    if absent(d):
        return 2
    v, known, n, used = Vault(d / KEY / "key.json"), back.names(d, KEY), 0, set()
    v.join(engine.load_same(d / DICT) if (d / DICT).exists() else [])
    twins = {p.name for p in files(d / CLEAN) if p.name.endswith(".docx.txt")}
    todo = copies(d)
    used.update(d / CLEAN / p.name for p in todo)
    for p in todo:
        stem = p.name[:-len(p.suffix)].removesuffix(".masked")
        new = fname.flat(fname.hide(stem, v))
        if new == stem:
            continue
        dst = cli._free(d / CLEAN / f"{new}.masked{p.suffix}", used)
        p.rename(dst)
        if p.name + ".txt" in twins:
            (d / CLEAN / (p.name + ".txt")).rename(d / CLEAN / (dst.name + ".txt"))
        if p.name in known:
            known[dst.name] = known.pop(p.name)
        n += 1
    v.save()
    (d / KEY / "names.json").write_text(json.dumps(known, ensure_ascii=False), "utf-8")
    back.keep_key(d, KEY)
    log(d, f"в названиях чистых копий спрятаны лишние слова: {n}")
    print(f"Переименовано копий: {n} из {len(todo)}.")
    return 0


def plain(name):
    """Чистые копии Word ещё и текстом рядом: так их может прочитать ИИ. Берём только уже открытое человеком."""
    d, n = client_dir(name), 0
    if absent(d):
        return 2
    for p in files(d / CLEAN):
        if p.suffix.lower() == ".docx":
            tmp = d / KEY / "build" / p.name
            tmp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, tmp)
            (d / CLEAN / (p.name + ".txt")).write_text("\n".join(back.texts(tmp)), "utf-8")
            tmp.unlink()
            n += 1
    print(f"Текстовых копий: {n}.")
    return 0


def stats(name):
    """Точность на настоящих документах по правкам человека. Только числа и типы."""
    d = client_dir(name)
    if absent(d):
        return 2
    p = d / KEY / "count.json"
    if not p.exists():
        print("Данные ещё не прятали, считать нечего.")
        return 1
    hid, shown, unknown = Counter(), Counter(), 0
    notes = edits(d)
    for ln, (_, n, t) in notes.items():
        r = engine.scoped(ln) if ln[0] == "~" else None
        (shown if ln[0] in "-–—" or r and r["type"] == "НЕТ" else hid)[t or "без типа"] += n
    if (d / DICT).exists():
        unknown = sum(ln.strip()[0] not in "#=" and ln.strip() not in notes for ln in (d / DICT).read_text("utf-8-sig").splitlines() if ln.strip())
    total, by = sum(json.loads(p.read_text("utf-8")).values()), lambda c: ", ".join(f"{k} {n}" for k, n in c.most_common()) or "нет"
    print(f"Спрятано сейчас мест: {total}.\nЧеловек спрятал сам: {sum(hid.values())} ({by(hid)}).\nЧеловек открыл лишнее: {sum(shown.values())} ({by(shown)}).")
    if unknown:
        print(f"Строк словаря без счёта (вписаны руками или до этой версии): {unknown}. Доля не считается, она была бы завышена.")
    elif total:
        print(f"Программа нашла сама примерно {100 * max(0, total - sum(hid.values())) / total:.1f}% спрятанного. Чего не заметил и человек, здесь не видно.")
    return 0


def after(d):
    """Что с проектом и чей следующий шаг. Имён файлов и данных в ответе нет."""
    name, src, pend, ready, out = d.name, files_or_none(d / IN), [p for p in files_or_none(d / KEY / "pending") if p.name != SUMS], copies(d) if (d / CLEAN).exists() else [], files_or_none(d / OUT)
    have = f"Файлов в приёме {len(src)}, ждут проверки {len(pend)}, открыто для ИИ {len(ready)}, готовых документов {len(out)}."
    if not src:
        return have, [f"Человек: положить файлы в {d / IN}", f"Потом: python gate.py next {name}"]
    page = (d / PAGE).stat().st_mtime if (d / PAGE).exists() else 0
    # у скопированного файла время правки старое, а время появления новое
    fresh = sum(max(p.stat().st_mtime, p.stat().st_ctime) > page for p in [*src, *files_or_none(d / PEOPLE)]) if page else 0
    go = [f"Человек: дважды нажать «СПРЯТАТЬ» в {d}, прочитать страницу и нажать «Готово: отдать ИИ»" if os.name == "nt" else f"Человек, в своём терминале: python gate.py apply {name}, прочитать страницу и нажать «Готово: отдать ИИ»"]
    if not page:
        return have + " Данные ещё не прятали.", go
    if fresh:
        return have + f" После последней проверки добавлено или изменено файлов: {fresh}.", go
    if pend:
        return have + " Человек ещё не закончил проверку.", go + [f"Или человек читает «{PAGE}» и пишет «можно», потом агент: python gate.py approve {name}"]
    if not ready:
        return have + " Чистых копий нет.", go
    todo = [f"Агент: работать с файлами из {d / CLEAN}, ответ с метками сохранить вне папки данных",
            f"Агент, если это договор: python gate.py sides {name} <файл с метками> --base <имя файла из 2_clean>",
            f"Агент: python gate.py restore {name} <файл с метками> --base <имя файла из 2_clean>"]
    if out:
        return have + " Последний документ собран.", [f"Человек: сверить {d / back.PAGE}, прочитать готовый документ в {d / OUT} и отправить самому", "Нужен ещё один документ: " + todo[0][0].lower() + todo[0][1:] + ", потом sides и restore, как раньше"]
    return have, todo


def following(name=None):
    """Команда next: первое, что стоит запустить тому, кто видит программу впервые."""
    base = root() / "clients"
    if name and absent(client_dir(name)):
        return 2
    if not base.exists():
        print("Папка для данных ещё не выбрана.\n  1. Агент или человек: python gate.py setup\n  2. Потом: python gate.py new proekt-1 (код латиницей, без имени клиента; для договоров добавить --strict)")
        return 0
    ds = [d for d in sorted(base.iterdir()) if d.is_dir() and name in (None, d.name)]
    if not ds:
        print("Проектов пока нет.\n  1. python gate.py new proekt-1 (код латиницей, без имени клиента; для договоров добавить --strict)")
    for d in ds:
        have, todo = after(d)
        print(f"{d.name}. {have}\n" + "\n".join(f"  {i}. {x}" for i, x in enumerate(todo, 1)))
    if any(lacks_models(d) for d in ds):
        print("Модели для PDF, сканов, фото и названий компаний не скачаны, без них пропусков больше: python get_models.py (около 1 ГБ, один раз), потом спрятать заново.")
    print("Памятка для ИИ-агента: AGENTS.md. Ответы на вопросы: FAQ.md.")
    return 0


def status(name=None):
    base = root() / "clients"
    if name and absent(client_dir(name)):
        return 2
    if not base.exists() or not any(x.is_dir() for x in base.iterdir()):
        print("Клиентов пока нет. Сначала: gate.py new <код>")
    for d in sorted(base.iterdir()) if base.exists() else []:
        if d.is_dir() and name in (None, d.name):
            pend = d / KEY / "pending"
            print(f"{d.name}: принято {len(files(d / IN))}, ждут проверки {sum(p.name != SUMS for p in files(pend)) if pend.exists() else 0}, "
                  f"открыто для ИИ {len(copies(d))}, готово {len(files(d / OUT))}")
    return 0


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="gate.py", description="Шлюз данных клиента")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="выбрать папку для данных: один раз, до начала работы")
    s.add_argument("folder", nargs="?", help="по умолчанию pd-gate-data в домашней папке")
    s.add_argument("--shortcut", action="store_true", help="ярлык «Данные клиентов» на рабочем столе (Windows)")
    for c, h in (("new", "создать папку клиента"), ("mask", "спрятать данные во всех принятых файлах"), ("apply", "забрать отметки страницы из буфера и спрятать заново"), ("review", "открыть страницу проверки с кнопкой «Готово»"), ("approve", "открыть чистую копию ИИ (после «можно»)")):
        q = sub.add_parser(c, help=h)
        q.add_argument("client")
        if c == "new":
            q.add_argument("--firms", action="store_true", help="прятать и названия компаний")
            q.add_argument("--prices", action="store_true", help="прятать суммы, ИИ получит только связи между ними")
            q.add_argument("--strict", action="store_true", help="строгий режим: прятать каждое незнакомое слово с большой буквы и длинный номер")
    r = sub.add_parser("restore", help="вернуть имена в готовый файл")
    r.add_argument("client")
    r.add_argument("files", nargs="*", help="без них откроется окно выбора")
    r.add_argument("--base", help="чистая копия, из которой сделан документ: сравнить наборы меток")
    q = sub.add_parser("sides", help="задание второму ИИ: не перепутаны ли стороны в документе с метками")
    q.add_argument("client")
    q.add_argument("file")
    q.add_argument("--base", help="чистая копия договора, по которому сделан документ")
    sub.add_parser("check", help="собрать чистые копии обратно и сравнить с исходниками").add_argument("client")
    sub.add_parser("rename", help="спрятать лишнее в названиях открытых копий").add_argument("client")
    sub.add_parser("plain", help="текстовые копии открытых Word").add_argument("client")
    t = sub.add_parser("take", help="переложить файлы в папку приёма, не открывая")
    t.add_argument("client")
    t.add_argument("files", nargs="+")
    sub.add_parser("stats", help="сколько мест программа нашла сама, сколько поправил человек").add_argument("client")
    b = sub.add_parser("backup", help="зашифрованная копия папки клиента одним файлом")
    b.add_argument("client")
    b.add_argument("folder", nargs="?", help="куда сохранить; без неё откроется окно выбора")
    sub.add_parser("unpack", help="вернуть клиента из зашифрованной копии").add_argument("file")
    sub.add_parser("status", help="что где лежит").add_argument("client", nargs="?")
    sub.add_parser("next", help="что сейчас и что дальше: начните с этой команды").add_argument("client", nargs="?")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "setup":
            place = setup(a.folder, a.shortcut)
            print(f"Папка для данных: {place}\nДальше: python gate.py new proekt-1")
            if re.search(r"(?i)onedrive|dropbox|google ?drive|yandex|яндекс|icloud|[\\/]te?mp[\\/]", str(place)):
                print("Внимание: похоже, эта папка временная или копируется в облако. Выберите другую: python gate.py setup <папка>")
            return 0
        if a.cmd == "new":
            return new(a.client, a.firms, a.strict, a.prices)
        if a.cmd == "unpack":
            return unpack(a.file)
        if a.cmd == "status":
            return status(a.client)
        if a.cmd == "next":
            return following(a.client)
        d = client_dir(a.client)
        if a.cmd == "review":   # пока человек читает, клиент не заперт: замок берут сами ответы
            return 2 if absent(d) else review(a.client)
        if a.cmd == "apply" and not os.environ.get("PDGATE_ROOT") and safe.human():
            with lock.hold(d / KEY / LOCK) if d.exists() else nullcontext():
                code = apply(a.client)
            return code or review(a.client)
        with lock.hold(d / KEY / LOCK) if d.exists() else nullcontext():
            if a.cmd == "restore":
                return restore(a.client, a.files, a.base)
            if a.cmd == "sides":
                return second(a.client, a.file, a.base)
            if a.cmd == "take":
                return take(a.client, a.files)
            if a.cmd == "backup":
                return backup(a.client, a.folder)
            return {"mask": mask, "apply": apply, "approve": approve, "check": check, "plain": plain, "rename": rename, "stats": stats}[a.cmd](a.client)
    except lock.Busy:
        print("С этим клиентом уже работает другой запуск PD Gate. Дождитесь, пока он закончит, и повторите. Ничего не изменено.")
        return 2
    except safe.Refuse as e:
        print(e)
        return 2
    except PermissionError as e:
        print("Ошибка: " + trouble(e) + ".")
        return 2
    except Exception as e:   # текст ошибки может содержать данные
        print(f"Ошибка {type(e).__name__}. Подробности не выводятся, чтобы не показать данные.")
        return 2
