# -*- coding: utf-8 -*-
"""Regression tests for persistent duplicate indexing and background scans."""
from __future__ import annotations

import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import library_db as db
import duplicate_search as ds
import duplicate_jobs


class DuplicateIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Path(self.tmp.name) / "library"
        self.lib.mkdir()
        self.db_path = self.lib / "library.db"
        self.conn = db.connect(self.db_path)
        self.conn.execute("INSERT INTO books(id,title) VALUES(1,'Index book')")
        self.conn.execute(
            "INSERT INTO images(id,book_id,page,file,w,h,phash) VALUES(1,1,1,'images/a.jpg',10,10,'0000000000000000')"
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_index_is_idempotent_and_tracks_image_mutations(self):
        first = ds.ensure_duplicate_index(self.conn)
        self.assertTrue(first["ready"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM duplicate_hash_index").fetchone()[0], 1)

        second = ds.ensure_duplicate_index(self.conn)
        self.assertTrue(second["ready"])
        self.assertFalse(second["rebuilt"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM duplicate_hash_index").fetchone()[0], 1)

        self.conn.execute("INSERT INTO images(id,book_id,page,file,w,h,phash) VALUES(2,1,2,'images/b.jpg',20,20,'0000000000000001')")
        self.conn.execute("UPDATE images SET phash='ffffffffffffffff' WHERE id=1")
        self.conn.commit()
        indexed = {r["image_id"]: r["phash"] for r in self.conn.execute("SELECT image_id,phash FROM duplicate_hash_index")}
        self.assertEqual(indexed, {1: "ffffffffffffffff", 2: "0000000000000001"})

        self.conn.execute("DELETE FROM images WHERE id=2")
        self.conn.commit()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM duplicate_hash_index").fetchone()[0], 1)

    def test_index_is_updated_by_smart_merge_delete_trigger(self):
        self.conn.execute(
            "INSERT INTO images(id,book_id,page,file,w,h,phash) VALUES(2,1,2,'images/b.jpg',20,20,'0000000000000000')"
        )
        self.conn.commit()
        ds.ensure_duplicate_index(self.conn)
        merged = ds.merge_images(self.conn, self.lib, 1, [2])
        self.assertEqual(merged["merged"], [2])
        ids = [r[0] for r in self.conn.execute("SELECT image_id FROM duplicate_hash_index ORDER BY image_id")]
        self.assertEqual(ids, [1])

    def test_path_traversal_is_not_resolved_as_library_file(self):
        outside = Path(self.tmp.name) / "outside.jpg"
        outside.write_bytes(b"not a library image")
        self.assertIsNone(ds._safe_file(self.lib, "../outside.jpg"))

    def test_empty_and_single_image_library_returns_no_groups(self):
        self.conn.execute("DELETE FROM images")
        self.conn.commit()
        empty = ds.find_groups(self.conn, self.lib, threshold=0)
        self.assertEqual(empty["checked"], 0)
        self.assertEqual(empty["groups"], [])
        self.conn.execute(
            "INSERT INTO images(id,book_id,page,file,w,h,phash) VALUES(2,1,2,'images/b.jpg',20,20,'0000000000000001')"
        )
        self.conn.commit()
        single = ds.find_groups(self.conn, self.lib, threshold=0)
        self.assertEqual(single["checked"], 1)
        self.assertEqual(single["groups"], [])

    def test_cancelled_index_build_is_not_marked_ready(self):
        self.conn.execute("INSERT INTO images(id,book_id,page,file,w,h,phash) VALUES(2,1,2,'images/b.jpg',20,20,'0000000000000001')")
        self.conn.commit()
        cancel = threading.Event()
        def stop_after_first_batch(stage, done, total):
            if stage == "Построение индекса" and done >= 1:
                cancel.set()
        with self.assertRaises(ds.DuplicateScanCancelled):
            ds.ensure_duplicate_index(self.conn, cancel_event=cancel, progress_callback=stop_after_first_batch, batch_size=1)
        row = self.conn.execute("SELECT value FROM duplicate_index_meta WHERE key='version'").fetchone()
        self.assertIsNone(row)


class DuplicateScanManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Path(self.tmp.name) / "library"
        self.lib.mkdir()
        self.db_path = self.lib / "library.db"
        conn = db.connect(self.db_path)
        conn.execute("INSERT INTO books(id,title) VALUES(1,'Scan book')")
        for image_id, page, phash in (
            (1, 1, "0000000000000000"), (2, 2, "0000000000000000"),
            (3, 3, "1111111111111111"), (4, 4, "1111111111111111"),
            (5, 5, "2222222222222222"), (6, 6, "2222222222222222"),
        ):
            conn.execute(
                "INSERT INTO images(id,book_id,page,file,w,h,phash) VALUES(?,1,?,'missing.jpg',10,10,?)",
                (image_id, page, phash),
            )
        conn.commit()
        conn.close()
        self.manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib)

    def tearDown(self):
        self.manager.close()
        self.tmp.cleanup()

    def _wait(self, task_id, expected, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            task = self.manager.get(task_id)
            if task and task["status"] in expected:
                return task
            time.sleep(0.01)
        self.fail(f"task {task_id} did not reach {expected}; last={self.manager.get(task_id)}")

    def test_task_list_does_not_expose_internal_owner_fields(self):
        task = self.manager.submit(threshold=0)
        listed = self.manager.list()
        self.assertTrue(listed)
        item = next(row for row in listed if row["id"] == task["id"])
        self.assertNotIn("owner_token", item)
        self.assertNotIn("owner_pid", item)
        self.assertIn("can_cancel", item)

    def test_submit_rejects_invalid_threshold_and_book_id(self):
        with self.assertRaises(ValueError):
            self.manager.submit(threshold="not-a-number")
        with self.assertRaises(ValueError):
            self.manager.submit(threshold=8, book_id="1 OR 1=1")

    def test_background_scan_persists_and_paginates_groups(self):
        task = self.manager.submit(threshold=0)
        done = self._wait(task["id"], {"done", "error", "cancelled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertEqual(done["checked"], 6)
        self.assertEqual(done["total_groups"], 3)

        page_one_item = self.manager.results(task["id"], offset=0, limit=1)
        self.assertEqual(len(page_one_item["groups"]), 1)
        page1 = self.manager.results(task["id"], offset=0, limit=2)
        page2 = self.manager.results(task["id"], offset=2, limit=2)
        self.assertEqual([g[0]["id"] for g in page1["groups"]], [1, 3])
        self.assertEqual([g[0]["id"] for g in page2["groups"]], [5])
        self.assertEqual(page1["total_groups"], 3)
        self.assertEqual(page2["offset"], 2)
        self.assertTrue(all(not image["file_exists"] for group in page1["groups"] for image in group))

    def test_manager_marks_orphaned_running_tasks_interrupted(self):
        conn = db.connect(self.db_path)
        conn.execute(
            "INSERT INTO duplicate_scan_tasks(id,threshold,book_id,status,progress,checked,total,stage,created) "
            "VALUES(77,8,NULL,'running',0.4,40,100,'Сопоставление',1)"
        )
        conn.commit()
        conn.close()
        self.manager.close()
        self.manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib)
        task = self.manager.get(77)
        self.assertEqual(task["status"], "interrupted")
        self.assertEqual(task["progress"], 0.4)
        resumed = self.manager.resume(77)
        self.assertIn(resumed["status"], ("queued", "running"))
        completed = self._wait(77, {"done", "error", "cancelled"})
        self.assertEqual(completed["status"], "done", completed.get("error"))
        self.assertEqual(completed["total_groups"], 3)

    def test_results_are_unavailable_until_scan_completes_and_page_limit_is_bounded(self):
        started = threading.Event()
        release = threading.Event()

        def delayed_scan(conn, lib, threshold, book_id, cancel_event=None, progress_callback=None):
            started.set()
            release.wait(3)
            return ds.find_groups(conn, lib, threshold, book_id, cancel_event=cancel_event,
                                  progress_callback=progress_callback)

        self.manager.close()
        self.manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib, scan_function=delayed_scan)
        task = self.manager.submit(threshold=0)
        self.assertTrue(started.wait(3))
        with self.assertRaises(duplicate_jobs.DuplicateScanNotReady):
            self.manager.results(task["id"], 0, 20)
        release.set()
        done = self._wait(task["id"], {"done", "error", "cancelled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        page = self.manager.results(task["id"], -10, 10000)
        self.assertEqual(page["offset"], 0)
        self.assertEqual(page["limit"], 100)
        self.assertEqual(len(page["groups"]), 3)

    def test_worker_survives_transient_database_connect_failure(self):
        original_connect = self.manager._connect
        failed = {"once": False}

        def flaky_connect():
            if threading.current_thread().name == "duplicate-scans" and not failed["once"]:
                failed["once"] = True
                raise sqlite3.OperationalError("simulated transient database connect failure")
            return original_connect()

        self.manager._connect = flaky_connect
        task = self.manager.submit(threshold=8)
        failed_task = self._wait(task["id"], {"error"})
        self.assertIn("simulated transient database connect failure", failed_task["error"])
        self.assertTrue(self.manager._thread.is_alive(), "worker thread died after one task error")

    def test_worker_handles_database_connect_failure_after_task_load(self):
        original_connect = self.manager._connect
        calls = {"worker": 0}

        def flaky_connect():
            if threading.current_thread().name == "duplicate-scans":
                calls["worker"] += 1
                if calls["worker"] == 2:
                    raise sqlite3.OperationalError("simulated worker connection failure")
            return original_connect()

        self.manager._connect = flaky_connect
        task = self.manager.submit(threshold=8)
        failed_task = self._wait(task["id"], {"error"})
        self.assertIn("simulated worker connection failure", failed_task["error"])
        self.assertTrue(self.manager._thread.is_alive())

    def test_sqlite_locked_error_is_persisted(self):
        def locked_scan(conn, lib, threshold, book_id, cancel_event=None, progress_callback=None):
            raise sqlite3.OperationalError("database is locked")

        self.manager.close()
        self.manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib, scan_function=locked_scan)
        task = self.manager.submit(threshold=8)
        failed = self._wait(task["id"], {"error"})
        self.assertIn("database is locked", failed["error"])

    def test_scan_exception_is_persisted_as_error(self):
        def failing_scan(conn, lib, threshold, book_id, cancel_event=None, progress_callback=None):
            raise OSError("simulated index read failure")

        self.manager.close()
        self.manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib, scan_function=failing_scan)
        task = self.manager.submit(threshold=8)
        failed = self._wait(task["id"], {"error"})
        self.assertEqual(failed["status"], "error")
        self.assertIn("simulated index read failure", failed["error"])

    def test_result_page_uses_constant_number_of_selects(self):
        task = self.manager.submit(threshold=0)
        done = self._wait(task["id"], {"done", "error", "cancelled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        conn = db.connect(self.db_path)
        statements = []
        conn.set_trace_callback(statements.append)
        original_connect = self.manager._connect
        self.manager._connect = lambda: conn
        try:
            self.manager.results(task["id"], 0, 3)
        finally:
            self.manager._connect = original_connect
        selects = [sql for sql in statements if sql.lstrip().upper().startswith("SELECT")]
        self.assertEqual(len(selects), 2, selects)

    def test_manager_does_not_interrupt_task_owned_by_live_other_process(self):
        conn = db.connect(self.db_path)
        conn.execute(
            "INSERT INTO duplicate_scan_tasks(id,threshold,book_id,status,progress,checked,total,stage,created,owner_pid) "
            "VALUES(79,8,NULL,'running',0.3,30,100,'Сопоставление',1,999999)"
        )
        conn.commit();conn.close()
        self.manager.close()
        with patch("duplicate_jobs._pid_is_alive", return_value=True):
            self.manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib)
        task = self.manager.get(79)
        self.assertEqual(task["status"], "running")
        with self.assertRaises(duplicate_jobs.DuplicateScanBusy):
            self.manager.submit(threshold=8)

    def test_only_one_active_scan_is_accepted_and_running_scan_can_be_cancelled(self):
        started = threading.Event()

        def blocking_scan(conn, lib, threshold, book_id, cancel_event=None, progress_callback=None):
            started.set()
            while not cancel_event.wait(0.01):
                pass
            raise ds.DuplicateScanCancelled("cancelled by test")

        self.manager.close()
        self.manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib, scan_function=blocking_scan)
        task = self.manager.submit(threshold=8)
        self.assertTrue(started.wait(3), "scan worker did not start")
        with self.assertRaises(duplicate_jobs.DuplicateScanBusy):
            self.manager.submit(threshold=8)
        conn = db.connect(self.db_path)
        conn.execute(
            "INSERT INTO duplicate_scan_tasks(id,threshold,book_id,status,progress,checked,total,stage,created,owner_pid) "
            "VALUES(88,8,NULL,'interrupted',0,0,0,'interrupted',1,?)", (__import__('os').getpid(),)
        )
        conn.commit();conn.close()
        with self.assertRaises(duplicate_jobs.DuplicateScanBusy):
            self.manager.resume(88)
        second_manager = duplicate_jobs.DuplicateScanManager(self.db_path, self.lib)
        try:
            self.assertEqual(second_manager.get(task["id"])["status"], "running")
            self.assertFalse(second_manager.get(task["id"])["can_cancel"])
            self.assertFalse(second_manager.cancel(task["id"]))
            with self.assertRaises(duplicate_jobs.DuplicateScanBusy):
                second_manager.submit(threshold=8)
        finally:
            second_manager.close()
        self.assertTrue(self.manager.cancel(task["id"]))
        cancelled = self._wait(task["id"], {"cancelled"})
        self.assertEqual(cancelled["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
