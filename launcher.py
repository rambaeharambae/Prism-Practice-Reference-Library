# -*- coding: utf-8 -*-
"""Окно запуска Prism Practice. Из этого файла build.bat собирает PrismPractice.exe.

Вся логика — в launcher_core.py; здесь только окно (pywebview + Microsoft Edge WebView2):
сначала в нём идёт прогресс запуска, затем в том же окне открывается программа.

Правило одно: пока жив PrismPractice.exe, жив и сервер программы; закрыли окно — не остаётся ничего.
Поэтому окно одно на папку программы, а .exe не выходит, пока не остановит сервер.
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import os
import sys
import threading
import time
from pathlib import Path

import launcher_core as core

TITLE = "Prism Practice"
CLOSING_WAIT = 25            # столько ждём, пока прошлый экземпляр без окна договорит с сервером
EXIT_GRACE = 10              # после этого процесс гасится, даже если что-то внутри не отпускает его

# pywebview отдаёт ссылки target="_blank" обычному браузеру, а у того нет cookie программы — читалка и PDF
# ответили бы 403. Свои ссылки поэтому открываем вторым окном; внешние по-прежнему уходят в браузер.
LINKS_JS = """(() => {
  if (window.__prismLinks) return;
  window.__prismLinks = true;
  const open = e => {
    const a = e.target.closest && e.target.closest('a[target="_blank"]');
    if (!a || a.origin !== location.origin || e.button > 1 || !window.pywebview?.api?.open_page) return;
    e.preventDefault();
    window.pywebview.api.open_page(a.href);
  };
  document.addEventListener('click', open, true);
  document.addEventListener('auxclick', open, true);
})()"""


def app_root() -> Path:
    """Папка программы: рядом с .exe (или рядом с этим файлом при запуске без сборки)."""
    return Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent


class Api:
    """Методы, доступные странице окна как window.pywebview.api.*"""

    def __init__(self, launcher: core.Launcher, new_window=None):
        self._launcher = launcher                          # с «_», чтобы pywebview не выставлял объект в JS
        self._new_window = new_window

    def poll(self, since=0):
        return self._launcher.snapshot(int(since))

    def set_lang(self, lang):
        return self._launcher.set_lang(str(lang))

    def answer(self, yes):
        self._launcher.answer(bool(yes))

    def retry(self, skip_deps=False):
        return self._launcher.start(bool(skip_deps))

    def open_page(self, url):
        """Читалка или PDF в отдельном окне. Только адреса своего сервера."""
        base = self._launcher.url
        if not base or not str(url).startswith(base) or not self._new_window:
            return False
        self._new_window(str(url))
        return True


def message_box(text: str) -> None:
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)
    elif sys.stderr:
        print(text, file=sys.stderr)


def ask_yes_no(text: str) -> bool:
    """Вопрос перед закрытием. По умолчанию «Нет»: случайный Enter ничего не прерывает."""
    if os.name != "nt":
        return True
    flags = 0x04 | 0x30 | 0x100 | 0x2000               # Да/Нет, предупреждение, вторая кнопка, поверх окна
    return ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags) == 6


def focus_window(pid: int) -> bool:
    """Выводит вперёд окно уже запущенного экземпляра. False — окна у него нет."""
    if os.name != "nt" or not pid:
        return False
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found: list = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(visit, 0)
    if not found:
        return False
    if user32.IsIconic(found[0]):
        user32.ShowWindow(found[0], 9)                     # SW_RESTORE
    user32.SetForegroundWindow(found[0])
    return True


def claim_window(root: Path, say) -> tuple[bool, core.FileLock | None]:
    """(можно ли открываться, блокировка). Одно окно на папку программы.

    Второй запуск выводит вперёд уже открытое окно. Если прошлый экземпляр ещё закрывается
    (окна нет, блокировка занята), ждём его, а не открываемся поверх.
    """
    lock = core.FileLock(root / ".window.lock")
    pid_file = root / ".window.pid"
    deadline = time.monotonic() + CLOSING_WAIT
    while True:
        try:
            if lock.acquire():
                with contextlib.suppress(OSError):
                    pid_file.write_text(str(os.getpid()), encoding="ascii")
                return True, lock
        except OSError:                                    # папка не пишется — об этом скажет само окно
            return True, None
        pid = 0
        with contextlib.suppress(OSError, ValueError):
            pid = int(pid_file.read_text(encoding="ascii"))
        if focus_window(pid):
            return False, None
        if time.monotonic() > deadline:
            say("fatal_hung")
            return False, None
        time.sleep(0.3)


def may_close(launcher: core.Launcher) -> bool:
    """False отменяет закрытие окна. Спрашиваем, только если закрытие что-то прервёт."""
    activity = core.server_activity(launcher.url) if launcher.url else None
    key = "" if not activity else "close_jobs" if activity["jobs"] else "close_practice" if activity["practice"] else ""
    if not key:
        return True
    lang = core.read_preferences(launcher.library)[0]      # язык могли сменить уже внутри программы
    return ask_yes_no(core.translate(launcher.texts, lang, key))


def window_size() -> tuple[int, int]:
    """1500×940, как у прежнего окна программы, но не больше рабочей области экрана."""
    if os.name == "nt":
        from ctypes import wintypes
        area = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0):
            return min(1500, area.right - area.left), min(940, area.bottom - area.top)
    return 1280, 820


def hand_over(window, url: str, closed: threading.Event, extra: list) -> None:
    """Открывает программу в этом же окне и закрывает его, когда сервер остановлен («Выход»)."""
    time.sleep(0.7)                                        # чтобы было видно «100%»
    if closed.is_set():
        return
    window.load_url(url)
    misses = 0
    while not closed.wait(1.5):
        misses = misses + 1 if core.server_gone(url) else 0
        if misses >= 2:
            for other in [*extra, window]:                 # вместе с открытыми читалками
                with contextlib.suppress(Exception):       # окно могли уже закрыть
                    other.destroy()
            return


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--library")
    parser.add_argument("--port", type=int, default=8765)
    args, _ = parser.parse_known_args(argv)                # у оконного .exe некуда печатать ошибки аргументов
    launcher = core.Launcher(app_root(), args.library, args.port)

    def say(key: str, *params) -> None:
        message_box(core.translate(launcher.texts, launcher.lang, key, *params))

    needed = ("app.py", "requirements.txt", "launcher_window.html", "launcher_i18n.json", "ui/style.css", "ui/icons.js")
    missing = [name for name in needed if not (launcher.root / name).is_file()]
    if missing:
        message_box(f"PrismPractice.exe must be in the Prism Practice folder, next to app.py.\n"
                    f"Missing: {', '.join(missing)}\n{launcher.root}")
        return 1
    try:
        import webview
    except ImportError as error:
        say("fatal_window", error)
        return 1

    allowed, lock = claim_window(launcher.root, say)
    if not allowed:
        return 0
    webview.settings["ALLOW_DOWNLOADS"] = True              # иначе не сохранить PDF из встроенного просмотрщика
    width, height = window_size()
    extra: list = []                                       # окна читалок и PDF

    def create(**content):
        window = webview.create_window(
            TITLE, js_api=api, width=width, height=height, min_size=(860, 600),
            background_color="#f3f4f7" if launcher.theme == "light" else "#1a1b1e",
            text_select=True, zoomable=True, **content)    # по умолчанию pywebview запрещает и то и другое
        window.events.loaded += lambda: window.evaluate_js(LINKS_JS)
        return window

    api = Api(launcher, lambda url: extra.append(create(url=url)))
    window = create(html=core.build_page(launcher))
    closed = threading.Event()

    def on_closed() -> None:
        closed.set()
        for other in extra:                                # читалки закрываются вместе с главным окном
            with contextlib.suppress(Exception):
                other.destroy()

    window.events.closing += lambda: may_close(launcher)
    window.events.closed += on_closed
    launcher.on_ready = lambda url: threading.Thread(
        target=hand_over, args=(window, url, closed, extra), daemon=True).start()

    def started() -> None:
        if os.name == "nt" and getattr(webview, "renderer", "") == "mshtml":      # нет WebView2
            say("fatal_webview2")
            window.destroy()
            return
        launcher.start()

    try:
        # private_mode=False — иначе программа забывала бы сортировку и состояние панелей
        webview.start(started, gui="edgechromium" if os.name == "nt" else None, private_mode=False,
                      storage_path=str(launcher.library / ".webview"))
    except Exception as error:                             # noqa: BLE001
        say("fatal_window", f"{type(error).__name__}: {error}")
        return 1
    finally:
        closed.set()
        launcher.close()
        if lock:
            lock.release()
    return 0


if __name__ == "__main__":
    status = main()
    # Выход обычным путём; если потоки оконной библиотеки его задержат, процесс всё равно не останется висеть.
    guard = threading.Timer(EXIT_GRACE, os._exit, (status,))
    guard.daemon = True
    guard.start()
    sys.exit(status)
