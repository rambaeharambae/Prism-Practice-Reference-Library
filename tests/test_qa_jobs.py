# -*- coding: utf-8 -*-
"""QA: фоновые задачи (E-01, E-02, S-05, B-07, PERF-03) и util."""
from __future__ import annotations

import sys
import threading
import time
from unittest.mock import patch

import pytest

import jobs
import util
from jobs import Job, JobManager, progress_from_line


def wait(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.01)
    return False


def finished(job):
    return job.status in ("done", "error", "cancelled")


@pytest.fixture()
def jm():
    made = []

    def make(runner):
        m = JobManager(runner)
        made.append(m)
        return m

    yield make


# --------------------------------------------------------------------------- B-07: прогресс
@pytest.mark.parametrize("line,expected", [
    ("[3/12] страница", 0.25), ("[12/12]", 1.0), ("…20/51 страниц", 20 / 51), ("[ 1 / 4 ]", 0.25),
    ("[0/0]", None), ("[5/3]", None), ("[0/5]", 0.0), ("без числа", None), ("", None), (None, None),
    ("20/51 без префикса", None), ("[a/b]", None),
])
def test_progress_from_line(line, expected):
    got = progress_from_line(line)
    assert (got is None and expected is None) or got == pytest.approx(expected)


# --------------------------------------------------------------------------- Job
def test_job_add_splits_lines_skips_leading_blanks_and_tracks_stage_and_progress():
    j = Job(1, "k", "t", [])
    j.add("\n\n")
    assert j.log == []
    j.add("первая\n[2/4] вторая\n")
    assert j.log[:2] == ["первая", "[2/4] вторая"]
    assert j.progress == 0.5 and j.stage == "[2/4] вторая"


def test_job_log_is_capped_and_since_offsets_stay_consistent():
    j = Job(1, "k", "t", [])
    for i in range(jobs.MAX_LOG_LINES + 100):
        j.add(f"line {i}")
    assert len(j.log) == jobs.MAX_LOG_LINES and j.dropped == 100
    d = j.to_dict(since=0)
    assert d["n"] == jobs.MAX_LOG_LINES + 100 and d["from"] == 100 and d["lines"][0] == "line 100"
    d = j.to_dict(since=jobs.MAX_LOG_LINES + 90)
    assert d["lines"] == [f"line {i}" for i in range(jobs.MAX_LOG_LINES + 90, jobs.MAX_LOG_LINES + 100)] and d["from"] == jobs.MAX_LOG_LINES + 90
    assert j.to_dict(since=10**9)["lines"] == [] and "lines" not in j.to_dict()
    assert j.to_dict(since=-5)["from"] == 100


def test_job_add_localizes_known_lines_and_keeps_unknown_text_verbatim():
    j = Job(1, "k", "t", [], locale="en")
    j.add("Готово.")
    j.add("Совершенно произвольная пользовательская строка 123")
    assert j.log[0] != "Готово." and j.log[1] == "Совершенно произвольная пользовательская строка 123"


# --------------------------------------------------------------------------- E-01: статусы
def test_successful_job_is_done_with_full_progress_and_final_line(jm):
    m = jm(lambda argv: 0)
    j = m.submit("x", "title", ["a"])
    assert wait(lambda: finished(j))
    assert j.status == "done" and j.progress == 1.0 and j.log[-1] == "Готово." and j.error == ""
    assert j.started <= j.finished and not m.busy() and m.current is None


def test_runner_returning_none_counts_as_success(jm):
    m = jm(lambda argv: None)
    j = m.submit("x", "t", [])
    assert wait(lambda: finished(j)) and j.status == "done"


def test_nonzero_return_code_marks_error_with_code_in_message(jm):
    m = jm(lambda argv: 3)
    j = m.submit("x", "t", [])
    assert wait(lambda: finished(j))
    assert j.status == "error" and "3" in j.error and j.progress is None and j.log[-1] != "Готово."


def test_exception_in_runner_becomes_error_with_traceback_tail(jm):
    def boom(argv):
        raise RuntimeError("модель недоступна")

    m = jm(boom)
    j = m.submit("x", "t", [])
    assert wait(lambda: finished(j))
    assert j.status == "error" and j.error == "RuntimeError: модель недоступна"
    assert any(ln.startswith("Ошибка: RuntimeError") for ln in j.log) and any("boom" in ln for ln in j.log)


def test_very_long_exception_message_is_truncated_in_error_field(jm):
    def boom(argv):
        raise ValueError("x" * 5000)

    m = jm(boom)
    j = m.submit("x", "t", [])
    assert wait(lambda: finished(j)) and len(j.error) <= 300


@pytest.mark.parametrize("code,status", [(0, "done"), (None, "done"), (2, "error"), ("Файл не найден", "error")])
def test_system_exit_is_mapped_to_job_status(jm, code, status):
    def runner(argv):
        print("import_book.py: error: bad", file=sys.stderr)
        raise SystemExit(code)

    m = jm(runner)
    j = m.submit("x", "t", [])
    assert wait(lambda: finished(j))
    assert j.status == status
    if status == "error":
        assert "bad" in j.error or j.error


