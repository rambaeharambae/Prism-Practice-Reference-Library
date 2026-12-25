# -*- coding: utf-8 -*-
"""Запуск Prism Practice без .bat: Python, .venv, зависимости, локальный сервер.

Модуль не знает про окно и использует только стандартную библиотеку. Окно (launcher.py)
читает состояние через snapshot() и отвечает на вопрос о .venv через answer(), поэтому
всё поведение проверяется тестами без графики. Все тексты — ключи из launcher_i18n.json.
"""
from __future__ import annotations

import contextlib
import copy
import ctypes
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

PY_MIN, PY_MAX = (3, 12), (3, 14)
PY_ORDER = ("3.12", "3.14", "3.13")                        # тот же порядок, что в PrismPractice.bat
VERSION_CODE = "import sys; print('%d.%d.%d' % sys.version_info[:3]); print(sys.prefix)"
IMPORT_CODE = "import pdfplumber, pypdfium2, PIL, numpy, requests"
MARKER = ".prism_requirements"                             # хэш requirements.txt; лежит внутри .venv
HEAVY = {"torch", "torchvision", "easyocr", "rapidocr", "rapidocr_onnxruntime", "onnxruntime",
         "paddleocr", "paddlepaddle", "pytesseract"}
STAGES = ("python", "venv", "deps", "server", "open")
LANGS = ("en", "ru", "zh")
DEFAULT_LANG = "en"
URL_RE = re.compile(r"http://127\.0\.0\.1:\d+/")
LOG_LIMIT = 4000
LOG_FILE_LIMIT = 2_000_000
SERVER_TIMEOUT = 120
QUIT_TIMEOUT = 8                                           # столько ждём сервер после просьбы «Выход»
PARENT_ENV = "PRISM_PARENT_PID"                            # то же имя, что в app.py
PROBE_TIMEOUT = 120
WINDOWS = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_SPAWN_LOCK = threading.Lock()


class Cancelled(Exception):
    """Окно закрыли во время запуска."""


class LaunchError(Exception):
    def __init__(self, key: str, *args, can_skip: bool = False):
        super().__init__(key)
        self.key, self.params, self.can_skip = key, [str(a) for a in args], can_skip


# --------------------------------------------------------------------------- тексты и настройки
def load_texts(root: Path) -> dict:
    try:
        return json.loads((root / "launcher_i18n.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def translate(texts: dict, lang: str, key: str, *args) -> str:
    text = texts.get(lang, {}).get(key) or texts.get(DEFAULT_LANG, {}).get(key) or key
    for i, value in enumerate(args):
        text = text.replace("{%d}" % i, str(value))
    return text


def _read_settings(library: Path) -> dict | None:
    """{} — файла ещё нет; None — файл есть, но не читается (тогда его не трогаем)."""
    path = library / "settings.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_preferences(library: Path) -> tuple[str, str]:
    """Язык и тема из настроек самой программы. Первый запуск — английский и тёмная тема."""
    data = _read_settings(library) or {}
    lang = data.get("ui_lang") if data.get("ui_lang") in LANGS else DEFAULT_LANG
    theme = "light" if data.get("theme") == "light" else "dark"
    return lang, theme


def write_language(library: Path, lang: str) -> bool:
    """Выбор языка в окне запуска действует и внутри программы: пишем его в settings.json."""
    data = _read_settings(library)
    if data is None:
        return False
    data["ui_lang"] = lang
    try:
        library.mkdir(parents=True, exist_ok=True)
        tmp = library / "settings.launcher.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, library / "settings.json")
    except OSError:
        return False
    return True


# --------------------------------------------------------------------------- внешние процессы
def child_env(extra: dict | None = None) -> dict:
    env = dict(os.environ)
    if getattr(sys, "frozen", False):                      # не передаём дочернему Python внутренности .exe
        bundle = os.path.normcase(getattr(sys, "_MEIPASS", ""))
        for name in list(env):
            if name.startswith(("_PYI", "_MEI")) or name in ("PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY"):
                del env[name]
        if bundle:
            env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep)
                                          if not os.path.normcase(p).startswith(bundle))
    env["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = "false"      # Python Install Manager не должен сам ничего скачивать
    env.update(extra or {})
    return env


def spawn(argv: list[str], **kw) -> subprocess.Popen:
    """Popen без чёрного окна и без DLL-путей, принадлежащих самому .exe (требование PyInstaller)."""
    reset_dll = WINDOWS and getattr(sys, "frozen", False)
    kw.setdefault("stdin", subprocess.DEVNULL)             # у оконного .exe нет своего stdin
    if WINDOWS:
        kw.setdefault("creationflags", NO_WINDOW)
    else:
        kw.setdefault("start_new_session", True)           # чтобы останавливать всё дерево процессов
    with _SPAWN_LOCK:
        if reset_dll:
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            return subprocess.Popen(argv, **kw)
        finally:
            if reset_dll:
                ctypes.windll.kernel32.SetDllDirectoryW(getattr(sys, "_MEIPASS", None))


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=NO_WINDOW, timeout=10)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        proc.kill()
        proc.wait(5)


