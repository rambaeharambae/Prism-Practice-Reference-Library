# -*- coding: utf-8 -*-
"""QA: practice.py и его API (B-03, N-08, S-xx, C-04 для Windows-ветвей)."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import library_db as db
import practice
from conftest import add_book, add_image


@pytest.fixture()
def pc(tmp_path):
    lib = tmp_path / "lib"
    (lib / "images").mkdir(parents=True)
    conn = db.connect(lib / "library.db")
    practice.ensure_schema(conn)
    add_book(conn, 1, "A"); add_book(conn, 2, "B")
    LIB[0] = lib
    yield conn, lib
    conn.close()


def make_images(conn, lib, n=6, book=1, subject="nose", topic="proportions", start=1, **extra):
    for i in range(start, start + n):
        add_image(conn, lib, i, book_id=book, page=i, subject=subject, topic=topic, topics=json.dumps([topic]),
                  usable=1, **extra)
        db.rebuild_tags(conn, i)
    conn.commit()


def task(conn, **payload):
    payload.setdefault("_lib", str(LIB[0]))                       # сервер всегда передаёт папку библиотеки
    return practice.create_task(conn, payload)


LIB: list = [None]


# --------------------------------------------------------------------------- фильтры
def test_subject_book_and_tag_filters_select_only_matching_images(pc):
    conn, lib = pc
    make_images(conn, lib, 4, book=1, subject="nose", start=1)
    make_images(conn, lib, 4, book=2, subject="hands", start=5)
    db.set_user(conn, [2, 6], add_tags=["Мой тег"])
    db.rebuild_tags(conn, 2); db.rebuild_tags(conn, 6)
    conn.commit()
    ids = lambda t: sorted(r["id"] for r in t["references"])                                    # noqa: E731
    assert ids(task(conn, subject="hands", rounds=40)) == [5, 6, 7, 8]
    assert ids(task(conn, book_id=1, rounds=40)) == [1, 2, 3, 4]
    assert ids(task(conn, book_id="2", rounds=40)) == [5, 6, 7, 8]
    assert ids(task(conn, filter_tag="  мой ТЕГ ", rounds=40)) == [2, 6]
    assert ids(task(conn, filter_tag="мой тег", book_id=2, rounds=40)) == [6]
    assert ids(task(conn, book_id=0, rounds=40)) == list(range(1, 9))


@pytest.mark.parametrize("payload,message", [
    ({"subject": "hands"}, "subject"), ({"mode": "topic", "topic": "gesture"}, "valid drawing topic"),
    ({"filter_tag": "нет такого"}, "book and tag"), ({"book_id": 2}, "book and tag"),
])
def test_filters_with_no_matches_explain_what_to_change(pc, payload, message):
    conn, lib = pc
    make_images(conn, lib, 3)
    with pytest.raises(ValueError, match=message):
        task(conn, **payload)


def test_empty_library_gives_clear_message(pc):
    with pytest.raises(ValueError, match="no usable reference images"):
        task(pc[0])


def test_unusable_and_missing_file_images_are_never_offered(pc):
    conn, lib = pc
    make_images(conn, lib, 3)
    conn.execute("UPDATE images SET usable=0 WHERE id=1")
    conn.execute("UPDATE images SET file=NULL WHERE id=2")
    conn.commit()
    assert [r["id"] for r in task(conn)["references"]] == [3]


def test_rounds_are_clamped_and_never_exceed_available_images(pc):
    conn, lib = pc
    make_images(conn, lib, 12)
    assert task(conn, rounds=0)["rounds"] == 10 and task(conn, rounds=-3)["rounds"] == 1 and task(conn, rounds=2)["rounds"] == 2
    assert task(conn, rounds=999)["rounds"] == 12 and len({r["id"] for r in task(conn, rounds=12)["references"]}) == 12


@pytest.mark.parametrize("value,expected", [(1, 15), (14, 15), (15, 15), (60, 60), (900, 900), (901, 900), (None, 60), ("120", 120), (-5, 15)])
def test_duration_is_clamped_between_15_and_900_seconds(pc, value, expected):
    conn, lib = pc
    make_images(conn, lib, 2)
    assert task(conn, duration_sec=value)["duration_sec"] == expected


@pytest.mark.parametrize("payload", [{"duration_sec": "abc"}, {"rounds": "x"}, {"duration_sec": [1]}, {"rounds": {"a": 1}},
                                     {"duration_sec": float("inf")}, {"rounds": float("-inf")}, {"book_id": float("inf")}, {"book_id": [1]}])
def test_non_numeric_or_infinite_values_are_value_errors_not_crashes(pc, payload):
    conn, lib = pc
    make_images(conn, lib, 2)
    with pytest.raises(ValueError):
        task(conn, **payload)


@pytest.mark.parametrize("app_exe,ok", [("krita.exe", True), ('"C:/Program Files/Krita/bin/krita.exe"', True), ("mypaint", False), ("a.EXE", True), ("", True), ("evil.sh", False)])
def test_app_exe_must_be_an_executable_name(pc, app_exe, ok):
    conn, lib = pc
    make_images(conn, lib, 2)
    if ok:
        assert task(conn, app_exe=app_exe)["app_exe"].lower().endswith(".exe")
    else:
        with pytest.raises(ValueError, match="executable"):
            task(conn, app_exe=app_exe)


@pytest.mark.parametrize("scheduled,valid", [
    ("2030-05-01T10:00:00Z", True), ("2030-05-01T10:00:00+03:00", True), ("2030-05-01T10:00:00", True), ("2030-05-01", True),
    ("not a date", False), ("2030-13-45T99:00:00", False), ("", True),
])
def test_scheduled_at_is_normalised_to_utc_or_rejected(pc, scheduled, valid):
    conn, lib = pc
    make_images(conn, lib, 2)
    if not valid:
        with pytest.raises(ValueError, match="schedule"):
            task(conn, scheduled_at=scheduled)
        return
    t = task(conn, scheduled_at=scheduled)
    dt = datetime.fromisoformat(t["scheduled_at"])
    assert dt.tzinfo is not None and dt.utcoffset().total_seconds() == 0
    if scheduled == "2030-05-01T10:00:00+03:00":
        assert dt == datetime(2030, 5, 1, 7, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("day,valid", [("2030-02-28", True), ("2030-02-30", False), ("28.02.2030", False), ("", True)])
def test_scheduled_day_validation(pc, day, valid):
    conn, lib = pc
    make_images(conn, lib, 2)
    if valid:
        assert task(conn, scheduled_day=day)["scheduled_day"]
    else:
        with pytest.raises(ValueError, match="schedule date"):
            task(conn, scheduled_day=day)


def test_random_topic_mode_picks_a_topic_that_has_images(pc):
    conn, lib = pc
    make_images(conn, lib, 3, topic="gesture")
    t = task(conn, mode="random_topic")
    assert t["mode"] == "random_topic" and t["topic"] == "gesture" and t["title"].startswith("Random topic")
    assert task(conn, mode="TOPIC", topic="gesture")["topic"] == "gesture"


def test_stored_image_ids_survive_corrupt_json(pc):
    assert practice._json_list("[1, 2, 0, -3, 5]") == [1, 2, 5]
    for bad in (None, "", "{", '{"a": 1}', '"text"', '["x"]', "[null]"):
        assert practice._json_list(bad) == []


# --------------------------------------------------------------------------- состояние сеансов
def test_session_lifecycle_and_single_active_session_rule(pc):
    conn, lib = pc
    make_images(conn, lib, 3)
    a, b = task(conn), task(conn)
    s = practice.start_task(conn, a["id"])
    with pytest.raises(ValueError, match="active"):
        practice.start_task(conn, b["id"])
    with pytest.raises(ValueError):
        practice.delete_task(conn, a["id"])                                                    # задание с активным сеансом не удалить
    assert practice.heartbeat(conn, s["session_id"], 1, 30)["elapsed_seconds"] == 30
    hb = practice.heartbeat(conn, s["session_id"], 2, 30)               # пропуск эталона двигает время, но не активное время
    assert hb["current_round"] == 2 and hb["elapsed_seconds"] == a["duration_sec"] and hb["active_seconds"] == 0
    done = practice.finish_session(conn, s["session_id"], True)
    assert done == {"ok": True, "status": "done", "task_id": a["id"]}
    assert practice.finish_session(conn, s["session_id"], False)["already_finished"] is True
    with pytest.raises(ValueError, match="already been completed"):
        practice.start_task(conn, a["id"])
    assert practice.start_task(conn, b["id"])["session_id"] != s["session_id"]


def test_unknown_task_and_session_raise_value_errors(pc):
    conn, lib = pc
    for call in (lambda: practice.start_task(conn, 999), lambda: practice.heartbeat(conn, 999, 1), lambda: practice.finish_session(conn, 999, True)):
        with pytest.raises(ValueError):
            call()


def test_heartbeat_elapsed_time_never_goes_backwards_or_negative(pc):
    conn, lib = pc
    make_images(conn, lib, 3)
    s = practice.start_task(conn, task(conn)["id"])["session_id"]
    practice.heartbeat(conn, s, 1, 50)
    back = practice.heartbeat(conn, s, 1, 10)
    neg = practice.heartbeat(conn, s, 1, -100)
    assert back["elapsed_seconds"] >= 0 and neg["elapsed_seconds"] >= 0


# --------------------------------------------------------------------------- мониторинг окна
@pytest.fixture()
def fake_windows(monkeypatch):
    monkeypatch.setattr(practice, "os", SimpleNamespace(name="nt", path=os.path, environ=os.environ))


def test_monitor_is_unsupported_outside_windows():
    if os.name == "nt":
        pytest.skip("только для не-Windows")
    st = practice._monitor_windows("krita.exe")
    assert st["supported"] is False and st["state"] == "unsupported" and st["active"] is False and st["process"] == "krita.exe"


@pytest.mark.parametrize("name", ["", "   ", "notepad", "calc.txt", "bad*.exe", "a|b.exe", "x;rm.exe", '"?".exe'])
def test_monitor_rejects_invalid_process_names_before_running_any_command(fake_windows, monkeypatch, name):
    run = MagicMock()
    monkeypatch.setattr(practice.subprocess, "run", run)
    st = practice._monitor_windows(name)
    assert st["state"] == "invalid_process" and st["running"] is False
    run.assert_not_called()


@pytest.mark.parametrize("stdout,state", [('"krita.exe","1234","Console","1","50 000 K"', "background"),
                                         ("INFO: No tasks are running which match the specified criteria.", "not_running")])
def test_monitor_classifies_running_and_not_running_processes(fake_windows, monkeypatch, stdout, state):
    run = MagicMock(return_value=SimpleNamespace(stdout=stdout))
    monkeypatch.setattr(practice.subprocess, "run", run)
    st = practice._monitor_windows('"C:/Apps/Krita/krita.exe"')
    assert st["state"] == state and st["supported"] is True and st["active"] is False
    assert run.call_args[0][0][:3] == ["tasklist", "/FI", "IMAGENAME eq krita.exe"] and run.call_args[1]["timeout"] == 4


def test_monitor_survives_tasklist_failures(fake_windows, monkeypatch):
    monkeypatch.setattr(practice.subprocess, "run", MagicMock(side_effect=subprocess.TimeoutExpired("tasklist", 4)))
    assert practice._monitor_windows("krita.exe")["state"] == "not_running"


# --------------------------------------------------------------------------- API: числа из JSON
def test_api_practice_rejects_non_finite_and_wrong_typed_numbers_without_500(server, app, lib):
    conn = db.connect(app.db_path)
    add_book(conn, 1, "A")
    make_images(conn, lib, 3)
    conn.close()
    for body in (b'{"duration_sec": Infinity}', b'{"rounds": -Infinity}', b'{"book_id": Infinity}', b'{"duration_sec": [1]}', b'{"rounds": {"a": 1}}'):
        status, resp = server.json("POST", "/api/practice/tasks", body)
        assert 400 <= status < 500, (body, status, resp)
    t = server.json("POST", "/api/practice/tasks", {"duration_sec": 30})[1]["task"]
    s = server.json("POST", f"/api/practice/tasks/{t['id']}/start", {})[1]["session_id"]
    for body in (b'{"current_round": Infinity}', b'{"current_round": [1]}', b'{"elapsed_seconds": "abc"}', b'{"elapsed_seconds": NaN}', b'{"elapsed_seconds": [5]}'):
        status, resp = server.json("POST", f"/api/practice/sessions/{s}/heartbeat", body)
        assert 400 <= status < 500, (body, status, resp)
    assert server.json("POST", f"/api/practice/sessions/{s}/heartbeat", {"current_round": 1, "elapsed_seconds": 5})[0] == 200
    assert server.json("POST", f"/api/practice/sessions/{s}/finish", {"completed": False})[0] == 200
    assert server.json("POST", "/api/practice/sessions/abc/finish", {})[0] == 400


def test_api_practice_snapshot_reports_monitor_support_and_active_session(server, app, lib):
    conn = db.connect(app.db_path)
    add_book(conn, 1, "A")
    make_images(conn, lib, 3)
    conn.close()
    snap = server.json("GET", "/api/practice")[1]
    assert snap["monitor_supported"] is (os.name == "nt") and snap["active"] is None and snap["tasks"] == []
    assert snap["topics"] == [{"key": "proportions", "count": 3}]
    t = server.json("POST", "/api/practice/tasks", {})[1]["task"]
    server.json("POST", f"/api/practice/tasks/{t['id']}/start", {})
    active = server.json("GET", "/api/practice")[1]["active"]
    assert active["task"]["id"] == t["id"] and active["session"]["current_round"] == 1


# --------------------------------------------------------------------------- решение владельца: предупреждать и давать пересобрать набор
def shown(conn, lib, task_id):
    return next(t for t in practice.snapshot(conn, lib)["tasks"] if t["id"] == task_id)


def test_deleted_references_are_reported_and_the_set_can_be_rebuilt(pc):
    conn, lib = pc
    make_images(conn, lib, 8)
    t = task(conn, rounds=5)
    ids = t["image_ids"]
    assert (t["missing_count"], t["needs_rebuild"], len(t["references"])) == (0, False, 5)
    db.delete_images(conn, lib, ids[:2])
    warn = shown(conn, lib, t["id"])
    assert warn["missing_count"] == 2 and warn["needs_rebuild"] is True and len(warn["references"]) == 3
    rebuilt = practice.rebuild_task(conn, lib, t["id"])
    assert rebuilt["rounds"] == 5 and rebuilt["missing_count"] == 0 and rebuilt["needs_rebuild"] is False and len(rebuilt["references"]) == 5
    assert set(ids[2:]) <= set(rebuilt["image_ids"])                       # живые эталоны остались
    assert not set(ids[:2]) & set(rebuilt["image_ids"])                    # удалённых нет
    assert len(set(rebuilt["image_ids"])) == 5


def test_rebuild_keeps_everything_else_about_the_task(pc):
    conn, lib = pc
    make_images(conn, lib, 8)
    t = task(conn, rounds=4, duration_sec=45, app_exe="krita.exe", scheduled_at="2030-05-01T10:00:00Z")
    db.delete_images(conn, lib, t["image_ids"][:1])
    r = practice.rebuild_task(conn, lib, t["id"])
    for key in ("title", "mode", "topic", "subject", "duration_sec", "app_exe", "scheduled_at", "scheduled_day", "status", "book_id", "filter_tag"):
        assert r[key] == t[key], key


def test_rebuild_with_too_few_candidates_shortens_the_set_instead_of_failing(pc):
    conn, lib = pc
    make_images(conn, lib, 6)
    t = task(conn, rounds=6)
    db.delete_images(conn, lib, t["image_ids"][:2])
    r = practice.rebuild_task(conn, lib, t["id"])
    assert r["rounds"] == 4 and len(r["references"]) == 4 and r["missing_count"] == 0


def test_rebuild_respects_the_original_book_subject_topic_and_tag_filters(pc):
    conn, lib = pc
    make_images(conn, lib, 5, book=1, subject="nose", topic="gesture", start=1)
    make_images(conn, lib, 5, book=1, subject="hands", topic="gesture", start=6)
    make_images(conn, lib, 5, book=2, subject="nose", topic="proportions", start=11)
    db.set_user(conn, [1, 2, 3, 4, 5, 11, 12], add_tags=["тренировка"])
    for i in (1, 2, 3, 4, 5, 11, 12):
        db.rebuild_tags(conn, i)
    conn.commit()
    book_of = lambda ids: {conn.execute("SELECT book_id FROM images WHERE id=?", (i,)).fetchone()[0] for i in ids}       # noqa: E731
    subj_of = lambda ids: {conn.execute("SELECT subject FROM images WHERE id=?", (i,)).fetchone()[0] for i in ids}       # noqa: E731
    for payload, check in (({"book_id": 1, "rounds": 4}, lambda ids: book_of(ids) == {1}),
                           ({"subject": "hands", "rounds": 4}, lambda ids: subj_of(ids) == {"hands"}),
                           ({"mode": "topic", "topic": "proportions", "rounds": 3}, lambda ids: book_of(ids) == {2}),
                           ({"filter_tag": "тренировка", "rounds": 4}, lambda ids: set(ids) <= {1, 2, 3, 4, 5, 11, 12})):
        t = task(conn, **payload)
        db.delete_images(conn, lib, t["image_ids"][:1])
        r = practice.rebuild_task(conn, lib, t["id"])
        assert check(r["image_ids"]) and r["missing_count"] == 0, payload


def test_images_whose_files_vanished_are_counted_missing_and_not_picked_again(pc):
    conn, lib = pc
    make_images(conn, lib, 8)
    t = task(conn, rounds=4)
    victim = t["image_ids"][0]
    (lib / conn.execute("SELECT file FROM images WHERE id=?", (victim,)).fetchone()[0]).unlink()
    assert shown(conn, lib, t["id"])["missing_count"] == 1
    for i in range(1, 9):                                       # из оставшихся кандидатов у одного тоже нет файла
        if i not in t["image_ids"]:
            (lib / conn.execute("SELECT file FROM images WHERE id=?", (i,)).fetchone()[0]).unlink()
            break
    r = practice.rebuild_task(conn, lib, t["id"])
    assert victim not in r["image_ids"] and r["missing_count"] == 0 and len(r["references"]) == len(r["image_ids"])


def test_rebuild_fails_clearly_when_nothing_matches_and_does_not_touch_the_task(pc):
    conn, lib = pc
    make_images(conn, lib, 3)
    t = task(conn, rounds=3)
    db.delete_images(conn, lib, [1, 2, 3])
    with pytest.raises(ValueError, match="No references match this exercise any more"):
        practice.rebuild_task(conn, lib, t["id"])
    assert conn.execute("SELECT image_ids FROM practice_tasks WHERE id=?", (t["id"],)).fetchone()[0] == json.dumps(t["image_ids"])


def test_only_planned_tasks_can_be_rebuilt_and_unknown_ids_are_rejected(pc):
    conn, lib = pc
    make_images(conn, lib, 6)
    t = task(conn, rounds=3)
    s = practice.start_task(conn, t["id"], lib)
    with pytest.raises(ValueError, match="planned"):
        practice.rebuild_task(conn, lib, t["id"])                 # идёт сессия
    practice.finish_session(conn, s["session_id"], True)
    with pytest.raises(ValueError, match="planned"):
        practice.rebuild_task(conn, lib, t["id"])                 # уже выполнено
    with pytest.raises(ValueError, match="not found"):
        practice.rebuild_task(conn, lib, 999)
    done = shown(conn, lib, t["id"])
    assert done["needs_rebuild"] is False                          # предупреждение только для запланированных


def test_start_is_refused_only_when_no_reference_is_left_and_still_works_with_some(pc):
    conn, lib = pc
    make_images(conn, lib, 5)
    t = task(conn, rounds=4)
    db.delete_images(conn, lib, t["image_ids"][:3])               # осталось 1 из 4
    assert practice.start_task(conn, t["id"], lib)["session_id"]    # предупреждение — не запрет
    practice.finish_session(conn, practice.snapshot(conn, lib)["active"]["session"]["id"], False)
    t2 = task(conn, rounds=2)
    db.delete_images(conn, lib, t2["image_ids"])
    with pytest.raises(ValueError, match="No references left in this exercise"):
        practice.start_task(conn, t2["id"], lib)
    assert conn.execute("SELECT status FROM practice_tasks WHERE id=?", (t2["id"],)).fetchone()[0] == "planned"
    assert conn.execute("SELECT COUNT(*) FROM practice_sessions WHERE task_id=?", (t2["id"],)).fetchone()[0] == 0


def test_start_without_lib_argument_keeps_the_old_behaviour(pc):
    conn, lib = pc
    make_images(conn, lib, 3)
    t = task(conn, rounds=2)
    db.delete_images(conn, lib, t["image_ids"])
    assert practice.start_task(conn, t["id"])["session_id"]


def test_api_rebuild_flow_warning_and_start_guard(server, app, lib):
    conn = db.connect(app.db_path)
    add_book(conn, 1, "A")
    make_images(conn, lib, 8)
    t = server.json("POST", "/api/practice/tasks", {"rounds": 5})[1]["task"]
    assert t["missing_count"] == 0 and t["needs_rebuild"] is False
    db.delete_images(conn, lib, t["image_ids"][:2])
    listed = next(x for x in server.json("GET", "/api/practice")[1]["tasks"] if x["id"] == t["id"])
    assert listed["missing_count"] == 2 and listed["needs_rebuild"] is True
    status, resp = server.json("POST", f"/api/practice/tasks/{t['id']}/rebuild", {})
    assert status == 200 and resp["task"]["missing_count"] == 0 and len(resp["task"]["references"]) == 5
    t2 = server.json("POST", "/api/practice/tasks", {"rounds": 2})[1]["task"]
    db.delete_images(conn, lib, t2["image_ids"])
    status, resp = server.json("POST", f"/api/practice/tasks/{t2['id']}/start", {})
    assert status == 409 and "No references left" in resp["error"]
    assert server.json("POST", "/api/practice/tasks/999/rebuild", {})[0] == 409
    assert server.json("POST", "/api/practice/tasks/abc/rebuild", {})[0] == 400
    s = server.json("POST", f"/api/practice/tasks/{t['id']}/start", {})[1]["session_id"]
    assert server.json("POST", f"/api/practice/tasks/{t['id']}/rebuild", {})[0] == 409
    server.json("POST", f"/api/practice/sessions/{s}/finish", {"completed": False})
    conn.close()
