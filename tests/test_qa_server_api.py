# -*- coding: utf-8 -*-
"""QA: REST API сервера Prism Practice (F-01 … F-06, B-02 … B-07, N-02 … N-08, S-05, S-07, PERF-02/04, E-04/05/06)."""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

import library_db as db
import server as server_mod
from conftest import ROOT, add_book, add_image, make_jpeg


@pytest.fixture()
def lib_data(app, lib, conn):
    """Две книги, три картинки, одна подборка."""
    add_book(conn, 1, "Alpha", path=str(lib / "pdfs" / "alpha.pdf"))
    add_book(conn, 2, "Beta")
    (lib / "pdfs" / "alpha.pdf").write_bytes(b"%PDF-1.4 alpha")
    for iid, bid in ((1, 1), (2, 1), (3, 2)):
        add_image(conn, lib, iid, book_id=bid, page=iid, subject="nose", topic="proportions",
                  topics=json.dumps(["proportions"]), kind="diagram", medium="pencil", analyzed=1, tax_ver=2)
        db.rebuild_tags(conn, iid)
    conn.commit()
    return lib


# --------------------------------------------------------------------------- F-01
def test_bootstrap_has_expected_shape(server, lib_data):
    status, d = server.json("GET", "/api/bootstrap")
    assert status == 200
    assert {"version", "settings", "taxonomy", "colors", "languages", "library"} <= set(d)
    assert d["version"] == server_mod.VERSION and Path(d["library"]) == lib_data.resolve()
    assert {"hue", "temp", "light"} == set(d["colors"])


def test_api_ping_and_about(server):
    assert server.json("GET", "/api/ping")[1] == {"ok": True, "busy": False}
    status, about = server.json("GET", "/api/about")
    assert status == 200 and about["version"] == server_mod.VERSION and "license" in about


def test_index_serves_html_and_unknown_route_is_json_404(server):
    status, h, body = server.raw("GET", "/", cookie=False)
    assert status == 200 and h["Content-Type"].startswith("text/html") and b"<html" in body.lower()
    status, resp = server.json("GET", "/nope")
    assert status == 404 and resp == {"error": "not found"}
    status, resp = server.json("GET", "/api/nope")
    assert status == 404


def test_unsupported_http_method_does_not_crash_server(server):
    status, _, _ = server.raw("PUT", "/api/settings", b"{}")
    assert status in (404, 405, 501)
    assert server.json("GET", "/api/ping")[0] == 200


# --------------------------------------------------------------------------- F-02
def test_library_lists_books_rows_collections(server, lib_data):
    status, d = server.json("GET", "/api/library")
    assert status == 200
    titles = {b["title"]: b for b in d["books"]}
    assert set(titles) == {"Alpha", "Beta"}
    assert titles["Alpha"]["count"] == 2 and titles["Beta"]["count"] == 1
    assert titles["Alpha"]["exists"] is True and titles["Beta"]["exists"] is False
    assert [r["id"] for r in d["rows"]] == [1, 2, 3]
    row = d["rows"][0]
    assert row["subject"] == "nose" and row["topics"] == ["proportions"] and row["fav"] == 0 and row["cols"] == []
    assert {"notes", "collections", "readers"} <= set(d)


def test_library_on_empty_database_is_valid(server):
    status, d = server.json("GET", "/api/library")
    assert status == 200 and d["books"] == [] and d["rows"] == [] and d["collections"] == []


# --------------------------------------------------------------------------- F-03
def test_image_edit_updates_classification_and_user_fields(server, lib_data, conn):
    status, resp = server.json("POST", "/api/image/1", {
        "subject": "eyes", "topic": "gesture", "kind": "study_sketch", "medium": "ink", "difficulty": 3,
        "fav": True, "rate": 4, "note": "хорошая ссылка", "add_tags": ["Мой тег", "x"]})
    assert status == 200
    r = resp["rows"][0]
    assert (r["subject"], r["kind"], r["medium"], r["diff"]) == ("eyes", "study_sketch", "ink", 3)
    assert (r["fav"], r["rate"], r["un"]) == (1, 4, "хорошая ссылка") and set(r["ut"]) == {"Мой тег", "x"}
    assert r["reviewed"] == 1 and r["src"] == "manual" and r["conf"] == 1.0
    # теги пересобраны
    facets = {(f, v) for f, v in conn.execute("SELECT facet,value FROM image_tags WHERE image_id=1")}
    assert ("subject", "eyes") in facets and ("subject", "nose") not in facets


