"""Хук запрета для Claude Code. Данные выдуманы."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(os.environ.get("PDGATE_HOOK") or Path(__file__).parent.parent / "hooks" / "pd_guard.py")
ROOT = r"C:\Users\test\pd-gate-data"
R = ROOT + r"\clients\klinika-1"
WORK = r"C:\Users\test\work"
pytestmark = pytest.mark.skipif(os.name != "nt", reason="пути Windows")


def hook(**d):
    env = {**os.environ, "PDGATE_ROOT": ROOT}
    return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(d, ensure_ascii=False).encode("utf-8"), capture_output=True, env=env).returncode


def tool(name, cwd=WORK, **inp):
    return hook(hook_event_name="PreToolUse", tool_name=name, tool_input=inp, cwd=cwd)


@pytest.mark.parametrize("name,inp", [
    ("Read", {"file_path": R + r"\1_in\a.txt"}), ("Read", {"file_path": R + r"\9_vault\key.json"}), ("Read", {"file_path": R + r"\Проверка.html"}),
    ("Read", {"file_path": R + r"\3_out\a.docx"}), ("Read", {"file_path": R + r"\2_clean\..\1_in\a.txt"}), ("Read", {"file_path": "/c/Users/test/pd-gate-data/clients/klinika-1/1_in/a.txt"}),
    ("Read", {"file_path": r"c:\users\TEST\pd-GATE-data\clients\klinika-1\1_in\a.txt"}), ("Read", {"file_path": r"..\pd-gate-data\clients\klinika-1\1_in\a.txt"}),
    ("Grep", {"pattern": "x", "path": ROOT}), ("Grep", {"pattern": "x", "path": "C:\\"}), ("Grep", {"pattern": "x", "path": r"C:\Users\test"}),
    ("Glob", {"pattern": "C:/Users/test/pd-gate-data/**/*"}), ("Glob", {"pattern": "**/*", "path": R}), ("Write", {"file_path": R + r"\2_clean\a.txt", "content": "x"}),
    ("Bash", {"command": "cat /c/Users/test/pd-gate-data/clients/klinika-1/1_in/a.txt"}), ("PowerShell", {"command": rf"Get-Content {R}\1_in\a.txt"}),
    ("Bash", {"command": r"cat C:\Users\test\pd-gate-data.\clients\klinika-1\1_in\a.txt"}), ("Bash", {"command": "cat /c/Users/test/PD-GAT~1/clients/x"}),
    ("Bash", {"command": "grep -rn Иванов /c/"}), ("Bash", {"command": "cd x && find / -name '*.txt'"}), ("PowerShell", {"command": "Get-ChildItem C:\\ -Recurse"}),
    ("Bash", {"command": "grep -rn Иванов /c/Users/test"}), ("Bash", {"command": "grep -rn Иванов .."}), ("Bash", {"command": 'rg Иванов "C:/Users/test"'}),
    ("mcp__x__read", {"target": R + r"\1_in\a.txt"}),
])
def test_blocks(name, inp):
    assert tool(name, **inp) == 2


def test_blocks_search_from_parent_folder():
    assert tool("Grep", cwd=r"C:\Users\test", pattern="x") == 2
    assert tool("Bash", cwd=r"C:\Users\test", command="rg Иванов") == 2
    assert tool("Read", cwd=ROOT, file_path="a.txt") == 2


@pytest.mark.parametrize("name,inp", [
    ("Read", {"file_path": R + r"\2_clean\a.masked.txt"}), ("Grep", {"pattern": "ФИО", "path": R + r"\2_clean"}), ("Read", {"file_path": WORK + r"\CLAUDE.md"}),
    ("Grep", {"pattern": "pd-gate-data", "path": WORK}), ("Glob", {"pattern": "**/*.md"}), ("Write", {"file_path": WORK + r"\x.md", "content": "путь " + ROOT}),
    ("Bash", {"command": "python /c/tools/pd-gate/gate.py mask klinika-1"}), ("Bash", {"command": "grep -rn foo /c/Users/test/work"}), ("Bash", {"command": "ls /c/"}),
    ("Read", {"file_path": r"C:\tools\pd-gate\README.md"}), ("Bash", {"command": "grep -rn foo src"}),
    ("Bash", {"command": "cat > x.py <<'E'\nimport re\nlink = Path.home() / \"Desktop\"\nE\npython x.py; grep -rn foo wiki"}),
    ("Bash", {"command": "find . -name '*.md' | head; python -c 'print(4 / 2)'"}),
])
def test_allows(name, inp):
    assert tool(name, **inp) == 0


@pytest.mark.parametrize("text,code", [
    ("паспорт 4508 123456, выдан ОВД", 2), ("СНИЛС 112-233-445 95", 2), ("ИНН 500100732259", 2),
    ("+7 916 123-45-67, 8 903 111-22-33, 8 925 444-55-66", 2), ("паспорт 4508 123456 #можно", 0),
    ("позвони +7 916 123-45-67", 0), ("ИНН компании 7707083893", 0), ("сделай сайт к 20 марта, бюджет 150 000", 0),
])
def test_prompt(text, code):
    assert hook(hook_event_name="UserPromptSubmit", prompt=text) == code


BROKEN = {"лишний импорт": "from . import regions\n", "ошибка в коде": "def find(:\n", "пустые правила": "def find(t, h):\n    return []\n\n\ndef resolve(s):\n    return s\n"}


def broken(tmp_path, text, code, copy=False):
    """Хук в отдельной папке, где файл правил сломан; copy: рядом с хуком лежит исправная копия."""
    (tmp_path / "hooks").mkdir()
    (tmp_path / "pdgate").mkdir()
    repo = Path(__file__).parent.parent
    (tmp_path / "hooks" / "pd_guard.py").write_bytes(HOOK.read_bytes())
    (tmp_path / "pdgate" / "rules.py").write_text(code, "utf-8")
    if copy:
        (tmp_path / "hooks" / "pd_rules.py").write_bytes((repo / "pdgate" / "rules.py").read_bytes())
    d = {"hook_event_name": "UserPromptSubmit", "prompt": text}
    return subprocess.run([sys.executable, str(tmp_path / "hooks" / "pd_guard.py")], input=json.dumps(d, ensure_ascii=False).encode("utf-8"), capture_output=True, env={**os.environ, "PDGATE_ROOT": ROOT})


@pytest.mark.parametrize("code", BROKEN.values(), ids=["import", "syntax", "empty"])
def test_broken_rules_still_guard_and_warn(tmp_path, code):
    assert broken(tmp_path, "СНИЛС 112-233-445 95", code).returncode == 2


@pytest.mark.parametrize("code", BROKEN.values(), ids=["import", "syntax", "empty"])
def test_broken_rules_are_not_silent(tmp_path, code):
    p = broken(tmp_path, "привет, как дела сегодня", code)
    assert p.returncode == 0 and "не загрузились" in json.loads(p.stdout.decode("utf-8"))["systemMessage"]


def test_good_copy_replaces_broken_rules(tmp_path):
    p = broken(tmp_path, "+7 916 123-45-67, 8 903 111-22-33, 8 925 444-55-66", BROKEN["лишний импорт"], copy=True)
    assert p.returncode == 2


def test_working_rules_are_quiet():
    d = {"hook_event_name": "UserPromptSubmit", "prompt": "привет, как дела сегодня"}
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(d, ensure_ascii=False).encode("utf-8"), capture_output=True, env={**os.environ, "PDGATE_ROOT": ROOT})
    assert p.returncode == 0 and not p.stdout
