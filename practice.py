# -*- coding: utf-8 -*-
"""Drawing-practice planner, timed sessions and conservative drawing-app activity monitor."""
from __future__ import annotations

import json
import os
import random
import re
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import taxonomy as tx

SCHEMA = """
CREATE TABLE IF NOT EXISTS practice_tasks(
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT 'random',
  topic TEXT,
  subject TEXT,
  duration_sec INTEGER NOT NULL DEFAULT 60,
  rounds INTEGER NOT NULL DEFAULT 10,
  scheduled_at TEXT,
  scheduled_day TEXT,
  status TEXT NOT NULL DEFAULT 'planned',
  app_exe TEXT NOT NULL DEFAULT 'krita.exe',
  image_ids TEXT NOT NULL DEFAULT '[]',
  filter_tag TEXT NOT NULL DEFAULT '',
  book_id INTEGER,
  created_at TEXT NOT NULL,
  started_at TEXT,
  completed_at TEXT,
  active_seconds INTEGER NOT NULL DEFAULT 0,
  elapsed_seconds INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS practice_sessions(
  id INTEGER PRIMARY KEY,
  task_id INTEGER NOT NULL,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  elapsed_seconds INTEGER NOT NULL DEFAULT 0,
  active_seconds INTEGER NOT NULL DEFAULT 0,
  current_round INTEGER NOT NULL DEFAULT 1,
  last_heartbeat REAL NOT NULL DEFAULT 0,
  monitor_state TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_practice_tasks_schedule ON practice_tasks(scheduled_at, status);
CREATE INDEX IF NOT EXISTS idx_practice_sessions_task ON practice_sessions(task_id, status);
"""


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(practice_tasks)")}
    # Additive migrations keep existing practice plans compatible with newer versions.
    if "filter_tag" not in columns:
        conn.execute("ALTER TABLE practice_tasks ADD COLUMN filter_tag TEXT NOT NULL DEFAULT ''")
    if "book_id" not in columns:
        conn.execute("ALTER TABLE practice_tasks ADD COLUMN book_id INTEGER")
    if "scheduled_day" not in columns:
        conn.execute("ALTER TABLE practice_tasks ADD COLUMN scheduled_day TEXT")
    conn.commit()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json_list(value: str | None) -> list[int]:
    try:
        data = json.loads(value or "[]")
        return [int(x) for x in data if int(x) > 0] if isinstance(data, list) else []
    except (ValueError, TypeError):
        return []


def _image_rows(conn: sqlite3.Connection, lib: Path, ids: list[int]) -> list[dict]:
    if not ids:
        return []
    q = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"""SELECT i.id, i.file, i.page, i.caption, i.description, i.instruction,
                   i.subject, i.topic, i.book_id, b.title AS book_title
            FROM images i LEFT JOIN books b ON b.id=i.book_id WHERE i.id IN ({q})""", ids
    ).fetchall()
    by_id = {int(r["id"]): r for r in rows}
    result = []
    for iid in ids:
        r = by_id.get(iid)
        if not r:
            continue
        rel = str(r["file"] or "")
        path = (lib / rel).resolve()
        if lib.resolve() not in path.parents or not path.is_file():
            continue
        result.append({"id": iid, "file": rel.replace("\\", "/"), "page": r["page"],
                       "caption": r["caption"] or "", "description": r["description"] or "",
                       "instruction": r["instruction"] or "", "subject": r["subject"] or "",
                       "topic": r["topic"] or "", "book_title": r["book_title"] or ""})
    return result


