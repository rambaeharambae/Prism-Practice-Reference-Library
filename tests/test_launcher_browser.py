# -*- coding: utf-8 -*-
"""Окно .exe должно вести себя как окно Edge из .bat: масштаб, клавиши, меню, быстрое закрытие.

WebView2 есть только на Windows, поэтому вместо элемента окна — подставной с теми же именами.
"""
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import launcher  # noqa: E402
import launcher_browser as browser  # noqa: E402
import launcher_core as core  # noqa: E402
from test_launcher import Base, FakeWebview  # noqa: E402


class Event(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self

    def fire(self, args=None):
        for handler in self:
            handler(None, args)


class Control:
    """То, чем launcher_browser пользуется у Microsoft.Web.WebView2.WinForms.WebView2."""

    def __init__(self):
        self.ZoomFactor = 1.0
        self.ZoomFactorChanged, self.KeyDown, self.NavigationStarting = Event(), Event(), Event()
        settings = SimpleNamespace(AreBrowserAcceleratorKeysEnabled=False, AreDefaultContextMenusEnabled=False)
        self.CoreWebView2 = SimpleNamespace(Settings=settings, ContextMenuRequested=Event())


class Window:
    def __init__(self, control=None):
        self.native = SimpleNamespace(webview=control or Control(), Invoke=lambda action: action())
        self.done = threading.Event()
        self.calls = []

    def toggle_fullscreen(self):
        self.calls.append("fullscreen")
        self.done.set()

    def destroy(self):
        self.calls.append("destroy")
        self.done.set()


def key(name, control=False, alt=False, shift=False):
    return SimpleNamespace(KeyCode=SimpleNamespace(ToString=lambda: name), Control=control, Alt=alt, Shift=shift,
                           Handled=False)


class EdgeBehaviourTests(Base):
    def setUp(self):
        super().setUp()
        self.window = Window()
        self.control = self.window.native.webview
        self.zoom_file = self.root / "library" / browser.ZOOM_FILE
        self.logged = []

    def apply(self):
        edge = browser.EdgeBehaviour(self.window, self.zoom_file, self.logged.append)
        with mock.patch.object(browser, "run_on_ui_thread", lambda form, action: action()):
            edge.apply()
            edge.apply()                                            # повторный вызов ничего не удваивает
        return edge

    def test_browser_keys_and_context_menu_are_switched_on_once(self):
        self.apply()
        settings = self.control.CoreWebView2.Settings
        self.assertTrue(settings.AreBrowserAcceleratorKeysEnabled and settings.AreDefaultContextMenusEnabled)
        self.assertEqual([len(self.control.KeyDown), len(self.control.ZoomFactorChanged),
                          len(self.control.CoreWebView2.ContextMenuRequested)], [1, 1, 1])

    def test_zoom_is_remembered_between_launches(self):
        self.apply()
        self.assertEqual(self.control.ZoomFactor, 1.0)
        self.control.ZoomFactor = 1.25
        self.control.ZoomFactorChanged.fire()
        self.window = Window()
        self.control = self.window.native.webview
        self.apply()
        self.assertEqual(self.control.ZoomFactor, 1.25)

    def test_bad_zoom_file_means_normal_size(self):
        self.zoom_file.parent.mkdir(parents=True, exist_ok=True)
        for text in ("", "abc", "nan", "0", "99", "-1"):
            self.zoom_file.write_text(text)
            self.assertEqual(browser.read_zoom(self.zoom_file), 1.0, text)

    def test_window_without_webview2_is_left_alone(self):
        for native in (None, SimpleNamespace(webview=object())):
            browser.EdgeBehaviour(SimpleNamespace(native=native), self.zoom_file, self.logged.append).apply()
        self.assertEqual(self.logged, [])

    def test_window_still_starting_is_set_up_once_its_first_page_has_loaded(self):
        ready, self.control.CoreWebView2 = self.control.CoreWebView2, None
        self.window.events = SimpleNamespace(loaded=SimpleNamespace(
            wait=lambda timeout: setattr(self.control, "CoreWebView2", ready)))
        edge = browser.EdgeBehaviour(self.window, self.zoom_file, self.logged.append)
        with mock.patch.object(browser, "run_on_ui_thread", lambda form, action: action()):
            edge.apply()
            self.assertEqual(len(self.control.KeyDown), 0)
            edge.apply_when_loaded()
        self.assertTrue(ready.Settings.AreBrowserAcceleratorKeysEnabled)
        self.assertEqual((len(self.control.KeyDown), self.logged), (1, []))

    def test_f11_and_ctrl_w_work_and_other_keys_reach_the_browser(self):
        self.apply()
        for name, pressed, expected in (("F11", {}, "fullscreen"), ("W", {"control": True}, "destroy")):
            self.window.done.clear()
            args = key(name, **pressed)
            self.control.KeyDown.fire(args)
            self.assertTrue(args.Handled and self.window.done.wait(5), name)
            self.assertEqual(self.window.calls[-1], expected)
        for args in (key("Oemplus", control=True), key("OemMinus", control=True), key("D0", control=True),
                     key("W"), key("W", control=True, alt=True), key("F5"), key("F", control=True)):
            self.control.KeyDown.fire(args)
            self.assertFalse(args.Handled)
        self.assertEqual(len(self.window.calls), 2)

    def test_back_never_returns_from_the_program_to_the_launch_screen(self):
        self.apply()

        def navigate(uri):
            args = SimpleNamespace(Uri=uri, Cancel=False)
            self.control.NavigationStarting.fire(args)
            return args.Cancel

        self.assertFalse(navigate("data:text/html,launch"))          # F5 на окне запуска можно
        self.assertFalse(navigate("http://127.0.0.1:8765/"))
        self.assertTrue(navigate("data:text/html,launch"))
        self.assertTrue(navigate("about:blank"))
        self.assertFalse(navigate("http://127.0.0.1:8765/files/a.html"))

    def test_open_in_new_window_is_removed_from_the_menu(self):
        class Items(list):
            Count = property(len)

            def RemoveAt(self, index):
                del self[index]

        self.apply()
        items = Items(SimpleNamespace(Name=name) for name in
                      ("copy", "openLinkInNewWindow", "saveImageAs", "openImageInNewTab", "paste"))
        self.control.CoreWebView2.ContextMenuRequested.fire(SimpleNamespace(MenuItems=items))
        self.assertEqual([item.Name for item in items], ["copy", "saveImageAs", "paste"])

    def test_error_inside_a_window_event_is_logged_not_raised(self):
        self.apply()
        self.control.NavigationStarting.fire(SimpleNamespace())      # нет Uri
        self.assertIn("AttributeError", self.logged[-1])


class ClosingSpeedTests(Base):
    def test_refused_close_keeps_the_window_visible(self):
        fake = FakeWebview()
        with mock.patch.dict(sys.modules, {"webview": fake}), \
                mock.patch.object(launcher, "app_root", return_value=self.root), \
                mock.patch.object(launcher, "may_close", return_value=False):
            launcher.main([])
            window = fake.windows[0]
            self.assertEqual([handler() for handler in window.events.closing], [False])
        self.assertFalse(window.hidden)

    def test_exited_server_is_not_asked_before_closing(self):
        self.launcher.url = "http://127.0.0.1:1/"
        self.launcher._server_proc = SimpleNamespace(poll=lambda: 0)
        with mock.patch.object(core, "server_activity") as activity:
            self.assertTrue(launcher.may_close(self.launcher))
        activity.assert_not_called()

    def stop(self, proc):
        self.launcher.url, self.launcher._server_proc = "http://127.0.0.1:1/", proc
        with mock.patch.object(core, "request_quit") as quit_, mock.patch.object(core, "wait_gone") as gone:
            self.launcher.stop_server()
        return quit_, gone

    def test_port_is_not_polled_once_our_server_process_has_ended(self):
        quit_, gone = self.stop(SimpleNamespace(poll=lambda: None, wait=lambda timeout: 0))
        quit_.assert_called_once()
        gone.assert_not_called()
        quit_, gone = self.stop(SimpleNamespace(poll=lambda: 0))     # вышел раньше, по «Выходу»
        quit_.assert_not_called()
        gone.assert_not_called()

    def test_leftover_server_is_still_checked(self):
        quit_, gone = self.stop(None)
        quit_.assert_called_once()
        gone.assert_called_once()

    def test_one_opener_for_all_requests(self):
        with mock.patch.object(core, "_opener", None), \
                mock.patch.object(core.urllib.request, "build_opener") as build:
            core._open("http://127.0.0.1:1/", 1)
            core._open("http://127.0.0.1:1/", 1)
        self.assertEqual(build.call_count, 1)

    def activity(self, ping, practice=None):
        class Response:
            def __init__(self, data):
                self.data, self.headers = data, {"Set-Cookie": "dt=x; Path=/"}

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps(self.data).encode()

        asked = []

        def fake_open(request, timeout):
            url = getattr(request, "full_url", request)
            asked.append(url.split("/", 3)[3])
            return Response(ping if "ping" in url else practice or {})

        with mock.patch.object(core, "_open", fake_open):
            return core.server_activity("http://127.0.0.1:1/"), asked

    def test_activity_is_one_light_request(self):
        result, asked = self.activity({"busy": False, "practice": True})
        self.assertEqual(result, {"jobs": False, "practice": True})
        self.assertEqual(asked, ["", "api/ping?activity=1"])

    def test_older_server_is_still_asked_about_practice(self):
        result, asked = self.activity({"busy": True}, {"active": {"id": 1}})
        self.assertEqual(result, {"jobs": True, "practice": True})
        self.assertEqual(asked[-1], "api/practice")

    def hand_over(self, exited, gone):
        order, waits = [], []
        window = SimpleNamespace(load_url=lambda url: order.append("load"), destroy=lambda: order.append("destroy"))

        def wait(seconds):
            waits.append(seconds)
            return len(waits) > 20

        with mock.patch.object(core, "server_gone", return_value=gone), mock.patch.object(launcher.time, "sleep"):
            launcher.hand_over(window, "u", SimpleNamespace(is_set=lambda: False, wait=wait), [],
                               lambda: exited, lambda: order.append("prepare"))
        return order, len(waits)

    def test_window_is_prepared_before_the_program_opens(self):
        self.assertEqual(self.hand_over(False, False)[0], ["prepare", "load"])

    def test_window_closes_at_once_after_exit_inside_the_program(self):
        self.assertEqual(self.hand_over(True, True), (["prepare", "load", "destroy"], 1))

    def test_ended_stub_with_a_live_server_keeps_the_window(self):
        self.assertEqual(self.hand_over(True, False)[0], ["prepare", "load"])


if __name__ == "__main__":
    unittest.main()
