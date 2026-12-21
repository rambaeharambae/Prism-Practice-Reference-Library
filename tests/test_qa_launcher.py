# -*- coding: utf-8 -*-
"""QA: app.py — запуск, повторный запуск, занятый порт, автозавершение (F-01, E-xx, S-xx, C-04)."""
from __future__ import annotations

import builtins
import http.client
import json
import os
import socket
import sys
import threading
import time
from unittest.mock import MagicMock

import pytest

import app as launcher
import server as server_mod
from conftest import ROOT


# --------------------------------------------------------------------------- find_chromium / open_window
def test_find_chromium_returns_first_existing_candidate_on_linux(monkeypatch, tmp_path):
    fake = tmp_path / "chromium"
    fake.write_text("#!/bin/sh\n")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(launcher.shutil, "which", lambda n: str(fake) if n == "chromium" else None)
    assert launcher.find_chromium() == str(fake)


def test_find_chromium_ignores_which_results_that_do_not_exist(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(launcher.shutil, "which", lambda n: "/definitely/not/here/" + n)
    assert launcher.find_chromium() is None


def test_find_chromium_on_windows_checks_edge_before_chrome(monkeypatch, tmp_path):
    base = tmp_path / "PF"
    edge = base / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    chrome = base / "Google" / "Chrome" / "Application" / "chrome.exe"
    for p in (edge, chrome):
        p.parent.mkdir(parents=True)
        p.write_text("x")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    monkeypatch.setenv("ProgramFiles", str(base))
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(launcher.shutil, "which", lambda n: None)
    assert launcher.find_chromium() == str(edge)
    edge.unlink()
    assert launcher.find_chromium() == str(chrome)


def test_open_window_launches_app_mode_with_private_profile(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "find_chromium", lambda: "/usr/bin/fake-chrome")
    popen = MagicMock(return_value="proc")
    monkeypatch.setattr(launcher.subprocess, "Popen", popen)
    profile = tmp_path / "lib" / ".browser"
    assert launcher.open_window("http://127.0.0.1:1/", profile) == "proc"
    argv = popen.call_args[0][0]
    assert argv[0] == "/usr/bin/fake-chrome" and "--app=http://127.0.0.1:1/" in argv and f"--user-data-dir={profile}" in argv
    assert profile.is_dir()


@pytest.mark.parametrize("exe,no_app,popen_error", [(None, False, None), ("/x/chrome", True, None), ("/x/chrome", False, OSError("denied"))])
def test_open_window_falls_back_to_default_browser_tab(monkeypatch, tmp_path, exe, no_app, popen_error):
    monkeypatch.setattr(launcher, "find_chromium", lambda: exe)
    popen = MagicMock(side_effect=popen_error) if popen_error else MagicMock()
    monkeypatch.setattr(launcher.subprocess, "Popen", popen)
    wb = MagicMock()
    monkeypatch.setattr(launcher.webbrowser, "open", wb)
    assert launcher.open_window("http://127.0.0.1:1/", tmp_path / "p", no_app) is None
    wb.assert_called_once_with("http://127.0.0.1:1/")
    if no_app or exe is None:
        popen.assert_not_called()


# --------------------------------------------------------------------------- already_running
@pytest.fixture()
def live(app, server):
    return app, server


def test_already_running_recognises_own_library_through_the_real_ping_endpoint(live, lib):
    app, _ = live
    assert launcher.already_running(app.port, lib) is True


def test_already_running_is_false_for_other_library_closed_port_or_foreign_server(live, lib, tmp_path):
    app, _ = live
    assert launcher.already_running(app.port, tmp_path / "another_library") is False
    s = socket.socket(); s.bind(("127.0.0.1", 0)); closed = s.getsockname()[1]; s.close()
    assert launcher.already_running(closed, lib) is False


@pytest.mark.parametrize("payload", [b"not json", b'{"app": "other"}', b"[]", b'{"app": "prism_practice"}', b""])
def test_already_running_rejects_foreign_http_servers(payload, lib):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Length", str(len(payload))); self.end_headers(); self.wfile.write(payload)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    t.start()
    try:
        assert launcher.already_running(srv.server_address[1], lib) is False
    finally:
        srv.shutdown(); srv.server_close()


# --------------------------------------------------------------------------- переход в .venv
def test_switch_to_local_environment_is_noop_without_venv_and_execs_when_present(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "HERE", tmp_path)
    execv = MagicMock()
    monkeypatch.setattr(launcher.os, "execv", execv)
    launcher.switch_to_local_environment()
    execv.assert_not_called()
    py = tmp_path / ".venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    py.parent.mkdir(parents=True)
    py.write_text("x")
    monkeypatch.setattr(sys, "argv", ["app.py", "--no-window"])
    launcher.switch_to_local_environment()
    execv.assert_called_once()
    assert execv.call_args[0][0] == str(py) and execv.call_args[0][1][1:] == [str(tmp_path / "app.py"), "--no-window"]


def test_switch_to_local_environment_does_not_loop_when_already_inside_venv(monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "HERE", tmp_path)
    py = tmp_path / ".venv" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")
    py.parent.mkdir(parents=True)
    py.write_text("x")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".venv"))
    execv = MagicMock()
    monkeypatch.setattr(launcher.os, "execv", execv)
    launcher.switch_to_local_environment()
    execv.assert_not_called()


