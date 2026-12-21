# -*- coding: utf-8 -*-
"""QA новых функций 1.4.3: доска референсов — API, негативные кейсы и стыки со старыми модулями."""
from pathlib import Path
import json
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from PIL import Image

import library_db as db
from server import App, make_server

ROOT = Path(__file__).resolve().parents[1]
HUGE = 10 ** 400


class _LiveServer(unittest.TestCase):
    """Временная библиотека с тремя картинками одной книги и настоящий HTTP-сервер на 127.0.0.1."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Path(self.tmp.name) / "library"
        (self.lib / "images").mkdir(parents=True)
        conn = db.connect(self.lib / "library.db")
        conn.execute("INSERT INTO books(id,title,path) VALUES(1,'Book','')")
        for i in (1, 2, 3):
            Image.new("RGB", (64, 48), (i * 40, 80, 120)).save(self.lib / "images" / f"{i}.png")
            conn.execute("INSERT INTO images(id,book_id,page,file,w,h,bbox) VALUES(?,1,?,?,64,48,?)",
                         (i, i, f"images/{i}.png", f"b{i}"))
        conn.commit()
        conn.close()
        self.app = App(self.lib, ROOT / "ui", runner=lambda argv: 0)
        self.httpd = make_server(self.app, 0)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.app.port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.app.close()
        self.tmp.cleanup()

    def call(self, method, path, payload=None, raw=None, headers=None):
        body = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else None)
        h = {"Cookie": f"dt={self.app.token}", "Content-Type": "application/json"}
        h.update(headers or {})
        req = urllib.request.Request(self.base + "/api/" + path, data=body, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def board(self, name="B", images=()):
        status, data = self.call("POST", "boards", {"name": name})
        self.assertEqual(status, 200)
        bid = data["board"]["id"]
        if images:
            self.assertEqual(self.call("POST", f"boards/{bid}/items", {"image_ids": list(images)})[0], 200)
        return bid

    def items(self, bid):
        status, data = self.call("GET", f"boards/{bid}")
        self.assertEqual(status, 200)
        return data["items"]


class BoundaryTests(_LiveServer):
    def test_createBoard_missingOrBlankName_returns400(self):
        for payload in ({}, {"name": None}, {"name": ""}, {"name": " \t\n "}):
            with self.subTest(payload=payload):
                self.assertEqual(self.call("POST", "boards", payload)[0], 400)
        self.assertEqual(self.call("GET", "boards")[1]["boards"], [])

    def test_createBoard_longUnicodeName_isTruncatedTo120Characters(self):
        name = "Жест 🎨 参考 " * 40
        _, data = self.call("POST", "boards", {"name": name})
        self.assertEqual(data["board"]["name"], " ".join(name.split())[:120])

    def test_updateItem_widthOnAndOutsideLimits_acceptsOnlyRange(self):
        bid = self.board(images=[1])
        iid = self.items(bid)[0]["id"]
        for width, expected in ((80, 200), (20000, 200), (79.99, 400), (20000.01, 400)):
            with self.subTest(width=width):
                self.assertEqual(self.call("POST", f"boards/{bid}/items/{iid}", {"w": width})[0], expected)
        self.assertEqual(self.items(bid)[0]["w"], 20000)

    def test_addNote_unicodeText_roundtripsExactly(self):
        bid = self.board()
        text = "Привет 👋 手の構造 مرحبا\nвторая строка <b>&</b>"
        self.call("POST", f"boards/{bid}/items", {"note": True, "note_text": text})
        self.assertEqual(self.items(bid)[0]["note_text"], text)

    def many_images(self, total):
        conn = db.connect(self.lib / "library.db")
        conn.executemany("INSERT INTO images(id,book_id,page,file,w,h,bbox) VALUES(?,1,?,'images/1.png',64,48,?)",
                         [(i, i, f"b{i}") for i in range(4, total + 1)])
        conn.commit()
        conn.close()
        return list(range(1, total + 1))

    def add(self, bid, ids):
        status, data = self.call("POST", f"boards/{bid}/items", {"image_ids": ids})
        self.assertEqual(status, 200, data.get("error"))
        return len(data["added"]), data.get("truncated"), data.get("requested"), data.get("limit")

    def test_addItems_exactly500Images_addsAllWithoutWarning(self):
        ids = self.many_images(500)
        self.assertEqual(self.add(self.board(), ids), (500, None, None, None))

    def test_addItems_501Images_reportsTruncationAndRepeatAddsRest(self):
        ids = self.many_images(501)
        bid = self.board()
        self.assertEqual(self.add(bid, ids), (500, True, 501, 500))
        self.assertEqual(self.add(bid, ids), (1, None, None, None))
        self.assertEqual(len(self.items(bid)), 501)

    def test_addItems_manyUnknownIds_doNotConsumeLimitOrOverflowSql(self):
        ids = list(range(1000, 41000)) + [1, 2]
        self.assertEqual(self.add(self.board(), ids), (2, None, None, None))


class NegativeInputTests(_LiveServer):
    def test_addItems_imageIdsNotAList_returns400AndAddsNothing(self):
        bid = self.board()
        for value in ("12", 5, {"a": 1}, True):
            with self.subTest(value=value):
                self.assertEqual(self.call("POST", f"boards/{bid}/items", {"image_ids": value})[0], 400)
        self.assertEqual(self.items(bid), [])

    def test_addItems_nonRepresentableIds_areSkippedNotServerError(self):
        bid = self.board()
        for value in ([float("inf")], [10 ** 30], [None], [{}]):
            with self.subTest(value=value):
                self.assertEqual(self.call("POST", f"boards/{bid}/items", {"image_ids": value})[0], 400)
        status, data = self.call("POST", f"boards/{bid}/items", {"image_ids": [float("inf"), 10 ** 30, 2]})
        self.assertEqual((status, data["added"]), (200, [2]))

    def test_updateItem_hugeOrNonFiniteNumber_returns400(self):
        bid = self.board(images=[1])
        iid = self.items(bid)[0]["id"]
        for key, value in (("x", HUGE), ("y", float("nan")), ("w", float("inf")), ("z", -HUGE), ("x", [1])):
            with self.subTest(key=key):
                self.assertEqual(self.call("POST", f"boards/{bid}/items/{iid}", {key: value})[0], 400)
        self.assertEqual(self.items(bid)[0]["x"], 0)

    def test_addNote_hugeCoordinate_returns400(self):
        bid = self.board()
        self.assertEqual(self.call("POST", f"boards/{bid}/items", {"note": True, "x": HUGE})[0], 400)
        self.assertEqual(self.items(bid), [])

    def test_restoreItem_malformedSnapshot_returns400(self):
        bid = self.board()
        bad = ["abc", [1], 7, {"item_type": "video"}, {"item_type": "image", "image_id": float("inf")},
               {"item_type": "image", "image_id": 10 ** 30}, {"item_type": "note", "x": HUGE}]
        for item in bad:
            with self.subTest(item=str(item)[:40]):
                self.assertEqual(self.call("POST", f"boards/{bid}/restore", {"item": item})[0], 400)
        self.assertEqual(self.items(bid), [])

    def test_boardRoutes_oversizedIdInUrl_returnClientError(self):
        bid = self.board()
        big = 10 ** 30
        for method, path, body in (("GET", f"boards/{big}", None), ("DELETE", f"boards/{big}", None),
                                   ("POST", f"boards/{big}", {"name": "x"}),
                                   ("DELETE", f"boards/{bid}/items/{big}", None),
                                   ("POST", f"boards/{bid}/items/{big}", {"x": 1})):
            with self.subTest(method=method, path=path[:20]):
                self.assertIn(self.call(method, path, body)[0], (400, 404))


class ErrorAndAccessTests(_LiveServer):
    def test_boardRoutes_unknownBoardOrItem_return404(self):
        bid = self.board()
        for method, path, body in (("GET", "boards/999", None), ("POST", "boards/999", {"name": "n"}),
                                   ("DELETE", "boards/999", None), ("POST", "boards/999/items", {"image_ids": [1]}),
                                   ("DELETE", f"boards/{bid}/items/999", None),
                                   ("POST", f"boards/{bid}/items/999", {"x": 1}), ("GET", f"boards/{bid}/nope", None)):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.call(method, path, body)[0], 404)

    def test_boardRoutes_missingCookieOrForeignHost_return403(self):
        bid = self.board("keep")
        for headers in ({"Cookie": "dt=wrong"}, {"Host": "evil.example"}, {"Origin": "http://evil.example"}):
            for method, path, body in (("GET", "boards", None), ("POST", "boards", {"name": "x"}),
                                       ("DELETE", f"boards/{bid}", None)):
                with self.subTest(headers=headers, method=method):
                    self.assertEqual(self.call(method, path, body, headers=headers)[0], 403)
        self.assertEqual([b["name"] for b in self.call("GET", "boards")[1]["boards"]], ["keep"])

    def test_boardRoutes_brokenJsonBody_returns400(self):
        self.assertEqual(self.call("POST", "boards", raw=b"{not json")[0], 400)


class IdempotencyAndMigrationTests(_LiveServer):
    def test_deleteItem_twice_secondCallReturns404(self):
        bid = self.board(images=[1])
        iid = self.items(bid)[0]["id"]
        self.assertEqual(self.call("DELETE", f"boards/{bid}/items/{iid}")[0], 200)
        self.assertEqual(self.call("DELETE", f"boards/{bid}/items/{iid}")[0], 404)

    def test_restoreItem_calledTwice_keepsSingleReference(self):
        bid = self.board(images=[1])
        snapshot = self.items(bid)[0]
        self.call("DELETE", f"boards/{bid}/items/{snapshot['id']}")
        first = self.call("POST", f"boards/{bid}/restore", {"item": snapshot})[1]["item_id"]
        second = self.call("POST", f"boards/{bid}/restore", {"item": snapshot})[1]["item_id"]
        self.assertEqual(first, second)
        self.assertEqual(len(self.items(bid)), 1)

    def test_appStart_libraryWithoutBoardTables_addsThemAndKeepsData(self):
        lib = Path(self.tmp.name) / "old_library"
        lib.mkdir()
        conn = db.connect(lib / "library.db")
        conn.execute("INSERT INTO books(id,title) VALUES(7,'Старая книга')")
        conn.commit()
        conn.close()
        for _ in range(2):                                        # повторный старт идемпотентен
            App(lib, ROOT / "ui", runner=lambda argv: 0).close()
        conn = sqlite3.connect(lib / "library.db")
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"reference_boards", "reference_board_items"} <= tables)
            self.assertEqual(conn.execute("SELECT title FROM books WHERE id=7").fetchone()[0], "Старая книга")
        finally:
            conn.close()


class IntegrationWithLibraryTests(_LiveServer):
    def test_deleteImage_usedOnBoard_removesReferenceAndKeepsNote(self):
        bid = self.board(images=[1, 2])
        self.call("POST", f"boards/{bid}/items", {"note": True, "note_text": "n"})
        self.assertEqual(self.call("DELETE", "image/1")[0], 200)
        self.assertEqual(sorted((i["item_type"], i["image_id"]) for i in self.items(bid)),
                         [("image", 2), ("note", None)])

    def test_deleteBook_usedOnBoard_removesReferencesButKeepsBoard(self):
        bid = self.board(images=[1, 2])
        self.assertEqual(self.call("DELETE", "book/1")[0], 200)
        self.assertEqual(self.items(bid), [])

    def test_mergeDuplicates_duplicateOnBoard_referenceMovesToKeeper(self):
        bid = self.board(images=[2])
        before = self.items(bid)[0]
        self.call("POST", f"boards/{bid}/items/{before['id']}", {"x": 111, "y": 222, "w": 333, "mirror": 1})
        status, data = self.call("POST", "duplicates/merge", {"keeper_id": 1, "duplicate_ids": [2]})
        self.assertEqual(status, 200, data)
        after = self.items(bid)
        self.assertEqual([(i["image_id"], i["x"], i["y"], i["w"], i["mirror"]) for i in after],
                         [(1, 111, 222, 333, 1)])

    def test_mergeDuplicates_keeperAlreadyOnBoard_leavesOneKeeperReference(self):
        bid = self.board(images=[1, 2, 3])
        other = self.board("other", images=[3])
        status, data = self.call("POST", "duplicates/merge", {"keeper_id": 1, "duplicate_ids": [2, 3]})
        self.assertEqual(status, 200, data)
        self.assertEqual([i["image_id"] for i in self.items(bid)], [1])
        self.assertEqual([i["image_id"] for i in self.items(other)], [1])

    def test_mergeDuplicates_boardReferences_areRecordedInArchive(self):
        bid = self.board(images=[2])
        self.call("POST", "duplicates/merge", {"keeper_id": 1, "duplicate_ids": [2]})
        conn = sqlite3.connect(self.app.db_path)
        try:
            payload = json.loads(conn.execute("SELECT payload FROM duplicate_merge_archive").fetchone()[0])
        finally:
            conn.close()
        self.assertEqual([r["board_id"] for r in payload["reference_boards"]], [bid])

    def test_mergeDuplicates_failsAfterBoardTransfer_referenceIsRolledBack(self):
        import duplicate_search
        bid = self.board(images=[2])
        self.call("POST", "image/1", {"note": "a"})
        self.call("POST", "image/2", {"note": "b"})
        with patch.object(duplicate_search, "_merge_text_notes", side_effect=RuntimeError("disk full")):
            status, _ = self.call("POST", "duplicates/merge", {"keeper_id": 1, "duplicate_ids": [2]})
        self.assertEqual(status, 500)
        self.assertEqual([i["image_id"] for i in self.items(bid)], [2])

    def test_mergeImages_databaseWithoutBoardTables_stillMerges(self):
        """Старый модуль объединения работает и без таблиц доски (соединение не из приложения)."""
        import duplicate_search
        lib = Path(self.tmp.name) / "plain"
        (lib / "images").mkdir(parents=True)
        conn = db.connect(lib / "library.db")
        try:
            for i in (1, 2):
                Image.new("RGB", (8, 8)).save(lib / "images" / f"{i}.png")
                conn.execute("INSERT INTO images(id,book_id,page,file,bbox) VALUES(?,1,?,?,?)",
                             (i, i, f"images/{i}.png", str(i)))
            conn.commit()
            self.assertTrue(duplicate_search.merge_images(conn, lib, 1, [2])["ok"])
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
