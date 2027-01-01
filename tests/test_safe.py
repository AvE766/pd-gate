"""Зашифрованная копия клиента и замок от двух запусков. Все люди выдуманы."""
import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import docx
import openpyxl
import pytest

from pdgate import gate, lock, safe

TEXT = "Кравцов Илья Петрович, тел. +7 916 123-45-67"
WORD = "верно лошадь скрепка"
APP = Path(gate.__file__).resolve().parent.parent


@pytest.fixture
def box(tmp_path, monkeypatch):
    home, usb = tmp_path / "данные", tmp_path / "флешка"
    usb.mkdir()
    monkeypatch.setenv("PDGATE_ROOT", str(home))
    monkeypatch.setattr(safe, "human", lambda: True)
    monkeypatch.setattr(safe, "ask", lambda twice: WORD)
    gate.main(["new", "novyj"])
    d = home / "clients" / "novyj"
    (d / "1_in" / "папка").mkdir()
    (d / "1_in" / "папка" / "чат Кравцов.txt").write_text(TEXT, "utf-8")
    x = docx.Document()
    x.add_paragraph("Продавец: " + TEXT)
    x.save(d / "1_in" / "договор.docx")
    w = openpyxl.Workbook()
    w.active.append(["Клиент", "Телефон"])
    w.active.append(["Лебедева Анна", "+7 903 555-01-02"])
    w.save(d / "1_in" / "клиенты.xlsx")
    assert gate.main(["mask", "novyj"]) == 0 and gate.main(["approve", "novyj"]) == 0
    return d


def copy(usb):
    assert gate.main(["backup", "novyj", str(usb)]) == 0
    return max(usb.iterdir(), key=lambda p: p.stat().st_mtime)


def move(monkeypatch, tmp_path):
    new = tmp_path / "новый компьютер"
    monkeypatch.setenv("PDGATE_ROOT", str(new))
    return new / "clients" / "novyj"


def test_copy_restores_on_an_empty_place(box, tmp_path, monkeypatch, capsys):
    usb = tmp_path / "флешка"
    (box / "9_vault" / "cache").mkdir(exist_ok=True)
    (box / "9_vault" / "cache" / "a.json").write_text("{}")
    f = copy(usb)
    assert [p.name for p in usb.iterdir()] == [f.name] and f.suffix == ".pdgate"
    raw = f.read_bytes()
    for s in ("Кравцов", "договор", "key.json", "novyj"):
        assert s.encode() not in raw, s
    was = {rel: p.read_bytes() for rel, p in safe.content(box)}
    d = move(monkeypatch, tmp_path)
    capsys.readouterr()
    assert gate.main(["unpack", str(f)]) == 0
    now = {rel: p.read_bytes() for rel, p in safe.content(d)}
    assert {k: v for k, v in was.items() if k != gate.LOG} == {k: v for k, v in now.items() if k != gate.LOG}
    assert not (d / "9_vault" / "cache").exists() and (d / "3_out").is_dir()
    assert gate.main(["check", "novyj"]) == 0
    out = capsys.readouterr().out
    assert "совпало 3 из 3" in out and "Кравцов" not in out and WORD not in out
    assert [p.name for p in d.parent.iterdir() if p.is_dir()] == ["novyj"]
    assert (d / "1_in" / "договор.docx").stat().st_mtime == pytest.approx((box / "1_in" / "договор.docx").stat().st_mtime, abs=0.01)


