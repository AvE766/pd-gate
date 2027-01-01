"""Открыть страницу в браузере по умолчанию.

webbrowser.open для file:// в Windows идёт через старую связку htmlfile и может открыть
Internet Explorer, хотя браузером по умолчанию выбран другой.
"""
import os
import subprocess
import webbrowser


def command():
    """Команда браузера, выбранного для http в параметрах Windows."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice") as k:
        prog = winreg.QueryValueEx(k, "ProgId")[0]
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\shell\open\command") as k:
        return winreg.QueryValueEx(k, None)[0]


def open_page(url):
    if os.name == "nt":
        try:
            line = command()
            if "%1" in line:
                subprocess.Popen(line.replace("%1", url))
                return True
        except OSError:
            pass
    return webbrowser.open(url)
