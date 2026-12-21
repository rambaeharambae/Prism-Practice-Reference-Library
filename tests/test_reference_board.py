# -*- coding: utf-8 -*-
"""QA regression tests for reference-board persistence and original-file linking."""
from pathlib import Path
import json
import re
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from urllib.parse import quote

from PIL import Image

import library_db as db
import reference_board
from server import App, make_server

ROOT = Path(__file__).resolve().parents[1]


class ReferenceBoardPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(Path(self.tmp.name) / "library.db")
        reference_board.ensure_schema(self.conn)
        self.conn.execute("INSERT INTO books(id,title) VALUES(1,'Reference Book')")
        self.conn.executemany(
            "INSERT INTO images(id,book_id,page,file,w,h,bbox,caption,description,subject) VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                (1, 1, 3, "images/one.png", 1920, 1080, "a", "First", "First image", "anatomy"),
                (2, 1, 4, "images/two.png", 800, 1200, "b", "Second", "Second image", "gesture"),
            ],
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_create_board_normalizes_name_and_rejects_empty(self):
        board_id = reference_board.create_board(self.conn, "  Character   study  ")
        self.assertEqual(reference_board.board_data(self.conn, board_id)["board"]["name"], "Character study")
        with self.assertRaises(ValueError):
            reference_board.create_board(self.conn, "   ")

    def test_add_items_keeps_unique_library_references_only(self):
        board_id = reference_board.create_board(self.conn, "Refs")
        added = reference_board.add_items(self.conn, board_id, [1, "1", 2, 999, -1, "bad"])
        self.assertEqual(added, [1, 2])
        data = reference_board.board_data(self.conn, board_id)
        self.assertEqual([it["image_id"] for it in data["items"]], [1, 2])
        self.assertEqual([it["file"] for it in data["items"]], ["images/one.png", "images/two.png"])
        self.assertEqual([it["image_w"] for it in data["items"]], [1920, 800])
        self.assertEqual(reference_board.add_items(self.conn, board_id, [1, 2]), [])

    def test_add_items_rejects_missing_or_empty_image_set(self):
        board_id = reference_board.create_board(self.conn, "Refs")
        with self.assertRaises(ValueError):
            reference_board.add_items(self.conn, board_id, [])
        with self.assertRaises(ValueError):
            reference_board.add_items(self.conn, board_id, [12345])

    def test_notes_start_empty_and_store_long_text_with_limit(self):
        board_id = reference_board.create_board(self.conn, "Notes")
        note_id = reference_board.add_note(self.conn, board_id, 12, 34, "")
        data = reference_board.board_data(self.conn, board_id)
        note = next(item for item in data["items"] if item["id"] == note_id)
        self.assertEqual(note["item_type"], "note")
        self.assertEqual(note["note_text"], "")
        reference_board.update_item(self.conn, board_id, note_id, {"note_text": "N" * 6000})
        updated = reference_board.board_data(self.conn, board_id)["items"][0]
        self.assertEqual(len(updated["note_text"]), 5000)

    def test_note_position_validation_rejects_non_finite_and_out_of_bounds_values(self):
        board_id = reference_board.create_board(self.conn, "Note bounds")
        for x, y in (("not-a-number", 0), (float("nan"), 0), (100001, 0), (0, -100001)):
            with self.subTest(x=x, y=y), self.assertRaises(ValueError):
                reference_board.add_note(self.conn, board_id, x, y)

    def test_item_updates_validate_bounds_and_board_ownership(self):
        first = reference_board.create_board(self.conn, "First")
        second = reference_board.create_board(self.conn, "Second")
        reference_board.add_items(self.conn, first, [1])
        item = reference_board.board_data(self.conn, first)["items"][0]
        reference_board.update_item(self.conn, first, item["id"], {"x": -100000, "y": 100000, "w": 2400, "z": 100})
        updated = reference_board.board_data(self.conn, first)["items"][0]
        self.assertEqual((updated["x"], updated["y"], updated["w"]), (-100000, 100000, 2400))
        with self.assertRaises(ValueError):
            reference_board.update_item(self.conn, first, item["id"], {"w": 79})
        with self.assertRaises(KeyError):
            reference_board.update_item(self.conn, second, item["id"], {"x": 1})

    def test_image_transform_settings_persist_and_validate(self):
        board_id = reference_board.create_board(self.conn, "Transforms")
        reference_board.add_items(self.conn, board_id, [1])
        item = reference_board.board_data(self.conn, board_id)["items"][0]
        reference_board.update_item(self.conn, board_id, item["id"], {
            "mirror": True, "grayscale": True, "original_size": True
        })
        saved = reference_board.board_data(self.conn, board_id)["items"][0]
        self.assertEqual((saved["mirror"], saved["grayscale"], saved["original_size"]), (1, 1, 1))
        self.assertNotIn("rotation", saved)
        reference_board.update_item(self.conn, board_id, item["id"], {"mirror": False})
        saved = reference_board.board_data(self.conn, board_id)["items"][0]
        self.assertEqual(saved["mirror"], 0)
        with self.assertRaises(ValueError):
            reference_board.update_item(self.conn, board_id, item["id"], {"grayscale": "yes"})

    def test_additive_migration_adds_transform_columns_to_existing_schema(self):
        legacy = sqlite3.connect(":memory:")
        legacy.row_factory = sqlite3.Row
        legacy.execute("CREATE TABLE reference_boards(id INTEGER PRIMARY KEY,name TEXT NOT NULL,theme TEXT NOT NULL DEFAULT 'dark',created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        legacy.execute("CREATE TABLE reference_board_items(id INTEGER PRIMARY KEY,board_id INTEGER NOT NULL,image_id INTEGER,item_type TEXT NOT NULL DEFAULT 'image',note_text TEXT NOT NULL DEFAULT '',x REAL NOT NULL DEFAULT 0,y REAL NOT NULL DEFAULT 0,w REAL NOT NULL DEFAULT 240,z INTEGER NOT NULL DEFAULT 0,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(board_id,image_id))")
        reference_board.ensure_schema(legacy)
        columns = {row[1] for row in legacy.execute("PRAGMA table_info(reference_board_items)")}
        self.assertTrue({"mirror", "grayscale", "original_size"}.issubset(columns))
        self.assertNotIn("rotation", columns)
        legacy.close()

    def test_legacy_rotation_column_is_ignored_without_breaking_existing_boards(self):
        board_id = reference_board.create_board(self.conn, "Legacy rotation")
        reference_board.add_items(self.conn, board_id, [1])
        item = reference_board.board_data(self.conn, board_id)["items"][0]
        self.conn.execute("ALTER TABLE reference_board_items ADD COLUMN rotation INTEGER NOT NULL DEFAULT 0")
        self.conn.execute("UPDATE reference_board_items SET rotation=90 WHERE id=?", (item["id"],))
        self.conn.commit()
        reference_board.update_item(self.conn, board_id, item["id"], {"rotation": 180, "mirror": True})
        saved = reference_board.board_data(self.conn, board_id)["items"][0]
        self.assertNotIn("rotation", saved)
        self.assertEqual(saved["mirror"], 1)
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(reference_board_items)")}
        self.assertIn("rotation", columns, "Existing library columns must not be destructively migrated")

    def test_theme_validation_and_board_deletion(self):
        board_id = reference_board.create_board(self.conn, "Theme")
        reference_board.update_board(self.conn, board_id, {"theme": "light"})
        self.assertEqual(reference_board.board_data(self.conn, board_id)["board"]["theme"], "light")
        with self.assertRaises(ValueError):
            reference_board.update_board(self.conn, board_id, {"theme": "neon"})
        reference_board.add_note(self.conn, board_id)
        reference_board.delete_board(self.conn, board_id)
        self.assertEqual(reference_board.list_boards(self.conn), [])

    def test_image_transform_settings_persist_and_validate(self):
        board_id = reference_board.create_board(self.conn, "Transforms")
        reference_board.add_items(self.conn, board_id, [1])
        item = reference_board.board_data(self.conn, board_id)["items"][0]
        reference_board.update_item(self.conn, board_id, item["id"], {
            "mirror": True, "grayscale": True, "original_size": True
        })
        saved = reference_board.board_data(self.conn, board_id)["items"][0]
        self.assertEqual((saved["mirror"], saved["grayscale"], saved["original_size"]), (1, 1, 1))
        self.assertNotIn("rotation", saved)
        reference_board.update_item(self.conn, board_id, item["id"], {"mirror": False})
        saved = reference_board.board_data(self.conn, board_id)["items"][0]
        self.assertEqual(saved["mirror"], 0)
        with self.assertRaises(ValueError):
            reference_board.update_item(self.conn, board_id, item["id"], {"grayscale": "yes"})

    def test_additive_migration_adds_transform_columns_to_existing_schema(self):
        legacy = sqlite3.connect(":memory:")
        legacy.row_factory = sqlite3.Row
        legacy.execute("CREATE TABLE reference_boards(id INTEGER PRIMARY KEY,name TEXT NOT NULL,theme TEXT NOT NULL DEFAULT 'dark',created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        legacy.execute("CREATE TABLE reference_board_items(id INTEGER PRIMARY KEY,board_id INTEGER NOT NULL,image_id INTEGER,item_type TEXT NOT NULL DEFAULT 'image',note_text TEXT NOT NULL DEFAULT '',x REAL NOT NULL DEFAULT 0,y REAL NOT NULL DEFAULT 0,w REAL NOT NULL DEFAULT 240,z INTEGER NOT NULL DEFAULT 0,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(board_id,image_id))")
        reference_board.ensure_schema(legacy)
        columns = {row[1] for row in legacy.execute("PRAGMA table_info(reference_board_items)")}
        self.assertTrue({"mirror", "grayscale", "original_size"}.issubset(columns))
        self.assertNotIn("rotation", columns)
        legacy.close()


class ReferenceBoardApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Path(self.tmp.name) / "library"
        self.lib.mkdir()
        self.app = App(self.lib, ROOT / "ui", runner=lambda argv: 0)
        image_dir = self.lib / "images"
        image_dir.mkdir(exist_ok=True)
        self.source = image_dir / "original.png"
        Image.new("RGB", (1920, 1280), (37, 91, 147)).save(self.source, format="PNG")
        self.original_bytes = self.source.read_bytes()
        conn = db.connect(self.app.db_path)
        conn.execute("INSERT INTO books(id,title) VALUES(1,'Original Book')")
        conn.execute(
            "INSERT INTO images(id,book_id,page,file,w,h,bbox,caption) VALUES(1,1,1,?,1920,1280,'bbox','Original')",
            ("images/original.png",),
        )
        conn.commit()
        conn.close()
        self.httpd = make_server(self.app, 0)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.app.port}"
        with urllib.request.urlopen(self.base + "/") as response:
            self.cookie = response.headers.get("Set-Cookie").split(";", 1)[0]

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        self.app.close()
        self.tmp.cleanup()

    def request(self, path, method="GET", payload=None, headers=None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request_headers = {"Cookie": self.cookie, "Content-Type": "application/json"}
        request_headers.update(headers or {})
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=request_headers)
        with urllib.request.urlopen(req) as response:
            return response.status, response.headers, response.read()

    def test_board_item_api_returns_original_file_metadata(self):
        _, _, body = self.request("/api/boards", "POST", {"name": "Original quality"})
        board = json.loads(body)
        board_id = board["board"]["id"]
        _, _, body = self.request(f"/api/boards/{board_id}/items", "POST", {"image_ids": [1]})
        result = json.loads(body)
        item = result["items"][0]
        self.assertEqual(item["file"], "images/original.png")
        self.assertEqual((item["image_w"], item["image_h"]), (1920, 1280))
        self.assertEqual(item["image_id"], 1)

    def test_image_transform_api_roundtrip_and_board_deletion(self):
        _, _, body = self.request("/api/boards", "POST", {"name": "Edit tools"})
        board_id = json.loads(body)["board"]["id"]
        _, _, body = self.request(f"/api/boards/{board_id}/items", "POST", {"image_ids": [1]})
        item_id = json.loads(body)["items"][0]["id"]
        _, _, body = self.request(f"/api/boards/{board_id}/items/{item_id}", "POST", {
            "mirror": True, "grayscale": True, "original_size": True
        })
        item = json.loads(body)["items"][0]
        self.assertEqual((item["mirror"], item["grayscale"], item["original_size"]), (1, 1, 1))
        self.assertNotIn("rotation", item)
        _, _, body = self.request(f"/api/boards/{board_id}", "DELETE")
        self.assertTrue(json.loads(body)["ok"])
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request(f"/api/boards/{board_id}")
        self.assertEqual(error.exception.code, 404)

    def test_image_transform_api_roundtrip_and_board_deletion(self):
        _, _, body = self.request("/api/boards", "POST", {"name": "Edit tools"})
        board_id = json.loads(body)["board"]["id"]
        _, _, body = self.request(f"/api/boards/{board_id}/items", "POST", {"image_ids": [1]})
        item_id = json.loads(body)["items"][0]["id"]
        _, _, body = self.request(f"/api/boards/{board_id}/items/{item_id}", "POST", {
            "mirror": True, "grayscale": True, "original_size": True
        })
        item = json.loads(body)["items"][0]
        self.assertEqual((item["mirror"], item["grayscale"], item["original_size"]), (1, 1, 1))
        self.assertNotIn("rotation", item)
        _, _, body = self.request(f"/api/boards/{board_id}", "DELETE")
        self.assertTrue(json.loads(body)["ok"])
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request(f"/api/boards/{board_id}")
        self.assertEqual(error.exception.code, 404)
        self.assertEqual((self.lib / "images" / "original.png").read_bytes(), self.original_bytes)

    def test_removing_reference_from_board_preserves_original_library_image(self):
        _, _, body = self.request("/api/boards", "POST", {"name": "Link removal"})
        board_id = json.loads(body)["board"]["id"]
        _, _, body = self.request(f"/api/boards/{board_id}/items", "POST", {"image_ids": [1]})
        item_id = json.loads(body)["items"][0]["id"]
        self.request(f"/api/boards/{board_id}/items/{item_id}", "DELETE")
        _, _, body = self.request(f"/api/boards/{board_id}")
        self.assertEqual(json.loads(body)["items"], [])
        self.assertEqual((self.lib / "images" / "original.png").read_bytes(), self.original_bytes)
        conn = db.connect(self.app.db_path)
        try:
            self.assertIsNotNone(conn.execute("SELECT id FROM images WHERE id=1").fetchone())
        finally:
            conn.close()

    def test_note_api_roundtrip_persists_inline_text_including_blank_start(self):
        _, _, body = self.request("/api/boards", "POST", {"name": "Notes"})
        board_id = json.loads(body)["board"]["id"]
        _, _, body = self.request(f"/api/boards/{board_id}/items", "POST", {"note": True, "x": 12, "y": 34, "note_text": ""})
        result = json.loads(body)
        note_id = result["item_id"]
        note = next(item for item in result["items"] if item["id"] == note_id)
        self.assertEqual(note["note_text"], "")
        _, _, body = self.request(f"/api/boards/{board_id}/items/{note_id}", "POST", {"note_text": "Saved in place"})
        updated = json.loads(body)
        self.assertEqual(next(item for item in updated["items"] if item["id"] == note_id)["note_text"], "Saved in place")
        self.request(f"/api/boards/{board_id}/items/{note_id}", "DELETE")
        _, _, body = self.request(f"/api/boards/{board_id}")
        self.assertEqual(json.loads(body)["items"], [])

    def test_adding_board_reference_does_not_generate_or_copy_image_files(self):
        _, _, body = self.request("/api/boards", "POST", {"name": "Links only"})
        board_id = json.loads(body)["board"]["id"]
        self.request(f"/api/boards/{board_id}/items", "POST", {"image_ids": [1]})
        self.assertEqual((self.lib / "images" / "original.png").read_bytes(), self.original_bytes)
        self.assertEqual(list((self.lib / "thumbs").glob("*")), [])

    def test_files_route_serves_exact_original_bytes_and_supports_ranges(self):
        path = "/files/" + quote("images/original.png")
        status, headers, body = self.request(path)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "image/png")
        self.assertEqual(body, self.original_bytes)
        self.assertEqual(headers.get("Accept-Ranges"), "bytes")
        status, headers, body = self.request(path, headers={"Range": "bytes=0-15"})
        self.assertEqual(status, 206)
        self.assertEqual(body, self.original_bytes[:16])

    def test_reference_board_ui_uses_direct_file_links_and_inline_notes(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        self.assertIn("rbFileUrl(it.file)", js)
        self.assertNotIn("/thumb/", js)
        self.assertIn("contenteditable=\"true\"", js)
        self.assertNotIn("prompt(t('rb_note_prompt')", js)
        self.assertIn("#rb-root{", css)
        self.assertIn("height:100%", css[css.index("#rb-root{"):css.index("#rb-root{") + 500])

    def test_board_management_uses_in_app_dialogs_not_native_prompt_or_confirm(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        self.assertIn("promptDialog(t('rb_new_board'), t('rb_new_board_prompt')", js)
        self.assertIn("await confirmDialog(t('rb_delete_board')", js)
        self.assertNotRegex(js, r"\bprompt\s*\(")
        self.assertNotRegex(js, r"\bconfirm\s*\(")

    def test_reference_image_remove_control_is_styled_icon_button(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        self.assertIn('class="rb-remove"', js)
        self.assertIn("ic('trash', 14)", js)
        self.assertIn("type=\"button\" class=\"rb-remove\"", js)
        self.assertIn(".rb-remove .ic{", css)
        self.assertIn(".rb-image-item.selected .rb-remove", css)
        self.assertIn(".rb-remove:focus-visible", css)

    def test_board_rotation_option_is_removed_but_other_image_transforms_remain(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        py = (ROOT / "reference_board.py").read_text(encoding="utf-8")
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        self.assertNotIn("rb_context_rotate", js + i18n)
        self.assertNotIn("'rotate'", js)
        self.assertNotIn("rotation", py)
        self.assertIn("'mirror'", js)
        self.assertIn("'grayscale'", js)
        self.assertIn("'original-size'", js)

    def test_all_reference_board_visible_keys_exist_in_ru_en_zh(self):
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        boot = (ROOT / "ui" / "boot.js").read_text(encoding="utf-8")
        keys = set(re.findall(r"\bt\(['\"](rb_[^'\"]+)", js + "\n" + boot))
        self.assertTrue(keys, "Expected to find Reference Board translation keys in the UI scripts")
        for locale in ("ru", "en", "zh"):
            for key in keys:
                self.assertRegex(i18n, rf"Object\.assign\(I18N\.{locale},\s*\{{[\s\S]*?\b{key}\s*:")

    def test_library_reference_drag_is_not_misrouted_to_pdf_import(self):
        boot = (ROOT / "ui" / "boot.js").read_text(encoding="utf-8")
        board = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        self.assertIn("!isReferenceBoardDrag(e)", boot)
        self.assertIn("if (isReferenceBoardDrag(e)) return", boot)
        self.assertIn("e.stopPropagation();", board[board.index("document.addEventListener('drop'"):])
        self.assertIn("RB_DRAG_TYPE = 'application/x-prism-image-ids'", board)

    def test_reference_board_zoom_limit_is_800_percent(self):
        board = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        self.assertIn("Math.min(8, next)", board)
        self.assertNotIn("Math.min(4, next)", board)

    def test_board_controls_themes_and_image_transform_ui_are_present(self):
        board = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        self.assertIn("S.cfg.theme === 'light' ? 'light' : 'dark'", board)
        self.assertNotIn("data-rb=\"theme\"", board)
        self.assertIn("data-rb-resize=", board)
        self.assertIn(".rb-resize-handle{", css)
        self.assertIn("RB.resize = {id, startX: e.clientX", board)
        self.assertIn("RB.resize.width = nextWidth", board)
        self.assertIn("Math.min(20000", board)
        self.assertIn("e.stopImmediatePropagation()", board)
        self.assertIn("document.addEventListener('keydown', async e => {", board)
        self.assertTrue(board.rstrip().endswith("}, true);"))
        self.assertIn("data-rb=\"delete-board\"", board)
        self.assertIn("RB.boards = [n.board]", board)
        self.assertIn("--rb-note-bg", css)
        self.assertIn("#rb-root[data-board-theme=light]", css)
        self.assertIn("#tabs:hover::-webkit-scrollbar-thumb", css)
        self.assertIn("scrollbar-color:transparent transparent", css)
        for locale in ("ru", "en", "zh"):
            for key in ("rb_delete_board_confirm", "rb_context_mirror", "rb_context_grayscale", "rb_context_original_size", "rb_context_fit_image", "rb_resize"):
                self.assertRegex(i18n, rf"Object\.assign\(I18N\.{locale},\s*\{{[\s\S]*?\b{key}\s*:")

    def test_context_menu_add_action_is_localized_in_all_languages(self):
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        boot = (ROOT / "ui" / "boot.js").read_text(encoding="utf-8")
        self.assertIn("t('rb_add_to_board_context')", boot)
        expected = {
            "ru": "Добавить на доску референсов",
            "en": "Add to Reference Board",
            "zh": "添加到参考图板",
        }
        for value in expected.values():
            self.assertIn(value, i18n)
        for locale in ("ru", "en", "zh"):
            self.assertRegex(i18n, rf"Object\.assign\(I18N\.{locale},\s*\{{[\s\S]*?\brb_add_to_board_context\s*:")

    def test_reference_board_tab_has_icon_spacing_and_localized_title(self):
        app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        icons = (ROOT / "ui" / "icons.js").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        self.assertIn("['board', 'images', t('tab_board')]", app)
        self.assertIn("  images:", icons)
        self.assertIn("#tabs .tab[data-v=board]{gap:7px", css)
        self.assertIn("white-space:nowrap", css[css.index(".tab{"):css.index(".tab{") + 250])
        self.assertIn("tab_board:'Доска референсов'", i18n)
        self.assertIn("tab_board:'Reference Board'", i18n)
        self.assertIn("tab_board:'参考图板'", i18n)


if __name__ == "__main__":
    unittest.main()


class ReferenceBoardUiRegressionTests(unittest.TestCase):
    def test_remove_button_matches_corner_resize_marker_dimensions(self):
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        remove = re.search(r"\.rb-remove\{([^}]*)\}", css)
        marker = re.search(r"\.rb-resize-handle\{([^}]*)\}", css)
        self.assertIsNotNone(remove)
        self.assertIsNotNone(marker)
        for prop in ("width", "height", "border-radius"):
            with self.subTest(property=prop):
                self.assertEqual(re.search(rf"{prop}:([^;]+)", remove.group(1)).group(1),
                                 re.search(rf"{prop}:([^;]+)", marker.group(1)).group(1))

    def test_library_drag_zone_refreshes_translations_for_current_locale(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        dragstart = js.split("document.addEventListener('dragstart'", 1)[1].split("document.addEventListener('dragend'", 1)[0]
        self.assertIn("zone.innerHTML =", dragstart)
        self.assertIn("t('rb_drop_title')", dragstart)
        self.assertIn("t('rb_drop_hint')", dragstart)
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        for key in ("rb_drop_title", "rb_drop_hint"):
            with self.subTest(key=key):
                self.assertEqual(len(re.findall(rf"{key}:", i18n)), 3)

class ReferenceBoardUndoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(Path(self.tmp.name) / "library.db")
        reference_board.ensure_schema(self.conn)
        self.conn.execute("INSERT INTO books(id,title) VALUES(1,'Undo Book')")
        self.conn.execute("INSERT INTO images(id,book_id,page,file,w,h,bbox) VALUES(1,1,1,'images/undo.png',640,480,'a')")
        self.conn.commit()
        self.board_id = reference_board.create_board(self.conn, "Undo")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_undo_uses_standard_transient_toast_without_action_button(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        # Подсказка «Ctrl+Z» входит в саму строку rb_removed (во всех трёх языках) — отдельная приписка дала бы её дважды.
        self.assertIn("toast(t('rb_removed'))", js)
        self.assertEqual(len(re.findall(r"rb_removed:'[^']*Ctrl\+Z", (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8"))), 3)
        self.assertNotIn("rb-undo-toast", js + css)
        self.assertIn(".toast{", css)
        self.assertIn("undoStack.push({boardId: RB.board, item: snapshot})", js)

    def test_keyboard_delete_routes_through_undo_aware_delete_function(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        self.assertIn("try { await rbDeleteItem(id); }", js)
        self.assertIn("e.stopImmediatePropagation();", js)
        self.assertIn("}, true);", js)

    def test_restore_deleted_reference_preserves_position_and_transforms(self):
        reference_board.add_items(self.conn, self.board_id, [1])
        item = reference_board.board_data(self.conn, self.board_id)["items"][0]
        reference_board.update_item(self.conn, self.board_id, item["id"],
                                    {"x": 123, "y": 456, "w": 510, "z": 9,
                                     "mirror": True, "grayscale": True, "original_size": True})
        snapshot = reference_board.board_data(self.conn, self.board_id)["items"][0]
        reference_board.delete_item(self.conn, self.board_id, snapshot["id"])
        restored_id = reference_board.restore_item(self.conn, self.board_id, snapshot)
        restored = reference_board.board_data(self.conn, self.board_id)["items"][0]
        self.assertEqual(restored["id"], restored_id)
        self.assertEqual(restored["image_id"], 1)
        self.assertEqual((restored["x"], restored["y"], restored["w"], restored["z"]), (123, 456, 510, 9))
        self.assertEqual((restored["mirror"], restored["grayscale"], restored["original_size"]), (1, 1, 1))

    def test_restore_deleted_note_preserves_text_and_position(self):
        note_id = reference_board.add_note(self.conn, self.board_id, 22, 33, "Undo this note")
        snapshot = reference_board.board_data(self.conn, self.board_id)["items"][0]
        reference_board.delete_item(self.conn, self.board_id, note_id)
        restored_id = reference_board.restore_item(self.conn, self.board_id, snapshot)
        restored = reference_board.board_data(self.conn, self.board_id)["items"][0]
        self.assertEqual(restored_id, restored["id"])
        self.assertEqual(restored["item_type"], "note")
        self.assertEqual(restored["note_text"], "Undo this note")
        self.assertEqual((restored["x"], restored["y"]), (22, 33))

    def test_restore_reference_fails_if_library_image_was_deleted(self):
        reference_board.add_items(self.conn, self.board_id, [1])
        snapshot = reference_board.board_data(self.conn, self.board_id)["items"][0]
        self.conn.execute("DELETE FROM images WHERE id=1")
        self.conn.commit()
        with self.assertRaises(ValueError):
            reference_board.restore_item(self.conn, self.board_id, snapshot)

    def test_undo_ui_and_translations_are_present_in_all_locales(self):
        js = (ROOT / "ui" / "reference_board.js").read_text(encoding="utf-8")
        self.assertIn("async function rbUndoDelete()", js)
        self.assertIn("e.code === 'KeyZ'", js)
        self.assertIn("}, true);", js)
        # Подсказка «Ctrl+Z» входит в саму строку rb_removed (во всех трёх языках) — отдельная приписка дала бы её дважды.
        self.assertIn("toast(t('rb_removed'))", js)
        self.assertEqual(len(re.findall(r"rb_removed:'[^']*Ctrl\+Z", (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8"))), 3)
        self.assertNotIn("data-rb-undo", js)
        self.assertIn("await rbDeleteItem(id)", js)
        i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        for key in ("rb_removed", "rb_undo_shortcut", "rb_undo", "rb_undo_board_mismatch"):
            with self.subTest(key=key):
                self.assertEqual(len(re.findall(rf"{key}:", i18n)), 3)