def test_image_edit_with_invalid_taxonomy_values_keeps_previous_ones(server, lib_data):
    status, resp = server.json("POST", "/api/image/1", {"subject": "not-a-subject", "kind": "???", "medium": 5})
    r = resp["rows"][0]
    assert status == 200 and r["subject"] == "nose" and r["kind"] == "diagram" and r["medium"] == "pencil"


@pytest.mark.parametrize("rate,expected", [(-3, 0), (0, 0), (5, 5), (99, 5)])
def test_rating_is_clamped_to_0_5(server, lib_data, rate, expected):
    status, resp = server.json("POST", "/api/image/2", {"rate": rate})
    assert status == 200 and resp["rows"][0]["rate"] == expected


@pytest.mark.parametrize("rate", ["x", None, [1], {"a": 1}])
def test_rating_with_non_numeric_value_is_client_error(server, lib_data, rate):
    status, _ = server.json("POST", "/api/image/2", {"rate": rate})
    assert 400 <= status < 500


def test_tags_are_deduplicated_case_insensitively_and_truncated(server, lib_data):
    server.json("POST", "/api/image/1", {"add_tags": ["Pose", "pose", "POSE", "a" * 100]})
    status, resp = server.json("POST", "/api/image/1", {"add_tags": [f"t{i}" for i in range(50)]})
    tags = resp["rows"][0]["ut"]
    assert status == 200 and [t.lower() for t in tags].count("pose") == 1
    assert all(len(t) <= 40 for t in tags)
    status, resp = server.json("POST", "/api/image/1", {"remove_tags": ["POSE"]})
    assert "Pose" not in resp["rows"][0]["ut"]


def test_bulk_edit_fav_collection_and_empty_selection(server, lib_data):
    cid = server.json("POST", "/api/collections", {"name": "Эскизы", "color": "#ff0000"})[1]["id"]
    status, resp = server.json("POST", "/api/images/bulk", {"ids": [1, 2, 3], "fav": True, "collection": {"id": cid, "add": True}})
    assert status == 200 and [r["fav"] for r in resp["rows"]] == [1, 1, 1]
    assert [c["count"] for c in resp["collections"]] == [3]
    status, resp = server.json("POST", "/api/images/bulk", {"ids": [1], "collection": {"id": cid, "add": False}})
    assert resp["collections"][0]["count"] == 2
    assert server.json("POST", "/api/images/bulk", {"ids": []})[0] == 400
    assert server.json("POST", "/api/images/bulk", {"ids": ["a"]})[0] == 400


def test_bulk_edit_with_unknown_collection_is_client_error(server, lib_data):
    status, resp = server.json("POST", "/api/images/bulk", {"ids": [1], "collection": {"id": 999, "add": True}})
    assert status == 400


def test_bulk_edit_does_not_create_rows_for_nonexistent_images(server, lib_data, conn):
    # S-02: правка несуществующих id не должна оставлять «сирот» в user_meta
    status, resp = server.json("POST", "/api/images/bulk", {"ids": [1, 777], "fav": True})
    assert status == 200 and [r["id"] for r in resp["rows"]] == [1]
    assert conn.execute("SELECT COUNT(*) FROM user_meta WHERE image_id=777").fetchone()[0] == 0


def test_bulk_edit_with_zero_id_does_not_return_whole_library(server, lib_data):
    status, resp = server.json("POST", "/api/images/bulk", {"ids": [0], "fav": True})
    assert status == 200 and resp["rows"] == []


# --------------------------------------------------------------------------- F-04: подборки, книги, картинки
def test_collections_crud(server, lib_data):
    s, r = server.json("POST", "/api/collections", {"name": "  Руки   и   ноги  "})
    cid = r["id"]
    assert s == 200 and r["collections"][0]["name"] == "Руки и ноги"
    s, r = server.json("POST", f"/api/collections/{cid}", {"name": "Только руки", "color": "#00f"})
    assert r["collections"][0]["name"] == "Только руки" and r["collections"][0]["color"] == "#00f"
    s, r = server.json("DELETE", f"/api/collections/{cid}")
    assert s == 200 and r["collections"] == []


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "   "}, {}, {"name": None}])
def test_collection_with_empty_name_is_rejected(server, body):
    status, resp = server.json("POST", "/api/collections", body)
    assert status == 400


@pytest.mark.parametrize("body", [{"name": 123}, {"name": ["a"]}, {"name": "ok", "color": {"a": 1}}, {"name": "ok", "color": ["x"]}])
def test_collection_with_wrong_json_types_is_client_error_not_500(server, body):
    status, _ = server.json("POST", "/api/collections", body)
    assert status < 500