# --------------------------------------------------------------------------- main()
@pytest.fixture()
def run_main(monkeypatch, tmp_path):
    """Запускает main() в потоке, перехватывая App и HTTP-сервер, чтобы тест мог остановить приложение."""
    captured: dict = {}
    real_app, real_make = server_mod.App, server_mod.make_server

    class SpyApp(real_app):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            captured["app"] = self

    def spy_make(app, port):
        httpd = real_make(app, port)
        captured["httpd"] = httpd
        return httpd

    monkeypatch.setattr(server_mod, "App", SpyApp)
    monkeypatch.setattr(server_mod, "make_server", spy_make)
    real_sleep = time.sleep
    monkeypatch.setattr(launcher.time, "sleep", lambda s: real_sleep(min(s, 0.02)))
    results: dict = {}

    def start(argv):
        t = threading.Thread(target=lambda: results.setdefault("rc", launcher.main(argv)), daemon=True)
        t.start()
        end = time.time() + 10
        while "httpd" not in captured and time.time() < end and t.is_alive():
            real_sleep(0.01)
        return t, captured, results

    yield start
    httpd = captured.get("httpd")
    if httpd:
        httpd.shutdown()


def get_cookie_and_ping(port):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", "/", headers={"Host": f"127.0.0.1:{port}"})
    r = c.getresponse(); r.read()
    cookie = r.getheader("Set-Cookie").split(";", 1)[0]
    c.close()
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", "/api/ping", headers={"Host": f"127.0.0.1:{port}", "Cookie": cookie})
    r = c.getresponse(); body = r.read()
    c.close()
    return r.status, json.loads(body)


def test_main_starts_serves_and_stops_cleanly_without_window(run_main, tmp_path, capsys):
    t, cap, res = run_main(["--library", str(tmp_path / "L"), "--no-window", "--port", "0"])
    assert "httpd" in cap
    port = cap["app"].port
    assert get_cookie_and_ping(port) == (200, {"ok": True, "busy": False})
    assert launcher.already_running(port, tmp_path / "L") is True
    cap["httpd"].shutdown()
    t.join(5)
    assert not t.is_alive() and res["rc"] == 0
    assert "Prism Practice запущен: http://127.0.0.1:%d/" % port in capsys.readouterr().out
    assert (tmp_path / "L" / "library.db").is_file()


def test_main_picks_a_free_port_when_requested_one_is_busy(run_main, tmp_path):
    blocker = socket.socket()
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    busy = blocker.getsockname()[1]
    try:
        t, cap, res = run_main(["--library", str(tmp_path / "L"), "--no-window", "--port", str(busy)])
        assert "httpd" in cap and cap["app"].port != busy and cap["app"].port > 0
        assert get_cookie_and_ping(cap["app"].port)[0] == 200
        cap["httpd"].shutdown(); t.join(5)
        assert res["rc"] == 0
    finally:
        blocker.close()


