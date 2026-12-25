# -*- coding: utf-8 -*-
"""Тесты окна запуска (launcher.py / launcher_core.py): переводы, .venv, зависимости,
блокировка, настоящий запуск сервера и само окно в браузере (если есть playwright)."""
import contextlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import launcher  # noqa: E402
import launcher_core as core  # noqa: E402

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

TEXTS = core.load_texts(ROOT)


def make_root(tmp: str) -> Path:
    """Копия программы во временной папке, чтобы тесты не писали журналы в настоящую."""
    root = Path(tmp) / "Prism Practice (копия)"      # пробелы, скобки и кириллица в пути
    root.mkdir()
    for item in ROOT.iterdir():
        if item.is_file() and item.suffix in (".py", ".txt", ".json", ".html"):
            shutil.copy(item, root / item.name)
    shutil.copytree(ROOT / "ui", root / "ui")
    return root


def wait_for(condition, seconds=30.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = make_root(tmp.name)
        self.launcher = core.Launcher(self.root, port=0)

    def stage(self, name):
        return next(s for s in self.launcher.snapshot()["stages"] if s["id"] == name)

    def fake_venv_python(self, text="stub"):
        python = self.launcher.venv_python()
        python.parent.mkdir(parents=True, exist_ok=True)
        python.write_text(text)
        return python


class TranslationTests(unittest.TestCase):
    def test_three_languages_have_the_same_keys(self):
        self.assertEqual(set(TEXTS), {"en", "ru", "zh"})
        for lang in ("ru", "zh"):
            self.assertEqual(sorted(TEXTS[lang]), sorted(TEXTS["en"]), lang)

    def test_placeholders_match_and_nothing_is_empty(self):
        for key, english in TEXTS["en"].items():
            for lang in core.LANGS:
                value = TEXTS[lang][key]
                self.assertTrue(value.strip(), (lang, key))
                self.assertEqual(sorted(re.findall(r"\{\d\}", value)), sorted(re.findall(r"\{\d\}", english)), (lang, key))

    def test_each_value_is_in_its_own_language(self):
        cyrillic, cjk = re.compile("[а-яё]", re.I), re.compile("[\u4e00-\u9fff]")
        for key in TEXTS["en"]:
            self.assertFalse(cyrillic.search(TEXTS["en"][key]) or cjk.search(TEXTS["en"][key]), key)
            if key != "st_python":                              # «Python» не переводится
                self.assertTrue(cyrillic.search(TEXTS["ru"][key]), key)
            if key != "download_size":                          # только числа и «MB»
                self.assertTrue(cjk.search(TEXTS["zh"][key]), key)

    def test_every_used_key_exists_and_every_key_is_used(self):
        code = (ROOT / "launcher_core.py").read_text(encoding="utf-8") + (ROOT / "launcher.py").read_text(encoding="utf-8")
        page = (ROOT / "launcher_window.html").read_text(encoding="utf-8")
        used = set(re.findall(r'["\']((?:d|err|log|why|n|fatal|close)_[a-z0-9_]+)["\']', code))
        used |= set(re.findall(r"\bt\('([a-z0-9_]+)'[,)]", page))
        used |= set(re.findall(r"'((?:title|app)_[a-z0-9_]+)'", page))
        used |= set(re.findall(r"copyState \|\| '([a-z_]+)'|ok \? '([a-z_]+)' : '([a-z_]+)'", page)[0]) - {""}
        for pair in re.findall(r"copyState = ok \? '([a-z_]+)' : '([a-z_]+)'", page):
            used |= set(pair)
        used |= {"st_" + stage for stage in core.STAGES}
        used -= {"st_", "title_", "app_"}
        self.assertEqual(sorted(used - set(TEXTS["en"])), [], "используются, но не переведены")
        self.assertEqual(sorted(set(TEXTS["en"]) - used), [], "переведены, но не используются")

    def test_program_texts_point_to_the_exe(self):
        for name in ("ui/boot.js", "ui/i18n.js"):
            self.assertNotIn("PrismPractice.bat", (ROOT / name).read_text(encoding="utf-8"), name)
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        self.assertEqual(i18n.count("boot_restart_hint:"), 3)
        self.assertIn("t('boot_restart_hint')", (ROOT / "ui" / "boot.js").read_text(encoding="utf-8"))


class PreferenceTests(Base):
    def test_first_launch_is_english_and_dark(self):
        self.assertEqual((self.launcher.lang, self.launcher.theme), ("en", "dark"))
        import server
        self.assertEqual(server.DEFAULTS["ui_lang"], "en")

    def test_choice_is_saved_for_the_program_and_keeps_other_settings(self):
        self.launcher.library.mkdir()
        settings = self.launcher.library / "settings.json"
        settings.write_text(json.dumps({"ui_lang": "ru", "theme": "light", "font": "x"}), encoding="utf-8")
        launcher = core.Launcher(self.root)
        self.assertEqual((launcher.lang, launcher.theme), ("ru", "light"))
        self.assertTrue(launcher.set_lang("zh"))
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8")), {"ui_lang": "zh", "theme": "light", "font": "x"})
        self.assertEqual(core.Launcher(self.root).lang, "zh")

    def test_unreadable_settings_are_not_overwritten(self):
        self.launcher.library.mkdir()
        settings = self.launcher.library / "settings.json"
        settings.write_text("{broken", encoding="utf-8")
        self.launcher.set_lang("ru")
        self.assertEqual(settings.read_text(encoding="utf-8"), "{broken")

    def test_unknown_language_and_changes_after_start_are_refused(self):
        self.assertFalse(self.launcher.set_lang("fr"))
        self.launcher.url = "http://127.0.0.1:1/"
        self.assertFalse(self.launcher.set_lang("ru"))
        self.assertFalse(self.launcher.start())


class VenvTests(Base):
    def run_environment(self):
        errors = []

        def target():
            try:
                self.launcher._environment()
            except core.LaunchError as error:
                errors.append(error.key)

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        return thread, errors

    def test_healthy_and_missing_and_broken_are_told_apart(self):
        self.assertEqual(self.launcher.inspect_venv()[0], "missing")
        self.launcher.venv.mkdir()
        self.assertEqual(self.launcher.inspect_venv(), ("broken", "", "why_no_python"))
        self.fake_venv_python("not a program")
        self.assertEqual(self.launcher.inspect_venv(), ("broken", "", "why_not_starting"))
        shutil.rmtree(self.launcher.venv)
        subprocess.run([sys.executable, "-m", "venv", str(self.launcher.venv)], check=True, capture_output=True)
        status, version, _ = self.launcher.inspect_venv()
        self.assertEqual((status, version.split(".")[0]), ("ok", "3"))

    def test_broken_venv_is_only_touched_after_yes(self):
        package = self.launcher.venv / "Lib" / "site-packages" / "torch-2.5.0.dist-info"
        package.mkdir(parents=True)
        self.launcher.state["phase"] = "running"
        thread, errors = self.run_environment()
        self.assertTrue(wait_for(lambda: self.launcher.snapshot()["phase"] == "ask"))
        ask = self.launcher.snapshot()["ask"]
        self.assertEqual((ask["reason"], ask["packages"]), ("why_no_python", ["torch"]))
        self.launcher.answer(False)
        thread.join(20)
        self.assertEqual(errors, ["err_declined"])
        self.assertTrue(package.is_dir())

    def test_yes_keeps_the_old_folder_and_builds_a_new_one(self):
        (self.launcher.venv / "keep").mkdir(parents=True)
        self.launcher.state["phase"] = "running"
        thread, errors = self.run_environment()
        self.assertTrue(wait_for(lambda: self.launcher.snapshot()["phase"] == "ask"))
        self.launcher.answer(True)
        thread.join(120)
        self.assertEqual(errors, [])
        backups = list(self.root.glob(".venv.broken-*"))
        self.assertEqual(len(backups), 1)
        self.assertTrue((backups[0] / "keep").is_dir())
        self.assertTrue(self.launcher.venv_python().is_file())

    def test_without_python_the_venv_is_left_alone(self):
        self.launcher.venv.mkdir()
        with mock.patch.object(self.launcher, "find_python", return_value=None):
            with self.assertRaises(core.LaunchError) as caught:
                self.launcher._environment()
        self.assertEqual(caught.exception.key, "err_no_python")
        self.assertTrue(self.launcher.venv.is_dir())


class DependencyTests(Base):
    def setUp(self):
        super().setUp()
        self.launcher.venv.mkdir()
        self.imports = 0
        self.pip_code = 0
        self.commands = []
        self.marker = self.launcher.venv / core.MARKER

        def probe(argv):
            if "-c" in argv:
                return self.imports, ""
            return 0, "--progress-bar <progress_bar>  Specify type [auto, on, off, raw]"

        def run(argv, on_line=None):
            self.commands.append(argv)
            if self.pip_code == 0:
                self.imports = 0
            return self.pip_code

        self.launcher._probe, self.launcher._run = probe, run

    def digest(self):
        return core.requirements_digest(self.root / "requirements.txt")

    def test_comments_and_line_endings_do_not_reinstall(self):
        path = self.root / "requirements.txt"
        before = self.digest()
        path.write_bytes(b"# new comment\r\n" + path.read_bytes().replace(b"\n", b"\r\n") + b"\r\n")
        self.assertEqual(self.digest(), before)
        path.write_text(path.read_text() + "\nanother-package>=1\n")
        self.assertNotEqual(self.digest(), before)

    def test_unchanged_requirements_skip_pip(self):
        self.marker.write_text(self.digest())
        self.launcher._dependencies()
        self.assertEqual(self.commands, [])
        self.assertEqual(self.stage("deps")["key"], "d_uptodate")

    def test_changed_requirements_reinstall_even_if_imports_work(self):
        self.marker.write_text("old")
        self.launcher._dependencies()
        self.assertEqual(len(self.commands), 1)                      # без обновления pip: пакеты уже есть
        self.assertIn("requirements.txt", self.commands[0][-3])
        self.assertEqual(self.commands[0][-2:], ["--progress-bar", "raw"])
        self.assertEqual(self.marker.read_text(), self.digest())

    def test_failed_update_can_be_skipped_only_if_the_program_still_works(self):
        self.pip_code = 1
        with self.assertRaises(core.LaunchError) as caught:
            self.launcher._dependencies()
        self.assertTrue(caught.exception.can_skip)
        self.assertFalse(self.marker.exists())
        self.launcher._skip_deps = True
        self.launcher._dependencies()
        self.assertEqual(self.stage("deps")["key"], "d_skipped")
        self.imports = 1
        with self.assertRaises(core.LaunchError) as caught:
            self.launcher._dependencies()
        self.assertFalse(caught.exception.can_skip)

    def test_pip_output_drives_the_status_line(self):
        self.assertTrue(self.launcher._pip_line("Collecting pdfplumber>=0.11"))
        self.assertTrue(self.launcher._pip_line("  Downloading numpy-2.0.0-cp312-win_amd64.whl (12.6 MB)"))
        self.assertFalse(self.launcher._pip_line("Progress 1048576 of 2097152"))
        self.assertEqual(self.launcher.snapshot()["download"], {"name": "numpy", "done": 1048576, "total": 2097152})


class LockTests(Base):
    def test_second_launch_waits_for_the_first(self):
        first = core.FileLock(self.root / ".launcher.lock")
        self.assertTrue(first.acquire())
        self.addCleanup(first.release)
        self.assertFalse(core.FileLock(self.root / ".launcher.lock").acquire())
        with mock.patch.object(self.launcher, "_environment") as environment, \
                mock.patch.object(self.launcher, "_dependencies"), \
                mock.patch.object(self.launcher, "_server", return_value="http://127.0.0.1:1/"):
            self.launcher.start()
            self.assertTrue(wait_for(lambda: self.launcher.snapshot()["notice"] == "n_waiting"))
            environment.assert_not_called()
            first.release()
            self.assertTrue(wait_for(lambda: self.launcher.snapshot()["phase"] == "ready"))
            environment.assert_called_once()

    def test_closing_the_window_stops_a_waiting_launch(self):
        first = core.FileLock(self.root / ".launcher.lock")
        self.assertTrue(first.acquire())
        self.addCleanup(first.release)
        self.launcher.start()
        self.assertTrue(wait_for(lambda: self.launcher.snapshot()["notice"] == "n_waiting"))
        self.launcher.close()
        self.assertEqual(self.launcher.snapshot()["phase"], "cancelled")


def stub_environment(launcher_object):
    """Без настоящих .venv и pip: сервер запускается тем же Python, что и тесты."""
    launcher_object.venv_python = lambda: Path(sys.executable)
    launcher_object._environment = lambda: None
    launcher_object._dependencies = lambda: None
    return launcher_object


def api(url, path, body=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=5) as response:
        cookie = response.headers["Set-Cookie"].split(";", 1)[0]
    request = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Cookie": cookie, "Content-Type": "application/json"})
    with opener.open(request, timeout=10) as response:
        return json.loads(response.read())


def process_gone(pid):
    """Только для Linux (/proc); зомби, которого некому прибрать, тоже считается завершённым."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] == "Z"
    except OSError:
        return True


def slow_import(root, hangs_on_exit=False):
    """Подменяет импорт книги долгой задачей. hangs_on_exit — её поток не даёт Python завершиться,
    как рабочие потоки ThreadPoolExecutor в настоящем импорте."""
    body = ("    with ThreadPoolExecutor(1) as pool:\n        pool.submit(time.sleep, 60).result()\n"
            if hangs_on_exit else "    time.sleep(60)\n")
    (root / "import_book.py").write_text(
        "import time\nfrom concurrent.futures import ThreadPoolExecutor\n\ndef run_argv(argv):\n" + body,
        encoding="utf-8")


def start_job(url, root):
    pdf = root / "book.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    api(url, "api/jobs", {"kind": "import", "params": {"pdf": str(pdf), "level": "none"}})
    assert wait_for(lambda: api(url, "api/ping")["busy"], 10)


def start_server_without_owner(app, library):
    """app.py без PrismPractice.exe: так он работает после .bat и так работал после прежней версии окна."""
    env = {k: v for k, v in os.environ.items() if k != core.PARENT_ENV}
    proc = subprocess.Popen([sys.executable, "-u", str(app), "--no-window", "--library", str(library), "--port", "0"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    for raw in proc.stdout:
        match = core.URL_RE.search(raw.decode("utf-8", "replace"))
        if match:
            return proc, match.group(0)
    raise AssertionError("сервер не запустился")


def stop_process(proc):
    if proc.poll() is None:
        proc.kill()
    proc.wait(10)
    if proc.stdout:
        proc.stdout.close()


class ServerCase(Base):
    def setUp(self):
        super().setUp()
        stub_environment(self.launcher)

    def run_launcher(self):
        self.assertTrue(self.launcher.run(), self.launcher.snapshot())
        url = self.launcher.url
        proc = self.launcher._server_proc
        if proc:
            self.addCleanup(stop_process, proc)
        self.addCleanup(core.request_quit, url)
        return url

    def leftover_server(self):
        """Сервер, оставшийся в фоне: его адрес записан в библиотеке, хозяина нет."""
        library = self.root / "library"
        proc, url = start_server_without_owner(self.root / "app.py", library)
        self.addCleanup(stop_process, proc)
        (library / ".launcher_url").write_text(url, encoding="ascii")
        return proc, url


class ShutdownTests(ServerCase):
    """Пока жив PrismPractice.exe, жив сервер; не стало .exe — не стало и сервера."""

    def test_closing_the_window_stops_the_server(self):
        url = self.run_launcher()
        proc = self.launcher._server_proc
        self.assertTrue(core.is_our_server(url, self.launcher.library))
        self.launcher.close()
        self.assertIsNotNone(proc.poll(), "процесс сервера остался")
        self.assertTrue(core.server_gone(url), "порт всё ещё отвечает")
        self.assertIn("The local server is stopped.", (self.root / "launcher.log").read_text(encoding="utf-8"))

    def test_quit_button_inside_the_program_then_closing(self):
        url = self.run_launcher()
        self.assertTrue(core.request_quit(url))                      # «Выход» в настройках программы
        self.assertTrue(wait_for(lambda: core.server_gone(url), 10))
        self.launcher.close()
        self.assertIsNotNone(self.launcher._server_proc.poll())

    def test_import_that_will_not_stop_is_killed_on_close(self):
        slow_import(self.root, hangs_on_exit=True)
        url = self.run_launcher()
        start_job(url, self.root)
        proc = self.launcher._server_proc
        with mock.patch.object(core, "QUIT_TIMEOUT", 2):
            self.launcher.close()
        self.assertIsNotNone(proc.poll())
        self.assertTrue(core.server_gone(url))

    def killed_launcher(self, busy):
        """Запускает «.exe» отдельным процессом и убивает его, как «Снять задачу» в диспетчере."""
        helper = self.root / "helper.py"
        helper.write_text(
            "import sys, time\nfrom pathlib import Path\nimport launcher_core as core\n"
            "l = core.Launcher(Path(__file__).parent, port=0)\n"
            "l.venv_python = lambda: Path(sys.executable)\n"
            "l._environment = l._dependencies = lambda: None\n"
            "assert l.run(), l.snapshot()\n"
            "print(l.url, l._server_proc.pid, flush=True)\n"
            "time.sleep(600)\n", encoding="utf-8")
        owner = subprocess.Popen([sys.executable, str(helper)], stdout=subprocess.PIPE, cwd=str(self.root))
        self.addCleanup(stop_process, owner)
        url, pid = owner.stdout.readline().decode().split()
        self.addCleanup(core.request_quit, url)
        if busy:
            start_job(url, self.root)
        self.assertFalse(core.server_gone(url))
        owner.kill()                                                 # ни close(), ни finally не выполнятся
        owner.wait(10)
        return url, int(pid)

    def test_killing_the_launcher_stops_the_server(self):
        url, pid = self.killed_launcher(busy=False)
        self.assertTrue(wait_for(lambda: core.server_gone(url), 15), "сервер пережил .exe")
        if sys.platform.startswith("linux"):
            self.assertTrue(wait_for(lambda: process_gone(pid), 15))

    @unittest.skipUnless(sys.platform.startswith("linux"), "проверка процесса через /proc")
    def test_killing_the_launcher_during_an_import_still_ends_the_process(self):
        slow_import(self.root, hangs_on_exit=True)
        url, pid = self.killed_launcher(busy=True)
        self.assertTrue(wait_for(lambda: process_gone(pid), 20), "процесс сервера остался висеть")
        self.assertTrue(core.server_gone(url))

    def test_silence_does_not_stop_a_server_that_has_a_window(self):
        """После сна компьютера или долгого сворачивания сервер не должен выйти из-под открытого окна."""
        app = self.root / "app.py"
        source = app.read_text(encoding="utf-8")
        self.assertIn("IDLE_EXIT_SECONDS = 240", source)
        app.write_text(source.replace("IDLE_EXIT_SECONDS = 240", "IDLE_EXIT_SECONDS = 1"), encoding="utf-8")
        owned = self.run_launcher()
        api(owned, "api/ping")
        control, control_url = start_server_without_owner(app, self.root / "other library")
        self.addCleanup(stop_process, control)
        api(control_url, "api/ping")
        self.assertEqual(control.wait(30), 0)                        # без хозяина тишина по-прежнему гасит сервер
        self.assertIsNone(self.launcher._server_proc.poll())
        self.assertFalse(core.server_gone(owned))


class LeftoverServerTests(ServerCase):
    def test_idle_leftover_is_replaced_by_an_owned_server(self):
        old, _ = self.leftover_server()
        url = self.run_launcher()
        self.assertEqual(old.wait(10), 0, "старый сервер не остановлен")
        self.assertIsNotNone(self.launcher._server_proc)
        self.assertTrue(core.is_our_server(url, self.launcher.library))
        self.launcher.close()
        self.assertTrue(core.server_gone(url))

    def test_busy_leftover_is_reused_and_stopped_on_close(self):
        slow_import(self.root)
        old, old_url = self.leftover_server()
        start_job(old_url, self.root)
        url = self.run_launcher()
        self.assertEqual(url, old_url)                               # импорт не прерываем
        self.assertIsNone(self.launcher._server_proc)
        self.assertIsNone(old.poll())
        self.launcher.close()                                        # но вместе с окном закрывается и он
        self.assertTrue(core.server_gone(url))
        self.assertEqual(old.wait(10), 0)


class CloseQuestionTests(ServerCase):
    def add_practice(self):
        with contextlib.closing(sqlite3.connect(str(self.root / "library" / "library.db"))) as db, db:
            db.execute("INSERT INTO practice_tasks(id,title,created_at,status) VALUES(1,'t','2026-01-01','active')")
            db.execute("INSERT INTO practice_sessions(task_id,started_at) VALUES(1,'2026-01-01')")

    def test_no_question_when_nothing_is_running(self):
        url = self.run_launcher()
        self.assertEqual(core.server_activity(url), {"jobs": False, "practice": False})
        with mock.patch.object(launcher, "ask_yes_no") as ask:
            self.assertTrue(launcher.may_close(self.launcher))
        ask.assert_not_called()

    def test_running_import_is_confirmed_in_the_language_chosen_in_the_program(self):
        slow_import(self.root)
        url = self.run_launcher()
        start_job(url, self.root)
        core.write_language(self.launcher.library, "ru")             # сменили язык уже внутри программы
        for answer in (False, True):
            with mock.patch.object(launcher, "ask_yes_no", return_value=answer) as ask:
                self.assertEqual(launcher.may_close(self.launcher), answer)
            ask.assert_called_once_with(TEXTS["ru"]["close_jobs"])

    def test_practice_session_is_confirmed(self):
        url = self.run_launcher()
        self.add_practice()
        self.assertEqual(core.server_activity(url), {"jobs": False, "practice": True})
        with mock.patch.object(launcher, "ask_yes_no", return_value=False) as ask:
            self.assertFalse(launcher.may_close(self.launcher))
        ask.assert_called_once_with(TEXTS["en"]["close_practice"])

    def test_dead_server_never_blocks_closing(self):
        self.launcher.url = "http://127.0.0.1:1/"
        self.assertTrue(launcher.may_close(self.launcher))


class ServerTests(ServerCase):
    def test_server_crash_is_reported_with_its_output(self):
        (self.root / "app.py").write_text("print('boom'); raise SystemExit(3)\n")
        self.assertFalse(self.launcher.run())
        state = self.launcher.snapshot()
        self.assertEqual((state["phase"], state["error"]["key"], state["error"]["args"]), ("error", "err_server", ["3"]))
        self.assertEqual(self.stage("server")["state"], "error")
        self.assertIn("boom", state["log"])
        self.assertIn("boom", (self.root / "launcher.log").read_text(encoding="utf-8"))

    def test_retry_after_an_error_works(self):
        (self.root / "app.py").write_text("raise SystemExit(3)\n")
        self.assertFalse(self.launcher.run())
        (self.root / "app.py").write_text("print('http://127.0.0.1:1/', flush=True)\n")
        self.assertTrue(self.launcher.start())
        self.assertTrue(wait_for(lambda: self.launcher.snapshot()["phase"] == "ready"))
        self.assertIsNone(self.launcher.snapshot()["error"])

    def test_silent_server_times_out(self):
        (self.root / "app.py").write_text("import time; time.sleep(60)\n")
        with mock.patch.object(core, "SERVER_TIMEOUT", 1):
            self.assertFalse(self.launcher.run())
        self.assertEqual(self.launcher.snapshot()["error"]["key"], "err_server_timeout")

    def test_closing_during_startup_stops_the_child(self):
        (self.root / "app.py").write_text("import time; time.sleep(60)\n")
        self.launcher.start()
        self.assertTrue(wait_for(lambda: self.launcher._proc is not None))
        proc = self.launcher._proc
        self.launcher.close()
        self.assertTrue(wait_for(lambda: proc.poll() is not None, 10))


class FakeWebview:
    """Подставной модуль pywebview: проверяем, как launcher.main() его использует."""

    class Events(list):
        def __iadd__(self, handler):
            self.append(handler)
            return self

        def wait(self, timeout=None):
            return True

    class Window:
        def __init__(self, kw):
            self.kw, self.scripts, self.destroyed, self.hidden = kw, [], False, False
            self.events = type("E", (), {})()
            self.events.loaded, self.events.closed = FakeWebview.Events(), FakeWebview.Events()
            self.events.closing = FakeWebview.Events()
            self.url = None

        def load_url(self, url):
            self.url = url

        def evaluate_js(self, script):
            self.scripts.append(script)

        def hide(self):
            self.hidden = True

        def destroy(self):
            self.destroyed = True

    def __init__(self):
        self.windows, self.started, self.settings = [], {}, {}

    def create_window(self, title, **kw):
        self.windows.append(self.Window(kw))
        return self.windows[-1]

    def start(self, func, **kw):
        self.started = kw


class ExeFlowTests(Base):
    """launcher.main() целиком, с настоящим app.py: что происходит от двойного щелчка до закрытия окна."""

    def setUp(self):
        super().setUp()
        patches = [mock.patch.object(launcher, "app_root", return_value=self.root),
                   mock.patch.object(core.Launcher, "venv_python", lambda self: Path(sys.executable)),
                   mock.patch.object(core.Launcher, "_environment", lambda self: None),
                   mock.patch.object(core.Launcher, "_dependencies", lambda self: None)]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def run_main(self, fake):
        with mock.patch.dict(sys.modules, {"webview": fake}):
            return launcher.main(["--port", "0"])

    def test_double_click_work_close_leaves_nothing_behind(self):
        test, seen = self, {}

        class Session(FakeWebview):
            def start(self, func, **kw):
                window = self.windows[0]
                func()                                               # окно показано — пошёл запуск
                test.assertTrue(wait_for(lambda: window.url), "программа не открылась")
                seen["url"] = window.url
                test.assertFalse(core.server_gone(window.url))
                test.assertTrue(window.kw["js_api"].open_page(window.url + "files/book.pdf"))  # открыли читалку
                reader = self.windows[1]
                test.assertTrue(wait_for(lambda: reader.url), "читалка не получила адрес")
                test.assertIn("<body", reader.kw["html"])           # сначала пустая страница, потом книга
                test.assertNotIn(False, [handler() for handler in window.events.closing])
                test.assertTrue(window.hidden and reader.hidden, "окна не пропали сразу")
                for handler in window.events.closed:                 # пользователь закрыл главное окно
                    handler()
                seen["reader_closed"] = reader.destroyed

        self.assertEqual(self.run_main(Session()), 0)
        self.assertTrue(core.server_gone(seen["url"]), "после закрытия окна программа всё ещё отвечает")
        self.assertTrue(seen["reader_closed"], "окно читалки осталось открытым")
        lock = core.FileLock(self.root / ".window.lock")
        self.assertTrue(lock.acquire(), "блокировка окна не освобождена")
        lock.release()

    def hold_window_lock(self):
        lock = core.FileLock(self.root / ".window.lock")
        self.assertTrue(lock.acquire())
        self.addCleanup(lock.release)
        return lock

    def test_second_start_only_brings_the_open_window_forward(self):
        self.hold_window_lock()
        (self.root / ".window.pid").write_text("4242")
        fake = FakeWebview()
        with mock.patch.object(launcher, "focus_window", return_value=True) as focus, \
                mock.patch.object(launcher, "message_box") as box:
            self.assertEqual(self.run_main(fake), 0)
        focus.assert_called_once_with(4242)
        box.assert_not_called()
        self.assertEqual(fake.windows, [])

    def test_second_start_without_a_window_explains_the_task_manager(self):
        self.hold_window_lock()
        fake = FakeWebview()
        with mock.patch.object(launcher, "CLOSING_WAIT", 0.5), mock.patch.object(launcher, "message_box") as box:
            self.assertEqual(self.run_main(fake), 0)
        box.assert_called_once_with(TEXTS["en"]["fatal_hung"])
        self.assertEqual(fake.windows, [])

    def test_start_waits_for_the_previous_copy_to_finish_closing(self):
        lock = self.hold_window_lock()
        timer = threading.Timer(0.8, lock.release)
        timer.start()
        self.addCleanup(timer.join)
        fake = FakeWebview()
        self.assertEqual(self.run_main(fake), 0)
        self.assertEqual(len(fake.windows), 1)

    def test_task_manager_shows_the_program_by_name(self):
        strings = []

        class Node:
            def __init__(self, *args, **kw):
                pass

        class String(Node):
            def __init__(self, *args):
                strings.append(args)

        scope = {name: Node for name in ("VSVersionInfo", "FixedFileInfo", "StringFileInfo", "StringTable",
                                         "VarFileInfo", "VarStruct")}
        scope["StringStruct"] = String
        eval((ROOT / "version_info.txt").read_text(encoding="utf-8"), scope)
        self.assertIn(("FileDescription", "Prism Practice"), strings)
        build = (ROOT / "build.bat").read_text(encoding="utf-8")
        self.assertIn('--version-file "%~dp0version_info.txt"', build)


class WindowSetupTests(Base):
    def test_window_is_created_with_the_needed_options(self):
        fake = FakeWebview()
        with mock.patch.dict(sys.modules, {"webview": fake}), \
                mock.patch.object(launcher, "app_root", return_value=self.root):
            self.assertEqual(launcher.main([]), 0)
        window = fake.windows[0]
        self.assertIn("Prism Practice", window.kw["html"])
        self.assertTrue(window.kw["text_select"] and window.kw["zoomable"])
        self.assertLessEqual(window.kw["min_size"], (500, 400))     # узкие раскладки программы достижимы, как в Edge
        self.assertFalse(fake.started["private_mode"])              # настройки панелей сохраняются
        self.assertTrue(fake.settings["ALLOW_DOWNLOADS"])
        for handler in window.events.loaded:
            handler()
        self.assertEqual(window.scripts, [launcher.LINKS_JS])

    def test_only_own_pages_open_in_a_second_window(self):
        opened = []
        api = launcher.Api(self.launcher, opened.append)
        self.assertFalse(api.open_page("http://127.0.0.1:8765/files/a.html"))     # сервер ещё не запущен
        self.launcher.url = "http://127.0.0.1:8765/"
        self.assertTrue(api.open_page("http://127.0.0.1:8765/files/a.html"))
        for url in ("https://example.com/", "http://127.0.0.1:87650/", "file:///C:/x"):
            self.assertFalse(api.open_page(url), url)
        self.assertEqual(opened, ["http://127.0.0.1:8765/files/a.html"])

    def test_quitting_the_program_closes_reader_windows_too(self):
        main, reader = FakeWebview.Window({}), FakeWebview.Window({})
        main.load_url = lambda url: None
        with mock.patch.object(core, "server_gone", return_value=True), mock.patch.object(launcher.time, "sleep"):
            closed = mock.Mock()
            closed.is_set.return_value, closed.wait.return_value = False, False
            launcher.hand_over(main, "http://127.0.0.1:1/", closed, [reader])
        self.assertTrue(main.destroyed and reader.destroyed)


@unittest.skipIf(sync_playwright is None, "playwright не установлен")
class WindowTests(Base):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def open_page(self):
        self.calls, self.errors = [], []
        page = self.browser.new_page(viewport={"width": 1280, "height": 820})
        self.addCleanup(page.close)
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.expose_function("__poll", self.launcher.snapshot)
        page.expose_function("__call", lambda *a: self.calls.append(list(a)))
        page.add_init_script("""window.pywebview = {api: {poll: n => window.__poll(n),
            set_lang: v => window.__call('set_lang', v), answer: v => window.__call('answer', v),
            retry: v => window.__call('retry', v)}};""")
        file = self.root / "page.html"
        file.write_text(core.build_page(self.launcher), encoding="utf-8")
        page.goto(file.as_uri())
        return page

    def test_error_state_opens_console_and_offers_retry_and_copy(self):
        self.launcher.log("Библиотека: C:\\Prism\\library")
        self.launcher.state["phase"] = "running"
        self.launcher._stage("deps", "active", "d_installing")
        self.launcher._fail(core.LaunchError("err_deps", 1, can_skip=True))
        page = self.open_page()
        expect(page.locator("#title")).to_have_text("Prism Practice could not start")
        expect(page.locator(".l-step[data-id=deps]")).to_have_attribute("data-state", "error")
        expect(page.locator("#console")).to_be_visible()
        expect(page.locator("#console")).to_contain_text("Library: C:\\Prism\\library")
        for button in ("#retry", "#copy", "#skip"):
            expect(page.locator(button)).to_be_visible()
        expect(page.locator(".l-step[data-id=deps] .l-det")).to_have_text("Failed")
        page.set_viewport_size({"width": 860, "height": 600})         # наименьший размер окна
        for button in ("#retry", "#copy", "#skip"):
            expect(page.locator(button)).to_be_in_viewport()
        page.click("#copy")
        expect(page.locator("#copy")).to_contain_text("Copied")
        page.click("#retry")
        page.click("#skip")
        self.assertTrue(wait_for(lambda: page.wait_for_timeout(50) or len(self.calls) == 2, 5))
        self.assertEqual(self.calls, [["retry", False], ["retry", True]])

        page.click("#lang button[data-lang=zh]")
        expect(page.locator("#title")).to_have_text("Prism Practice 启动失败")
        expect(page.locator("#console")).to_contain_text("资料库：C:\\Prism\\library")
        page.click("#lang button[data-lang=ru]")
        expect(page.locator("#retry")).to_contain_text("Повторить")
        self.assertEqual(self.errors, [])

    def test_own_new_tab_links_stay_inside_the_app(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        opened, popups = [], []
        page.route("http://app.test/**", lambda route: route.fulfill(content_type="text/html", body=(
            '<a id="own" target="_blank" href="/files/book.pdf"><b>PDF</b></a>'
            '<a id="out" target="_blank" href="http://other.test/">site</a>')))
        page.context.route("http://other.test/**", lambda route: route.fulfill(body="x"))
        page.expose_function("__open", lambda url: opened.append(url))
        page.goto("http://app.test/")
        page.evaluate("window.pywebview = {api: {open_page: url => window.__open(url)}}")
        page.evaluate(launcher.LINKS_JS)
        page.evaluate(launcher.LINKS_JS)                              # повторная вставка не удваивает окна
        page.on("popup", lambda popup: popups.append(popup))
        page.click("#own b")
        page.wait_for_timeout(200)
        self.assertEqual((opened, popups), (["http://app.test/files/book.pdf"], []))
        with page.expect_popup():
            page.click("#out")                                        # чужие ссылки не перехватываем
        self.assertEqual(len(opened), 1)

    def test_damaged_venv_asks_before_doing_anything(self):
        self.launcher.state.update(phase="ask", ask={"reason": "why_not_starting", "packages": ["easyocr", "torch"],
                                                     "backup": ".venv.broken-1"})
        page = self.open_page()
        expect(page.locator("#ask")).to_be_visible()
        expect(page.locator("#asktags")).to_contain_text("easyocr")
        expect(page.locator("#no")).to_be_focused()                  # Enter по умолчанию ничего не пересоздаёт
        page.click("#yes")
        page.wait_for_timeout(100)
        self.assertEqual(self.calls, [["answer", True]])
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