def _task_dict(conn: sqlite3.Connection, lib: Path, row: sqlite3.Row) -> dict:
    ids = _json_list(row["image_ids"])
    refs = _image_rows(conn, lib, ids)
    missing = len(ids) - len(refs)                    # эталоны, удалённые из библиотеки (или пропавшие с диска) после создания задания
    return {"id": row["id"], "title": row["title"], "mode": row["mode"], "topic": row["topic"],
            "subject": row["subject"], "duration_sec": row["duration_sec"], "rounds": row["rounds"],
            "scheduled_at": row["scheduled_at"], "scheduled_day": row["scheduled_day"],
            "status": row["status"], "app_exe": row["app_exe"],
            "image_ids": ids, "references": refs, "missing_count": missing,
            "needs_rebuild": missing > 0 and row["status"] == "planned", "filter_tag": row["filter_tag"] or "",
            "book_id": row["book_id"],
            "book_title": (conn.execute("SELECT title FROM books WHERE id=?", (row["book_id"],)).fetchone() or [None])[0]
                           if row["book_id"] else "",
            "created_at": row["created_at"], "started_at": row["started_at"],
            "completed_at": row["completed_at"], "active_seconds": row["active_seconds"],
            "elapsed_seconds": row["elapsed_seconds"]}


def _monitor_windows(app_exe: str) -> dict:
    """Detect only foreground process + recent system input; never reads screen or keystrokes."""
    if os.name != "nt":
        return {"supported": False, "running": False, "foreground": False, "active": False,
                "state": "unsupported", "idle_seconds": None, "process": app_exe}
    name = Path((app_exe or "").strip().strip('"')).name.lower()
    if not name or not re.fullmatch(r"[a-z0-9_. -]+\.exe", name):
        return {"supported": True, "running": False, "foreground": False, "active": False,
                "state": "invalid_process", "idle_seconds": None, "process": name}
    running = False
    try:
        cp = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                            capture_output=True, text=True, timeout=4, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        running = name in cp.stdout.lower()
    except Exception:
        pass
    foreground = False
    idle_seconds = None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.GetTickCount.restype = wintypes.DWORD
        hwnd = user32.GetForegroundWindow()
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value:
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if handle:
                try:
                    buf = ctypes.create_unicode_buffer(32768)
                    size = wintypes.DWORD(len(buf))
                    if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                        foreground = Path(buf.value).name.lower() == name
                        if foreground:
                            running = True
                finally:
                    kernel32.CloseHandle(handle)
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(LASTINPUTINFO)
        user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
        user32.GetLastInputInfo.restype = wintypes.BOOL
        if user32.GetLastInputInfo(ctypes.byref(li)):
            now_tick = kernel32.GetTickCount()
            idle_ms = (now_tick - li.dwTime) & 0xFFFFFFFF
            idle_seconds = round(idle_ms / 1000, 1)
    except Exception:
        pass
    # 90 sec gives a reasonable buffer for stylus users; this is still an activity estimate.
    active = bool(foreground and idle_seconds is not None and idle_seconds <= 90)
    if active:
        state = "active"
    elif foreground:
        state = "idle"
    elif running:
        state = "background"
    else:
        state = "not_running"
    return {"supported": True, "running": running, "foreground": foreground, "active": active,
            "state": state, "idle_seconds": idle_seconds, "process": name}


