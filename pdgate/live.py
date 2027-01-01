"""Окно проверки: страница и кнопка «Готово» без копирования ответов.

Сервер живёт, пока идёт проверка, и отвечает только этому компьютеру (127.0.0.1). Вход по одноразовому ключу:
он лежит в файле внутри закрытой папки 9_vault, на экран и в адрес страницы не попадает. Запускает проверку только человек.
"""
import hmac
import json
import re
import secrets
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from . import browser

IDLE = 12 * 3600   # забытое окно закрывается само
LIMIT = 8 << 20    # больше ответы человека не занимают
SEEN = re.compile(r"[0-9a-f]{16}|v2")
SAFE = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
# вход: страница с диска передаёт ключ и галочки, поставленные раньше на странице, открытой с диска
ENTER = """<!doctype html><html lang=ru><meta charset=utf-8><title>Открываю проверку</title><p style="font:16px sans-serif;padding:30px">Открываю проверку. Если страница не сменилась, запустите «СПРЯТАТЬ» ещё раз.</p>
<form method=post action="http://127.0.0.1:@PORT@/enter"><input type=hidden name=key value="@KEY@"><input type=hidden name=seen></form>
<script>let h=[];try{h=JSON.parse(localStorage.getItem('pdgate:@NAME@')||'[]')}catch(e){}document.forms[0].seen.value=h.join(' ');document.forms[0].submit()</script></html>"""


def fingerprints(items):
    return {x for x in items if isinstance(x, str) and SEEN.fullmatch(x)}


class Desk(ThreadingHTTPServer):
    """page() -> html; seen(отпечатки); done(текст, отпечатки, закончить ли, метка страницы) -> ответ странице."""
    daemon_threads = True

    def __init__(self, page, seen, done):
        super().__init__(("127.0.0.1", 0), Window)
        self.page, self.seen, self.done = page, seen, done
        self.port = self.server_address[1]
        self.host = f"127.0.0.1:{self.port}"
        self.key, self.pass_ = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.turn, self.result, self.timer = threading.Lock(), None, None
        self.touch()

    def touch(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(IDLE, self.shutdown)
        self.timer.daemon = True
        self.timer.start()

    def handle_error(self, request, client_address):   # в тексте ошибки могут быть данные
        pass


class Window(BaseHTTPRequestHandler):
    timeout = 60

    def log_message(self, *a):
        pass

    def answer(self, code, body="", kind="text/html", cookie=None):
        body = body.encode("utf-8")
        self.send_response(code)
        for k, v in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", len(body)), ("Cache-Control", "no-store"), ("Content-Security-Policy", SAFE),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"), ("Cross-Origin-Opener-Policy", "same-origin")):
            self.send_header(k, str(v))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def known(self):
        """Тот же браузер, который вошёл по ключу."""
        c = SimpleCookie(self.headers.get("Cookie", "")).get(f"pdgate{self.server.port}")
        return bool(c) and hmac.compare_digest(c.value.encode(), self.server.pass_.encode())

    def do_GET(self):
        s = self.server
        if self.headers.get("Host") != s.host:
            return self.answer(403)
        if self.path != "/":
            return self.answer(404)
        if not self.known():
            return self.answer(403, "Проверка открывается из папки клиента: дважды нажмите «СПРЯТАТЬ».")
        s.touch()
        with s.turn:
            self.answer(200, s.page())

    def do_POST(self):
        s, size = self.server, self.headers.get("Content-Length", "")
        if self.headers.get("Host") != s.host or not size.isdigit() or int(size) > LIMIT:
            self.close_connection = True
            return self.answer(403)
        body = self.rfile.read(int(size)).decode("utf-8", "replace")
        if self.path == "/enter":
            q = parse_qs(body)
            with s.turn:
                ok = s.key and hmac.compare_digest(q.get("key", [""])[0].encode(), s.key.encode())
                if ok:
                    s.key = None   # второй раз по этому ключу не войти
                    s.seen(fingerprints(q.get("seen", [""])[0].split()))
            if not ok:
                return self.answer(403, "Ключ уже использован. Дважды нажмите «СПРЯТАТЬ» в папке клиента.")
            # переход отдельным шагом: пропуск со Strict не уходит с запросом, который начала другая страница
            return self.answer(200, "<!doctype html><meta charset=utf-8><script>location.replace('/')</script>", cookie=f"pdgate{s.port}={s.pass_}; HttpOnly; SameSite=Strict; Path=/")
        if self.headers.get("Origin") != f"http://{s.host}" or not self.known() or not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.answer(403)
        s.touch()
        try:
            q = json.loads(body)
            seen = fingerprints(q.get("seen") or [])
            with s.turn:
                if s.result is not None:
                    return self.answer(409)
                if self.path == "/seen":
                    s.seen(seen)
                    return self.answer(200, "{}", "application/json")
                if self.path != "/done":
                    return self.answer(404)
                res = s.done(str(q.get("text") or ""), seen, q.get("done") is True, str(q.get("stamp") or ""))
                if res["state"] == "ok":
                    s.result = res
        except (Exception, SystemExit) as e:
            print(f"Ответы не применены: {e}" if isinstance(e, SystemExit) else f"Ответы не применены, ошибка {type(e).__name__}. Подробности не выводятся, чтобы не показать данные.", flush=True)
            return self.answer(500)
        self.answer(200, json.dumps(res, ensure_ascii=False), "application/json")
        if s.result is not None:
            threading.Thread(target=s.shutdown, daemon=True).start()


def run(name, enter, page, seen, done, opener=None):
    """Открыть проверку и ждать «Готово». -> ответ или None, если окно закрыли раньше."""
    with Desk(page, seen, done) as s:
        enter.parent.mkdir(parents=True, exist_ok=True)
        enter.write_text(ENTER.replace("@PORT@", str(s.port)).replace("@KEY@", s.key).replace("@NAME@", name), "utf-8")
        print("Проверка открыта в браузере. Не закрывайте это окно, пока не нажмёте на странице «Готово».", flush=True)
        try:
            (opener or browser.open_page)(enter.as_uri())
            s.serve_forever(.3)
        except KeyboardInterrupt:
            pass
        finally:
            s.timer.cancel()
            enter.unlink(missing_ok=True)
        return s.result
