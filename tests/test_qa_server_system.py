# -*- coding: utf-8 -*-
"""QA: интеграция сервера с ОС — диалог выбора файла, открытие папок, сведения о системе, выход (E-05, N-02, C-xx)."""
from __future__ import annotations

import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import server as server_mod
from conftest import add_book


# --------------------------------------------------------------------------- pick_file
def run_result(returncode=0, stdout=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr="")


@pytest.mark.parametrize("stdout,expected", [("C:/books/a.pdf\n", "C:/books/a.pdf"), ("noise\nC:/b.pdf\n", "C:/b.pdf"), ("\n", ""), ("", "")])
def test_pick_file_returns_last_line_of_dialog_output(app, stdout, expected):
    with patch("server.subprocess.run", return_value=run_result(0, stdout)) as run:
        assert app.pick_file("pdf") == {"path": expected}
    code = run.call_args[0][0][2]
    assert "askopenfilename" in code and "PDF" in code and run.call_args[1]["timeout"] == 900


def test_pick_file_font_kind_uses_font_filter_and_unknown_kind_is_generic(app):
    with patch("server.subprocess.run", return_value=run_result(0, "")) as run:
        app.pick_file("font"); font_code = run.call_args[0][0][2]
        app.pick_file("whatever"); generic_code = run.call_args[0][0][2]
    assert "*.ttf" in font_code and "*.ttf" not in generic_code and "'*.*'" in generic_code


@pytest.mark.parametrize("effect", [OSError("no python"), subprocess.TimeoutExpired("x", 900)])
def test_pick_file_reports_unavailable_dialog_on_os_errors(app, effect):
    with patch("server.subprocess.run", side_effect=effect):
        res = app.pick_file("pdf")
    assert res["path"] == "" and "недоступен" in res["error"]


def test_pick_file_without_tkinter_tells_the_user_to_drag_the_file(app):
    with patch("server.subprocess.run", return_value=run_result(1, "")):
        res = app.pick_file("pdf")
    assert res["path"] == "" and "перетащите" in res["error"]


def test_pick_file_endpoint_passes_kind_and_survives_garbage(server, app):
    with patch.object(server_mod.App, "pick_file", return_value={"path": "x"}) as pf:
        assert server.json("POST", "/api/pick-file", {"kind": "font"})[1] == {"path": "x"}
        pf.assert_called_with("font")
        server.json("POST", "/api/pick-file", {})
        pf.assert_called_with("pdf")
        assert server.json("POST", "/api/pick-file", b"[1]")[0] == 200


# --------------------------------------------------------------------------- open_in_os / reveal
@pytest.mark.parametrize("platform,expect", [("linux", ["xdg-open"]), ("darwin", ["open"])])
def test_open_in_os_uses_platform_opener(monkeypatch, tmp_path, platform, expect):
    monkeypatch.setattr(sys, "platform", platform)
    popen = MagicMock()
    monkeypatch.setattr(server_mod.subprocess, "Popen", popen)
    server_mod.open_in_os(tmp_path)
    assert popen.call_args[0][0] == expect + [str(tmp_path)]


def test_open_in_os_on_windows_uses_startfile(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    start = MagicMock()
    monkeypatch.setattr(server_mod.os, "startfile", start, raising=False)
    server_mod.open_in_os(tmp_path)
    start.assert_called_once_with(str(tmp_path))


@pytest.mark.parametrize("what", ["translations", "notes", "images", "pdfs"])
def test_reveal_known_folders_are_created_and_opened(server, app, lib, what):
    with patch("server.open_in_os") as op:
        status, resp = server.json("POST", "/api/reveal", {"what": what})
    assert status == 200 and (lib / what).is_dir() and op.call_args[0][0] == lib / what


@pytest.mark.parametrize("what", ["../..", "etc", "library.db", "unknown"])
def test_reveal_unknown_targets_only_open_the_library_folder(server, app, lib, what):
    with patch("server.open_in_os") as op:
        status, _ = server.json("POST", "/api/reveal", {"what": what, "path": "../../etc"})
    assert status == 200 and op.call_args[0][0] == lib


def test_reveal_book_requires_existing_pdf_and_numeric_id(server, app, lib, conn):
    pdf = lib / "pdfs" / "b.pdf"
    pdf.write_bytes(b"%PDF")
    add_book(conn, 1, "A", path=str(pdf)); add_book(conn, 2, "B", path=str(lib / "gone.pdf")); add_book(conn, 3, "C")
    conn.commit()
    with patch("server.open_in_os") as op:
        assert server.json("POST", "/api/reveal", {"what": "book", "id": 1})[0] == 200
        assert op.call_args[0][0] == pdf.parent
        for bad in (2, 3, 99, 0, None):
            assert server.json("POST", "/api/reveal", {"what": "book", "id": bad})[0] == 404, bad
        for bad in ("abc", [1], {"a": 1}):
            assert 400 <= server.json("POST", "/api/reveal", {"what": "book", "id": bad})[0] < 500, bad


def test_reveal_reports_failure_to_open_as_api_error(server, app):
    with patch("server.open_in_os", side_effect=OSError("no opener")):
        status, resp = server.json("POST", "/api/reveal", {"what": "library"})
    assert status == 400 and "Не удалось открыть папку" in resp["error"]


# --------------------------------------------------------------------------- system
def test_system_info_is_cached_for_20_seconds_and_refresh_bypasses_cache(app):
    calls = []

    def fake(key, deep=False):
        calls.append((key, deep))
        return {"n": len(calls)}

    with patch.object(app, "_system", side_effect=fake):
        assert app.system()["n"] == 1 and app.system()["n"] == 1
        assert app.system("zh")["n"] == 2                       # другой язык OCR — другой ключ кэша
        assert app.system(refresh=True)["n"] == 3 and calls[-1] == ("en", True)
        app._sys_cache = (app._sys_cache[0], time.time() - 25, app._sys_cache[2])
        assert app.system()["n"] == 4


def test_system_endpoint_reports_modules_fonts_and_paths(server, app, lib):
    status, d = server.json("GET", "/api/system")
    assert status == 200
    assert d["version"] == server_mod.VERSION and d["library"] == str(lib.resolve()) and d["python"].count(".") == 2
    assert {"pdfplumber", "pypdfium2", "PIL", "numpy", "requests"} <= set(d["modules"]) and d["modules"]["PIL"] is True
    assert set(d["fonts"]) == {"ru", "en", "zh", "ja", "ko"} and "ocr" in d


# --------------------------------------------------------------------------- выход
def test_quit_endpoint_answers_and_shuts_the_http_server_down(server, app):
    app.httpd = MagicMock()
    status, resp = server.json("POST", "/api/quit", {})
    assert (status, resp) == (200, {"ok": True})
    end = time.time() + 3
    while not app.httpd.shutdown.called and time.time() < end:
        time.sleep(0.01)
    assert app.httpd.shutdown.called
