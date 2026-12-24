#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prism Practice — приложение с окном: библиотека референсов из PDF-книг по рисованию.

Запуск:  двойной щелчок по PrismPractice.exe (окно запуска, см. launcher.py), PrismPractice.bat   или   python app.py

Приложение запускает локальный сервер (только 127.0.0.1) и открывает окно браузера Edge/Chrome в режиме приложения
(без адресной строки). Если такого браузера нет — открывается обычная вкладка. Закрыть приложение можно кнопкой
«Выход» в окне или Ctrl+C в консоли.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
IDLE_EXIT_SECONDS = 240           # нет сигналов от окна и нет задач — выходим (окно закрыто)
PARENT_ENV = "PRISM_PARENT_PID"   # PrismPractice.exe передаёт свой PID: сервер живёт не дольше окна
SHUTDOWN_GRACE_SECONDS = 5        # столько даётся на обычное завершение, потом процесс гасится принудительно


def switch_to_local_environment() -> None:
    """Если рядом с программой есть .venv, запускаем Prism Practice именно из неё.

    Так системные pip-пакеты не смешиваются с зависимостями приложения, а OCR
    автоматически обнаруживается тем же Python, которым запущен сервер.
    """
    if os.name == "nt":
        env_dir = HERE / ".venv"
        env_python = env_dir / "Scripts" / "python.exe"
    else:
        env_dir = HERE / ".venv"
        env_python = env_dir / "bin" / "python"
    if not env_python.is_file():
        return
    try:
        if Path(sys.prefix).resolve() == env_dir.resolve():
            return
    except OSError:
        pass
    os.execv(str(env_python), [str(env_python), str(HERE / "app.py"), *sys.argv[1:]])


switch_to_local_environment()


def find_chromium() -> str | None:
    """Edge или Chrome для режима --app (окно без адресной строки)."""
    cands: list[str] = []
    env = os.environ
    if sys.platform.startswith("win"):
        for base in (env.get("ProgramFiles(x86)"), env.get("ProgramFiles"), env.get("LOCALAPPDATA")):
            if base:
                cands += [os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"),
                          os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
                          os.path.join(base, "Chromium", "Application", "chrome.exe"),
                          os.path.join(base, "BraveSoftware", "Brave-Browser", "Application", "brave.exe")]
    elif sys.platform == "darwin":
        cands += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome"):
        p = shutil.which(name)
        if p:
            cands.append(p)
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def open_window(url: str, profile_dir: Path, no_app_window: bool = False) -> subprocess.Popen | None:
    exe = None if no_app_window else find_chromium()
    if exe:
        profile_dir.mkdir(parents=True, exist_ok=True)
        try:
            return subprocess.Popen([exe, f"--app={url}", "--window-size=1500,940", f"--user-data-dir={profile_dir}",
                                     "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"])
        except OSError:
            pass
    webbrowser.open(url)
    return None


def already_running(port: int, lib: Path) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=1.5) as r:
            d = json.loads(r.read().decode("utf-8"))
            return d.get("app") == "prism_practice" and Path(d.get("library", "")).resolve() == lib.resolve()
    except Exception:                                            # noqa: BLE001
        return False


def wait_for_process(pid: int) -> None:
    """Возвращается, когда процесс pid завершился — любым способом, в том числе из диспетчера задач."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel32.OpenProcess(0x00100000, False, pid)      # SYNCHRONIZE
        if handle:
            kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)       # INFINITE
            kernel32.CloseHandle(handle)
        elif ctypes.get_last_error() != 87:                        # 87 — такого процесса уже нет
            threading.Event().wait()                               # следить нельзя — не выходим наугад
        return
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        except OSError:
            pass
        time.sleep(0.5)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prism Practice — библиотека референсов (приложение с окном)")
    ap.add_argument("--library", default=str(HERE / "library"), help="папка библиотеки (по умолчанию library рядом с программой)")
    ap.add_argument("--port", type=int, default=8765, help="порт (по умолчанию 8765; если занят — выберется свободный)")
    ap.add_argument("--no-window", action="store_true", help="не открывать окно, только запустить сервер")
    ap.add_argument("--browser-tab", action="store_true", help="открыть обычную вкладку браузера вместо окна приложения")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:                                        # noqa: BLE001
            pass

    # проверка зависимостей до запуска — понятным текстом, а не трассировкой
    missing = []
    for mod, pkg in (("pdfplumber", "pdfplumber"), ("pypdfium2", "pypdfium2"), ("PIL", "Pillow"), ("numpy", "numpy"), ("requests", "requests")):
        try:
            __import__(mod)
        except Exception:                                        # noqa: BLE001
            missing.append(pkg)
    if missing:
        print("Не хватает пакетов: " + ", ".join(missing) + f"\nУстановите:  {sys.executable} -m pip install -r requirements.txt")
        return 2

    from server import App, make_server

    lib = Path(args.library).resolve()
    if already_running(args.port, lib):
        print(f"Prism Practice уже запущен: http://127.0.0.1:{args.port}/ — открываю окно.")
        if not args.no_window:
            open_window(f"http://127.0.0.1:{args.port}/", lib / ".browser", args.browser_tab)
        return 0

    app = App(lib, HERE / "ui")
    httpd = None
    for port in (args.port, 0):
        try:
            httpd = make_server(app, port)
            break
        except OSError:
            continue
    if httpd is None:
        print("Не удалось занять порт для локального сервера.")
        return 3
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True, name="http")
    srv_thread.start()
    url = f"http://127.0.0.1:{app.port}/"
    print(f"Prism Practice запущен: {url}\nБиблиотека: {lib}\nЗакройте окно или нажмите «Выход» в приложении (Ctrl+C — остановить).")

    if not args.no_window:
        open_window(url, lib / ".browser", args.browser_tab)

    def watchdog() -> None:
        while True:
            time.sleep(5)
            idle = time.time() - app.last_ping
            if app.pinged and idle > IDLE_EXIT_SECONDS and not app.jobs.busy() and not app.practice_busy():
                print("Окно приложения закрыто — выхожу.")
                threading.Thread(target=httpd.shutdown, daemon=True).start()
                return

    def watch_parent(pid: int) -> None:
        wait_for_process(pid)
        print("PrismPractice.exe закрыт — останавливаю сервер.")
        force = threading.Timer(SHUTDOWN_GRACE_SECONDS, os._exit, (0,))   # импорт не должен удерживать процесс
        force.daemon = True
        force.start()
        httpd.shutdown()

    parent = os.environ.pop(PARENT_ENV, "")
    if parent.isdigit():          # нами владеет окно запуска: живём, пока жив он, тишина — не повод выходить
        threading.Thread(target=watch_parent, args=(int(parent),), daemon=True, name="parent").start()
    else:
        threading.Thread(target=watchdog, daemon=True, name="watchdog").start()
    try:
        while srv_thread.is_alive():
            time.sleep(0.4)                       # sleep, а не join: на Windows join не прерывается Ctrl+C
    except KeyboardInterrupt:
        print("\nОстанавливаю…")
    finally:
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:                                        # noqa: BLE001
            pass
        app.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
