import json

import pytest

from pdgate import gate, place


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.delenv("PDGATE_ROOT", raising=False)
    monkeypatch.setattr(place, "FILE", tmp_path / "app" / "local.json")
    monkeypatch.setattr(place.Path, "home", lambda: tmp_path)
    (tmp_path / "app").mkdir()
    return tmp_path


def test_order(here, monkeypatch):
    assert place.root() == here / "pd-gate-data"
    place.setup(here / "data")
    assert place.root() == here / "data" and (here / "data" / "clients").is_dir()
    monkeypatch.setenv("PDGATE_ROOT", str(here / "x"))
    assert place.root() == here / "x"


def test_setup_keeps_chosen_folder(here):
    place.setup(here / "data", True)
    place.setup()
    assert json.loads(place.FILE.read_text("utf-8")) == {"root": str(here / "data"), "shortcut": True}


def test_not_inside_program(here):
    with pytest.raises(SystemExit):
        place.setup(here / "app" / "data")


def test_command(here, capsys):
    assert gate.main(["setup", str(here / "мои данные")]) == 0
    assert place.root().name == "мои данные"