def test_collection_update_with_wrong_json_types_is_client_error(server):
    cid = server.json("POST", "/api/collections", {"name": "A"})[1]["id"]
    for body in ({"name": 5}, {"color": ["x"]}):
        status, _ = server.json("POST", f"/api/collections/{cid}", body)
        assert status < 500, body


def test_book_rename_normalizes_whitespace_truncates_and_rejects_empty(server, lib_data, conn):
    assert server.json("POST", "/api/book/1", {"title": "  Анатомия \n 人体 🎨  "})[0] == 200
    assert conn.execute("SELECT title FROM books WHERE id=1").fetchone()[0] == "Анатомия 人体 🎨"
    assert server.json("POST", "/api/book/1", {"title": "x" * 10_000})[0] == 200
    assert len(conn.execute("SELECT title FROM books WHERE id=1").fetchone()[0]) == 200
    assert server.json("POST", "/api/book/1", {"title": "   "})[0] == 400


def test_delete_book_removes_rows_and_files_but_keeps_source_pdf(server, lib_data, conn):
    for sub in ("pages", "translated"):
        (lib_data / sub / "1").mkdir(parents=True)
        (lib_data / sub / "1" / "x.jpg").write_bytes(b"x")
    db.set_user(conn, [1], fav=True)
    status, resp = server.json("DELETE", "/api/book/1")
    assert status == 200 and resp["images"] == 2
    assert conn.execute("SELECT COUNT(*) FROM images WHERE book_id=1").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM user_meta").fetchone()[0] == 0
    assert not (lib_data / "images" / "1").exists() and not (lib_data / "pages" / "1").exists()
    assert (lib_data / "pdfs" / "alpha.pdf").read_bytes() == b"%PDF-1.4 alpha"
    assert conn.execute("SELECT COUNT(*) FROM images WHERE book_id=2").fetchone()[0] == 1


def test_delete_images_removes_files_thumbs_and_related_rows(server, lib_data, conn):
    db.set_user(conn, [1], fav=True)
    cid = server.json("POST", "/api/collections", {"name": "C"})[1]["id"]
    server.json("POST", "/api/images/bulk", {"ids": [1, 2], "collection": {"id": cid, "add": True}})
    assert server.raw("GET", "/thumb/1.jpg?s=240")[0] == 200
    status, resp = server.json("DELETE", "/api/image/1")
    assert status == 200 and resp["deleted"] == 1
    assert not (lib_data / "images" / "1" / "1.jpg").exists()
    assert not list((lib_data / "thumbs").glob("1_*.jpg"))
    for table, col in (("image_tags", "image_id"), ("user_meta", "image_id"), ("collection_items", "image_id")):
        assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {col}=1").fetchone()[0] == 0, table
    assert (lib_data / "images" / "1" / "2.jpg").exists()


def test_bulk_delete_with_invalid_payloads(server, lib_data):
    assert server.json("DELETE", "/api/images/bulk", {"ids": []})[0] == 400
    assert server.json("DELETE", "/api/images/bulk", {"ids": ["x"]})[0] == 400
    assert server.json("DELETE", "/api/images/bulk", {"ids": [1, 2]})[1]["deleted"] == 2


def test_delete_note_removes_all_language_versions(server, lib_data, conn):
    for lang in ("ru", "en"):
        conn.execute("INSERT INTO notes(kind,key,book_id,lang,title,body,created) VALUES('subject','nose',1,?,?,?,datetime('now'))",
                     (lang, "T", "B"))
    conn.commit()
    nid = conn.execute("SELECT id FROM notes LIMIT 1").fetchone()[0]
    status, resp = server.json("DELETE", f"/api/note/{nid}")
    assert status == 200 and resp["deleted"] == 2 and conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0


@pytest.mark.parametrize("method,path", [("DELETE", "/api/book/999"), ("DELETE", "/api/note/999"), ("POST", "/api/image/999")])
def test_operations_on_missing_entities_return_404(server, lib_data, method, path):
    status, _ = server.json(method, path, {"title": "x"} if "book" in path else {})
    assert status == 404


def test_delete_of_missing_image_is_not_a_server_error(server, lib_data):
    status, resp = server.json("DELETE", "/api/image/999")
    assert status in (200, 404)


