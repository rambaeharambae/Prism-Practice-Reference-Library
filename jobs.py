# -*- coding: utf-8 -*-
"""Фоновые задачи приложения: импорт, разметка, перевод, конспекты…

Каждая задача — та же «команда», что раньше вводилась в консоли (import_book.run_argv), только запущенная в потоке,
с журналом, прогрессом и кнопкой «Остановить». Задачи идут по одной, в порядке очереди: так LM Studio не перегружается
и два процесса не пишут в базу одновременно.
"""
from __future__ import annotations

import contextlib
import io
import queue
import re
import threading
import time
import traceback
from dataclasses import dataclass, field

import util
import log_i18n

_PROGRESS_RE = re.compile(r"(?:\[|…)\s*(\d+)\s*/\s*(\d+)")
MAX_LOG_LINES = 6000


def progress_from_line(line: str) -> float | None:
    """«[3/12] …» или «…20/51 страниц» → 0.25 / 0.39. Нет числа — None."""
    m = _PROGRESS_RE.search(line or "")
    if not m:
        return None
    done, total = int(m.group(1)), int(m.group(2))
    if total <= 0 or done > total:
        return None
    return done / total


@dataclass
class Job:
    id: int
    kind: str
    title: str
    argv: list[str]
    locale: str = "ru"
    status: str = "queued"            # queued / running / done / error / cancelled
    log: list[str] = field(default_factory=list)
    created: float = field(default_factory=time.time)
    started: float = 0.0
    finished: float = 0.0
    progress: float | None = None
    stage: str = ""
    error: str = ""
    cancel_ev: threading.Event = field(default_factory=threading.Event)
    dropped: int = 0                  # сколько старых строк журнала отброшено

    def add(self, line: str) -> None:
        for ln in str(line).split("\n"):
            if not ln.strip() and not self.log:
                continue
            localized = log_i18n.localize_line(ln, self.locale)
            self.log.append(localized)
            if localized.strip():
                self.stage = localized.strip()[:160]
            p = progress_from_line(ln)
            if p is not None:
                self.progress = p
        if len(self.log) > MAX_LOG_LINES:
            cut = len(self.log) - MAX_LOG_LINES
            del self.log[:cut]
            self.dropped += cut

    def to_dict(self, since: int | None = None) -> dict:
        d = {"id": self.id, "kind": self.kind, "title": self.title, "status": self.status, "progress": self.progress,
             "stage": self.stage, "error": self.error, "created": self.created, "started": self.started,
             "finished": self.finished, "n": self.dropped + len(self.log)}
        if since is not None:
            start = max(0, since - self.dropped)
            d["lines"] = self.log[start:]
            d["from"] = self.dropped + start
        return d


class JobManager:
    def __init__(self, runner):
        """runner(argv) -> int: выполняет команду (import_book.run_argv). Исключения превращаются в статус задачи."""
        self.runner = runner
        self.jobs: dict[int, Job] = {}
        self.order: list[int] = []
        self._next = 1
        self._q: queue.Queue[Job] = queue.Queue()
        self._lock = threading.Lock()
        self.current: Job | None = None
        threading.Thread(target=self._loop, daemon=True, name="jobs").start()

    # ---------------------------------------------------------------- API
    def submit(self, kind: str, title: str, argv: list[str], locale: str = "ru") -> Job:
        locale = locale if locale in ("ru", "en", "zh") else "ru"
        title = log_i18n.localize_title(title, locale)
        with self._lock:
            job = Job(self._next, kind, title, argv, locale=locale)
            self._next += 1
            self.jobs[job.id] = job
            self.order.append(job.id)
            if len(self.order) > 60:                       # история в памяти ограничена
                for old in list(self.order):
                    j = self.jobs[old]
                    if j.status in ("done", "error", "cancelled") and len(self.order) > 60:
                        self.order.remove(old)
                        del self.jobs[old]
        job.add(f"В очереди: {title}")
        self._q.put(job)
        return job

    def cancel(self, job_id: int) -> bool:
        job = self.jobs.get(job_id)
        if job is None or job.status in ("done", "error", "cancelled"):
            return False
        job.cancel_ev.set()
        if job.status == "queued":
            job.status = "cancelled"
            job.finished = time.time()
            job.add("Отменено до запуска.")
        return True

    def list(self) -> list[dict]:
        return [self.jobs[i].to_dict() for i in reversed(self.order) if i in self.jobs]

    def get(self, job_id: int, since: int | None = 0) -> dict | None:
        job = self.jobs.get(job_id)
        return job.to_dict(since) if job else None

    def busy(self) -> bool:
        return any(j.status in ("queued", "running") for j in self.jobs.values())

    def clear_finished(self) -> None:
        with self._lock:
            for i in list(self.order):
                if self.jobs[i].status in ("done", "error", "cancelled"):
                    self.order.remove(i)
                    del self.jobs[i]

    # ------------------------------------------------------------- рабочий поток
    def _loop(self) -> None:
        while True:
            job = self._q.get()
            if job.status == "cancelled":
                continue
            try:
                self._run(job)
            except Exception as e:                          # noqa: BLE001
                # Сбой в самой обвязке задачи (не в runner) не должен навсегда останавливать очередь.
                if job.status == "running":
                    job.status = "error"
                    job.error = f"{type(e).__name__}: {e}"[:300]
                job.finished = job.finished or time.time()
                util.set_sink(None)
                util.set_cancel(None)
                self.current = None

    def _run(self, job: Job) -> None:
        job.status = "running"
        job.started = time.time()
        self.current = job
        util.set_sink(job.add)
        util.set_cancel(job.cancel_ev)
        err_buf = io.StringIO()
        try:
            with contextlib.redirect_stderr(err_buf):
                rc = self.runner(job.argv)
            job.status = "done" if not rc else "error"
            if rc:
                job.error = log_i18n.localize_line(f"код завершения {rc}", job.locale)
        except util.JobCancelled:
            job.status = "cancelled"
            job.add("Остановлено пользователем. Всё, что уже сохранено, остаётся в библиотеке.")
        except SystemExit as e:                          # ap.error(), «Файл не найден» и т.п.
            msg = (err_buf.getvalue().strip().splitlines() or [""])[-1] or (str(e.code) if e.code not in (None, 0) else "")
            if e.code in (None, 0):
                job.status = "done"
            else:
                job.status = "error"
                job.error = log_i18n.localize_line(msg or "ошибка запуска", job.locale)
                job.add(f"Ошибка: {msg or 'ошибка запуска'}")
        except Exception as e:                          # noqa: BLE001
            job.status = "error"
            raw_error = f"{type(e).__name__}: {e}"[:300]
            job.error = log_i18n.localize_line(raw_error, job.locale)
            job.add("Ошибка: " + raw_error)
            for ln in traceback.format_exc().strip().splitlines()[-8:]:
                job.add("   " + ln)
        finally:
            util.set_sink(None)
            util.set_cancel(None)
            job.finished = time.time()
            job.progress = 1.0 if job.status == "done" else job.progress
            if job.status == "done":
                job.add("Готово.")
            self.current = None
