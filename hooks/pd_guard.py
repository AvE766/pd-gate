"""pd_guard: хук Claude Code, который не даёт ИИ-ассистенту открыть исходники, ключ и готовые документы с именами.

PreToolUse: внутри закрытой папки PD Gate разрешено только читать clients/<код>/2_clean.
С остальным работает gate.py: он выводит одни числа.
UserPromptSubmit: сообщение с паспортом, СНИЛС, картой, ИНН человека или несколькими контактами
останавливается ДО отправки. Пропустить осознанно: добавить в сообщение #можно

Защищает от ошибки, а не от намеренного обхода. exit 2 = блок, exit 0 = пропустить.
Подключение: hooks/README.md
"""
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
RULES = [os.path.join(os.path.dirname(os.path.realpath(__file__)), "pd_rules.py"), os.path.join(REPO, "pdgate", "rules.py")]   # первого файла может не быть
PATH_KEYS = ("file_path", "path", "notebook_path", "pattern", "glob", "file_paths", "files", "out_dir", "uri", "root", "paths")
RECURSIVE = re.compile(r"(?i)\b(?:grep|rg|find|ls|dir|tree|cat|type|Get-ChildItem|gci|Get-Content|Select-String|robocopy|xcopy|cp|tar|zip|repomix)\b")
DRIVE = re.compile(r"""(?i)(?:^|[\s"'=])(?:c:[\\/]*|/c/?|/)(?:\*+)?(?=["'\s;|&)]|$)""")


def say(msg):
    sys.stderr.buffer.write(msg.encode("utf-8"))
    sys.exit(2)


def place():
    """Где лежит закрытая папка. Тот же порядок, что в pdgate/place.py."""
    if os.environ.get("PDGATE_ROOT"):
        return os.environ["PDGATE_ROOT"]
    try:
        with open(os.path.join(REPO, "local.json"), encoding="utf-8-sig") as f:
            return json.load(f)["root"]
    except FileNotFoundError:
        return os.path.join(os.path.expanduser("~"), "pd-gate-data")


try:
    ROOT = os.path.normcase(os.path.realpath(place()))
except Exception:
    say("[PD-GUARD] Не прочитан local.json, неизвестно, какая папка закрыта. Исправьте файл: python gate.py setup <папка>.")
NAME = os.path.basename(ROOT).lower()
SHORT = re.compile(r"(?i)(?<!\w)" + re.escape(re.sub(r"[ .]", "", NAME)[:6]) + r"~\d")   # короткое имя Windows


def mentions(text):
    """Имя папки целым словом: папка программы pd-gate и папка данных pd-gate-data это разное."""
    return re.search(r"(?i)(?<![\w.-])" + re.escape(NAME) + r"(?![\w-]|\.\w)", text)


def block(why):
    say("[PD-GUARD] " + why + "\nИсходные данные ИИ-ассистент не читает. Порядок: python gate.py status | mask | approve | restore. "
        "Не обходить: если нужно иначе, спросить человека.")


def norm(p, cwd):
    p = os.path.expandvars(os.path.expanduser(p))
    m = re.match(r"^/([a-zA-Z])(/|$)", p) if os.name == "nt" else None
    if m:
        p = m[1] + ":/" + p[3:]
    return os.path.normcase(os.path.realpath(os.path.join(cwd or os.getcwd(), p)))


def inside(p, base):
    return p == base or p.startswith(base.rstrip("\\/") + os.sep)


def is_clean(p):
    parts = os.path.relpath(p, ROOT).split(os.sep)
    return len(parts) >= 3 and parts[0] == "clients" and parts[2] == "2_clean"


def strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from strings(x)


def targets(part, cwd):
    """Пути, которые названы в команде. Не названо ни одного — рабочая папка."""
    words = [w.strip("\"'") for w in re.findall(r"\"[^\"]*\"|'[^']*'|\S+", part)][1:]
    out = []
    for w in words:
        w = re.sub(r"(?i)^(?:\$HOME|\$\{HOME\}|\$env:USERPROFILE|%USERPROFILE%)", "~", w)
        if re.match(r"^(?:[a-zA-Z]:[\\/]|[\\/~]|\.{1,2}(?:[\\/]|$))", w):
            out.append(w)
    for w in out or ["."]:
        try:
            yield norm(re.split(r"[*?\[]", w)[0] or ".", cwd)
        except (OSError, ValueError):
            continue