# --------------------------------------------------------------------------- N-02: нечисловые идентификаторы
@pytest.mark.parametrize("method,path,body", [
    ("GET", "/api/jobs/abc", None), ("POST", "/api/jobs/abc/cancel", {}),
    ("POST", "/api/image/abc", {}), ("DELETE", "/api/image/abc", None),
    ("DELETE", "/api/book/abc", None), ("POST", "/api/book/abc", {"title": "x"}),
    ("DELETE", "/api/note/abc", None),
    ("POST", "/api/collections/abc", {"name": "x"}), ("DELETE", "/api/collections/abc", None),
    ("DELETE", "/api/practice/tasks/abc", None), ("POST", "/api/practice/tasks/abc/start", {}),
    ("POST", "/api/practice/sessions/abc/heartbeat", {}), ("POST", "/api/practice/sessions/abc/finish", {}),
    ("GET", "/api/pages?book=abc", None), ("GET", "/api/jobs/1?since=abc", None),
    ("GET", "/thumb/abc.jpg", None), ("GET", "/thumb/1.jpg?s=abc", None),
    ("GET", "/api/duplicates/tasks/abc", None), ("POST", "/api/duplicates/tasks/abc/cancel", {}),
    ("POST", "/api/images/bulk", {"ids": [1], "collection": {"id": "abc"}}),
    ("POST", "/api/image/1", {"collections": ["abc"]}),
])
def test_non_numeric_ids_and_params_are_client_errors_not_500(server, lib_data, method, path, body):
    status, resp = server.json(method, path, body)
    if path.startswith("/thumb/1.jpg"):
        assert status in (200, 400, 404)
    else:
        assert 400 <= status < 500, (status, resp)


# --------------------------------------------------------------------------- F-05 / N-04 / B-02: настройки
def test_settings_roundtrip_persists_to_disk_and_survives_restart(server, app, lib):
    status, resp = server.json("POST", "/api/settings", {"theme": "light", "ui_lang": "zh", "workers": 3, "titles": False, "model": " m1 "})
    assert status == 200 and resp["settings"]["theme"] == "light" and resp["settings"]["model"] == "m1"
    on_disk = json.loads((lib / "settings.json").read_text(encoding="utf-8"))
    assert on_disk["ui_lang"] == "zh" and on_disk["workers"] == 3 and on_disk["titles"] is False
    assert not (lib / "settings.tmp").exists()
    app2 = server_mod.App(lib, app.ui, runner=lambda argv: 0)
    try:
        assert app2.settings["theme"] == "light" and app2.settings["workers"] == 3
    finally:
        app2.close()


@pytest.mark.parametrize("key,value,expected", [
    ("workers", 0, 1), ("workers", -5, 1), ("workers", 99, 12), ("workers", "7", 7), ("workers", 2.9, 2),
    ("thumb", 10, 120), ("thumb", 9999, 520), ("thumb", 300, 300),
])
def test_numeric_settings_are_clamped(server, key, value, expected):
    status, resp = server.json("POST", "/api/settings", {key: value})
    assert status == 200 and resp["settings"][key] == expected


@pytest.mark.parametrize("patch_", [
    {"theme": "neon"}, {"level": "ultra"}, {"layout": "list"}, {"ui_lang": "de"}, {"ocr": "magic"},
    {"lm_url": "ftp://host"}, {"lm_url": "localhost:1234"}, {"workers": "abc"}, {"workers": None}, {"unknown": 1},
])
def test_invalid_settings_values_are_ignored(server, app, patch_):
    before = dict(app.settings)
    status, resp = server.json("POST", "/api/settings", patch_)
    assert status == 200
    assert {k: v for k, v in resp["settings"].items() if k in patch_} == {k: v for k, v in before.items() if k in patch_}
    assert "unknown" not in resp["settings"]


@pytest.mark.parametrize("value", ["false", "true", "0", [], {}, None, 1.5])
def test_boolean_settings_ignore_non_boolean_values(server, app, value):
    before = app.settings["titles"]
    status, resp = server.json("POST", "/api/settings", {"titles": value})
    assert status == 200 and resp["settings"]["titles"] is before


@pytest.mark.parametrize("value,expected", [(True, True), (False, False), (1, True), (0, False)])
def test_boolean_settings_accept_booleans_and_integers(server, value, expected):
    assert server.json("POST", "/api/settings", {"titles": value})[1]["settings"]["titles"] is expected


@pytest.mark.parametrize("raw", [b'{"workers": Infinity}', b'{"workers": -Infinity}', b'{"workers": NaN}', b'{"thumb": 1e999}'])
def test_non_finite_numbers_in_settings_do_not_crash_server(server, app, raw):
    before = dict(app.settings)
    status, resp = server.json("POST", "/api/settings", raw)
    assert status == 200 and app.settings["workers"] == before["workers"] and app.settings["thumb"] == before["thumb"]


