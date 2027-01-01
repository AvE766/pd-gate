"""Окно проверки: вход по одноразовому ключу, чужие запросы, «Готово». Все люди выдуманы."""
import http.client
import json
import re
import threading
from urllib.parse import urlencode

import pytest

from pdgate import gate, live, safe

TEXT = {"а.txt": "Звонил Орлов Вадим. Зюзюка подтвердила заказ.", "б.txt": "Счёт для ООО «Хлебный дом» готов."}


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("PDGATE_ROOT", str(tmp_path))
    gate.main(["new", "okno"])
    d = tmp_path / "clients" / "okno"
    for n, t in TEXT.items():
        (d / "1_in" / n).write_text(t, "utf-8")
    gate.main(["mask", "okno"])
    return d


def html(d):
    return (d / gate.PAGE).read_text("utf-8")


def stamp(d):
    return re.search(r'STAMP="(\w+)"', html(d))[1]


def marks(d):
    """Всё, что отмечает человек, когда прочитал страницу и ответил на вопросы."""
    files, asks = gate.parts(html(d))
    return set().union(*files.values()) | set(asks)


def done(d, *lines, seen=None, end=True, head="словарь"):
    text = f"{gate.TAG} okno {head}\n" + "\n".join(lines) + "\n" if lines else ""
    return gate.finish("okno", text, marks(d) if seen is None else seen, end, stamp(d))


def clean(d):
    return "\n".join(p.read_text("utf-8") for p in gate.files(d / "2_clean"))


def test_nothing_goes_out_until_everything_is_read(box):
    one = sorted(marks(box))
    for seen in (set(), set(one[1:]), set(one[:-1])):
        (box / "9_vault" / "seen.json").unlink(missing_ok=True)
        assert done(box, seen=seen)["state"] == "again" and not gate.files(box / "2_clean")
    assert done(box, seen=set(one)) == {"state": "ok", "files": 2} and "Орлов" not in clean(box)


def test_hiding_more_needs_no_second_reading(box):
    assert done(box, "Зюзюка;ФИО\tа.txt\t1\tФИО", "Хлебный дом;КОМПАНИЯ")["state"] == "ok"
    assert "Зюзюка" not in clean(box) and "Хлебный" not in clean(box)
    assert "человек на странице" in (box / gate.LOG).read_text("utf-8")


def test_opened_by_human_goes_out_at_once(box):
    assert done(box, "-Вадим;ИЗ;Орлов Вадим")["state"] == "ok"
    assert "Вадим" in clean(box) and "Орлов" not in clean(box)


def test_new_visible_data_is_shown_first(box):
    (box / "1_in" / "т.csv").write_text("Клиент;Статус\nОрлов Вадим;новый\nПетров Иван;старый\n", "utf-8")
    gate.main(["mask", "okno"])
    cols = (box / gate.COLS).read_text("utf-8").replace("- Статус", "+ Статус").splitlines()
    r = done(box, *cols, head="колонки")
    assert r["state"] == "again" and "не видели" in r["note"] and not gate.files(box / "2_clean")
    files, _ = gate.parts(html(box))
    unread = {i for i, x in files.items() if x - gate.seen(box)}
    assert len(unread) == 1, "перечитать нужно только таблицу"
    assert done(box)["state"] == "ok" and "новый" in clean(box)


def test_apply_without_finishing_opens_nothing(box):
    r = done(box, "Зюзюка;ФИО", end=False)
    assert r["state"] == "again" and "применены" in r["note"] and not gate.files(box / "2_clean")


def test_mark_that_hid_nothing_is_reported_once(box):
    r = done(box, "Зюзюка заказ;КОМПАНИЯ\tа.txt\t1\tКОМПАНИЯ")   # слова в тексте есть, но не подряд
    assert r["state"] == "again" and "Не получилось спрятать: «Зюзюка заказ»" in r["note"] and not gate.files(box / "2_clean")
    assert done(box)["state"] == "ok", "второе «Готово» не застревает"


def test_mark_that_worked_is_not_reported(box):
    for ln in ("Зюзюка подтвердила заказ;КОМПАНИЯ", "Орлов;КОМПАНИЯ", "~ДОКУМЕНТ;а.txt;ФИО;;;;Звонил", "-Вадим;ИЗ;Орлов Вадим"):
        assert "Не получилось" not in done(box, ln, end=False)["note"], ln


def test_stale_page_and_changed_files(box):
    old = stamp(box)
    gate.main(["mask", "okno"])
    before = (box / gate.DICT).read_text("utf-8")
    r = gate.finish("okno", f"{gate.TAG} okno словарь\nЗюзюка\n", marks(box), True, old)
    assert r["state"] == "again" and (box / gate.DICT).read_text("utf-8") == before
    seen = marks(box)
    import os, time
    (box / "1_in" / "в.txt").write_text("Пришёл Сидоров Пётр.", "utf-8")
    os.utime(box / "1_in" / "в.txt", (time.time() + 5,) * 2)
    assert done(box, seen=seen)["state"] == "again" and not gate.files(box / "2_clean"), "новый файл человек не читал"