def pre_tool(d):
    tool, inp, cwd = d.get("tool_name", ""), d.get("tool_input") or {}, d.get("cwd") or ""
    if cwd and inside(norm(cwd, None), ROOT):
        block("Рабочая папка внутри закрытой зоны.")
    if tool in ("Bash", "PowerShell", "Monitor"):
        cmd = str(inp.get("command", ""))
        if mentions(cmd) or SHORT.search(cmd):
            block("Команда обращается к закрытой папке напрямую.")
        # текст внутри heredoc и чужой код командами не считаем; смотрим каждую команду отдельно
        shell = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n.*?\n\s*\1\b", " ", cmd, flags=re.S)
        for part in re.split(r"[;\n|]|&&", shell):
            part = part.strip()
            m = RECURSIVE.match(part)
            if m and re.search(r"(?i)\s-\w*r|recurse|\s/s\b|^\s*(?:find|rg|tree|robocopy)\b|\*\*", part):
                if DRIVE.search(part) and os.path.splitdrive(ROOT)[0] in ("c:", "") or any(inside(ROOT, p) for p in targets(part, cwd)):
                    block("Поиск заденет закрытую папку. Сузьте путь.")
        return
    # у Grep поле pattern — что искать, а не где
    vals = [s for k in PATH_KEYS if k in inp and not (tool == "Grep" and k == "pattern") for s in strings(inp[k])]
    if tool.startswith("mcp__"):
        vals = [s for s in strings(inp) if len(s) < 1000]
    readers = tool in ("Read", "Grep", "Glob")
    if tool in ("Grep", "Glob") and not inp.get("path") and cwd and inside(ROOT, norm(cwd, None)):
        block("Поиск заденет закрытую папку. Укажите путь уже.")
    for s in vals:
        low = s.lower().replace("/", os.sep)
        named = mentions(low)
        if not (named or re.match(r"^(?:[a-z]:\\|\\|/|~|\.)", low)):
            continue
        if re.search(r"[*?\[{]", s):
            # шаблон: разрешён, только если неизменная часть уже в 2_clean
            s = re.split(r"[*?\[{]", s)[0]
            if not named and len(os.path.splitdrive(s)[1].strip("\\/")) > 0:
                continue
        try:
            p = norm(s, inp.get("path") if s is not inp.get("path") and isinstance(inp.get("path"), str) else cwd)
        except (OSError, ValueError):
            p = os.path.normcase(s)
        if inside(p, ROOT):
            if not (readers and is_clean(p)):
                block("Открыта только папка 2_clean, и только на чтение.")
        elif tool in ("Grep", "Glob") and inside(ROOT, p):
            block("Поиск заденет закрытую папку. Сузьте путь.")
        elif named and tool not in ("Write", "Edit") and not tool.startswith("mcp__"):
            block("Путь ведёт в закрытую папку.")


# Запасная проверка, если правила не загрузились: только самое опасное, зато без единого импорта
SPARE = {"ПАСПОРТ": r"(?i)паспорт\D{0,25}\d{2} ?\d{2} ?(?:№ ?)?\d{6}(?!\d)", "СНИЛС": r"(?<!\d)\d{3}-\d{3}-\d{3}[ -]?\d{2}(?!\d)",
         "КАРТА": r"(?<!\d)[2-6]\d{3}(?:[ -]?\d{4}){3}(?!\d)", "ИНН": r"(?i)\bинн\D{0,5}\d{12}(?!\d)"}


def load(path):
    """Правила из файла или None. Загрузились, но не узнают СНИЛС: тоже сломаны."""
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location("pd_rules", path)
        rules = importlib.util.module_from_spec(spec)
        sys.modules["pd_rules"] = rules
        spec.loader.exec_module(rules)
        if any(s.type == "СНИЛС" for s in rules.resolve(rules.find("СНИЛС 112-233-445 95", lambda i: ""))):
            return rules
    except Exception:
        pass
    return None


def found(text):
    """-> ({тип: значения}, сбой). Сначала проверенная копия рядом с хуком, потом файл программы, потом запасная проверка."""
    for path in RULES:
        rules = load(path) if os.path.exists(path) else None
        if not rules:
            continue
        try:
            got = {}
            for s in rules.resolve(rules.find(text[:200000], lambda i: "")):
                if s.sure:
                    got.setdefault(s.type, set()).add(re.sub(r"\W", "", text[s.start:s.stop]).lower())
            return got, False
        except Exception:
            continue
    got = {k: {re.sub(r"\D", "", m[0]) for m in re.finditer(rx, text)} for k, rx in SPARE.items()}
    return {k: v for k, v in got.items() if v}, True


def warn(msg):
    """Сообщение уходит, но человек видит предупреждение."""
    sys.stdout.buffer.write(json.dumps({"systemMessage": msg}, ensure_ascii=False).encode("utf-8"))


def prompt(d):
    text = d.get("prompt") or ""
    if "#можно" in text.lower() or len(text) < 9:
        return
    got, broken = found(text)
    n = {k: len(v) for k, v in got.items()}
    n["ИНН"] = sum(len(re.sub(r"\D", "", x)) == 12 for x in got.get("ИНН", ()))   # ИНН компании не личные данные
    strong = [k for k in ("ПАСПОРТ", "СНИЛС", "КАРТА", "ИНН", "ПОЛИС") if n.get(k)]
    many = n.get("ТЕЛЕФОН", 0) + n.get("EMAIL", 0) >= 3
    if strong or many:
        what = ", ".join(strong + (["несколько телефонов или почт"] if many else []))
        say(f"Сообщение НЕ отправлено: похоже на личные данные ({what}). Положите их файлом в папку приёма "
            f"{os.path.join(place(), 'clients', '<код>', '1_in')}. Если отправить можно, добавьте в сообщение #можно и пошлите ещё раз.")

    if broken:
        warn("[PD-GUARD] Правила поиска личных данных не загрузились. Сообщение проверено только на паспорт, СНИЛС, карту и ИНН человека: телефоны, почту и остальное хук сейчас не видит. Проверьте файл pdgate/rules.py.")


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    try:
        d = json.loads(raw)
    except ValueError:
        if mentions(raw):
            block("Не удалось разобрать запрос к закрытой папке.")
        return
    if d.get("hook_event_name") == "UserPromptSubmit":
        try:
            prompt(d)
        except Exception:
            warn("[PD-GUARD] Проверка сообщения на личные данные не сработала, оно ушло непроверенным. Проверьте файл pdgate/rules.py.")   # работу в чате сбой не останавливает
    else:
        try:
            pre_tool(d)
        except Exception:
            if mentions(raw):
                block("Сбой проверки пути к закрытой папке.")


if __name__ == "__main__":
    main()