def test_corrupt_settings_file_falls_back_to_defaults(lib):
    (lib / "settings.json").write_text("{broken", encoding="utf-8")
    a = server_mod.App(lib, ROOT / "ui", runner=lambda argv: 0)
    try:
        assert a.settings == server_mod.DEFAULTS
    finally:
        a.close()


def test_settings_file_with_unknown_keys_and_bad_types_is_tolerated(lib):
    (lib / "settings.json").write_text(json.dumps({"theme": "light", "evil": "x", "workers": 4}), encoding="utf-8")
    a = server_mod.App(lib, ROOT / "ui", runner=lambda argv: 0)
    try:
        assert a.settings["theme"] == "light" and "evil" not in a.settings
    finally:
        a.close()


# --------------------------------------------------------------------------- N-03: постановка задач
@pytest.mark.parametrize("body", [
    {}, {"kind": "nope"}, {"kind": "translate", "params": {}}, {"kind": "translate", "params": {"lang": "en", "what": ["x"]}},
    {"kind": "translate", "params": {"lang": "en", "what": ["pages"]}},
    {"kind": "notes", "params": {}}, {"kind": "notes", "params": {"keys": ["nonexistent_key"]}},
    {"kind": "import", "params": {"pdf": "/definitely/missing.pdf"}}, {"kind": "import", "params": {}},
    {"kind": "analyze", "params": {"book": 999}}, {"kind": "analyze", "params": {}},
    {"kind": "analyze", "params": {"book": 1, "pages": "5-"}}, {"kind": "analyze", "params": {"book": 1, "pages": "a-b"}},
    {"kind": "analyze", "params": {"book": 1, "level": "ultra"}}, {"kind": "analyze", "params": {"book": 1, "below": "abc"}},
    {"kind": "resume", "params": {"book": 2}},
])
def test_submitting_invalid_jobs_returns_400_with_message(server, lib_data, body):
    status, resp = server.json("POST", "/api/jobs", body)
    assert status == 400 and resp["error"], body


@pytest.mark.parametrize("params", [[1, 2], "string", 5, {"workers": "abc"}, {"workers": [1]}, {"workers": float("inf")}])
def test_job_params_of_wrong_type_are_client_errors_not_500(server, lib_data, params):
    body = json.dumps({"kind": "analyze", "params": params if not isinstance(params, dict) else {"book": 1, **params}}, allow_nan=True)
    status, resp = server.json("POST", "/api/jobs", body.encode())
    assert 400 <= status < 500, (status, resp)


def test_build_argv_workers_is_clamped(app, lib_data):
    argv, _ = app.build_argv("analyze", {"book": 1, "workers": 10**9})
    assert int(argv[argv.index("--workers") + 1]) <= 12


def test_build_argv_import_roundtrips_through_real_cli_parser(app, lib_data):
    import import_book
    for title in ("Plain", "-Anatomy", "--out", "-5", "Книга 人体", "x" * 500):
        argv, _ = app.build_argv("import", {"pdf": str(lib_data / "pdfs" / "alpha.pdf"), "title": title, "hint": "-hint"})
        args = import_book.build_parser().parse_args(argv)
        assert args.title == title[:200], title
        assert args.hint == "-hint"


def test_build_argv_notes_and_translate_shapes(app, lib_data):
    import import_book
    argv, title = app.build_argv("notes", {"keys": ["nose", "all"], "chapters": ["  Глава 1  ", ""], "book": 1, "refresh": True, "chars": "9000"})
    a = import_book.build_parser().parse_args(argv)
    assert a.book_id == 1 and a.notes == "nose,all" and a.chapter == ["Глава 1"] and a.notes_refresh and a.notes_chars == 9000
    argv, _ = app.build_argv("translate", {"lang": "en", "book": 1, "what": ["pages", "cards"], "pages": "3 - 7"})
    a = import_book.build_parser().parse_args(argv)
    assert a.translate == "en" and a.translate_what == "pages,cards" and a.pages == "3-7"


