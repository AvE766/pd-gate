"""Зашифрованная копия папки клиента: один файл, открыть можно только паролем человека.

Пароль вводят в окне программы. В параметры, журнал и вывод он не попадает: вывод читает ИИ.
Устройство: tar потоком, куски по 1 МБ под AES-256-GCM, ключ из пароля через scrypt.
В номере куска есть признак последнего, поэтому обрезанный или перемешанный файл не откроется.
"""
import errno
import getpass
import hashlib
import hmac
import os
import re
import shutil
import sys
import tarfile
import tempfile
import unicodedata
from datetime import date
from pathlib import Path, PurePosixPath

EXT = ".pdgate"
MAGIC = b"PDGATE-COPY-1\n"
CHUNK, TAG, LOG_N, MIN = 1 << 20, 16, 17, 10
HEAD = len(MAGIC) + 1 + 16 + 16   # метка, сила scrypt, соль, проверка пароля
SKIP = ("9_vault/cache/", "9_vault/build/")   # восстанавливается само


class Refuse(Exception):
    """Понятный отказ. Данных в тексте нет."""


def human():
    """Пароль вводит только человек в настоящем окне."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    if os.name != "nt":
        return True
    # пустой ввод NUL в Windows тоже называет себя терминалом: спрашиваем саму консоль
    import ctypes
    import msvcrt
    from ctypes import wintypes
    api = ctypes.WinDLL("kernel32")
    api.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    return bool(api.GetConsoleMode(msvcrt.get_osfhandle(sys.stdin.fileno()), ctypes.byref(wintypes.DWORD())))


def weak(p):
    if len(p) < MIN:
        return f"Пароль короче {MIN} знаков. Удобнее всего три-четыре случайных слова подряд."
    if p.isdigit() or len(set(p)) < 5:
        return "Такой пароль легко подобрать. Удобнее всего три-четыре случайных слова подряд."
    return ""


def ask(twice):
    if not human():
        raise Refuse("Пароль вводит человек: запустите эту команду сами в обычном окне терминала.")
    if not twice:
        return getpass.getpass("Пароль копии (на экране не виден): ")
    print("Придумайте пароль для копии. Программа его не хранит: забудете, и копию не откроет никто.")
    for _ in range(5):
        a = getpass.getpass("Пароль (на экране не виден): ")
        if weak(a):
            print(weak(a))
        elif a == getpass.getpass("Ещё раз: "):
            return a
        else:
            print("Пароли не совпали. Проверьте раскладку и Caps Lock.")
    raise Refuse("Пароль не задан, копия не сделана.")


def _keys(password, salt, log_n):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError:
        raise Refuse("Не установлен пакет cryptography. Выполните: python -m pip install -r requirements.txt") from None
    raw = Scrypt(salt=salt, length=48, n=1 << log_n, r=8, p=1).derive(unicodedata.normalize("NFC", password).encode("utf-8"))
    return AESGCM(raw[:32]), raw[32:]


def _nonce(i, last):
    # ключ у каждой копии свой (новая соль), поэтому номера куска достаточно
    return i.to_bytes(11, "big") + bytes([last])


class Writer:
    def __init__(self, f, password):
        salt = os.urandom(16)
        self.box, proof = _keys(password, salt, LOG_N)
        self.head = MAGIC + bytes([LOG_N]) + salt + proof
        self.f, self.buf, self.i = f, bytearray(), 0
        f.write(self.head)

    def _put(self, data, last):
        self.f.write(self.box.encrypt(_nonce(self.i, last), data, self.head))
        self.i += 1

    def write(self, data):
        self.buf += data
        while len(self.buf) > CHUNK:   # последний кусок ждёт finish()
            self._put(bytes(self.buf[:CHUNK]), 0)
            del self.buf[:CHUNK]
        return len(data)

    def finish(self):
        self._put(bytes(self.buf), 1)


class Reader:
    def __init__(self, f, password):
        self.head = f.read(HEAD)
        if len(self.head) < HEAD or not self.head.startswith(MAGIC):
            raise Refuse("Это не копия PD Gate, или её начало повреждено.")
        log_n = self.head[len(MAGIC)]
        if not 14 <= log_n <= 20:
            raise Refuse("Файл копии повреждён.")
        self.box, proof = _keys(password, self.head[len(MAGIC) + 1:len(MAGIC) + 17], log_n)
        if not hmac.compare_digest(proof, self.head[-16:]):
            raise Refuse("Пароль не подошёл. Проверьте раскладку и Caps Lock.")
        self.f, self.buf, self.i, self.end = f, bytearray(), 0, False
        self.next = f.read(CHUNK + TAG)

    def _more(self):
        from cryptography.exceptions import InvalidTag
        cur, self.next = self.next, self.f.read(CHUNK + TAG)
        self.end = not self.next
        try:
            self.buf += self.box.decrypt(_nonce(self.i, self.end), cur, self.head)
        except (InvalidTag, ValueError):
            raise Refuse("Файл копии повреждён или скопирован не до конца.") from None
        self.i += 1

    def read(self, n):
        while len(self.buf) < n and not self.end:
            self._more()
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def drain(self):
        while self.read(CHUNK):
            pass


class Hashing:
    """Считает отпечаток того, что прошло через чтение."""
    def __init__(self, f):
        self.f, self.h = f, hashlib.sha256()

    def read(self, n=-1):
        b = self.f.read(n)
        self.h.update(b)
        return b


def content(d):
    out = []
    for p in sorted(d.rglob("*")):
        rel = p.relative_to(d).as_posix()
        if p.is_file() and not p.is_symlink() and not rel.startswith(SKIP) and rel != "9_vault/lock" and not p.name.startswith("~$"):
            out.append((rel, p))
    return out


def _allowed(m, code):
    """Имя внутри копии не должно вывести файл за пределы папки клиента."""
    first, _, rel = m.name.partition("/")
    return (m.isfile() and re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", first) and code in (None, first) and rel and "\\" not in rel
            and not PurePosixPath(rel).is_absolute() and ".." not in rel.split("/")
            and not (os.name == "nt" and re.search(r'[:<>"|?*\x00-\x1f]', rel)))


def _walk(path, password, into=None):
    """Прочитать копию целиком. into: разложить файлы в эту папку. -> (код клиента, {имя: отпечаток})."""
    code, seen = None, {}
    with open(path, "rb") as f:
        r = Reader(f, password)
        try:
            with tarfile.open(fileobj=r, mode="r|") as tar:
                for m in tar:
                    if not _allowed(m, code):
                        raise Refuse("Внутри копии недопустимое имя файла, распаковка остановлена.")
                    code, _, rel = m.name.partition("/")
                    src = Hashing(tar.extractfile(m))
                    if into is None:
                        while src.read(CHUNK):
                            pass
                    else:
                        dst = into / rel
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        with open(dst, "xb") as o:
                            shutil.copyfileobj(src, o, CHUNK)
                        os.utime(dst, (m.mtime, m.mtime))
                    seen[rel] = src.h.hexdigest()
        except tarfile.TarError:
            raise Refuse("Файл копии повреждён.") from None
        r.drain()
    if code is None:
        raise Refuse("Копия пустая.")
    return code, seen


def same_disk(a, b):
    return a.stat().st_dev == b.stat().st_dev


def save(d, folder, password):
    """-> (готовый файл, сколько внутри файлов). Файл появляется под своим именем только после сверки."""
    try:
        fd, part = tempfile.mkstemp(".part", "pd-gate-", folder)
    except PermissionError:
        raise Refuse("В эту папку нельзя записывать. Выберите другую.") from None
    part, sums = Path(part), {}
    try:
        with os.fdopen(fd, "wb") as f:
            w = Writer(f, password)
            with tarfile.open(fileobj=w, mode="w|", format=tarfile.PAX_FORMAT) as tar:
                for rel, p in content(d):
                    with open(p, "rb") as src:
                        st, m, h = os.fstat(src.fileno()), tarfile.TarInfo(f"{d.name}/{rel}"), Hashing(src)
                        m.size, m.mtime = st.st_size, st.st_mtime
                        tar.addfile(m, h)
                        sums[rel] = h.h.hexdigest()
            w.finish()
            f.flush()
            os.fsync(f.fileno())
        if _walk(part, password) != (d.name, sums):
            raise Refuse("Записанная копия не совпала с папкой клиента и удалена. Попробуйте другой диск.")
        base, k = f"PD Gate {d.name} {date.today().isoformat()}", 2
        out = folder / (base + EXT)
        while out.exists():
            out, k = folder / f"{base} ({k}){EXT}", k + 1
        os.rename(part, out)
        return out, len(sums)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            raise Refuse("На диске не хватило места, копия не сделана.") from None
        raise
    finally:
        part.unlink(missing_ok=True)


def load(path, clients, password):
    """Разложить копию в папку клиентов. Существующего клиента не трогаем. -> (код, сколько файлов)."""
    code, sums = _walk(path, password)   # сначала целиком проверяем, потом пишем на диск
    dst = clients / code
    if dst.exists():
        raise Refuse(f"Клиент {code} здесь уже есть, поверх него копия не раскладывается. Ничего не изменено.")
    clients.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".unpack-", dir=clients) as tmp:
        ready = Path(tmp) / code
        ready.mkdir()
        if _walk(path, password, ready) != (code, sums):
            raise Refuse("Копия изменилась во время чтения. Ничего не разложено.")
        os.rename(ready, dst)
    return code, len(sums)