def snapshot(conn: sqlite3.Connection, lib: Path) -> dict:
    ensure_schema(conn)
    topic_counts = {r["value"]: r["n"] for r in conn.execute(
        """SELECT it.value, COUNT(DISTINCT it.image_id) AS n FROM image_tags it
           JOIN images i ON i.id=it.image_id
           WHERE it.facet='topic' AND COALESCE(i.usable,1)=1 GROUP BY it.value""")}
    topic_order = [k for k in tx.TOPICS if topic_counts.get(k, 0)]
    topic_order.extend(sorted(k for k in topic_counts if k not in tx.TOPICS))
    topics = [{"key": k, "count": int(topic_counts.get(k, 0))} for k in topic_order]

    # Combine model keywords and user-defined image tags into one filter list.
    tag_images: dict[str, set[int]] = {}
    for r in conn.execute(
        """SELECT it.image_id,it.value FROM image_tags it JOIN images i ON i.id=it.image_id
           WHERE it.facet='keyword' AND COALESCE(i.usable,1)=1 AND i.file IS NOT NULL"""
    ):
        key = str(r["value"] or "").strip()
        if key:
            tag_images.setdefault(key, set()).add(int(r["image_id"]))
    for r in conn.execute(
        """SELECT um.image_id,um.tags FROM user_meta um JOIN images i ON i.id=um.image_id
           WHERE COALESCE(i.usable,1)=1 AND i.file IS NOT NULL AND COALESCE(um.tags,'')<>''"""
    ):
        try:
            values = json.loads(r["tags"] or "[]")
        except (TypeError, ValueError):
            values = []
        if isinstance(values, list):
            for value in values:
                key = str(value or "").strip()
                if key:
                    tag_images.setdefault(key, set()).add(int(r["image_id"]))
    tags = [{"key": key, "count": len(ids)} for key, ids in sorted(tag_images.items(), key=lambda x: x[0].casefold())]

    books = [{"id": int(r["id"]), "title": r["title"] or f"Book #{r['id']}", "count": int(r["count"])}
             for r in conn.execute(
                 """SELECT b.id,b.title,COUNT(DISTINCT i.id) AS count FROM books b
                    JOIN images i ON i.book_id=b.id WHERE COALESCE(i.usable,1)=1 AND i.file IS NOT NULL
                    GROUP BY b.id,b.title ORDER BY b.title COLLATE NOCASE,b.id""")]

    tasks = [_task_dict(conn, lib, r) for r in conn.execute(
        "SELECT * FROM practice_tasks ORDER BY COALESCE(scheduled_at, created_at) DESC, id DESC LIMIT 300")]
    active_row = conn.execute(
        """SELECT s.*, t.title AS task_title, t.mode, t.topic, t.subject, t.duration_sec,
                  t.rounds, t.app_exe, t.image_ids, t.scheduled_at, t.status AS task_status,
                  t.active_seconds AS task_active_seconds, t.elapsed_seconds AS task_elapsed_seconds
           FROM practice_sessions s JOIN practice_tasks t ON t.id=s.task_id
           WHERE s.status='active' ORDER BY s.id DESC LIMIT 1""").fetchone()
    active = None
    if active_row:
        trow = conn.execute("SELECT * FROM practice_tasks WHERE id=?", (active_row["task_id"],)).fetchone()
        sess = {"id": active_row["id"], "task_id": active_row["task_id"], "started_at": active_row["started_at"],
                "elapsed_seconds": active_row["elapsed_seconds"], "active_seconds": active_row["active_seconds"],
                "current_round": active_row["current_round"], "monitor": json.loads(active_row["monitor_state"] or "{}")}
        active = {"session": sess, "task": _task_dict(conn, lib, trow)}
    return {"topics": topics, "tags": tags, "books": books, "tasks": tasks, "active": active,
            "monitor_supported": os.name == "nt"}


def _tag_image_ids(conn: sqlite3.Connection, tag: str) -> list[int]:
    """Return images carrying a keyword or a user-defined tag (case-insensitive)."""
    needle = str(tag or "").strip().casefold()
    if not needle:
        return []
    ids = {int(r[0]) for r in conn.execute(
        """SELECT it.image_id FROM image_tags it JOIN images i ON i.id=it.image_id
           WHERE it.facet='keyword' AND lower(it.value)=lower(?)
             AND COALESCE(i.usable,1)=1 AND i.file IS NOT NULL""", (tag,))}
    for row in conn.execute(
        """SELECT um.image_id,um.tags FROM user_meta um JOIN images i ON i.id=um.image_id
           WHERE COALESCE(i.usable,1)=1 AND i.file IS NOT NULL AND COALESCE(um.tags,'')<>''"""
    ):
        try:
            values = json.loads(row["tags"] or "[]")
        except (TypeError, ValueError):
            values = []
        if isinstance(values, list) and any(str(value or "").strip().casefold() == needle for value in values):
            ids.add(int(row["image_id"]))
    return sorted(ids)