# --------------------------------------------------------------------------- F-06 / S-05: очередь задач через API
def _wait(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


def test_job_lifecycle_through_api(server, app, lib_data):
    from util import log
    app.settings["ui_lang"] = "ru"                       # язык по умолчанию теперь en, а ниже проверяется русский текст
    app.jobs.runner = lambda argv: (log("[1/2] start"), log("[2/2] end"), 0)[-1]
    status, resp = server.json("POST", "/api/jobs", {"kind": "report"})
    jid = resp["job"]["id"]
    assert status == 200 and resp["job"]["kind"] == "report"
    assert _wait(lambda: server.json("GET", f"/api/jobs/{jid}")[1]["status"] == "done")
    d = server.json("GET", f"/api/jobs/{jid}?since=0")[1]
    assert d["progress"] == 1.0 and any("[2/2]" in ln for ln in d["lines"]) and d["lines"][-1] == "Готово."
    assert server.json("GET", "/api/jobs")[1]["jobs"][0]["id"] == jid
    assert server.json("POST", "/api/jobs/clear", {})[1]["jobs"] == []


def test_mutations_are_blocked_with_409_while_a_job_is_running(server, app, lib_data):
    gate = threading.Event()
    app.jobs.runner = lambda argv: (gate.wait(5), 0)[-1]
    server.json("POST", "/api/jobs", {"kind": "report"})
    try:
        assert _wait(lambda: app.jobs.busy())
        assert server.json("DELETE", "/api/image/1")[0] == 409
        assert server.json("DELETE", "/api/images/bulk", {"ids": [1]})[0] == 409
        assert server.json("DELETE", "/api/book/1")[0] == 409
        assert server.json("POST", "/api/duplicates/merge", {"keeper_id": 1, "duplicate_ids": [2]})[0] == 409
        assert server.json("GET", "/api/ping")[1]["busy"] is True
    finally:
        gate.set()
    assert _wait(lambda: not app.jobs.busy())
    assert server.json("DELETE", "/api/image/1")[0] == 200


def test_cancel_job_via_api_reports_ok_flag(server, app, lib_data):
    gate = threading.Event()
    app.jobs.runner = lambda argv: (gate.wait(5), 0)[-1]
    a = server.json("POST", "/api/jobs", {"kind": "report"})[1]["job"]["id"]
    b = server.json("POST", "/api/jobs", {"kind": "report"})[1]["job"]["id"]
    try:
        assert server.json("POST", f"/api/jobs/{b}/cancel", {})[1] == {"ok": True}
        assert server.json("GET", f"/api/jobs/{b}")[1]["status"] == "cancelled"
        assert server.json("POST", "/api/jobs/9999/cancel", {})[1] == {"ok": False}
    finally:
        gate.set()
    assert _wait(lambda: server.json("GET", f"/api/jobs/{a}")[1]["status"] == "done")


def test_unknown_job_id_returns_404(server):
    assert server.json("GET", "/api/jobs/12345")[0] == 404


# --------------------------------------------------------------------------- E-04 / E-05 / B-07 / PERF-04
def test_lm_info_for_unreachable_server_returns_structured_error(server):
    import requests
    with patch("lmstudio_client.requests.request", side_effect=requests.exceptions.ConnectionError("refused")):
        status, d = server.json("GET", "/api/lm?url=http://lm.test/v1")
    assert status == 200 and d["ok"] is False and d["error_code"] == "unavailable" and d["models"] == []


def test_lm_info_for_garbage_url_does_not_crash(server):
    for url in ("not-a-url", "file:///etc/passwd", "http://", "ftp://x/v1"):
        status, d = server.json("GET", "/api/lm?url=" + url)
        assert status == 200 and d["ok"] is False, url


def test_lm_info_lists_models_from_mocked_server(server):
    class R:
        def __init__(self, data, code=200):
            self._d, self.status_code, self.text = data, code, json.dumps(data)

        def json(self):
            return self._d

    def fake(method, url, **kw):
        if url.endswith("/api/v0/models"):
            return R({"data": [{"id": "gemma-vlm", "type": "vlm", "state": "loaded", "loaded_context_length": 4096}]})
        return R({"data": [{"id": "gemma-vlm"}, {"id": "text-embed-1"}]})

    with patch("lmstudio_client.requests.request", side_effect=fake):
        status, d = server.json("GET", "/api/lm?url=http://lm.test/v1")
    assert d["ok"] is True
    by = {m["id"]: m for m in d["models"]}
    assert by["gemma-vlm"]["type"] == "vlm" and by["gemma-vlm"]["loaded"] and by["gemma-vlm"]["context"] == 4096
    assert by["text-embed-1"]["type"] == "embeddings"


@pytest.mark.parametrize("size,bucket", [(-5, 240), (0, 240), (240, 240), (300, 240), (301, 480), (600, 480), (601, 960),
                                         (1200, 960), (1201, 1600), (10**9, 1600)])
def test_thumbnail_size_is_bucketed(app, lib_data, size, bucket):
    p = app.thumb(1, size)
    assert p is not None and p.name == f"1_{bucket}.jpg" and p.is_file()


def test_thumbnail_is_cached_between_calls(app, lib_data):
    app.thumb(1, 240)
    with patch("server.Image.open", side_effect=AssertionError("повторная генерация миниатюры")):
        assert app.thumb(1, 240).is_file()


def test_thumbnail_is_regenerated_when_source_is_newer(app, lib_data):
    import os
    t = app.thumb(1, 240)
    os.utime(t, (1_000_000, 1_000_000))
    assert app.thumb(1, 240).stat().st_mtime > 1_000_000


def test_thumbnail_for_unknown_or_escaping_image_is_404(server, app, lib_data, conn):
    assert server.raw("GET", "/thumb/999.jpg")[0] == 404
    make_jpeg(lib_data.parent / "outside.jpg")
    conn.execute("UPDATE images SET file='../outside.jpg' WHERE id=2")
    conn.commit()
    assert (lib_data.parent / "outside.jpg").is_file()
    assert server.raw("GET", "/thumb/2.jpg")[0] == 404


def test_corrupt_image_file_yields_404_for_thumbnail_not_500(server, lib_data):
    (lib_data / "images" / "1" / "1.jpg").write_bytes(b"this is not a jpeg")
    status, _, _ = server.raw("GET", "/thumb/1.jpg")
    assert status == 404
    assert server.raw("GET", "/thumb/2.jpg")[0] == 200       # остальные работают


# --------------------------------------------------------------------------- N-08: практика через API
def test_practice_api_validation_and_happy_path(server, lib_data):
    assert server.json("POST", "/api/practice/tasks", {"mode": "weird"})[0] == 400
    assert server.json("POST", "/api/practice/tasks", {"mode": "topic", "topic": "nope"})[0] == 400
    assert server.json("POST", "/api/practice/tasks", {"app_exe": "notepad.txt"})[0] == 400
    assert server.json("POST", "/api/practice/tasks", {"duration_sec": "abc"})[0] == 400
    assert server.json("POST", "/api/practice/tasks", {"scheduled_at": "not a date"})[0] == 400
    assert server.json("POST", "/api/practice/tasks", {"book_id": 999})[0] == 400
    s, r = server.json("POST", "/api/practice/tasks", {"duration_sec": 5, "rounds": 999, "app_exe": "krita.exe"})
    t = r["task"]
    assert s == 200 and t["duration_sec"] == 15 and t["rounds"] == 3 and t["app_exe"] == "krita.exe"
    s, started = server.json("POST", f"/api/practice/tasks/{t['id']}/start", {})
    assert s == 200 and started["session_id"]
    assert server.json("POST", f"/api/practice/tasks/{t['id']}/start", {})[0] == 409
    assert server.json("DELETE", f"/api/practice/tasks/{t['id']}")[0] == 409
    assert server.json("POST", f"/api/practice/sessions/{started['session_id']}/heartbeat", {"current_round": 1, "elapsed_seconds": 5})[0] == 200
    s, fin = server.json("POST", f"/api/practice/sessions/{started['session_id']}/finish", {"completed": True})
    assert s == 200
    assert server.json("POST", "/api/practice/sessions/999/heartbeat", {})[0] == 409
    assert server.json("GET", "/api/practice")[0] == 200


# --------------------------------------------------------------------------- PERF-02 / S-07
class _CountingApp:
    @staticmethod
    def instrument(app):
        counter = {"n": 0}
        real = app.conn

        def conn():
            c = real()
            c.set_trace_callback(lambda stmt: counter.__setitem__("n", counter["n"] + 1))
            return c

        app.conn = conn
        return counter


def _populate(conn, lib, n):
    add_book(conn, 1, "Big")
    conn.executemany(
        "INSERT INTO images(id,book_id,page,file,w,h,bbox,usable,subject,topic,topics,kind) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        [(i, 1, i, f"images/1/{i}.jpg", 10, 10, f"b{i}", 1, "nose", "proportions", '["proportions"]', "diagram") for i in range(1, n + 1)])
    conn.commit()


def test_library_endpoint_statement_count_does_not_grow_with_row_count(app, lib, conn):
    _populate(conn, lib, 20)
    counter = _CountingApp.instrument(app)
    app.library()
    small = counter["n"]
    conn.executemany(
        "INSERT INTO images(id,book_id,page,file,w,h,bbox,usable,subject) VALUES(?,?,?,?,?,?,?,?,?)",
        [(i, 1, i, f"images/1/{i}.jpg", 10, 10, f"b{i}", 1, "nose") for i in range(21, 421)])
    conn.commit()
    counter["n"] = 0
    app.library()
    assert counter["n"] <= small + 2, (small, counter["n"])      # PERF-02: нет N+1


def test_bulk_edit_response_does_not_rescan_whole_tables_per_selected_image(server, app, lib, conn):
    # PERF-02: ответ на массовую правку строился вызовом rows() на каждый id → O(N·k) полных сканов translations/user_meta
    _populate(conn, lib, 300)
    scans = {"n": 0}
    real = app.conn

    def conn_():
        c = real()
        c.set_trace_callback(lambda st: scans.__setitem__("n", scans["n"] + (1 if "FROM translations WHERE kind='image'" in st else 0)))
        return c

    app.conn = conn_
    status, resp = server.json("POST", "/api/images/bulk", {"ids": list(range(1, 301)), "fav": True})
    assert status == 200 and len(resp["rows"]) == 300
    assert scans["n"] <= 2, scans


def test_bulk_edit_response_keeps_requested_order(server, app, lib, conn):
    _populate(conn, lib, 10)
    status, resp = server.json("POST", "/api/images/bulk", {"ids": [7, 2, 9], "fav": True})
    assert [r["id"] for r in resp["rows"]] == [7, 2, 9]


def test_parallel_requests_do_not_produce_server_errors(server, lib_data):
    def hit(i):
        if i % 3 == 0:
            return server.json("GET", "/api/library")[0]
        if i % 3 == 1:
            return server.json("POST", "/api/image/1", {"rate": i % 6, "add_tags": [f"t{i}"]})[0]
        return server.raw("GET", "/thumb/2.jpg")[0]

    with ThreadPoolExecutor(8) as ex:
        codes = list(ex.map(hit, range(60)))
    assert set(codes) == {200}, codes


# --------------------------------------------------------------------------- решение владельца: лимит 5000 — предупреждать
def test_bulk_edit_over_limit_processes_first_5000_and_reports_truncation(server, app, lib, conn):
    _populate(conn, lib, 5003)
    status, resp = server.json("POST", "/api/images/bulk", {"ids": list(range(1, 5004)), "fav": True})
    assert status == 200 and resp["truncated"] is True and resp["requested"] == 5003 and resp["limit"] == server_mod.BULK_LIMIT == 5000
    assert len(resp["rows"]) == 5000 and [r["id"] for r in resp["rows"]][-1] == 5000
    assert conn.execute("SELECT COUNT(*) FROM user_meta WHERE fav=1").fetchone()[0] == 5000


def test_bulk_edit_at_the_limit_has_no_warning(server, app, lib, conn):
    _populate(conn, lib, 5000)
    status, resp = server.json("POST", "/api/images/bulk", {"ids": list(range(1, 5001)), "fav": True})
    assert status == 200 and len(resp["rows"]) == 5000 and "truncated" not in resp and "limit" not in resp


def test_bulk_delete_over_limit_deletes_first_5000_and_reports_truncation(server, app, lib, conn):
    _populate(conn, lib, 5003)
    status, resp = server.json("DELETE", "/api/images/bulk", {"ids": list(range(1, 5004))})
    assert status == 200 and resp["deleted"] == 5000 and resp["truncated"] is True and resp["requested"] == 5003 and resp["limit"] == 5000
    assert [r[0] for r in conn.execute("SELECT id FROM images ORDER BY id")] == [5001, 5002, 5003]        # остальные целы и остаются выбранными


def test_bulk_delete_under_limit_response_is_unchanged(server, app, lib, conn):
    _populate(conn, lib, 3)
    assert server.json("DELETE", "/api/images/bulk", {"ids": [1, 2, 3]})[1] == {"ok": True, "deleted": 3}


@pytest.mark.parametrize("ids", [5, "abc", ["x"], [None], [float("inf")], {"a": 1}])
def test_bulk_ids_of_wrong_type_are_client_errors(server, ids):
    body = json.dumps({"ids": ids, "fav": True}).encode()
    assert 400 <= server.json("POST", "/api/images/bulk", body)[0] < 500
    assert 400 <= server.json("DELETE", "/api/images/bulk", body)[0] < 500


def test_ui_bulk_limit_constant_matches_the_server_constant():
    import re
    boot = (ROOT / "ui" / "boot.js").read_text(encoding="utf-8")
    assert int(re.search(r"const BULK_LIMIT = (\d+);", boot).group(1)) == server_mod.BULK_LIMIT
