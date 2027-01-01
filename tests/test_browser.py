"""Страница открывается браузером по умолчанию, а не тем, что Windows назначила файлам .html по старинке."""
from pdgate import browser

URL = "file:///C:/data/9_vault/enter%20page.html"


def test_default_browser_gets_the_page(monkeypatch):
    ran = []
    monkeypatch.setattr(browser.os, "name", "nt")
    monkeypatch.setattr(browser, "command", lambda: '"C:\\FF\\firefox.exe" -osint -url "%1"')
    monkeypatch.setattr(browser.subprocess, "Popen", ran.append)
    monkeypatch.setattr(browser.webbrowser, "open", lambda url: ran.append("fallback"))
    assert browser.open_page(URL)
    assert ran == ['"C:\\FF\\firefox.exe" -osint -url "' + URL + '"']


def test_no_choice_falls_back(monkeypatch):
    seen = []

    def missing():
        raise FileNotFoundError

    monkeypatch.setattr(browser.os, "name", "nt")
    monkeypatch.setattr(browser, "command", missing)
    monkeypatch.setattr(browser.webbrowser, "open", lambda url: seen.append(url) or True)
    assert browser.open_page(URL) and seen == [URL]