def test_next_job_still_runs_after_a_failed_one(jm):
    calls = []

    def runner(argv):
        calls.append(argv[0])
        if argv[0] == "bad":
            raise RuntimeError("x")
        return 0

    m = jm(runner)
    a, b = m.submit("x", "t", ["bad"]), m.submit("x", "t", ["good"])
    assert wait(lambda: finished(b))
    assert (a.status, b.status) == ("error", "done") and calls == ["bad", "good"]


def test_worker_thread_survives_failure_in_post_processing(jm):
    """Сбой при локализации финальной строки не должен навсегда останавливать очередь."""
    m = jm(lambda argv: 0)
    real = jobs.log_i18n.localize_line

    def flaky(line, lang):
        if line == "Готово." and flaky.first:
            flaky.first = False
            raise RuntimeError("сбой локализации")
        return real(line, lang)

    flaky.first = True
    with patch.object(jobs.log_i18n, "localize_line", flaky):
        a = m.submit("x", "t", [])
        wait(lambda: not m.busy() or finished(a), 2.0)
        b = m.submit("x", "t", [])
        assert wait(lambda: finished(b), 3.0), "очередь остановилась после исключения в _run"
    assert b.status == "done"
    assert a.status in ("done", "error") and not m.busy()


# --------------------------------------------------------------------------- E-02 / S-05: отмена и очередь
def test_cancel_running_job_stops_at_next_log_call(jm):
    started = threading.Event()

    def runner(argv):
        started.set()
        for i in range(10_000):
            util.log(f"[{i}/10000] work")
            time.sleep(0.002)
        return 0

    m = jm(runner)
    j = m.submit("x", "t", [])
    assert started.wait(3)
    assert m.cancel(j.id) is True
    assert wait(lambda: finished(j))
    assert j.status == "cancelled" and "Остановлено" in j.log[-1] and j.progress != 1.0
    assert m.cancel(j.id) is False                      # повторная отмена завершённой задачи


def test_cancel_queued_job_never_calls_runner(jm):
    gate, ran = threading.Event(), []

    def runner(argv):
        ran.append(argv[0])
        gate.wait(5)
        return 0

    m = jm(runner)
    a, b = m.submit("x", "t", ["a"]), m.submit("x", "t", ["b"])
    assert wait(lambda: a.status == "running")
    assert m.cancel(b.id) is True and b.status == "cancelled" and b.log[-1] == "Отменено до запуска."
    gate.set()
    assert wait(lambda: finished(a))
    time.sleep(0.1)
    assert ran == ["a"] and b.status == "cancelled"


def test_cancel_unknown_job_returns_false(jm):
    assert jm(lambda a: 0).cancel(12345) is False


def test_jobs_run_strictly_one_at_a_time_in_submission_order(jm):
    state = {"now": 0, "max": 0, "order": []}
    lock = threading.Lock()

    def runner(argv):
        with lock:
            state["now"] += 1
            state["max"] = max(state["max"], state["now"])
            state["order"].append(argv[0])
        time.sleep(0.01)
        with lock:
            state["now"] -= 1
        return 0

    m = jm(runner)
    submitted = [m.submit("x", "t", [str(i)]) for i in range(8)]
    assert wait(lambda: all(finished(j) for j in submitted))
    assert state["max"] == 1 and state["order"] == [str(i) for i in range(8)]


def test_busy_reflects_queued_and_running_jobs(jm):
    gate = threading.Event()
    m = jm(lambda argv: (gate.wait(5), 0)[-1])
    assert not m.busy()
    j = m.submit("x", "t", [])
    assert m.busy()
    gate.set()
    assert wait(lambda: finished(j)) and not m.busy()


def test_sink_and_cancel_flag_are_reset_after_job(jm, capsys):
    m = jm(lambda argv: (util.log("внутри задачи"), 0)[-1])
    j = m.submit("x", "t", [])
    assert wait(lambda: finished(j))
    assert "внутри задачи" in j.log
    util.log("после задачи")
    assert "после задачи" in capsys.readouterr().out
    util.check_cancel()                                    # флаг отмены не «залип»


# --------------------------------------------------------------------------- PERF-03: память
def test_finished_history_is_capped_at_60_jobs(jm):
    m = jm(lambda argv: 0)
    for _ in range(75):
        j = m.submit("x", "t", [])
        assert wait(lambda: finished(j))
    assert len(m.jobs) == len(m.order) == 60
    assert min(m.jobs) == 16 and max(m.jobs) == 75


def test_active_jobs_are_never_dropped_by_history_cap(jm):
    gate = threading.Event()
    m = jm(lambda argv: (gate.wait(10), 0)[-1])
    js = [m.submit("x", "t", []) for _ in range(70)]
    assert len(m.jobs) == 70                                # все активны → ничего не вытеснено
    gate.set()
    assert wait(lambda: all(finished(j) for j in js), 10)