class FileLock:
    """Блокировка средствами ОС: снимается сама, даже если процесс убили."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._file = None

    def acquire(self) -> bool:
        handle = open(self.path, "a+b")
        try:
            handle.seek(0)
            if WINDOWS:
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._file = handle
        return True

    def release(self) -> None:
        if self._file is None:
            return
        with contextlib.suppress(OSError):
            if WINDOWS:
                import msvcrt
                self._file.seek(0)
                msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
        self._file.close()
        self._file = None


# --------------------------------------------------------------------------- связь с сервером программы
_opener: urllib.request.OpenerDirector | None = None


def _open(request, timeout: float):
    """Запросы к 127.0.0.1 — всегда мимо системного прокси.

    Объект один на всё время работы: в Python 3.12+ каждый новый заново читает системные сертификаты,
    и на Windows это заметно задерживало, в частности, закрытие окна.
    """
    global _opener
    if _opener is None:
        _opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return _opener.open(request, timeout=timeout)


def is_our_server(url: str, library: Path) -> bool:
    try:
        with _open(url + "ping", 1.5) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data.get("app") == "prism_practice" and Path(data.get("library", "")).resolve() == library.resolve()
    except Exception:                                      # noqa: BLE001
        return False


def server_gone(url: str) -> bool:
    """True только при отказе в соединении: медленный (занятый) сервер — не повод закрывать окно."""
    try:
        with _open(url + "ping", 5) as response:
            response.read()
        return False
    except urllib.error.URLError as error:
        return isinstance(error.reason, ConnectionError)
    except ConnectionError:
        return True
    except Exception:                                      # noqa: BLE001
        return False


def _session(url: str) -> dict:
    """Заголовки с cookie программы: без неё API сервера отвечает 403."""
    with _open(url, 5) as response:
        cookie = response.headers.get("Set-Cookie", "").split(";", 1)[0]
        response.read()
    return {"Cookie": cookie}


def server_activity(url: str) -> dict | None:
    """{'jobs': идёт импорт или перевод, 'practice': идёт практика}; None — сервер не отвечает."""
    def get(path: str) -> dict:
        with _open(urllib.request.Request(url + path, headers=headers), 5) as response:
            return json.loads(response.read().decode("utf-8"))

    try:
        headers = _session(url)
        state = get("api/ping?activity=1")
    except Exception:                                      # noqa: BLE001
        return None
    practice = state.get("practice")
    if practice is None:                                   # сервер прошлой версии: практику спрашиваем отдельно
        with contextlib.suppress(Exception):
            practice = get("api/practice").get("active")
    return {"jobs": bool(state.get("busy")), "practice": bool(practice)}


def request_quit(url: str) -> bool:
    """То же, что кнопка «Выход» внутри программы."""
    try:
        headers = {**_session(url), "Content-Type": "application/json"}
        with _open(urllib.request.Request(url + "api/quit", data=b"{}", headers=headers, method="POST"), 5) as response:
            response.read()
        return True
    except Exception:                                      # noqa: BLE001
        return False


def wait_gone(url: str, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while not server_gone(url):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.2)
    return True


def requirements_digest(path: Path) -> str:
    """Хэш только значимых строк: переносы строк и комментарии переустановку не вызывают."""
    lines = [line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    return hashlib.sha256("\n".join(line for line in lines if line).encode("utf-8")).hexdigest()


def app_version(root: Path) -> str:
    try:
        found = re.search(r'^VERSION\s*=\s*"([^"]+)"', (root / "server.py").read_text(encoding="utf-8"), re.M)
    except OSError:
        return ""
    return found.group(1) if found else ""


# --------------------------------------------------------------------------- сам запуск
class Launcher:
    def __init__(self, root: Path, library: str | Path | None = None, port: int = 8765):
        self.root = Path(root).resolve()
        self.library = Path(library).resolve() if library else self.root / "library"
        self.port = port
        self.venv = self.root / ".venv"
        self.texts = load_texts(self.root)
        self.lang, self.theme = read_preferences(self.library)
        self.version = app_version(self.root)
        self.on_ready = None                               # callback(url)
        self.url: str | None = None
        self._mutex = threading.RLock()
        self._cancel = threading.Event()
        self._reply = threading.Event()
        self._yes = False
        self._skip_deps = False
        self._collected = 0
        self._proc: subprocess.Popen | None = None         # venv, pip или ещё не готовый сервер
        self._server_proc: subprocess.Popen | None = None  # наш сервер: живёт не дольше окна
        self._thread: threading.Thread | None = None
        self._log: list = []                               # str — вывод программ; dict — наши сообщения
        self._dropped = 0
        self.state = self._fresh_state()

    @staticmethod
    def _fresh_state() -> dict:
        return {"phase": "idle", "progress": 0, "notice": "", "error": None, "ask": None, "download": None,
                "stages": [{"id": s, "state": "pending", "key": "", "args": []} for s in STAGES]}

    # ------------------------------------------------------------ то, что вызывает окно
    def start(self, skip_deps: bool = False) -> bool:
        with self._mutex:
            if self.url or (self._thread and self._thread.is_alive()):
                return False
            self._skip_deps = skip_deps
            self._thread = threading.Thread(target=self.run, daemon=True, name="launcher")
            self._thread.start()
        return True

    def snapshot(self, since: int = 0) -> dict:
        with self._mutex:
            data = copy.deepcopy(self.state)
            data.update(lang=self.lang, theme=self.theme, log=self._log[max(0, since - self._dropped):],
                        next=self._dropped + len(self._log))
            return data

    def answer(self, yes: bool) -> None:
        with self._mutex:
            if self.state["phase"] != "ask":
                return
            self._yes = bool(yes)
        self._reply.set()

    def set_lang(self, lang: str) -> bool:
        if lang not in LANGS or self.url:
            return False
        self.lang = lang
        write_language(self.library, lang)
        return True

    def cancel(self) -> None:
        self._cancel.set()
        self._reply.set()
        proc = self._proc
        if proc:
            kill_tree(proc)

    def close(self) -> None:
        """Окно закрыто — закрывается всё: и незаконченная установка, и сервер программы."""
        if not self.url:
            self.cancel()
            if self._thread:
                self._thread.join(10)
        self.stop_server()                                 # мог успеть запуститься, пока мы останавливали

    def server_exited(self) -> bool:
        """Наш процесс сервера уже завершился. Для сервера, оставшегося от прошлого запуска, всегда False."""
        return self._server_proc is not None and self._server_proc.poll() is not None

    def stop_server(self) -> None:
        """Сначала просим сервер выйти, как по кнопке «Выход»; не послушался — завершаем принудительно.

        Завершается только сам процесс сервера, не его дерево: среди потомков могут быть программы,
        которые пользователь открыл из библиотеки (просмотрщик PDF, проводник).
        """
        url, proc = self.url, self._server_proc
        if not url:                                        # сервер не успел стать готовым
            if proc:
                kill_tree(proc)
            return
        self.note("log_stopping")
        exited = self.server_exited()                      # уже вышел, например по кнопке «Выход»
        if not exited:
            request_quit(url)
            if proc:
                try:
                    proc.wait(QUIT_TIMEOUT)
                    exited = True
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(OSError, subprocess.SubprocessError):
                        proc.kill()
                        proc.wait(5)
        # Свой процесс вышел сам — порт не проверяем: на Windows отказ в соединении идёт около двух секунд.
        if exited or wait_gone(url, QUIT_TIMEOUT):
            self.note("log_stopped")
        else:
            self.note("log_not_stopped", url)

    # ------------------------------------------------------------ состояние и журнал
    def _stage(self, stage: str, state: str, key: str = "", *args) -> None:
        with self._mutex:
            item = self.state["stages"][STAGES.index(stage)]
            item.update(state=state, key=key, args=[str(a) for a in args])

    def _advance(self, value: int) -> None:
        with self._mutex:
            self.state["progress"] = max(self.state["progress"], int(value))

    def log(self, entry) -> None:
        with self._mutex:
            self._log.append(entry)
            extra = len(self._log) - LOG_LIMIT
            if extra > 0:
                del self._log[:extra]
                self._dropped += extra
        line = entry if isinstance(entry, str) else translate(self.texts, DEFAULT_LANG, entry["k"], *entry["a"])
        with contextlib.suppress(OSError):
            with open(self.root / "launcher.log", "a", encoding="utf-8", errors="replace") as handle:
                handle.write(line + "\n")

    def note(self, key: str, *args) -> None:
        self.log({"k": key, "a": [str(a) for a in args]})

    def _check_cancel(self) -> None:
        if self._cancel.is_set():
            raise Cancelled

    def _display(self, argv: list[str]) -> str:
        parts = []
        for part in argv:
            part = str(part).replace(str(self.root) + os.sep, "")
            parts.append(f'"{part}"' if " " in part else part)
        return "> " + " ".join(parts)

    # ------------------------------------------------------------ запуск команд
    def _probe(self, argv: list[str]) -> tuple[int, str]:
        """Короткая проверочная команда: вывод не показываем."""
        self._check_cancel()
        try:
            proc = spawn(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(self.root),
                         env=child_env({"PYTHONIOENCODING": "utf-8"}))
        except OSError as error:
            return 127, str(error)
        self._proc = proc
        try:
            output, _ = proc.communicate(timeout=PROBE_TIMEOUT)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            raise LaunchError("err_timeout", Path(argv[0]).name) from None
        self._check_cancel()
        return proc.returncode, output.decode("utf-8", "replace")

    def _run(self, argv: list[str], on_line=None) -> int:
        """Долгая команда: каждая строка вывода сразу попадает в консоль окна."""
        self._check_cancel()
        self.log(self._display(argv))
        try:
            proc = spawn(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(self.root),
                         env=child_env({"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}))
        except OSError as error:
            self.log(str(error))
            return 127
        self._proc = proc
        if self._cancel.is_set():
            kill_tree(proc)
        with proc.stdout:
            for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if on_line is None or on_line(line):
                    self.log(line)
        code = proc.wait()
        self._check_cancel()
        return code

    # ------------------------------------------------------------ Python и .venv
    def venv_python(self) -> Path:
        return self.venv / ("Scripts/python.exe" if WINDOWS else "bin/python")

    def find_python(self) -> tuple[list[str], str] | None:
        if WINDOWS:
            commands = [["py", f"-{v}"] for v in PY_ORDER] + [["python"]]
        else:
            commands = [[f"python{v}"] for v in PY_ORDER] + [["python3"], ["python"]]
        for command in commands:
            executable = shutil.which(command[0])
            if not executable:
                continue
            command = [executable, *command[1:]]
            code, output = self._probe([*command, "-c", VERSION_CODE])
            found = re.search(r"^(\d+)\.(\d+)\.(\d+)\s*$", output, re.M)
            if code == 0 and found and PY_MIN <= (int(found[1]), int(found[2])) <= PY_MAX:
                return command, ".".join(found.groups())
        return None

    def inspect_venv(self) -> tuple[str, str, str]:
        """('missing' | 'ok' | 'broken', версия Python, ключ причины)."""
        if not self.venv.exists():
            return "missing", "", ""
        python = self.venv_python()
        if not python.is_file():
            return "broken", "", "why_no_python"
        code, output = self._probe([str(python), "-c", VERSION_CODE])
        lines = output.strip().splitlines()
        if code or len(lines) < 2:
            self.log(output.strip())
            return "broken", "", "why_not_starting"
        version, prefix = lines[-2].strip(), lines[-1].strip()
        if os.path.normcase(os.path.realpath(prefix)) != os.path.normcase(os.path.realpath(self.venv)):
            return "broken", version, "why_not_venv"
        if self._probe([str(python), "-m", "pip", "--version"])[0]:
            self.note("log_repair_pip")                    # сначала чиним без пересоздания
            if self._run([str(python), "-m", "ensurepip", "--upgrade"]) or \
                    self._probe([str(python), "-m", "pip", "--version"])[0]:
                return "broken", version, "why_no_pip"
        return "ok", version, ""

    def heavy_packages(self) -> list[str]:
        found = set()
        for pattern in ("Lib/site-packages/*.dist-info", "lib/python*/site-packages/*.dist-info"):
            for info in self.venv.glob(pattern):
                name = info.name[:-len(".dist-info")].rsplit("-", 1)[0].lower().replace("-", "_")
                if name in HEAVY:
                    found.add(name)
        return sorted(found)

    def _confirm_rebuild(self, reason: str) -> None:
        backup = self.venv.with_name(".venv.broken-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        self._reply.clear()
        with self._mutex:
            self.state["ask"] = {"reason": reason, "packages": self.heavy_packages(), "backup": backup.name}
            self.state["phase"] = "ask"
        while not self._reply.wait(0.1):
            self._check_cancel()
        self._check_cancel()
        with self._mutex:
            self.state["ask"] = None
            self.state["phase"] = "running"
        if not self._yes:
            raise LaunchError("err_declined")
        try:
            self.venv.rename(backup)                       # не удаляем: пакеты пользователя остаются на диске
        except OSError:
            raise LaunchError("err_venv_locked") from None
        self.note("log_backup", backup.name)

    def _environment(self) -> None:
        self._stage("python", "active", "d_searching")
        status, version, reason = self.inspect_venv()
        if status == "ok":
            if not PY_MIN <= tuple(int(x) for x in version.split(".")[:2]) <= PY_MAX:
                self.note("log_py_unsupported", version)
            self._stage("python", "done", "d_python", version)
            self._stage("venv", "done", "d_venv_ok")
            self._advance(15)
            return
        found = self.find_python()
        if not found:
            raise LaunchError("err_no_python")             # .venv при этом не трогаем
        command, version = found
        self._stage("python", "done", "d_python", version)
        self._advance(5)
        if status == "broken":
            self._stage("venv", "active", "d_venv_broken")
            self._confirm_rebuild(reason)
        self._stage("venv", "active", "d_venv_creating")
        if self._run([*command, "-m", "venv", str(self.venv)]) or not self.venv_python().is_file():
            shutil.rmtree(self.venv, ignore_errors=True)   # недоделанную папку создали мы сами только что
            raise LaunchError("err_venv")
        self._stage("venv", "done", "d_venv_created")
        self._advance(15)

    # ------------------------------------------------------------ зависимости
    def _pip_line(self, line: str) -> bool:
        """Разбирает вывод pip для строки состояния. False — строку в консоль не добавлять."""
        progress = re.match(r"\s*Progress (\d+) of (\d+)\s*$", line)
        if progress:
            with self._mutex:
                if self.state["download"]:
                    self.state["download"].update(done=int(progress[1]), total=int(progress[2]))
            return False
        collecting = re.match(r"\s*Collecting ([A-Za-z0-9_.\-]+)", line)
        downloading = re.match(r"\s*Downloading (\S+)", line)
        if collecting:
            self._collected += 1
            self._stage("deps", "active", "d_resolving", collecting[1])
            self._advance(15 + min(40, 3 * self._collected))
            with self._mutex:
                self.state["download"] = None
        elif downloading:
            filename = downloading[1].rsplit("/", 1)[-1]
            if not filename.endswith(".metadata"):
                name = filename.split("-")[0]
                self._stage("deps", "active", "d_downloading", name)
                with self._mutex:
                    self.state["download"] = {"name": name, "done": 0, "total": 0}
        elif line.startswith("Installing collected packages"):
            self._stage("deps", "active", "d_unpacking")
            self._advance(70)
            with self._mutex:
                self.state["download"] = None
        elif line.startswith("Successfully installed"):
            self._advance(82)
        return True

    def _imports_ok(self) -> bool:
        return self._probe([str(self.venv_python()), "-c", IMPORT_CODE])[0] == 0

    def _dependencies(self) -> None:
        python = str(self.venv_python())
        requirements = self.root / "requirements.txt"
        digest = requirements_digest(requirements)
        marker = self.venv / MARKER
        saved = ""
        with contextlib.suppress(OSError):
            saved = marker.read_text(encoding="ascii", errors="replace").strip()
        self._stage("deps", "active", "d_checking")
        imports_ok = self._imports_ok()
        if imports_ok and saved == digest:
            self._stage("deps", "done", "d_uptodate")
            self._advance(85)
            return
        if imports_ok and self._skip_deps:                 # «Запустить без обновления» после ошибки
            self._stage("deps", "done", "d_skipped")
            self._advance(85)
            return
        self._collected = 0
        self._stage("deps", "active", "d_changed" if saved and saved != digest else "d_installing")
        if not imports_ok and self._run([python, "-m", "pip", "install", "--upgrade", "pip"]):
            self.note("log_pip_upgrade_failed")
        command = [python, "-m", "pip", "install", "-r", str(requirements)]
        if re.search(r"--progress-bar.{0,500}?\braw\b", self._probe([python, "-m", "pip", "install", "--help"])[1], re.S):
            command += ["--progress-bar", "raw"]
        code = self._run(command, on_line=self._pip_line)
        with self._mutex:
            self.state["download"] = None
        if code:
            raise LaunchError("err_deps", code, can_skip=imports_ok)
        if not self._imports_ok():
            raise LaunchError("err_imports")
        with contextlib.suppress(OSError):
            marker.write_text(digest, encoding="ascii")
        self._stage("deps", "done", "d_installed")
        self._advance(85)

    # ------------------------------------------------------------ сервер программы
    def _find_running(self) -> str | None:
        candidates = []
        with contextlib.suppress(OSError):
            candidates.append((self.library / ".launcher_url").read_text(encoding="ascii", errors="replace").strip())
        candidates.append(f"http://127.0.0.1:{self.port}/")
        return next((u for u in candidates if URL_RE.fullmatch(u) and is_our_server(u, self.library)), None)

    def _server(self) -> str:
        self._stage("server", "active", "d_starting")
        self._advance(86)
        command = [str(self.venv_python()), "-u", str(self.root / "app.py"), "--no-window",
                   "--library", str(self.library), "--port", str(self.port)]
        self.log(self._display(command))
        # Вывод сервера — в файл, а не в канал: его никто не обязан вычитывать, пока открыта программа.
        output = self.root / "server.log"
        with open(output, "wb") as sink:
            proc = spawn(command, stdout=sink, stderr=subprocess.STDOUT, cwd=str(self.root),
                         env=child_env({PARENT_ENV: str(os.getpid())}))
        self._proc = self._server_proc = proc
        if self._cancel.is_set():
            kill_tree(proc)
        url, pending, deadline = None, b"", time.monotonic() + SERVER_TIMEOUT
        with open(output, "rb") as reader:
            while True:
                self._check_cancel()
                finished = proc.poll() is not None
                chunk = reader.read()
                pending += chunk
                *lines, pending = pending.split(b"\n")
                if finished and not chunk and pending:
                    lines, pending = [*lines, pending], b""
                for raw in lines:
                    line = raw.decode("utf-8", "replace").rstrip("\r")
                    self.log(line)
                    match = URL_RE.search(line)
                    url = url or (match and match.group(0))
                if url and not chunk:                      # дочитали всё, что сервер успел напечатать
                    break
                if finished and not chunk:
                    break
                if time.monotonic() > deadline:
                    kill_tree(proc)
                    raise LaunchError("err_server_timeout", SERVER_TIMEOUT)
                time.sleep(0.15)
        if not url:
            raise LaunchError("err_server", proc.poll())
        self._proc = None                                  # дальше им занимается stop_server(), не cancel()
        with contextlib.suppress(OSError):
            (self.library / ".launcher_url").write_text(url, encoding="ascii")
        return url

    def _replace_leftover(self, url: str) -> bool:
        """Сервер остался от прошлого запуска. Свободный заменяем своим — тот завершится вместе с окном.

        Занятый (идёт импорт или перевод) не трогаем: подключаемся к нему и остановим при закрытии окна.
        Практику замена не прерывает — она записана в базе и продолжается на новом сервере.
        """
        activity = server_activity(url)
        if not activity or activity["jobs"]:
            return False
        self.note("log_replacing", url)
        return request_quit(url) and wait_gone(url, QUIT_TIMEOUT)

    # ------------------------------------------------------------ весь путь
    def _rotate_log(self) -> None:
        path = self.root / "launcher.log"
        with contextlib.suppress(OSError):
            if path.stat().st_size > LOG_FILE_LIMIT:
                os.replace(path, self.root / "launcher.log.old")

    def _fail(self, error: LaunchError) -> None:
        with self._mutex:
            stages = self.state["stages"]
            current = next((s for s in stages if s["state"] == "active"), None) \
                or next((s for s in stages if s["state"] == "pending"), stages[-1])
            current.update(state="error", key="d_failed", args=[])
            self.state.update(phase="error", notice="", ask=None, download=None,
                              error={"key": error.key, "args": error.params, "can_skip": error.can_skip})
        self.note(error.key, *error.params)

    def run(self) -> bool:
        with self._mutex:
            self.state = self._fresh_state()
            self.state["phase"] = "running"
        self._rotate_log()
        self.log(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} · Prism Practice {self.version} ---")
        lock = FileLock(self.root / ".launcher.lock")
        url = None
        try:
            try:
                while not lock.acquire():                  # другой запуск сейчас устанавливает зависимости
                    if not self.state["notice"]:
                        self.note("n_waiting")
                        with self._mutex:
                            self.state["notice"] = "n_waiting"
                    self._check_cancel()
                    time.sleep(0.3)
            except OSError as error:
                raise LaunchError("err_write", error) from None
            with self._mutex:
                self.state["notice"] = ""
            url = self._find_running()
            if url and self._replace_leftover(url):
                url = None
            if url:
                for stage in STAGES[:3]:
                    self._stage(stage, "done")
                self._stage("server", "done", "d_running")
                self.note("log_already", url)
            else:
                self._environment()
                self._dependencies()
                url = self._server()
                self._stage("server", "done", "d_server_ok")
            with self._mutex:
                self.url = url
                self._stage("open", "done")
                self.state.update(phase="ready", progress=100)
        except Cancelled:
            with self._mutex:
                self.state["phase"] = "cancelled"
        except LaunchError as error:
            self._fail(error)
        except Exception as error:                         # noqa: BLE001
            self.log(traceback.format_exc().rstrip())
            self._fail(LaunchError("err_unexpected", f"{type(error).__name__}: {error}"))
        finally:
            lock.release()
        if self.url and self.on_ready:
            self.on_ready(self.url)
        return bool(self.url)


# --------------------------------------------------------------------------- страница окна
def build_page(launcher: Launcher) -> str:
    """Собирает окно из шаблона и стилей и значков самой программы — отсюда единый дизайн."""
    root = launcher.root
    page = (root / "launcher_window.html").read_text(encoding="utf-8")

    def as_js(value) -> str:
        return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")

    initial = launcher.snapshot()
    initial.pop("log")
    for mark, value in (("__VERSION__", launcher.version), ("__THEME__", launcher.theme), ("__LANG__", launcher.lang),
                        ("__INITIAL__", as_js(initial)), ("__TEXTS__", as_js(launcher.texts)),
                        ("/*__APP_STYLE__*/", (root / "ui" / "style.css").read_text(encoding="utf-8")),
                        ("/*__APP_ICONS__*/", (root / "ui" / "icons.js").read_text(encoding="utf-8"))):
        page = page.replace(mark, value)
    return page