def test_wrong_password_and_damage(box, tmp_path, monkeypatch, capsys):
    f = copy(tmp_path / "флешка")
    d, raw = move(monkeypatch, tmp_path), f.read_bytes()
    monkeypatch.setattr(safe, "ask", lambda twice: "другой пароль совсем")
    assert gate.main(["unpack", str(f)]) == 2 and "Пароль не подошёл" in capsys.readouterr().out
    monkeypatch.setattr(safe, "ask", lambda twice: WORD)
    mid = bytearray(raw)
    mid[len(raw) // 2] ^= 1
    for bad, why in ((bytes(mid), "повреждён"), (raw[:-100], "повреждён"), (raw[:safe.HEAD], "повреждён"), (raw + b"x", "повреждён"), (b"PK" + raw, "не копия"), (b"", "не копия")):
        f.write_bytes(bad)
        assert gate.main(["unpack", str(f)]) == 2
        assert why in capsys.readouterr().out
        assert not d.exists()


def test_cut_and_swapped_chunks(monkeypatch):
    monkeypatch.setattr(safe, "CHUNK", 100)
    f = io.BytesIO()
    w = safe.Writer(f, WORD)
    w.write(bytes(range(250)))
    w.finish()
    raw, n = f.getvalue(), 100 + safe.TAG
    head, a, b, c = raw[:safe.HEAD], raw[safe.HEAD:][:n], raw[safe.HEAD:][n:2 * n], raw[safe.HEAD:][2 * n:]
    assert safe.Reader(io.BytesIO(raw), WORD).read(999) == bytes(range(250))
    for bad in (head + a + b, head + b + a + c, head + a + c, head + a + b + c[:-1]):
        with pytest.raises(safe.Refuse):
            safe.Reader(io.BytesIO(bad), WORD).drain()


@pytest.mark.parametrize("name", ["../чужое.txt", "novyj/../../чужое.txt", "/novyj/a.txt", "novyj/..\\..\\a.txt", "novyj//a.txt", "novyj/C:/a.txt", "novyj"])
def test_names_do_not_escape(tmp_path, name):
    if name == "novyj/C:/a.txt" and os.name != "nt":
        return
    f = tmp_path / "чужая.pdgate"
    with open(f, "wb") as o:
        w = safe.Writer(o, WORD)
        with tarfile.open(fileobj=w, mode="w|") as tar:
            m = tarfile.TarInfo(name)
            m.size = 1
            tar.addfile(m, io.BytesIO(b"x"))
        w.finish()
    with pytest.raises(safe.Refuse):
        safe.load(f, tmp_path / "clients", WORD)
    assert not (tmp_path / "clients").exists()


def test_existing_client_is_untouched(box, tmp_path, capsys):
    f = copy(tmp_path / "флешка")
    was = {rel: p.read_bytes() for rel, p in safe.content(box)}
    assert gate.main(["unpack", str(f)]) == 2 and "уже есть" in capsys.readouterr().out
    assert was == {rel: p.read_bytes() for rel, p in safe.content(box)}


def test_second_copy_keeps_the_first(box, tmp_path):
    usb = tmp_path / "флешка"
    a = copy(usb)
    was = a.read_bytes()
    assert gate.main(["backup", "novyj", str(usb)]) == 0
    assert len(list(usb.iterdir())) == 2 and a.read_bytes() == was


def test_failed_copy_leaves_nothing(box, tmp_path, monkeypatch, capsys):
    real = safe._walk
    monkeypatch.setattr(safe, "_walk", lambda *a: (real(*a)[0], {}))
    assert gate.main(["backup", "novyj", str(tmp_path / "флешка")]) == 2
    assert "не совпала" in capsys.readouterr().out and not list((tmp_path / "флешка").iterdir())


def test_where_the_copy_goes(box, tmp_path, monkeypatch, capsys):
    assert gate.main(["backup", "novyj", str(box / "3_out")]) == 2 and "внутри данных" in capsys.readouterr().out
    assert gate.main(["backup", "novyj", str(tmp_path / "нет")]) == 2 and "Такой папки нет" in capsys.readouterr().out
    monkeypatch.setattr(gate, "choose_folder", lambda: "")
    assert gate.main(["backup", "novyj"]) == 1 and "не выбрана" in capsys.readouterr().out
    copy(tmp_path / "флешка")
    assert "тот же диск" in capsys.readouterr().out


def test_password_rules(monkeypatch, capsys):
    monkeypatch.setattr(safe, "human", lambda: True)
    said = iter(["кот", "1234567890123", "ааааааааааааа", WORD, "опечатка", WORD, WORD])
    monkeypatch.setattr(safe.getpass, "getpass", lambda _: next(said))
    assert safe.ask(True) == WORD
    out = capsys.readouterr().out
    assert "короче" in out and "легко подобрать" in out and "не совпали" in out and WORD not in out


def run(root, *a):
    return subprocess.run([sys.executable, "gate.py", *a], cwd=APP, env={**os.environ, "PDGATE_ROOT": str(root), "PYTHONIOENCODING": "utf-8"},
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=25)


def test_assistant_cannot_type_the_password(box, tmp_path):
    f = copy(tmp_path / "флешка")
    r = run(box.parent.parent, "backup", "novyj", str(tmp_path / "флешка"))
    assert r.returncode == 2 and "делает человек" in r.stdout
    r = run(tmp_path / "другое", "unpack", str(f))
    assert r.returncode == 2 and "вводит человек" in r.stdout


def test_second_run_waits_its_turn(box):
    with lock.hold(box / "9_vault" / "lock"):
        for a in (["mask", "novyj"], ["apply", "novyj"], ["approve", "novyj"], ["check", "novyj"]):
            r = run(box.parent.parent, *a)
            assert r.returncode == 2 and "уже работает" in r.stdout, r.stdout + r.stderr
        assert run(box.parent.parent, "status", "novyj").returncode == 0
    assert run(box.parent.parent, "approve", "novyj").returncode == 1, "замок снят: теперь просто нечего открывать"


def test_lock_dies_with_its_owner(box):
    path = box / "9_vault" / "lock"
    code = f"import sys,time; from pathlib import Path; from pdgate import lock\nwith lock.hold(Path(sys.argv[1])):\n print('держу', flush=True); time.sleep(60)"
    p = subprocess.Popen([sys.executable, "-c", code, str(path)], cwd=APP, stdout=subprocess.PIPE)
    try:
        p.stdout.readline()
        with pytest.raises(lock.Busy):
            with lock.hold(path):
                pass
    finally:
        p.kill()
        p.wait()
    with lock.hold(path):
        pass


def test_copy_button(box):
    text = (box / gate.COPY).read_text("utf-8")
    assert "backup novyj" in text and text.rstrip().endswith("pause")