def test_clear_finished_keeps_active_jobs(jm):
    gate = threading.Event()
    m = jm(lambda argv: (gate.wait(5), 0)[-1] if argv and argv[0] == "slow" else 0)
    quick = m.submit("x", "t", [])
    assert wait(lambda: finished(quick))
    slow = m.submit("x", "t", ["slow"])
    queued = m.submit("x", "t", ["slow"])
    assert wait(lambda: slow.status == "running")
    m.clear_finished()
    assert set(m.jobs) == {slow.id, queued.id} and [d["id"] for d in m.list()] == [queued.id, slow.id]
    gate.set()


def test_title_is_localized_on_submit_and_unknown_locale_falls_back_to_ru(jm):
    m = jm(lambda a: 0)
    j = m.submit("x", "HTML-отчёт для обмена", [], locale="fr")
    assert j.locale == "ru" and j.title == "HTML-отчёт для обмена"
    j2 = m.submit("x", "HTML-отчёт для обмена", [], locale="en")
    assert j2.title != "HTML-отчёт для обмена"


# --------------------------------------------------------------------------- util
def test_util_log_joins_arguments_and_goes_to_console_without_sink(capsys):
    util.set_sink(None)
    util.log("a", 1, None)
    assert capsys.readouterr().out == "a 1 None\n"


def test_util_log_survives_broken_stdout():
    class Broken:
        def write(self, s):
            raise OSError("closed")

        def flush(self):
            pass

    util.set_sink(None)
    with patch.object(sys, "stdout", Broken()):
        util.log("x")                                       # не должно бросать


def test_util_log_raises_job_cancelled_when_flag_is_set():
    ev = threading.Event()
    util.set_cancel(ev)
    try:
        util.log("ok")
        ev.set()
        with pytest.raises(util.JobCancelled):
            util.log("stop")
    finally:
        util.set_cancel(None)


def test_iter_done_yields_each_future_once_and_honours_cancel():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex:
        futs = [ex.submit(lambda i=i: i, ) for i in range(5)]
        assert sorted(f.result() for f in util.iter_done(futs)) == [0, 1, 2, 3, 4]
    ev = threading.Event()
    ev.set()
    util.set_cancel(ev)
    try:
        from concurrent.futures import Future
        with pytest.raises(util.JobCancelled):
            list(util.iter_done([Future()]))
    finally:
        util.set_cancel(None)


def test_pool_does_not_block_on_hung_tasks_at_exit():
    gate = threading.Event()
    t0 = time.time()
    with util.Pool(2) as ex:
        ex.submit(gate.wait, 5)
    assert time.time() - t0 < 1.0
    gate.set()


# --------------------------------------------------------------------------- решение владельца: отмена сохраняет полученное
def test_iter_done_on_cancel_hands_over_finished_results_then_raises_and_restores_the_flag():
    from concurrent.futures import ThreadPoolExecutor
    ev, got = threading.Event(), []
    util.set_cancel(ev)
    blocker = threading.Event()
    try:
        with ThreadPoolExecutor(2) as ex:
            finished_futs = [ex.submit(lambda i=i: i) for i in range(3)]
            for f in finished_futs:
                f.result()
            slow = ex.submit(blocker.wait, 5)                       # ещё работает
            ev.set()
            with pytest.raises(util.JobCancelled):
                for f in util.iter_done(finished_futs + [slow]):
                    util.log("сохраняю результат")                 # в момент сохранения отмена не срабатывает
                    got.append(f.result())
            assert util._cancel is ev                               # флаг вернулся на место
    finally:
        blocker.set()
        util.set_cancel(None)
    assert sorted(got) == [0, 1, 2]


def test_iter_done_shield_protects_the_consumer_from_cancel_while_it_saves():
    from concurrent.futures import ThreadPoolExecutor
    ev = threading.Event()
    util.set_cancel(ev)
    try:
        with ThreadPoolExecutor(2) as ex:
            futs = [ex.submit(lambda i=i: i) for i in range(3)]
            for f in futs:
                f.result()
            saved = []
            for f in util.iter_done(futs, shield=True):
                ev.set()                                            # «Остановить» нажали посреди сохранения
                util.log("запись в БД")                             # не прерывается
                saved.append(f.result())
            assert sorted(saved) == [0, 1, 2] and util._cancel is ev
            ev.clear()
            futs2 = [ex.submit(lambda: 1), ex.submit(lambda: 2)]
            for f in futs2:
                f.result()
            with pytest.raises(util.JobCancelled):                  # без shield отмена по-прежнему прерывает цикл
                for f in util.iter_done(futs2):
                    ev.set()
                    util.log("без защиты")
    finally:
        util.set_cancel(None)


def test_iter_done_without_cancel_behaves_as_before_for_both_modes():
    from concurrent.futures import ThreadPoolExecutor
    util.set_cancel(None)
    with ThreadPoolExecutor(2) as ex:
        for shield in (False, True):
            futs = [ex.submit(lambda i=i: i * 2) for i in range(5)]
            assert sorted(f.result() for f in util.iter_done(futs, shield=shield)) == [0, 2, 4, 6, 8]
    assert list(util.iter_done([])) == []
