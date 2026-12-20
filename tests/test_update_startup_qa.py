import json
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from unittest.mock import patch

import server


class FakeHandler:
    def __init__(self, app, body=None):
        self.app = app
        self.body = body or {}
        self.response = None

    def _body(self):
        return self.body

    def _json(self, data, code=200):
        self.response = (code, data)
        return data


class FakeApp:
    def __init__(self, **settings):
        self.settings = {
            "skip_update_check": False,
            "update_last_check": 0,
            **settings,
        }
        self._update_check_lock = threading.Lock()
        self.token = "qa-token"
        self.port = 0
        self.last_ping = 0
        self.pinged = False

    def save_settings(self, patch):
        self.settings.update(patch)
        return self.settings


class UpdateEndpointQATests(unittest.TestCase):
    def call_endpoint(self, app, body=None):
        handler = FakeHandler(app, body)
        server.Handler._api(handler, "POST", "updates", {})
        return handler.response[1]

    @patch.object(server.update_checker, "check_for_update")
    def test_startup_check_runs_when_toggle_is_off(self, check):
        check.return_value = {
            "available": True,
            "release": {"version": "1.5.0", "url": "https://github.com/rambaeharambae/Prism-Practice-Reference-Library/releases/tag/1.5.0"},
            "source": "release",
        }
        app = FakeApp(skip_update_check=False, update_last_check=0)
        result = self.call_endpoint(app, {"force": False})
        check.assert_called_once_with(server.VERSION)
        self.assertTrue(result["checked"])
        self.assertTrue(result["available"])
        self.assertGreater(app.settings["update_last_check"], 0)

    @patch.object(server.update_checker, "check_for_update")
    def test_startup_check_is_skipped_when_toggle_is_on(self, check):
        app = FakeApp(skip_update_check=True)
        result = self.call_endpoint(app, {"force": False})
        check.assert_not_called()
        self.assertEqual(result, {"skipped": True, "reason": "disabled"})

    @patch.object(server.update_checker, "check_for_update")
    def test_daily_limit_skips_only_recent_successful_check(self, check):
        app = FakeApp(update_last_check=int(time.time()) - 3600)
        result = self.call_endpoint(app, {"force": False})
        check.assert_not_called()
        self.assertEqual(result["reason"], "daily_limit")

    @patch.object(server.update_checker, "check_for_update")
    def test_manual_force_bypasses_toggle_and_daily_limit(self, check):
        check.return_value = {"available": False, "release": None, "source": "release"}
        app = FakeApp(skip_update_check=True, update_last_check=int(time.time()))
        result = self.call_endpoint(app, {"force": True})
        check.assert_called_once_with(server.VERSION)
        self.assertTrue(result["checked"])

    @patch.object(server.update_checker, "check_for_update", side_effect=RuntimeError("offline"))
    def test_failed_network_check_does_not_consume_daily_limit(self, check):
        app = FakeApp(update_last_check=0)
        result = self.call_endpoint(app, {"force": False})
        self.assertFalse(result["checked"])
        self.assertEqual(app.settings["update_last_check"], 0)

    @patch.object(server.update_checker, "check_for_update")
    def test_corrupt_and_future_timestamps_do_not_suppress_check(self, check):
        check.return_value = {"available": False, "release": None, "source": "release"}
        for timestamp in ("not-a-number", int(time.time()) + 7 * 86400):
            with self.subTest(timestamp=timestamp):
                app = FakeApp(update_last_check=timestamp)
                result = self.call_endpoint(app, {"force": False})
                self.assertTrue(result["checked"])
        self.assertEqual(check.call_count, 2)

    @patch.object(server.update_checker, "check_for_update")
    def test_real_http_startup_endpoint_and_authentication(self, check):
        check.return_value = {"available": True, "release": {"version": "1.5.0"}}
        app = FakeApp()
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        app.port = httpd.server_address[1]
        server.Handler.app = app
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{app.port}/api/updates"
            payload = json.dumps({"force": False}).encode("utf-8")
            request = Request(url, data=payload, method="POST", headers={
                "Content-Type": "application/json",
                "Cookie": f"dt={app.token}",
                "Host": f"127.0.0.1:{app.port}",
            })
            with urlopen(request, timeout=3) as response:
                result = json.loads(response.read().decode("utf-8"))
            self.assertTrue(result["checked"])
            self.assertTrue(result["available"])
            check.assert_called_once_with(server.VERSION)

            denied = Request(url, data=payload, method="POST", headers={
                "Content-Type": "application/json", "Host": f"127.0.0.1:{app.port}",
            })
            with self.assertRaises(Exception) as error:
                urlopen(denied, timeout=3)
            self.assertEqual(getattr(error.exception, "code", None), 403)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=3)

    @patch.object(server.update_checker, "check_for_update")
    def test_concurrent_startup_requests_are_serialized(self, check):
        check.side_effect = lambda _version: (time.sleep(0.08) or {"available": False, "release": None})
        app = FakeApp()
        results = []
        threads = [threading.Thread(target=lambda: results.append(self.call_endpoint(app, {"force": False}))) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(check.call_count, 1)
        self.assertEqual(sum(bool(x.get("checked")) for x in results), 1)
        self.assertEqual(sum(x.get("reason") == "daily_limit" for x in results), 1)


class UpdateStartupUiQATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[1]
        cls.boot = (cls.root / "ui" / "boot.js").read_text(encoding="utf-8")
        cls.dialogs = (cls.root / "ui" / "dialogs.js").read_text(encoding="utf-8")
        cls.index = (cls.root / "ui" / "index.html").read_text(encoding="utf-8")

    def test_startup_request_starts_immediately_after_bootstrap(self):
        boot_start = self.boot.index("(async function boot()")
        boot_source = self.boot[boot_start:]
        bootstrap = boot_source.index("const b = await api('bootstrap')")
        request = boot_source.index("checkForUpdates(false)")
        library = boot_source.index("await loadLibrary()")
        practice = boot_source.index("await loadPractice()")
        self.assertLess(bootstrap, request)
        self.assertLess(request, library)
        self.assertLess(request, practice)

    def test_update_notice_is_deferred_until_main_ui_is_rendered(self):
        self.assertIn("if (!force && !_appBootReady)", self.dialogs)
        render = self.boot.index("renderAll();")
        ready = self.boot.index("_appBootReady = true;")
        flush = self.boot.index("flushPendingUpdateNotice();")
        self.assertLess(render, ready)
        self.assertLess(ready, flush)

    def test_dialog_script_is_loaded_before_boot_script(self):
        self.assertLess(self.index.index('/ui/dialogs.js'), self.index.index('/ui/boot.js'))


if __name__ == "__main__":
    unittest.main()
