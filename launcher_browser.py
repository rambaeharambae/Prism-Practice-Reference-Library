# -*- coding: utf-8 -*-
"""Поведение окна PrismPractice.exe — как у окна Edge, в котором программу открывает .bat.

pywebview выключает в WebView2 клавиши браузера (в том числе Ctrl + «+», «−», «0») и меню правой кнопки
и не запоминает масштаб. Здесь всё это возвращается напрямую через элемент WebView2 окна.

Настройки клавиш и меню WebView2 применяет только со следующего перехода на страницу, поэтому match_edge()
вызывается, когда в окне уже есть первая страница, а нужная открывается после него.
"""
from __future__ import annotations

import contextlib
import threading
import traceback
from pathlib import Path

ZOOM_FILE = ".window_zoom"                  # лежит в папке библиотеки: масштаб переживает перезапуск
ZOOM_MIN, ZOOM_MAX = 0.25, 5.0              # пределы масштаба самого Edge
UI_TIMEOUT = 15                             # столько ждём первую страницу окна


def read_zoom(path: Path) -> float:
    try:
        value = float(path.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return 1.0
    return value if ZOOM_MIN <= value <= ZOOM_MAX else 1.0


def write_zoom(path: Path, value: float) -> None:
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{float(value):.4f}", encoding="ascii")


def run_on_ui_thread(form, action) -> None:
    """Элементы окна можно трогать только из его потока."""
    try:
        from System import Action                  # pythonnet: есть везде, где есть окно WebView2
    except ImportError:
        action()
        return
    form.Invoke(Action(action))


class EdgeBehaviour:
    """Настройка одного окна. Повторные вызовы apply() ничего не делают."""

    def __init__(self, window, zoom_file: Path, log=print):
        self.window, self.zoom_file, self.log = window, Path(zoom_file), log
        self.control = None
        self._program_opened = False
        self._applied = False
        self._lock = threading.Lock()

    def apply(self) -> None:
        with self._lock:
            if self._applied:
                return
            form = getattr(self.window, "native", None)
            control = getattr(form, "webview", None)
            if control is None:                        # окна ещё нет или это не Windows
                return
            self.control = control
            # Под блокировкой: второй вызов (перед переходом на программу) дожидается конца настройки.
            try:
                run_on_ui_thread(form, self._attach)
            except Exception:                          # noqa: BLE001 — без этого окно всё равно работает
                self.log(traceback.format_exc().rstrip())

    def apply_when_loaded(self) -> None:
        """До первой страницы WebView2 может быть ещё не создан — тогда настраивать нечего."""
        self.window.events.loaded.wait(UI_TIMEOUT)
        self.apply()

    def _guarded(self, handler):
        def call(sender, args):
            try:
                handler(sender, args)
            except Exception:                          # noqa: BLE001 — исключение в событии уронило бы окно
                self.log(traceback.format_exc().rstrip())
        return call

    def _attach(self) -> None:
        control = self.control
        if not hasattr(control, "ZoomFactor"):                    # не WebView2
            return
        core = control.CoreWebView2
        if core is None:                                          # ещё создаётся: повторим позже
            return
        self._applied = True
        core.Settings.AreBrowserAcceleratorKeysEnabled = True     # Ctrl +/−/0, Ctrl+F, F5, Ctrl+P
        core.Settings.AreDefaultContextMenusEnabled = True        # копировать, вставить, сохранить картинку
        control.ZoomFactor = read_zoom(self.zoom_file)
        control.ZoomFactorChanged += self._guarded(self._zoom_changed)
        control.KeyDown += self._guarded(self._key_down)
        control.NavigationStarting += self._guarded(self._navigating)
        core.ContextMenuRequested += self._guarded(self._context_menu)

    def _zoom_changed(self, sender, args) -> None:
        write_zoom(self.zoom_file, self.control.ZoomFactor)

    def _navigating(self, sender, args) -> None:
        """«Назад» (Alt+←, кнопка мыши, меню) не должно возвращать из программы на окно запуска."""
        uri = str(args.Uri)
        if uri.startswith("http://127.0.0.1:"):
            self._program_opened = True
        elif self._program_opened and uri.startswith(("data:", "about:")):
            args.Cancel = True

    def _context_menu(self, sender, args) -> None:
        """«Открыть в новом окне» увело бы в обычный браузер, а без cookie программы там ошибка 403."""
        items = args.MenuItems
        for index in range(items.Count - 1, -1, -1):
            if "InNew" in str(items[index].Name):
                items.RemoveAt(index)

    def _key_down(self, sender, args) -> None:
        """F11 и Ctrl+W есть у окна Edge, а у WebView2 их выполняет само приложение."""
        key = args.KeyCode.ToString()
        if key == "F11" and not (args.Control or args.Alt or args.Shift):
            action = self.window.toggle_fullscreen
        elif key == "W" and args.Control and not (args.Alt or args.Shift):
            action = self.window.destroy               # закрытие идёт обычным путём, с вопросом
        else:
            return
        args.Handled = True
        threading.Thread(target=action, daemon=True).start()   # не закрывать элемент из его же события
