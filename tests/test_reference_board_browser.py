# -*- coding: utf-8 -*-
"""QA новых функций 1.4.3 в настоящем браузере: доска референсов и окно обновлений.

Нужно: pip install playwright && playwright install chromium. Внешняя сеть заблокирована, проверка обновлений подменена."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import library_db as db
import reference_board
import server

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:                                                  # необязательная dev-зависимость
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[1]
NO_UPDATE = {"available": False, "release": None, "source": "release"}
XSS = "<img src=x onerror=window.__xss=1>"


@unittest.skipIf(sync_playwright is None, "playwright не установлен")
class _Browser(unittest.TestCase):
    settings: dict = {}

    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Path(self.tmp.name) / "library"
        (self.lib / "images").mkdir(parents=True)
        conn = db.connect(self.lib / "library.db")
        conn.execute("INSERT INTO books(id,title,path) VALUES(1,'Book','')")
        for i in (1, 2, 3):
            Image.new("RGB", (320, 240), (i * 60, 90, 140)).save(self.lib / "images" / f"{i}.png")
            conn.execute("INSERT INTO images(id,book_id,page,file,w,h,bbox,caption,usable) VALUES(?,1,?,?,320,240,?,?,1)",
                         (i, i, f"images/{i}.png", f"b{i}", f"Picture {i}"))
        conn.commit()
        conn.close()
        base = {"ui_lang": "en", "skip_update_check": True, "lm_url": "http://127.0.0.1:9/v1"}
        (self.lib / "settings.json").write_text(json.dumps({**base, **self.settings}), encoding="utf-8")
        patcher = patch.object(server.update_checker, "check_for_update", return_value=dict(NO_UPDATE))
        self.check = patcher.start()
        self.addCleanup(patcher.stop)
        self.app = server.App(self.lib, ROOT / "ui", runner=lambda argv: 0)
        self.httpd = server.make_server(self.app, 0)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.app.port}/"
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 800})
        self.context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(self.url) else r.abort())
        self.page = self.context.new_page()
        self.page.set_default_timeout(5000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

    def tearDown(self):
        self.context.close()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)
        self.app.close()
        self.tmp.cleanup()
        self.assertEqual(self.errors, [], "необработанные ошибки JavaScript")

    # --- помощники
    def sql(self, fn):
        conn = self.app.conn()
        try:
            out = fn(conn)
            conn.commit()
            return out
        finally:
            conn.close()

    def seed(self, images=(1,), name="Seeded", **patch_item):
        def make(conn):
            bid = reference_board.create_board(conn, name)
            reference_board.add_items(conn, bid, list(images))
            if patch_item:
                for item in reference_board.board_data(conn, bid)["items"]:
                    reference_board.update_item(conn, bid, item["id"], patch_item)
            return bid
        return self.sql(make)

    def rows(self):
        return self.sql(lambda c: [dict(r) for r in c.execute("SELECT * FROM reference_board_items ORDER BY id")])

    def open(self):
        self.page.goto(self.url)
        expect(self.page.locator(".tile")).to_have_count(3)

    def open_board(self):
        self.open()
        self.page.click("#tabs .tab[data-v=board]")
        expect(self.page.locator("#rb-root")).to_be_visible()
        expect(self.page.locator("#tabs .tab.on[data-v=board]")).to_be_visible()

    def wait(self, js):
        self.page.wait_for_function(js)

    def view_matches_state(self):
        return self.page.evaluate("""() => document.querySelector('#rb-world').style.transform.replace(/\\s/g,'')
            === ('translate(' + RB.ox + 'px,' + RB.oy + 'px)scale(' + RB.scale + ')')""")


class BoardUiTests(_Browser):
    def test_boardTab_firstOpen_createsDefaultBoardWithHint(self):
        self.open_board()
        expect(self.page.locator("#rb-board-select option")).to_have_text(["My board"])
        expect(self.page.locator("#rb-hint")).to_be_visible()

    def test_contextMenuAddToBoard_selectedImage_appearsOnBoard(self):
        self.open()
        self.page.click('.tile[data-id="2"]', button="right")
        self.page.click("#ctx >> text=Add to Reference Board")
        expect(self.page.locator(".rb-image-item")).to_have_count(1)
        self.assertEqual([r["image_id"] for r in self.rows()], [2])

    def test_dragTile_toRightEdge_addsReferenceWithoutStartingPdfImport(self):
        self.open()
        self.page.locator('.tile[data-id="1"]').drag_to(self.page.locator("body"), target_position={"x": 1260, "y": 400})
        expect(self.page.locator(".rb-image-item")).to_have_count(1)
        expect(self.page.locator("#dropveil.on")).to_have_count(0)
        expect(self.page.locator("#modal-root .mback")).to_have_count(0)

    def test_addToBoard_overLimit_warnsAndRepeatAddsRest(self):
        with patch.object(server.reference_board_mod, "ADD_LIMIT", 2):
            self.open()
            self.page.keyboard.press("Control+a")
            # перетаскивание: после добавления идут ещё запросы позиций, предупреждение не должно потеряться
            self.page.locator('.tile[data-id="1"]').drag_to(self.page.locator("body"), target_position={"x": 1260, "y": 400})
            expect(self.page.locator("#toasts .toast.warn")).to_contain_text("Processed 2 of 3: at most 2 images")
            expect(self.page.locator(".rb-image-item")).to_have_count(2)
            self.page.evaluate("() => document.querySelectorAll('#toasts .toast').forEach(e => e.remove())")
            self.page.click("#tabs .tab[data-v=library]")
            self.page.click('.tile[data-id="1"]', button="right")
            self.page.click("#ctx >> text=Add to Reference Board")
            expect(self.page.locator(".rb-image-item")).to_have_count(3)
            expect(self.page.locator("#toasts")).to_contain_text("Added to board: 1")
            expect(self.page.locator("#toasts .toast.warn")).to_have_count(0)

    def test_dragTile_contentChangesUnderCursorBeforeRelease_dropStillAccepted(self):
        self.open()
        self.page.locator('.tile[data-id="1"]').hover()
        self.page.mouse.down()
        self.page.mouse.move(900, 400, steps=3)
        self.page.mouse.move(1260, 400, steps=3)
        # под курсором появляется новый элемент (так дорисовывается инспектор), и кнопку сразу отпускают
        self.page.evaluate("""() => { const d = document.createElement('div');
            d.style.cssText = 'position:fixed;right:0;top:0;bottom:0;width:250px;z-index:99999'; document.body.append(d); }""")
        self.page.mouse.up()
        expect(self.page.locator(".rb-image-item")).to_have_count(1)

    # --- перетаскивание из библиотеки не должно оставлять зону на экране, чем бы жест ни кончился
    def start_drag(self, x=1260, y=400):
        self.open()
        self.page.locator('.tile[data-id="1"]').hover()
        self.page.mouse.down()
        self.page.mouse.move(x, y, steps=5)
        expect(self.page.locator("#rb-dropzone.show")).to_be_visible()
        expect(self.page.locator("#rb-ghost")).to_be_visible()

    def assert_drag_is_over(self, added=0):
        expect(self.page.locator("#rb-dropzone.show")).to_have_count(0)
        expect(self.page.locator("#rb-ghost")).to_have_count(0)
        expect(self.page.locator("body.rb-dragging")).to_have_count(0)
        self.page.wait_for_timeout(200)
        self.assertEqual(len(self.rows()), added)

    def test_dragTile_releasedOutsideZone_nothingAddedAndSelectionKept(self):
        self.start_drag()
        expect(self.page.locator("#rb-dropzone.hot")).to_have_count(1)
        self.page.mouse.move(600, 500, steps=3)
        expect(self.page.locator("#rb-dropzone.hot")).to_have_count(0)
        self.page.mouse.up()
        self.assert_drag_is_over()
        expect(self.page.locator('.tile.sel[data-id="1"]')).to_have_count(1)

    def test_dragTile_escape_cancels(self):
        self.start_drag()
        self.page.keyboard.press("Escape")
        self.assert_drag_is_over()
        self.page.mouse.move(1265, 410)
        self.page.mouse.up()                                  # отпустили над бывшей зоной
        self.assert_drag_is_over()

    def test_dragTile_windowLosesFocus_zoneDoesNotStick(self):
        self.start_drag()
        self.page.evaluate("() => window.dispatchEvent(new Event('blur'))")
        self.assert_drag_is_over()

    def test_dragTile_pointerCancelled_zoneDoesNotStick(self):
        self.start_drag()
        self.page.evaluate("() => document.dispatchEvent(new PointerEvent('pointercancel', {bubbles: true}))")
        self.assert_drag_is_over()

    def test_dragTile_releaseNeverDelivered_nextMoveEndsTheDrag(self):
        self.start_drag()
        self.page.evaluate("""() => document.dispatchEvent(new PointerEvent('pointermove',
            {bubbles: true, buttons: 0, pointerId: rbTileDrag.pointer, clientX: 700, clientY: 300}))""")
        self.assert_drag_is_over()

    def test_dragTile_gridRerenderedDuringDrag_stillAdds(self):
        self.start_drag(x=700)
        self.page.evaluate("async () => { await loadLibrary(); await afterReload(); }")   # так бывает во время импорта
        self.page.mouse.move(1260, 400, steps=3)
        self.page.mouse.up()
        expect(self.page.locator(".rb-image-item")).to_have_count(1)
        self.assert_drag_is_over(added=1)

    def test_clickWithTinyJitter_selectsWithoutShowingZone(self):
        self.open()
        box = self.page.locator('.tile[data-id="2"]').bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + 3, y + 2)
        expect(self.page.locator("#rb-dropzone.show")).to_have_count(0)
        self.page.mouse.up()
        expect(self.page.locator('.tile.sel[data-id="2"]')).to_have_count(1)

    def test_tileImage_neverStartsSystemDrag_andStaleFileVeilIsDismissable(self):
        self.open()
        prevented = self.page.evaluate("""() => { const e = new DragEvent('dragstart', {bubbles: true, cancelable: true});
            document.querySelector('.tile img').dispatchEvent(e); return e.defaultPrevented; }""")
        self.assertTrue(prevented)
        self.page.evaluate("() => document.querySelector('#dropveil').classList.add('on')")   # dragleave не пришёл
        self.page.keyboard.press("Escape")
        expect(self.page.locator("#dropveil.on")).to_have_count(0)
        self.page.evaluate("() => document.querySelector('#dropveil').classList.add('on')")
        self.page.mouse.click(400, 300)
        expect(self.page.locator("#dropveil.on")).to_have_count(0)

    def test_noteTyping_thenReload_textIsPersisted(self):
        self.open_board()
        self.page.click("#rb-root .rb-toolbar [data-rb=note]")
        expect(self.page.locator(".rb-note-editor")).to_be_focused()   # заметка создаётся асинхронно
        self.page.keyboard.type("gesture first")
        expect(self.page.locator("[data-rb-note-save]")).to_have_attribute("data-state", "saved")
        self.open_board()
        expect(self.page.locator(".rb-note-editor")).to_have_text("gesture first")

    def test_noteEditing_backgroundLibraryRefresh_keepsTypedTextAndFocus(self):
        self.open_board()
        self.page.click("#rb-root .rb-toolbar [data-rb=note]")
        expect(self.page.locator(".rb-note-editor")).to_be_focused()   # заметка создаётся асинхронно
        self.page.keyboard.type("hello")
        # то же, что делает tick() во время импорта и после завершения задачи
        self.page.evaluate("async () => { await loadLibrary(); await afterReload(); }")
        self.wait("() => !RB.loading")
        self.page.keyboard.type(" world")
        expect(self.page.locator(".rb-note-editor")).to_have_text("hello world")
        self.wait("() => RB.noteTimers.size === 0 && RB.notePromises.size === 0")
        self.assertEqual(self.rows()[0]["note_text"], "hello world")

    def test_deleteKeyThenCtrlZ_restoresItem_andToastNamesShortcutOnce(self):
        self.seed([1], x=40, y=60)
        self.open_board()
        self.page.click(".rb-image-item .rb-item-caption")
        self.page.keyboard.press("Delete")
        expect(self.page.locator(".rb-item")).to_have_count(0)
        toast = self.page.locator("#toasts .toast").last
        expect(toast).to_contain_text("Item removed")
        self.assertEqual(toast.inner_text().count("Ctrl+Z"), 1)
        self.page.keyboard.press("Control+z")
        expect(self.page.locator(".rb-item")).to_have_count(1)
        self.assertEqual([(r["image_id"], r["x"], r["y"]) for r in self.rows()], [(1, 40, 60)])

    def test_keyboardResize_pressedTwice_growsTwiceAndKeepsSelection(self):
        self.seed([1], w=200)
        self.open_board()
        self.page.click(".rb-image-item .rb-item-caption")
        self.page.keyboard.press("]")
        self.wait("() => Math.round(document.querySelector('.rb-image-item').offsetWidth) === 220")
        expect(self.page.locator(".rb-item.selected")).to_have_count(1)
        self.page.keyboard.press("]")
        self.wait("() => Math.round(document.querySelector('.rb-image-item').offsetWidth) === 242")
        self.assertEqual(self.rows()[0]["w"], 242)

    def test_newBoard_afterZoom_viewStateMatchesCanvas(self):
        self.open_board()
        for _ in range(3):
            self.page.click("[data-rb=zoom-in]")
        self.page.click("#rb-root .rb-toolbar [data-rb=new-board]")
        self.page.fill("#pv", "Second")
        self.page.press("#pv", "Enter")
        expect(self.page.locator("#rb-board-select option:checked")).to_have_text("Second")
        self.wait("() => RB.scale === 1")
        self.assertTrue(self.view_matches_state(), "холст нарисован в одном масштабе, а координаты считаются в другом")

    def test_deleteBoard_afterZoom_viewStateMatchesCanvas(self):
        self.seed([1], name="Doomed")
        self.open_board()
        for _ in range(3):
            self.page.click("[data-rb=zoom-in]")
        self.page.click("[data-rb=delete-board]")
        self.page.click("#modal-root .btn.danger")
        expect(self.page.locator("#rb-board-select option")).to_have_text(["My board"])
        self.wait("() => RB.scale === 1")
        self.assertTrue(self.view_matches_state())

    def test_toolbarNote_afterDismissedContextMenu_isPlacedAtViewCentre(self):
        self.open_board()
        self.page.click("#rb-stage", button="right", position={"x": 20, "y": 20})
        self.page.click("#rb-stage", position={"x": 600, "y": 500})
        expect(self.page.locator("#rb-context-menu")).to_be_hidden()
        centre = self.page.evaluate("""() => { const s = document.querySelector('#rb-stage');
            return [(s.clientWidth / 2 - RB.ox) / RB.scale, (s.clientHeight / 2 - RB.oy) / RB.scale]; }""")
        self.page.click("#rb-root .rb-toolbar [data-rb=note]")
        expect(self.page.locator(".rb-note")).to_have_count(1)
        row = self.rows()[0]
        self.assertAlmostEqual(row["x"], centre[0], delta=2)
        self.assertAlmostEqual(row["y"], centre[1], delta=2)

    def test_spaceHeld_windowLosesFocus_dragMovesItemInsteadOfPanning(self):
        self.seed([1], x=40, y=40)
        self.open_board()
        box = self.page.locator(".rb-image-item .rb-item-caption").bounding_box()
        self.page.click(".rb-image-item .rb-item-caption")
        self.page.keyboard.down("Space")
        self.page.evaluate("() => window.dispatchEvent(new Event('blur'))")     # keyup уходит в другое окно
        ox = self.page.evaluate("() => RB.ox")
        self.page.mouse.move(box["x"] + 20, box["y"] + 5)
        self.page.mouse.down()
        self.page.mouse.move(box["x"] + 120, box["y"] + 55, steps=5)
        self.page.mouse.up()
        self.assertEqual(self.page.evaluate("() => RB.ox"), ox)
        self.wait("() => RB.drag === null")
        self.assertAlmostEqual(self.rows()[0]["x"], 140, delta=2)

    def test_deleteKey_whileConfirmDialogOpen_keepsBoardItems(self):
        self.seed([1])
        self.open_board()
        self.page.click(".rb-image-item .rb-item-caption")
        self.page.click("[data-rb=delete-board]")
        expect(self.page.locator("#modal-root .mback")).to_have_count(1)
        self.page.keyboard.press("Delete")
        self.page.evaluate("() => api('ping')")
        self.assertEqual(len(self.rows()), 1)
        expect(self.page.locator(".rb-item")).to_have_count(1)

    def test_contextMenuTransforms_mirrorGrayscaleOriginal_persistAfterReload(self):
        self.seed([1])
        self.open_board()
        for label, column in (("Mirror horizontally", "mirror"), ("Black and white", "grayscale"),
                              ("Original resolution", "original_size")):
            self.page.click(".rb-image-item .rb-item-caption", button="right")
            self.page.click(f"#rb-context-menu >> text={label}")
            self.wait(f"() => RB.items[0] && RB.items[0].{column}")
        self.assertEqual({k: self.rows()[0][k] for k in ("mirror", "grayscale", "original_size")},
                         {"mirror": 1, "grayscale": 1, "original_size": 1})
        self.open_board()
        style = self.page.locator(".rb-image-item img").get_attribute("style")
        self.assertIn("scaleX(-1)", style)
        self.assertIn("grayscale(1)", style)

    def test_boardNameNoteAndCaption_containingHtml_areShownAsText(self):
        self.sql(lambda c: c.execute("UPDATE images SET caption=? WHERE id=1", (XSS,)))
        bid = self.seed([1], name=XSS)
        self.sql(lambda c: reference_board.add_note(c, bid, 0, 300, XSS))
        self.open_board()
        expect(self.page.locator(".rb-note-editor")).to_have_text(XSS)
        self.page.click("[data-rb=delete-board]")
        expect(self.page.locator("#modal-root .mb")).to_contain_text(XSS)
        self.assertIsNone(self.page.evaluate("() => window.__xss || null"))

    def test_leaveBoardTab_restoresLibraryLayout(self):
        self.open_board()
        self.page.click("#tabs .tab[data-v=library]")
        expect(self.page.locator(".tile")).to_have_count(3)
        expect(self.page.locator("#app.rb-active")).to_have_count(0)
        expect(self.page.locator("#side")).to_be_visible()

    def test_boardTexts_inEveryLanguage_haveNoRawKeys(self):
        self.seed([1])
        for lang in ("ru", "en", "zh"):
            with self.subTest(lang=lang):
                self.app.save_settings({"ui_lang": lang})
                self.open_board()
                self.page.click(".rb-image-item .rb-item-caption", button="right")
                text = self.page.locator("#center").inner_text()
                self.assertNotIn("rb_", text)
                self.assertNotIn("tab_", self.page.locator("#tabs").inner_text())


class UpdateUiTests(_Browser):
    settings = {"skip_update_check": False}
    release = {"available": True, "source": "release", "release": {
        "version": "1.5.0", "body": "Notes " + XSS, "url": "https://github.com/rambaeharambae/x/releases/tag/1.5.0"}}

    def open_system_settings(self):
        self.page.click('.ibtn[data-act="settings"]')
        self.page.click("#modal-root [data-tab='3']")
        expect(self.page.locator("#s_update_check")).to_be_visible()

    def test_startupCheck_newRelease_showsDialogOverReadyUiWithEscapedNotes(self):
        self.check.return_value = self.release
        self.open()
        modal = self.page.locator("#modal-root .modal")
        expect(modal).to_contain_text("Prism Practice update available")
        expect(modal).to_contain_text("1.5.0")
        expect(modal).to_contain_text("Notes " + XSS)
        self.assertIsNone(self.page.evaluate("() => window.__xss || null"))

    def test_manualCheck_upToDateThenOffline_reportsBothResults(self):
        self.open()
        self.open_system_settings()
        self.page.click("#s_update_check")
        expect(self.page.locator("#toasts")).to_contain_text("You are using the latest version.")
        self.check.side_effect = RuntimeError("offline")
        self.page.click("#s_update_check")
        expect(self.page.locator("#toasts")).to_contain_text("Could not check for updates")
        expect(self.page.locator("#s_update_check")).to_be_enabled()

    def test_skipToggle_thenSaveAndReload_staysOnAndSuppressesStartupCheck(self):
        self.open()
        self.open_system_settings()
        self.page.click("#s_skip_updates")
        expect(self.page.locator("#s_skip_updates")).to_have_attribute("aria-checked", "true")
        self.page.click("#modal-root .mf .btn.primary")
        expect(self.page.locator("#modal-root .mback")).to_have_count(0)
        self.app.save_settings({"update_last_check": 0})
        self.check.reset_mock()
        self.open()
        self.open_system_settings()
        expect(self.page.locator("#s_skip_updates")).to_have_attribute("aria-checked", "true")
        self.check.assert_not_called()


class SharedStyleTests(_Browser):
    def test_duplicatesHelpTooltip_afterBoardStylesAdded_hasOpaqueBackground(self):
        self.open()
        self.page.click("#tabs .tab[data-v=duplicates]")
        self.page.hover(".dup-help")
        colour = self.page.evaluate("() => getComputedStyle(document.querySelector('.dup-help'), '::after').backgroundColor")
        self.assertNotEqual(colour, "rgba(0, 0, 0, 0)", "подсказка прозрачна и сливается с интерфейсом")


if __name__ == "__main__":
    unittest.main()
