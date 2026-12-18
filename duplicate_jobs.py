# -*- coding: utf-8 -*-
"""Persistent background duplicate scans and paginated result storage."""
from __future__ import annotations

import json
import os
import queue
import secrets
import sqlite3
import threading
import time
from pathlib import Path

import library_db as db
import duplicate_search


class DuplicateScanBusy(RuntimeError):
    """Raised when another duplicate scan is already queued or running."""


class DuplicateScanNotReady(RuntimeError):
    """Raised when paginated results are requested before a scan completes."""


def _pid_is_alive(pid):
    """Best-effort cross-platform check before recovering persisted task rows."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel32.GetExitCodeProcess.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return ctypes.get_last_error() == 5  # access denied: process may still exist
            try:
                exit_code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return True  # unknown means do not interrupt a possibly live task
                return exit_code.value == 259  # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return True  # fail closed: do not steal a task if liveness is unknown
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


class DuplicateScanManager:
    def __init__(self, db_path: Path, lib: Path, scan_function=None):
        self.db_path = Path(db_path)
        self.lib = Path(lib)
        self.scan_function = scan_function or duplicate_search.find_groups
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._events: dict[int, threading.Event] = {}
        self._owner_token = secrets.token_hex(16)
        self._lock = threading.RLock()
        self._closing = threading.Event()
        self._current_id: int | None = None
        self._ensure_schema()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="duplicate-scans")
        self._thread.start()

    def _connect(self):
        return db.connect(self.db_path)

    def _ensure_schema(self):
        conn = self._connect()
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS duplicate_scan_tasks(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    threshold INTEGER NOT NULL,
                    book_id INTEGER,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0,
                    checked INTEGER NOT NULL DEFAULT 0,
                    total INTEGER NOT NULL DEFAULT 0,
                    stage TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    created REAL NOT NULL,
                    started REAL,
                    finished REAL,
                    total_groups INTEGER NOT NULL DEFAULT 0,
                    owner_pid INTEGER,
                    owner_token TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_duplicate_scan_tasks_status
                    ON duplicate_scan_tasks(status, id);
                CREATE TABLE IF NOT EXISTS duplicate_scan_results(
                    task_id INTEGER NOT NULL,
                    group_index INTEGER NOT NULL,
                    group_size INTEGER NOT NULL,
                    payload TEXT NOT NULL,
                    PRIMARY KEY(task_id, group_index)
                );
            """)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(duplicate_scan_tasks)")}
            if "owner_pid" not in columns:
                conn.execute("ALTER TABLE duplicate_scan_tasks ADD COLUMN owner_pid INTEGER")
            if "owner_token" not in columns:
                conn.execute("ALTER TABLE duplicate_scan_tasks ADD COLUMN owner_token TEXT")
            # Do not steal a task from another live process. The app normally has
            # one local server, but SQLite may be shared by multiple app instances.
            active_rows = conn.execute(
                "SELECT id,owner_pid FROM duplicate_scan_tasks WHERE status IN ('queued','running')"
            ).fetchall()
            for active in active_rows:
                if not _pid_is_alive(active["owner_pid"]):
                    conn.execute(
                        "UPDATE duplicate_scan_tasks SET status='interrupted',finished=?, "
                        "error='Процесс приложения завершился до окончания поиска.' WHERE id=?",
                        (time.time(), int(active["id"])),
                    )
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_duplicate_scan_single_active "
                "ON duplicate_scan_tasks((1)) WHERE status IN ('queued','running')"
            )
            conn.commit()
        finally:
            conn.close()

    def _task_dict(self, row):
        if row is None:
            return None
        data = dict(row)
        data["can_cancel"] = (data.get("owner_token") == self._owner_token
                              and data.get("status") in ("queued", "running"))
        data.pop("owner_token", None)
        data.pop("owner_pid", None)
        return data

    def submit(self, threshold=8, book_id=None):
        try:
            threshold = max(0, min(32, int(threshold)))
        except (TypeError, ValueError):
            raise ValueError("Порог должен быть целым числом.")
        if book_id in (None, ""):
            book_id = None
        else:
            try:
                book_id = int(book_id)
            except (TypeError, ValueError):
                raise ValueError("Некорректный номер книги.")
            if book_id <= 0:
                raise ValueError("Некорректный номер книги.")
        with self._lock:
            conn = self._connect()
            try:
                active = conn.execute(
                    "SELECT id FROM duplicate_scan_tasks WHERE status IN ('queued','running') LIMIT 1"
                ).fetchone()
                if active:
                    raise DuplicateScanBusy("Поиск дубликатов уже выполняется или ожидает запуска.")
                try:
                    cur = conn.execute(
                        "INSERT INTO duplicate_scan_tasks(threshold,book_id,status,created,stage,owner_pid,owner_token) "
                        "VALUES(?,?,'queued',?,'В очереди',?,?)",
                        (threshold, book_id, time.time(), os.getpid(), self._owner_token),
                    )
                except sqlite3.IntegrityError as exc:
                    raise DuplicateScanBusy("Поиск дубликатов уже выполняется или ожидает запуска.") from exc
                task_id = int(cur.lastrowid)
                conn.commit()
            finally:
                conn.close()
            self._events[task_id] = threading.Event()
            self._queue.put(task_id)
        return self.get(task_id)

    def get(self, task_id):
        conn = self._connect()
        try:
            return self._task_dict(conn.execute(
                "SELECT * FROM duplicate_scan_tasks WHERE id=?", (int(task_id),)
            ).fetchone())
        finally:
            conn.close()

    def list(self, limit=20):
        limit = max(1, min(100, int(limit)))
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM duplicate_scan_tasks ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._task_dict(row) for row in rows]
        finally:
            conn.close()

    def cancel(self, task_id):
        task_id = int(task_id)
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT status,owner_token FROM duplicate_scan_tasks WHERE id=?", (task_id,)
                ).fetchone()
                if row is None or row["status"] not in ("queued", "running"):
                    return False
                # Cancellation is process-local; never claim success when this
                # manager does not own the worker event for a foreign process.
                if row["owner_token"] != self._owner_token:
                    return False
                event = self._events.get(task_id)
                if event is not None:
                    event.set()
                if row["status"] == "queued":
                    conn.execute(
                        "UPDATE duplicate_scan_tasks SET status='cancelled',finished=?,stage='Отменено' WHERE id=?",
                        (time.time(), task_id),
                    )
                    conn.commit()
                return True
            finally:
                conn.close()

    def resume(self, task_id):
        """Retry an interrupted/cancelled/failed scan from the persistent hash index."""
        task_id = int(task_id)
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT status FROM duplicate_scan_tasks WHERE id=?", (task_id,)
                ).fetchone()
                if row is None:
                    raise KeyError("Задача не найдена.")
                if row["status"] not in ("interrupted", "cancelled", "error"):
                    raise DuplicateScanBusy("Повторить можно только прерванную или завершившуюся ошибкой задачу.")
                conn.execute("DELETE FROM duplicate_scan_results WHERE task_id=?", (task_id,))
                try:
                    conn.execute(
                        "UPDATE duplicate_scan_tasks SET status='queued',progress=0,checked=0,total=0,"
                        "stage='Повторная постановка в очередь',error='',started=NULL,finished=NULL,total_groups=0,"
                        "owner_pid=?,owner_token=? WHERE id=?", (os.getpid(), self._owner_token, task_id)
                    )
                except sqlite3.IntegrityError as exc:
                    raise DuplicateScanBusy("Сначала дождитесь завершения другого поиска дубликатов.") from exc
                conn.commit()
            finally:
                conn.close()
            self._events[task_id] = threading.Event()
            self._queue.put(task_id)
        return self.get(task_id)

    def results(self, task_id, offset=0, limit=20):
        task_id = int(task_id)
        try:
            offset = max(0, int(offset))
            limit = max(1, min(100, int(limit)))
        except (TypeError, ValueError):
            raise ValueError("Некорректные параметры страницы результатов.")
        conn = self._connect()
        try:
            task = conn.execute(
                "SELECT status,checked,total_groups,threshold FROM duplicate_scan_tasks WHERE id=?",
                (task_id,),
            ).fetchone()
            if task is None:
                raise KeyError("Задача не найдена.")
            if task["status"] != "done":
                raise DuplicateScanNotReady("Результаты доступны после завершения поиска.")
            rows = conn.execute(
                "SELECT payload FROM duplicate_scan_results WHERE task_id=? ORDER BY group_index LIMIT ? OFFSET ?",
                (task_id, limit, offset),
            ).fetchall()
            groups = [json.loads(row["payload"]) for row in rows]
            return {
                "task_id": task_id, "groups": groups, "offset": offset, "limit": limit,
                "total_groups": int(task["total_groups"]), "checked": int(task["checked"]),
                "threshold": int(task["threshold"]),
                "has_more": offset + len(groups) < int(task["total_groups"]),
            }
        finally:
            conn.close()

    def _update(self, task_id, **values):
        if not values:
            return
        allowed = {"status", "progress", "checked", "total", "stage", "error", "started", "finished", "total_groups"}
        if any(key not in allowed for key in values):
            raise ValueError("Unsupported task field")
        assignments = ",".join(f"{key}=?" for key in values)
        conn = self._connect()
        try:
            conn.execute(
                f"UPDATE duplicate_scan_tasks SET {assignments} WHERE id=?",
                [*values.values(), int(task_id)],
            )
            conn.commit()
        finally:
            conn.close()

    def _loop(self):
        while not self._closing.is_set():
            try:
                task_id = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if task_id is None:
                self._queue.task_done()
                break
            try:
                task = self.get(task_id)
                if task and task["status"] == "queued":
                    self._run(task)
                else:
                    self._events.pop(task_id, None)
            except Exception as exc:  # noqa: BLE001
                # A transient DB-open/read failure must not kill the queue worker.
                try:
                    self._update(task_id, status="error", finished=time.time(), stage="Ошибка",
                                 error=f"{type(exc).__name__}: {exc}"[:300])
                except Exception:
                    # If SQLite itself is unavailable, the next process will mark
                    # this persisted queued/running row as interrupted.
                    pass
                self._events.pop(task_id, None)
            finally:
                self._queue.task_done()

    def _run(self, task):
        task_id = int(task["id"])
        cancel_event = self._events.setdefault(task_id, threading.Event())
        self._current_id = task_id
        conn = None
        try:
            conn = self._connect()
            if cancel_event.is_set():
                self._update(task_id, status="cancelled", finished=time.time(), stage="Отменено")
                return
            self._update(task_id, status="running", started=time.time(), stage="Подготовка индекса")

            progress_state = {"at": 0.0, "stage": ""}

            def progress(stage, done, total):
                if cancel_event.is_set():
                    raise duplicate_search.DuplicateScanCancelled("Поиск дубликатов отменён.")
                total = max(0, int(total or 0))
                done = max(0, int(done or 0))
                ratio = min(1.0, done / total) if total else 1.0
                # Index preparation occupies the first fifth; matching occupies the rest.
                fraction = 0.05 + ratio * 0.2 if stage == "Построение индекса" else 0.25 + ratio * 0.7
                now = time.monotonic()
                stage = str(stage)[:160]
                if now - progress_state["at"] < 0.25 and stage == progress_state["stage"] and done < total:
                    return
                progress_state["at"] = now
                progress_state["stage"] = stage
                self._update(task_id, progress=fraction, checked=done, total=total, stage=stage)

            duplicate_search.ensure_duplicate_index(
                conn, cancel_event=cancel_event, progress_callback=progress
            )
            if cancel_event.is_set():
                raise duplicate_search.DuplicateScanCancelled("Поиск дубликатов отменён.")
            result = self.scan_function(
                conn, self.lib, task["threshold"], task["book_id"],
                cancel_event=cancel_event, progress_callback=progress,
            )
            if cancel_event.is_set():
                raise duplicate_search.DuplicateScanCancelled("Поиск дубликатов отменён.")

            groups = result.get("groups", [])
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM duplicate_scan_results WHERE task_id=?", (task_id,))
            for group_index, group in enumerate(groups):
                if cancel_event.is_set():
                    raise duplicate_search.DuplicateScanCancelled("Поиск дубликатов отменён.")
                conn.execute(
                    "INSERT INTO duplicate_scan_results(task_id,group_index,group_size,payload) VALUES(?,?,?,?)",
                    (task_id, group_index, len(group), json.dumps(group, ensure_ascii=False, separators=(",", ":"))),
                )
            if cancel_event.is_set():
                raise duplicate_search.DuplicateScanCancelled("Поиск дубликатов отменён.")
            conn.execute(
                "UPDATE duplicate_scan_tasks SET status='done',progress=1,checked=?,total=?,stage='Готово',"
                "finished=?,error='',total_groups=? WHERE id=?",
                (int(result.get("checked", 0)), int(result.get("checked", 0)), time.time(), len(groups), task_id),
            )
            conn.commit()
        except duplicate_search.DuplicateScanCancelled as exc:
            if conn is not None and conn.in_transaction:
                conn.rollback()
            try:
                self._update(task_id, status="cancelled", finished=time.time(), stage="Отменено", error=str(exc)[:300])
            except Exception:
                pass
        except Exception as exc:  # noqa: BLE001
            if conn is not None and conn.in_transaction:
                conn.rollback()
            try:
                self._update(task_id, status="error", finished=time.time(), stage="Ошибка",
                             error=f"{type(exc).__name__}: {exc}"[:300])
            except Exception:
                pass
        finally:
            if conn is not None:
                conn.close()
            self._current_id = None
            self._events.pop(task_id, None)

    def close(self):
        if self._closing.is_set():
            return
        self._closing.set()
        if self._current_id is not None:
            event = self._events.get(self._current_id)
            if event is not None:
                event.set()
        self._queue.put(None)
        self._thread.join(timeout=10)
        if not self._thread.is_alive():
            # Tasks still queued when shutdown began must not remain falsely active.
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE duplicate_scan_tasks SET status='interrupted',finished=?, "
                    "error='Менеджер поиска был остановлен до запуска задачи.' "
                    "WHERE status='queued' AND owner_token=?",
                    (time.time(), self._owner_token),
                )
                conn.commit()
            finally:
                conn.close()
