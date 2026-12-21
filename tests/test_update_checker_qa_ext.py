# -*- coding: utf-8 -*-
"""QA новых функций 1.4.3: проверка обновлений — сбои сети, подмена ссылок, настройки. Сети нет: всё через подмену."""
import io
import socket
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

import server
import update_checker

ROOT = Path(__file__).resolve().parents[1]


class _Response:
    def __init__(self, body: str, url: str):
        self.body, self.url = body.encode("utf-8"), url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body

    def geturl(self):
        return self.url


class VersionBoundaryTests(unittest.TestCase):
    def test_isNewerVersion_boundaryInputs_comparesNumericallyOrRefuses(self):
        cases = [("1.10.0", "1.9.9", True), ("2", "1.99.99", True), (" V1.4.4 ", "1.4.3", True),
                 ("1.4.3.0", "1.4.3", False), ("1.4.3.1", "1.4.3", True), ("", "1.4.3", False),
                 (None, "1.4.3", False), ("1.5.0-rc1", "1.4.3", False), ("١.٥", "1.4.3", False),
                 ("9" * 5000, "1.4.3", False), ("1..5", "1.4.3", False)]
        for latest, current, expected in cases:
            with self.subTest(latest=str(latest)[:12]):
                self.assertIs(update_checker.is_newer_version(latest, current), expected)

    def test_safeReleaseUrl_lookalikeOrInsecureLinks_replacedByReleasePage(self):
        for url in ("https://github.com.evil.example/x", "http://github.com/x", "javascript:alert(1)",
                    "https://github.com@evil.example/x", "", None):
            with self.subTest(url=url):
                self.assertEqual(update_checker._safe_release_url(url), update_checker.RELEASE_PAGE)


class NetworkFailureTests(unittest.TestCase):
    def test_checkForUpdate_everyRequestTimesOut_raisesRuntimeErrorWithBoundedTimeouts(self):
        opener = Mock(side_effect=socket.timeout("timed out"))
        with self.assertRaises(RuntimeError):
            update_checker.check_for_update("1.4.3", opener=opener)
        self.assertEqual(opener.call_count, 4)                  # API, страница, main, master
        self.assertEqual({c.kwargs["timeout"] for c in opener.call_args_list}, {update_checker.TIMEOUT_SECONDS})

    def test_checkForUpdate_apiReturnsHtmlInsteadOfJson_offersNoRelease(self):
        opener = Mock(side_effect=[_Response("<html>captive portal</html>", update_checker.RELEASE_API),
                                   _Response('VERSION = "1.4.3"\n', update_checker._repository_version_url("main"))])
        result = update_checker.check_for_update("1.4.3", opener=opener)
        self.assertEqual((result["available"], result["release"], result["repository_ahead"]), (False, None, False))

    def test_checkForUpdate_noStableReleasePublished_offersNothing(self):
        not_found = urllib.error.HTTPError(update_checker.RELEASE_API, 404, "Not Found", {}, io.BytesIO())
        opener = Mock(side_effect=[not_found, _Response("<html>No releases</html>", update_checker.RELEASE_PAGE),
                                   _Response('VERSION = "1.4.3"\n', update_checker._repository_version_url("main"))])
        result = update_checker.check_for_update("1.4.3", opener=opener)
        self.assertEqual((result["available"], result["release"]), (False, None))

    def test_fetchRepositoryVersion_ownServerSource_isParsable(self):
        """Запасной путь читает VERSION из server.py репозитория: формат строки не должен разойтись с проверкой."""
        source = (ROOT / "server.py").read_text(encoding="utf-8")
        opener = Mock(return_value=_Response(source, update_checker._repository_version_url("main")))
        self.assertEqual(update_checker.fetch_repository_version(opener), server.VERSION)
        self.assertEqual(server.VERSION, "1.4.3")


class UpdateSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)                       # LIFO: сначала закроется App, потом удалится папка
        self.lib = Path(self.tmp.name) / "library"

    def app(self):
        app = server.App(self.lib, ROOT / "ui", runner=lambda argv: 0)
        self.addCleanup(app.close)
        return app

    def call(self, app, body, method="POST"):
        handler = Mock()
        handler.app = app
        handler._body.return_value = body
        server.Handler._api(handler, method, "updates", {})
        return handler._json.call_args.args

    def test_saveSettings_skipToggleAndTimestamp_surviveRestart(self):
        self.app().save_settings({"skip_update_check": True, "update_last_check": 1234567})
        restarted = self.app()
        self.assertTrue(restarted.settings["skip_update_check"])
        self.assertEqual(restarted.settings["update_last_check"], 1234567)

    def test_updatesEndpoint_offline_reportsUncheckedAndKeepsRetryable(self):
        app = self.app()
        with patch.object(server.update_checker, "check_for_update", side_effect=RuntimeError("offline")):
            (data,) = self.call(app, {"force": True})
        self.assertEqual(data, {"checked": False, "available": False})
        self.assertEqual(app.settings["update_last_check"], 0)

    def test_updatesEndpoint_exactlyOneDayLater_checksAgain(self):
        app = self.app()
        app.save_settings({"update_last_check": 1_000_000})
        with patch.object(server.time, "time", return_value=1_000_000 + 86400), \
             patch.object(server.update_checker, "check_for_update", return_value={"available": False}) as check:
            (data,) = self.call(app, {"force": False})
        self.assertTrue(data["checked"])
        check.assert_called_once_with(server.VERSION)

    def test_updatesEndpoint_wrongMethod_isNotFound(self):
        with self.assertRaises(server.ApiError) as caught:
            self.call(self.app(), {}, method="GET")
        self.assertEqual(caught.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