def test_main_second_instance_reuses_running_one_and_opens_a_window(run_main, tmp_path, monkeypatch):
    lib = tmp_path / "L"
    t, cap, _ = run_main(["--library", str(lib), "--no-window", "--port", "0"])
    port = cap["app"].port
    opened = []
    monkeypatch.setattr(launcher, "open_window", lambda url, prof, tab=False: opened.append((url, tab)))
    assert launcher.main(["--library", str(lib), "--port", str(port), "--browser-tab"]) == 0
    assert opened == [(f"http://127.0.0.1:{port}/", True)]
    cap["httpd"].shutdown(); t.join(5)


def test_main_exits_by_itself_when_window_was_closed_and_nothing_is_running(run_main, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(launcher, "IDLE_EXIT_SECONDS", 0.05)
    t, cap, res = run_main(["--library", str(tmp_path / "L"), "--no-window", "--port", "0"])
    # watchdog спит 5 с (замедлено до 0.02) и выходит только после первого сигнала от окна
    time.sleep(0.2)
    assert t.is_alive()
    get_cookie_and_ping(cap["app"].port)
    t.join(10)
    assert not t.is_alive() and res["rc"] == 0 and "Окно приложения закрыто" in capsys.readouterr().out


def test_main_does_not_exit_while_a_job_is_running(run_main, tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "IDLE_EXIT_SECONDS", 0.05)
    gate = threading.Event()
    t, cap, res = run_main(["--library", str(tmp_path / "L"), "--no-window", "--port", "0"])
    app = cap["app"]
    app.jobs.runner = lambda argv: (gate.wait(10), 0)[-1]
    app.jobs.submit("x", "t", [])
    get_cookie_and_ping(app.port)
    time.sleep(0.5)
    assert t.is_alive(), "приложение закрылось во время выполняемой задачи"
    gate.set()
    t.join(10)
    assert not t.is_alive() and res["rc"] == 0


def test_main_reports_missing_dependencies_in_plain_text(monkeypatch, capsys):
    real_import = builtins.__import__

    def fake_import(name, *a, **kw):
        if name in ("pdfplumber", "numpy"):
            raise ImportError("simulated")
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    assert launcher.main(["--no-window"]) == 2
    out = capsys.readouterr().out
    assert "pdfplumber" in out and "numpy" in out and "requirements.txt" in out


def test_main_rejects_unknown_arguments_with_exit_code_2():
    with pytest.raises(SystemExit) as e:
        launcher.main(["--port", "abc"])
    assert e.value.code == 2


def test_main_returns_3_when_no_port_can_be_bound(monkeypatch, tmp_path, capsys):
    def deny(app, port):
        raise OSError("no ports")

    monkeypatch.setattr(server_mod, "make_server", deny)
    assert launcher.main(["--library", str(tmp_path / "L"), "--no-window", "--port", "0"]) == 3
    assert "Не удалось занять порт" in capsys.readouterr().out


# --------------------------------------------------------------------------- настоящий процесс: Ctrl+C
@pytest.mark.skipif(os.name == "nt", reason="SIGINT-сценарий проверяется на POSIX; на Windows используется CTRL_C_EVENT")
def test_real_process_starts_serves_and_stops_cleanly_on_sigint(tmp_path):
    import signal
    import subprocess
    lib = tmp_path / "L"
    proc = subprocess.Popen([sys.executable, str(ROOT / "app.py"), "--library", str(lib), "--no-window", "--port", "0"],
                            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    try:
        first = proc.stdout.readline()
        assert "Prism Practice запущен: http://127.0.0.1:" in first
        port = int(first.split("127.0.0.1:")[1].split("/")[0])
        assert get_cookie_and_ping(port) == (200, {"ok": True, "busy": False})
        proc.send_signal(signal.SIGINT)
        out, _ = proc.communicate(timeout=15)
        assert proc.returncode == 0 and "Останавливаю" in out
    finally:
        if proc.poll() is None:
            proc.kill()
    assert (lib / "library.db").is_file()