def test_two_kinds_of_answers_in_one_text(box):
    (box / "1_in" / "т.csv").write_text("Клиент;Статус\nОрлов Вадим;новый\n", "utf-8")
    gate.main(["mask", "okno"])
    cols = (box / gate.COLS).read_text("utf-8").replace("- Статус", "+ Статус")
    assert gate.accept(box, "okno", f"{gate.TAG} okno колонки\n{cols}\n{gate.TAG} okno словарь\nЗюзюка;ФИО\n") == 2
    assert "Зюзюка;ФИО" in (box / gate.DICT).read_text("utf-8") and "+ Статус" in (box / gate.COLS).read_text("utf-8")
    with pytest.raises(SystemExit):
        gate.accept(box, "okno", f"{gate.TAG} drugoi словарь\nА\n{gate.TAG} okno словарь\nБ\n")
    assert "\nБ" not in (box / gate.DICT).read_text("utf-8")


def test_only_human_opens_window(box, monkeypatch, capsys):
    monkeypatch.setattr(safe, "human", lambda: False)
    assert gate.main(["review", "okno"]) == 2 and "человек" in capsys.readouterr().out
    assert not list((box / "9_vault").glob("*.html"))


@pytest.fixture
def desk():
    log = []
    s = live.Desk(lambda: "<p>страница</p>", lambda x: log.append(("seen", x)), lambda *a: log.append(("done", *a)) or {"state": "ok", "files": 1})
    s.log = log
    t = threading.Thread(target=s.serve_forever, args=(.05,), daemon=True)
    t.start()
    yield s
    s.shutdown()
    s.server_close()
    s.timer.cancel()
    t.join(3)


def ask(s, method, path, body=None, **head):
    c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
    c.request(method, path, body, {k.replace("_", "-"): v for k, v in head.items()})
    r = c.getresponse()
    return r.status, r.read().decode("utf-8"), r.headers


def enter(s, key, seen=""):
    return ask(s, "POST", "/enter", urlencode({"key": key, "seen": seen}), Content_Type="application/x-www-form-urlencoded", Origin="null")


def test_window_lets_in_one_browser_once(desk):
    key = desk.key
    assert ask(desk, "GET", "/")[0] == 403 and enter(desk, "мимо")[0] == 403
    code, _, h = enter(desk, key, "ab" * 8 + " <script> v2")
    cookie = h["Set-Cookie"]
    assert code == 200 and "HttpOnly" in cookie and "SameSite=Strict" in cookie and key not in cookie
    assert desk.log == [("seen", {"ab" * 8, "v2"})], "лишнее из галочек отбрасывается"
    assert enter(desk, key)[0] == 403, "ключ одноразовый"
    code, body, h = ask(desk, "GET", "/", Cookie=cookie.split(";")[0])
    assert code == 200 and "страница" in body and h["Cache-Control"] == "no-store" and "default-src 'none'" in h["Content-Security-Policy"]
    assert ask(desk, "GET", "/", Cookie=cookie.split(";")[0], Host="evil.example")[0] == 403
    assert ask(desk, "GET", "/../local.json", Cookie=cookie.split(";")[0])[0] == 404


def test_answers_only_from_own_page(desk):
    cookie = enter(desk, desk.key)[2]["Set-Cookie"].split(";")[0]
    desk.log.clear()
    body, ours = json.dumps({"text": "т", "seen": [], "done": True, "stamp": "s"}), f"http://127.0.0.1:{desk.port}"
    good = dict(Cookie=cookie, Origin=ours, Content_Type="application/json")
    for bad in ({**good, "Origin": "http://evil.example"}, {**good, "Origin": "null"}, {**good, "Cookie": "a=b"}, {**good, "Content_Type": "text/plain"}, {**good, "Host": "evil.example"}):
        assert ask(desk, "POST", "/done", body, **bad)[0] == 403
    assert desk.log == []
    code, got, _ = ask(desk, "POST", "/done", body, **good)
    assert code == 200 and json.loads(got)["state"] == "ok" and desk.log == [("done", "т", set(), True, "s")]


def test_window_closes_and_key_stays_in_vault(box, monkeypatch, capsys):
    monkeypatch.setattr(safe, "human", lambda: True)
    left = []

    def person(url):
        f = next((box / "9_vault").glob("*.html"))
        t = f.read_text("utf-8")
        assert url == f.as_uri()
        port, key = int(re.search(r":(\d+)/enter", t)[1]), re.search(r'name=key value="([^"]+)"', t)[1]

        class S:
            pass
        S.port = port

        def go():
            cookie = enter(S, key)[2]["Set-Cookie"].split(";")[0]
            body = json.dumps({"text": "", "seen": sorted(marks(box)), "done": True, "stamp": stamp(box)})
            left.append((key, ask(S, "POST", "/done", body, Cookie=cookie, Origin=f"http://127.0.0.1:{port}", Content_Type="application/json")[1]))
        threading.Thread(target=go, daemon=True).start()
    assert gate.review("okno", opener=person) == 0
    out = capsys.readouterr().out
    assert json.loads(left[0][1])["state"] == "ok" and left[0][0] not in out and "Готово" in out
    assert not list((box / "9_vault").glob("*.html")) and len(gate.files(box / "2_clean")) == 2


def test_button_hides_and_then_opens_window(box, tmp_path, monkeypatch):
    """Двойной щелчок «СПРЯТАТЬ»: замок к началу чтения уже снят."""
    monkeypatch.delenv("PDGATE_ROOT")
    monkeypatch.setattr(gate, "root", lambda: tmp_path)
    monkeypatch.setattr(gate, "clipboard", lambda: ("", lambda: None))
    monkeypatch.setattr(safe, "human", lambda: True)
    free = []

    def reading(name):
        with gate.lock.hold(box / gate.KEY / gate.LOCK):
            free.append(name)
        return 0
    monkeypatch.setattr(gate, "review", reading)
    assert gate.main(["apply", "okno"]) == 0 and free == ["okno"]
