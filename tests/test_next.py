"""Команда next: на каждом этапе называет следующий шаг и не показывает имён файлов. Все люди выдуманы."""
import os
import time

import pytest

from pdgate import gate


@pytest.fixture
def say(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path / "data"))

    def run(*a):
        capsys.readouterr()
        gate.main(["next", *a])
        return capsys.readouterr().out
    return run


def test_every_stage_names_next_step(say, tmp_path):
    assert "gate.py setup" in say()
    (tmp_path / "data" / "clients").mkdir(parents=True)
    assert "gate.py new" in say()
    gate.main(["new", "shag"])
    d = tmp_path / "data" / "clients" / "shag"
    assert "положить файлы" in say("shag")
    (d / "1_in" / "Орлов договор.txt").write_text("Продавец Орлов Вадим.", "utf-8")
    assert "ещё не прятали" in say()
    gate.main(["mask", "shag"])
    t = say()
    assert "не закончил проверку" in t and "approve shag" in t
    gate.main(["approve", "shag"])
    t = say()
    assert "restore shag" in t and "Орлов" not in t and "Человек: дважды" not in t
    time.sleep(.05)
    new = d / "1_in" / "Сидоров.txt"
    new.write_text("Покупатель Сидоров Пётр.", "utf-8")
    if os.name == "nt":   # скопированный файл сохраняет старое время правки
        os.utime(new, (1, 1))
    t = say("shag")
    assert "добавлено или изменено файлов: 1" in t and "Сидоров" not in t


def test_unknown_project(say):
    assert "Такого клиента нет" in say("netu")
