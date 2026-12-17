import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from PIL import Image

import library_db as db
import practice


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lib = self.root / "library"
        self.lib.mkdir()
        (self.lib / "images").mkdir()
        self.conn = db.connect(self.lib / "library.db")
        practice.ensure_schema(self.conn)
        self.conn.execute("INSERT INTO books(id,sha1,title,path,pages,imported_at) VALUES(1,'x','Test book','',1,'now')")
        for i in range(1, 4):
            rel = f"images/{i}.jpg"
            Image.new("RGB", (40, 40), (i * 40, 20, 20)).save(self.lib / rel)
            self.conn.execute(
                "INSERT INTO images(id,book_id,page,unit,file,w,h,bbox,subject,topic,usable,analyzed) VALUES(?,?,?,'image',?,40,40,'{}','head','gesture',1,1)",
                (i, 1, i, rel),
            )
            self.conn.execute("INSERT INTO image_tags(image_id,facet,value) VALUES(?, 'topic','gesture')", (i,))
            self.conn.execute("INSERT INTO image_tags(image_id,facet,value) VALUES(?, 'subject','head')", (i,))
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_create_topic_task_and_refs(self):
        task = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "topic", "topic": "gesture",
                                                "duration_sec": 30, "rounds": 2, "app_exe": "krita.exe"})
        self.assertEqual(task["rounds"], 2)
        self.assertEqual(len(task["references"]), 2)
        self.assertEqual(task["topic"], "gesture")

    def test_random_topic_picks_available_tagged_topic(self):
        task = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "random_topic", "rounds": 3,
                                                "subject": "head", "app_exe": "krita.exe"})
        self.assertEqual(task["topic"], "gesture")
        self.assertEqual(len(task["references"]), 3)

    def test_session_lifecycle_and_snapshot(self):
        task = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "random", "rounds": 1,
                                                "app_exe": "krita.exe"})
        start = practice.start_task(self.conn, task["id"])
        self.assertGreater(start["session_id"], 0)
        beat = practice.heartbeat(self.conn, start["session_id"], 1)
        self.assertIn("monitor", beat)
        result = practice.finish_session(self.conn, start["session_id"], True)
        self.assertEqual(result["status"], "done")
        snap = practice.snapshot(self.conn, self.lib)
        self.assertIsNone(snap["active"])
        self.assertEqual(snap["tasks"][0]["status"], "done")

    def test_cannot_start_second_concurrent_session(self):
        first = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "random", "rounds": 1})
        second = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "random", "rounds": 1})
        practice.start_task(self.conn, first["id"])
        with self.assertRaises(ValueError):
            practice.start_task(self.conn, second["id"])


    def test_background_tracker_persists_elapsed_and_active_time(self):
        task = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "random", "rounds": 1})
        started = practice.start_task(self.conn, task["id"])
        self.conn.execute(
            "UPDATE practice_sessions SET elapsed_seconds=12,active_seconds=7,last_heartbeat=1000 WHERE id=?",
            (started["session_id"],),
        )
        self.conn.commit()
        tracker = practice.ActivityTracker.__new__(practice.ActivityTracker)
        tracker.db_path = self.lib / "library.db"
        with patch("practice.time.time", return_value=1005.0), patch(
            "practice._monitor_windows", return_value={"active": True, "state": "active"}
        ):
            tracker.sample_once()
        row = self.conn.execute(
            "SELECT elapsed_seconds,active_seconds,last_heartbeat FROM practice_sessions WHERE id=?",
            (started["session_id"],),
        ).fetchone()
        self.assertEqual(row["elapsed_seconds"], 17)
        self.assertEqual(row["active_seconds"], 12)
        self.assertEqual(row["last_heartbeat"], 1005.0)


    def test_tracker_auto_finishes_completed_timed_session(self):
        task = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "random", "rounds": 1,
                                                "duration_sec": 15})
        started = practice.start_task(self.conn, task["id"])
        self.conn.execute(
            "UPDATE practice_sessions SET elapsed_seconds=14,active_seconds=4,last_heartbeat=1000 WHERE id=?",
            (started["session_id"],),
        )
        self.conn.commit()
        tracker = practice.ActivityTracker.__new__(practice.ActivityTracker)
        tracker.db_path = self.lib / "library.db"
        with patch("practice.time.time", return_value=1005.0), patch(
            "practice._monitor_windows", return_value={"active": False, "state": "idle"}
        ):
            tracker.sample_once()
        session = self.conn.execute("SELECT status,elapsed_seconds FROM practice_sessions WHERE id=?",
                                    (started["session_id"],)).fetchone()
        task_row = self.conn.execute("SELECT status,completed_at FROM practice_tasks WHERE id=?",
                                     (task["id"],)).fetchone()
        self.assertEqual(session["status"], "done")
        self.assertEqual(session["elapsed_seconds"], 15)
        self.assertEqual(task_row["status"], "done")
        self.assertTrue(task_row["completed_at"])
        # A browser that wakes up after the background tracker finished can safely finish idempotently.
        self.assertTrue(practice.finish_session(self.conn, started["session_id"], True)["already_finished"])


    def test_snapshot_includes_custom_topic_tags(self):
        self.conn.execute("INSERT INTO image_tags(image_id,facet,value) VALUES(1,'topic','custom-shading')")
        self.conn.commit()
        topics = practice.snapshot(self.conn, self.lib)["topics"]
        self.assertIn("custom-shading", [x["key"] for x in topics])

    def test_heartbeat_persists_skipped_elapsed_time(self):
        task = practice.create_task(self.conn, {"_lib": str(self.lib), "mode": "random", "rounds": 3,
                                                "duration_sec": 30})
        started = practice.start_task(self.conn, task["id"])
        result = practice.heartbeat(self.conn, started["session_id"], 3, elapsed_seconds=75)
        self.assertEqual(result["current_round"], 3)
        self.assertEqual(result["elapsed_seconds"], 75)
        task_row = self.conn.execute("SELECT elapsed_seconds FROM practice_tasks WHERE id=?", (task["id"],)).fetchone()
        self.assertEqual(task_row["elapsed_seconds"], 75)

    def test_windows_monitor_reports_unsupported_off_windows(self):
        if practice.os.name != "nt":
            self.assertFalse(practice._monitor_windows("krita.exe")["supported"])

    def test_snapshot_lists_books_and_both_tag_sources(self):
        self.conn.execute("INSERT INTO image_tags(image_id,facet,value) VALUES(2,'keyword','gesture-study')")
        self.conn.execute("INSERT INTO user_meta(image_id,fav,rating,tags,note) VALUES(1,0,0,?, '')",
                          (json.dumps(["warmup", "figure-study"]),))
        self.conn.commit()
        snap = practice.snapshot(self.conn, self.lib)
        self.assertIn({"id": 1, "title": "Test book", "count": 3}, snap["books"])
        tag_map = {x["key"]: x["count"] for x in snap["tags"]}
        self.assertEqual(tag_map["gesture-study"], 1)
        self.assertEqual(tag_map["warmup"], 1)
        self.assertEqual(tag_map["figure-study"], 1)

    def test_create_task_filters_by_book_and_keyword_or_user_tag(self):
        self.conn.execute("INSERT INTO books(id,sha1,title,path,pages,imported_at) VALUES(2,'y','Anatomy Notes','',1,'now')")
        rel = "images/4.jpg"
        Image.new("RGB", (40, 40), (160, 20, 20)).save(self.lib / rel)
        self.conn.execute(
            "INSERT INTO images(id,book_id,page,unit,file,w,h,bbox,subject,topic,usable,analyzed) VALUES(4,2,1,'image',?,40,40,'{}','head','gesture',1,1)",
            (rel,),
        )
        self.conn.execute("INSERT INTO image_tags(image_id,facet,value) VALUES(4,'topic','gesture')")
        self.conn.execute("INSERT INTO image_tags(image_id,facet,value) VALUES(4,'keyword','silhouette')")
        self.conn.execute("INSERT INTO user_meta(image_id,fav,rating,tags,note) VALUES(1,0,0,?, '')",
                          (json.dumps(["warmup"]),))
        self.conn.commit()

        user_tag_task = practice.create_task(self.conn, {
            "_lib": str(self.lib), "mode": "random", "rounds": 5,
            "filter_tag": "warmup", "book_id": 1, "app_exe": "krita.exe"
        })
        self.assertEqual(user_tag_task["image_ids"], [1])
        self.assertEqual(user_tag_task["book_title"], "Test book")
        self.assertEqual(user_tag_task["filter_tag"], "warmup")

        keyword_task = practice.create_task(self.conn, {
            "_lib": str(self.lib), "mode": "random_topic", "rounds": 5,
            "filter_tag": "silhouette", "book_id": 2, "app_exe": "krita.exe"
        })
        self.assertEqual(keyword_task["image_ids"], [4])
        self.assertEqual(keyword_task["book_title"], "Anatomy Notes")
        self.assertEqual(keyword_task["topic"], "gesture")

    def test_old_practice_task_schema_gets_filter_columns(self):
        legacy = self.root / "legacy.db"
        import sqlite3
        c = sqlite3.connect(str(legacy))
        c.execute("""CREATE TABLE practice_tasks(
            id INTEGER PRIMARY KEY,title TEXT NOT NULL,mode TEXT NOT NULL DEFAULT 'random',topic TEXT,
            subject TEXT,duration_sec INTEGER NOT NULL DEFAULT 60,rounds INTEGER NOT NULL DEFAULT 10,
            scheduled_at TEXT,status TEXT NOT NULL DEFAULT 'planned',app_exe TEXT NOT NULL DEFAULT 'krita.exe',
            image_ids TEXT NOT NULL DEFAULT '[]',created_at TEXT NOT NULL,started_at TEXT,completed_at TEXT,
            active_seconds INTEGER NOT NULL DEFAULT 0,elapsed_seconds INTEGER NOT NULL DEFAULT 0)""")
        c.commit()
        practice.ensure_schema(c)
        cols = {r[1] for r in c.execute("PRAGMA table_info(practice_tasks)")}
        self.assertIn("filter_tag", cols)
        self.assertIn("book_id", cols)
        self.assertIn("scheduled_day", cols)
        c.close()

    def test_create_task_preserves_selected_local_calendar_day(self):
        task = practice.create_task(self.conn, {
            "_lib": str(self.lib), "mode": "random", "rounds": 1,
            "scheduled_at": "2026-04-12T22:30:00+02:00",
            "scheduled_day": "2026-04-12",
            "app_exe": "krita.exe",
        })
        self.assertEqual(task["scheduled_day"], "2026-04-12")
        self.assertTrue(task["scheduled_at"].endswith("+00:00"))

    def test_create_task_rejects_invalid_selected_calendar_day(self):
        with self.assertRaisesRegex(ValueError, "Invalid schedule date"):
            practice.create_task(self.conn, {
                "_lib": str(self.lib), "mode": "random", "rounds": 1,
                "scheduled_at": "2026-04-12T22:30:00+02:00",
                "scheduled_day": "2026-02-31",
            })


if __name__ == "__main__":
    unittest.main()
