# -*- coding: utf-8 -*-
"""Общие мелочи: журнал (в консоль или в окно задач приложения), отмена задачи, безопасное ожидание потоков."""
from __future__ import annotations

import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor


class JobCancelled(Exception):
    """Пользователь нажал «Остановить» в окне задач."""


_sink = None                              # куда писать журнал; None — в консоль
_cancel: threading.Event | None = None    # флаг отмены текущей задачи


def set_sink(fn) -> None:
    global _sink
    _sink = fn


def set_cancel(ev: threading.Event | None) -> None:
    global _cancel
    _cancel = ev


def check_cancel() -> None:
    ev = _cancel
    if ev is not None and ev.is_set():
        raise JobCancelled()


def log(*a) -> None:
    """Строка журнала: одной записью, чтобы потоки не перемешивали вывод. Заодно проверяет отмену."""
    msg = " ".join(str(x) for x in a)
    check_cancel()
    sink = _sink
    if sink is not None:
        sink(msg)
        return
    try:
        sys.stdout.write(msg + "\n")
        sys.stdout.flush()
    except Exception:
        pass


class Pool:
    """ThreadPoolExecutor, который не ждёт зависшие запросы при выходе (Ctrl+C / «Остановить» сразу выводят из работы)."""

    def __init__(self, workers: int):
        self.ex = ThreadPoolExecutor(max_workers=max(1, workers))

    def __enter__(self) -> ThreadPoolExecutor:
        return self.ex

    def __exit__(self, *exc) -> None:
        self.ex.shutdown(wait=False, cancel_futures=True)


def _suspended(ev):
    """Временно снимает флаг отмены (возвращает прежний, чтобы восстановить)."""
    set_cancel(None)
    return ev


def iter_done(futures: list[Future], shield: bool = False):
    """Отдаёт завершённые задачи по мере готовности. Ждёт через time.sleep, а не через блокировку: на Windows
    блокировка не прерывается Ctrl+C. Заодно проверяет отмену задачи.

    shield=True — пока потребитель обрабатывает (сохраняет) очередной результат, отмена не срабатывает: иначе log()
    в его цикле бросил бы JobCancelled посреди сохранения. При отмене уже готовые результаты отдаются в любом случае."""
    pending = list(futures)
    while pending:
        try:
            check_cancel()
        except JobCancelled:
            # «Остановить»: ответы, которые уже получены от модели, не выбрасываем — отдаём их потребителю на сохранение
            # и только потом прерываем работу. Пока он их обрабатывает, отмену приостанавливаем: иначе log() в его цикле
            # сразу бросит JobCancelled и сохранится лишь одна запись.
            ready = [f for f in pending if f.done() and not f.cancelled()]
            prev = _suspended(_cancel)
            try:
                for f in ready:
                    yield f
            finally:
                set_cancel(prev)
            raise
        ready = [f for f in pending if f.done()]
        if not ready:
            time.sleep(0.15)
            continue
        for f in ready:
            pending.remove(f)
            if shield:
                prev = _suspended(_cancel)
                try:
                    yield f
                finally:
                    set_cancel(prev)
            else:
                yield f