def _base_filter(conn: sqlite3.Connection, subject: str, book_id, filter_tag: str) -> tuple[list[str], list]:
    """Условия отбора эталонов (предмет, книга, тег) — общие для создания и пересбора задания."""
    where = ["COALESCE(i.usable,1)=1", "i.file IS NOT NULL"]
    params: list = []
    if subject:
        where.append("EXISTS (SELECT 1 FROM image_tags s WHERE s.image_id=i.id AND s.facet='subject' AND s.value=?)")
        params.append(subject)
    if book_id is not None:
        where.append("i.book_id=?")
        params.append(book_id)
    if filter_tag:
        tagged_ids = _tag_image_ids(conn, filter_tag)
        if tagged_ids:
            where.append("i.id IN (" + ",".join("?" for _ in tagged_ids) + ")")
            params.extend(tagged_ids)
        else:
            where.append("0")
    return where, params


def create_task(conn: sqlite3.Connection, payload: dict) -> dict:
    ensure_schema(conn)
    mode = str(payload.get("mode") or "random").lower()
    if mode not in ("topic", "random_topic", "random"):
        raise ValueError("Unknown practice mode")
    topic = str(payload.get("topic") or "").strip()
    if mode == "topic" and not conn.execute(
        "SELECT 1 FROM image_tags WHERE facet='topic' AND value=? LIMIT 1", (topic,)
    ).fetchone():
        raise ValueError("Choose a valid drawing topic")
    subject = str(payload.get("subject") or "").strip()
    if subject and subject not in tx.SUBJECTS:
        raise ValueError("Choose a valid subject")
    filter_tag = str(payload.get("filter_tag") or "").strip()
    book_id = payload.get("book_id")
    try:
        book_id = int(book_id) if book_id not in (None, "", 0, "0") else None
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Choose a valid book")
    if book_id is not None and not conn.execute("SELECT 1 FROM books WHERE id=?", (book_id,)).fetchone():
        raise ValueError("Choose a valid book")
    try:
        duration = max(15, min(900, int(payload.get("duration_sec") or 60)))
        wanted_rounds = max(1, min(40, int(payload.get("rounds") or 10)))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Timer duration and rounds must be numbers")
    app_exe = Path(str(payload.get("app_exe") or "krita.exe").strip().strip('"')).name
    if not app_exe.lower().endswith(".exe"):
        raise ValueError("Drawing application must be an executable name, e.g. krita.exe")
    scheduled = str(payload.get("scheduled_at") or "").strip()
    if scheduled:
        try:
            dt = datetime.fromisoformat(scheduled.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.astimezone()
            scheduled = dt.astimezone(timezone.utc).isoformat(timespec="seconds")
        except ValueError:
            raise ValueError("Invalid schedule date/time")
    else:
        scheduled = _now_iso()

    scheduled_day = str(payload.get("scheduled_day") or "").strip()
    if scheduled_day:
        try:
            datetime.strptime(scheduled_day, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Invalid schedule date")
    else:
        # Legacy/API callers may omit the local date. Desktop UI sends it explicitly.
        scheduled_day = datetime.fromisoformat(scheduled.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d")

    where, params = _base_filter(conn, subject, book_id, filter_tag)

    selected_topic = topic if mode == "topic" else ""
    if mode == "topic":
        where.append("EXISTS (SELECT 1 FROM image_tags t WHERE t.image_id=i.id AND t.facet='topic' AND t.value=?)")
        params.append(topic)
    elif mode == "random_topic":
        topic_sql = """SELECT DISTINCT it.value FROM image_tags it JOIN images i ON i.id=it.image_id
                       WHERE it.facet='topic' AND """ + " AND ".join(where) + " ORDER BY it.value"
        available = [r["value"] for r in conn.execute(topic_sql, params)]
        if available:
            selected_topic = random.choice(available)
            where.append("EXISTS (SELECT 1 FROM image_tags t WHERE t.image_id=i.id AND t.facet='topic' AND t.value=?)")
            params.append(selected_topic)
        else:
            mode = "random"

    sql = "SELECT i.id FROM images i WHERE " + " AND ".join(where) + " ORDER BY RANDOM() LIMIT ?"
    params.append(wanted_rounds)
    ids = [int(r[0]) for r in conn.execute(sql, params).fetchall()]
    if not ids:
        if mode == "topic":
            raise ValueError("No references found for this topic. Import and analyze more images first.")
        if subject:
            raise ValueError("No references found for this subject. Try another subject or all subjects.")
        if book_id is not None or filter_tag:
            raise ValueError("No references match the selected book and tag filters. Choose another filter or clear one.")
        raise ValueError("The library has no usable reference images yet. Import a book first.")
    rounds = len(ids)
    if mode == "random_topic" and selected_topic:
        title = f"Random topic: {tx.TOPICS.get(selected_topic, selected_topic)}"
    elif mode == "topic":
        title = tx.TOPICS.get(topic, topic)
    else:
        title = "Random reference practice"
    created = _now_iso()
    cur = conn.execute(
        """INSERT INTO practice_tasks(title,mode,topic,subject,duration_sec,rounds,scheduled_at,scheduled_day,status,
           app_exe,image_ids,filter_tag,book_id,created_at)
           VALUES(?,?,?,?,?,?,?,?,'planned',?,?,?,?,?)""",
        (title, mode, selected_topic or None, subject or None, duration, rounds, scheduled, scheduled_day, app_exe,
         json.dumps(ids), filter_tag, book_id, created))
    conn.commit()
    row = conn.execute("SELECT * FROM practice_tasks WHERE id=?", (cur.lastrowid,)).fetchone()
    return _task_dict(conn, Path(payload.get("_lib") or ".").resolve(), row)


def start_task(conn: sqlite3.Connection, task_id: int, lib: Path | None = None) -> dict:
    ensure_schema(conn)
    row = conn.execute("SELECT * FROM practice_tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("Practice task not found")
    active = conn.execute("SELECT id FROM practice_sessions WHERE status='active' LIMIT 1").fetchone()
    if active:
        raise ValueError("Finish the active practice session first")
    if row["status"] == "done":
        raise ValueError("This task has already been completed")
    if lib is not None and not _image_rows(conn, lib, _json_list(row["image_ids"])):
        raise ValueError("No references left in this exercise. Rebuild the set first")
    started = _now_iso()
    cur = conn.execute(
        "INSERT INTO practice_sessions(task_id,started_at,status,last_heartbeat) VALUES(?,?,'active',?)",
        (task_id, started, time.time()))
    conn.execute("UPDATE practice_tasks SET status='active', started_at=? WHERE id=?", (started, task_id))
    conn.commit()
    return {"session_id": cur.lastrowid, "started_at": started, "current_round": 1,
            "elapsed_seconds": 0, "active_seconds": 0}


def rebuild_task(conn: sqlite3.Connection, lib: Path, task_id: int) -> dict:
    """Пересобрать набор запланированного задания: живые эталоны остаются, вместо удалённых подбираются новые
    по тем же условиям (предмет, тема, книга, тег). Число раундов — как было задумано, если хватает картинок."""
    ensure_schema(conn)
    row = conn.execute("SELECT * FROM practice_tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("Practice task not found")
    if row["status"] != "planned":
        raise ValueError("Only a planned exercise can be rebuilt")
    kept = [r["id"] for r in _image_rows(conn, lib, _json_list(row["image_ids"]))]
    wanted = max(1, int(row["rounds"] or 10))
    need = max(0, wanted - len(kept))
    picked: list[int] = []
    if need:
        where, params = _base_filter(conn, row["subject"] or "", row["book_id"], row["filter_tag"] or "")
        if row["topic"]:
            where.append("EXISTS (SELECT 1 FROM image_tags t WHERE t.image_id=i.id AND t.facet='topic' AND t.value=?)")
            params.append(row["topic"])
        if kept:
            where.append("i.id NOT IN (" + ",".join("?" for _ in kept) + ")")
            params.extend(kept)
        sql = "SELECT i.id FROM images i WHERE " + " AND ".join(where) + " ORDER BY RANDOM() LIMIT ?"
        candidates = [int(r[0]) for r in conn.execute(sql, params + [need * 3 + 10]).fetchall()]
        picked = [r["id"] for r in _image_rows(conn, lib, candidates)][:need]       # только те, чьи файлы есть на диске
    new_ids = kept + picked
    if not new_ids:
        raise ValueError("No references match this exercise any more. Delete it and create a new one")
    conn.execute("UPDATE practice_tasks SET image_ids=?, rounds=? WHERE id=?", (json.dumps(new_ids), len(new_ids), task_id))
    conn.commit()
    return _task_dict(conn, lib, conn.execute("SELECT * FROM practice_tasks WHERE id=?", (task_id,)).fetchone())


def heartbeat(conn: sqlite3.Connection, session_id: int, current_round: int, elapsed_seconds: int | None = None) -> dict:
    row = conn.execute(
        """SELECT s.*, t.duration_sec, t.rounds FROM practice_sessions s
           JOIN practice_tasks t ON t.id=s.task_id WHERE s.id=?""",
        (session_id,),
    ).fetchone()
    if row is None:
        raise ValueError("Active practice session not found")
    monitor = json.loads(row["monitor_state"] or "{}")
    if row["status"] != "active":
        return {"elapsed_seconds": row["elapsed_seconds"], "active_seconds": row["active_seconds"],
                "monitor": monitor, "current_round": row["current_round"], "status": row["status"]}
    requested_round = max(1, min(int(row["rounds"]), int(current_round or 1)))
    next_round = max(int(row["current_round"] or 1), requested_round)
    # Skipping a reference advances elapsed session time, but never adds active drawing time.
    target_elapsed = (next_round - 1) * int(row["duration_sec"])
    reported_elapsed = max(0, min(int(row["duration_sec"]) * int(row["rounds"]), int(elapsed_seconds))) if elapsed_seconds is not None else 0
    elapsed = max(int(row["elapsed_seconds"]), target_elapsed, reported_elapsed)
    conn.execute("UPDATE practice_sessions SET current_round=?,elapsed_seconds=? WHERE id=?",
                 (next_round, elapsed, session_id))
    conn.execute("UPDATE practice_tasks SET elapsed_seconds=? WHERE id=?", (elapsed, row["task_id"]))
    conn.commit()
    return {"elapsed_seconds": elapsed, "active_seconds": row["active_seconds"],
            "monitor": monitor, "current_round": next_round}


def finish_session(conn: sqlite3.Connection, session_id: int, completed: bool = True) -> dict:
    row = conn.execute("SELECT task_id,status FROM practice_sessions WHERE id=?", (session_id,)).fetchone()
    if row is None:
        raise ValueError("Active practice session not found")
    if row["status"] != "active":
        return {"ok": True, "status": row["status"], "task_id": row["task_id"], "already_finished": True}
    sess = conn.execute(
        """SELECT s.*,t.app_exe,t.duration_sec,t.rounds FROM practice_sessions s
           JOIN practice_tasks t ON t.id=s.task_id WHERE s.id=?""",
        (session_id,),
    ).fetchone()
    now_ts = time.time()
    delta = max(0, min(10, int(now_ts - float(sess["last_heartbeat"] or now_ts))))
    monitor = _monitor_windows(sess["app_exe"] or "")
    total_duration = max(1, int(sess["duration_sec"]) * int(sess["rounds"]))
    elapsed = min(total_duration, int(sess["elapsed_seconds"]) + delta)
    active = min(elapsed, int(sess["active_seconds"]) + (delta if monitor.get("active") else 0))
    now = _now_iso()
    status = "done" if completed else "cancelled"
    conn.execute("UPDATE practice_sessions SET status=?,ended_at=?,elapsed_seconds=?,active_seconds=?,monitor_state=? WHERE id=?",
                 (status, now, elapsed, active, json.dumps(monitor, ensure_ascii=False), session_id))
    conn.execute("UPDATE practice_tasks SET status=?,completed_at=?,elapsed_seconds=?,active_seconds=? WHERE id=?",
                 (status, now if completed else None, elapsed, active, row["task_id"]))
    conn.commit()
    return {"ok": True, "status": status, "task_id": row["task_id"]}


def delete_task(conn: sqlite3.Connection, task_id: int) -> None:
    row = conn.execute("SELECT status FROM practice_tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("Practice task not found")
    if row["status"] == "active":
        raise ValueError("Finish the active session before deleting its task")
    conn.execute("DELETE FROM practice_sessions WHERE task_id=?", (task_id,))
    conn.execute("DELETE FROM practice_tasks WHERE id=?", (task_id,))
    conn.commit()


class ActivityTracker:
    """Sample Windows foreground-app activity independently of browser tab timer throttling."""
    def __init__(self, db_path: Path, interval: float = 5.0):
        self.db_path = Path(db_path)
        self.interval = max(2.0, float(interval))
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="practice-activity-tracker")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def sample_once(self) -> None:
        """Persist one activity sample; separated from the loop to make tracking testable."""
        conn = None
        try:
            conn = sqlite3.connect(str(self.db_path), timeout=5)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout=5000")
            row = conn.execute(
                """SELECT s.id AS session_id, s.task_id, s.elapsed_seconds, s.active_seconds,
                          s.current_round, s.last_heartbeat, t.app_exe, t.duration_sec, t.rounds
                   FROM practice_sessions s JOIN practice_tasks t ON t.id=s.task_id
                   WHERE s.status='active' ORDER BY s.id DESC LIMIT 1"""
            ).fetchone()
            if row is None:
                return
            now = time.time()
            last = float(row["last_heartbeat"] or now)
            delta = max(0, min(10, int(now - last)))
            if delta <= 0:
                return
            monitor = _monitor_windows(row["app_exe"])
            elapsed = int(row["elapsed_seconds"]) + delta
            active = int(row["active_seconds"]) + (delta if monitor.get("active") else 0)
            total_duration = max(1, int(row["duration_sec"]) * int(row["rounds"]))
            finished = elapsed >= total_duration
            elapsed = min(elapsed, total_duration)
            if finished:
                stamp = _now_iso()
                conn.execute(
                    """UPDATE practice_sessions SET status='done',ended_at=?,elapsed_seconds=?,
                               active_seconds=?,current_round=?,last_heartbeat=?,monitor_state=?
                       WHERE id=? AND status='active'""",
                    (stamp, elapsed, active, int(row["rounds"]), now, json.dumps(monitor, ensure_ascii=False), row["session_id"]))
                conn.execute(
                    """UPDATE practice_tasks SET status='done',completed_at=?,elapsed_seconds=?,active_seconds=?
                       WHERE id=?""",
                    (stamp, elapsed, active, row["task_id"]))
            else:
                conn.execute(
                    """UPDATE practice_sessions SET elapsed_seconds=?,active_seconds=?,last_heartbeat=?,
                               monitor_state=? WHERE id=? AND status='active'""",
                    (elapsed, active, now, json.dumps(monitor, ensure_ascii=False), row["session_id"]))
                conn.execute("UPDATE practice_tasks SET elapsed_seconds=?,active_seconds=? WHERE id=?",
                             (elapsed, active, row["task_id"]))
            conn.commit()
        except Exception:
            # Monitoring must never crash the main app; UI can show an unknown status.
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            self.sample_once()
