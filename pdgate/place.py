"""Где лежат данные. Порядок: переменная PDGATE_ROOT, затем local.json рядом с программой, затем ~/pd-gate-data.

Тот же порядок у hooks/pd_guard.py: программа и запрет должны смотреть на одну папку.
"""
import json
import os
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "local.json"


def local():
    return json.loads(FILE.read_text("utf-8-sig")) if FILE.exists() else {}


def root():
    return Path(os.environ.get("PDGATE_ROOT") or local().get("root") or Path.home() / "pd-gate-data")


def setup(folder=None, shortcut=False):
    """Запомнить папку для данных и создать её. Уже выбранную папку без явного указания не меняем."""
    old = local()
    path = Path(folder).expanduser().resolve() if folder else Path(old.get("root") or Path.home() / "pd-gate-data")
    if path == FILE.parent or FILE.parent in path.parents:
        raise SystemExit("Папка для данных не может лежать внутри программы: выберите другую.")
    (path / "clients").mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({**old, "root": str(path), "shortcut": bool(shortcut or old.get("shortcut"))}, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, FILE)
    return path
