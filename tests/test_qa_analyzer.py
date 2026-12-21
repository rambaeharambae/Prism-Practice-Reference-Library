# -*- coding: utf-8 -*-
"""QA: цикл разметки analyzer.analyze_book на поддельной модели (F-10, E-02, E-03, S-01)."""
from __future__ import annotations

import random
import threading
import time
from types import SimpleNamespace

import pytest
from PIL import Image

import analyzer
import imagestats
import library_db as db
import taxonomy as tx
import util
from conftest import add_book
from lmstudio_client import LMStudioError, LMStudioUnavailable


def noisy(path, seed, size=(160, 160)):
    path.parent.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(seed)
    im = Image.new("RGB", size)
    px = im.load()
    for x in range(size[0]):
        for y in range(size[1]):
            px[x, y] = (rnd.randrange(256), (x * seed) % 256, (y * 7) % 256)
    im.save(path, "JPEG")
    return im


def add_real(conn, lib, iid, seed, page=None, book_id=1, **extra):
    rel = f"images/{book_id}/{iid}.jpg"
    im = noisy(lib / rel, seed)
    cols = {"id": iid, "book_id": book_id, "page": page or iid, "file": rel, "w": 160, "h": 160, "bbox": f"b{iid}",
            "phash": imagestats.dhash(im), "caption": f"Figure {iid}", "section_path": "Chapter", "context": "text near picture",
            "analyzed": 0, "usable": 1}
    cols.update(extra)
    conn.execute(f"INSERT INTO images({','.join(cols)}) VALUES({','.join('?' * len(cols))})", list(cols.values()))


class FakeClient:
    model = "fake-vlm"
    model_type = "vlm"

    def __init__(self, answer=None, fail=None, on_call=None):
        self.answer = answer or {"subject": "nose", "topics": ["proportions"], "kind": "diagram", "confidence": 1.0,
                                 "description": "nose in profile", "usable": True}
        self.fail = fail or {}
        self.on_call = on_call
        self.calls = []
        self.completed = []
        self._lock = threading.Lock()

    def ensure_model(self):
        return self.model

    def require_vision(self):
        pass

    def chat_json_ex(self, system, user_text, image=None, schema=None, max_tokens=900, image_side=None, extra=None):
        with self._lock:
            self.calls.append(user_text)
            n = len(self.calls)
        if self.on_call:
            self.on_call(n)
        for marker, exc in self.fail.items():
            if marker in user_text:
                raise exc
        ans = self.answer(user_text) if callable(self.answer) else dict(self.answer)
        with self._lock:
            self.completed.append(n)
        return ans, {"seconds": 0.01, "prompt_tokens": 100, "completion_tokens": 20, "retries": 0}


def make_args(lib, **kw):
    base = dict(level=2, image_side=0, workers=2, text_lang="ru", out=str(lib), limit=0, no_dedupe=False,
                no_prefilter=False, only_domain="", only_subject="", only_usable=False, reanalyze_below=None)
    base.update(kw)
    return SimpleNamespace(**base)


@pytest.fixture()
def env(tmp_path):
    lib = tmp_path / "lib"
    (lib / "images").mkdir(parents=True)
    conn = db.connect(lib / "library.db")
    add_book(conn, 1, "Book")
    yield conn, lib
    conn.close()


def run(conn, lib, client, first=0, last=99, **kw):
    book = conn.execute("SELECT * FROM books WHERE id=1").fetchone()
    return analyzer.analyze_book(conn, client, book, make_args(lib, **kw), first, last)


def row(conn, iid):
    return conn.execute("SELECT * FROM images WHERE id=?", (iid,)).fetchone()


# --------------------------------------------------------------------------- happy path
def test_analysis_saves_normalized_tags_with_source_level_and_calibrated_confidence(env):
    conn, lib = env
    for i in (1, 2, 3):
        add_real(conn, lib, i, seed=i * 11)
    conn.commit()
    client = FakeClient()
    assert run(conn, lib, client) is True and len(client.calls) == 3
    for i in (1, 2, 3):
        r = row(conn, i)
        assert (r["subject"], r["topic"], r["kind"], r["tags_source"], r["analyzed"], r["analysis_level"]) == ("nose", "proportions", "diagram", "llm", 1, 2)
        assert r["tax_ver"] == tx.TAXONOMY_VERSION and r["error"] is None and 0 < r["confidence"] <= 0.9      # модель сказала 1.0
        assert r["domain"] == tx.SUBJECT_DOMAIN["nose"]
        assert ("subject", "nose") in {(f, v) for f, v in conn.execute("SELECT facet,value FROM image_tags WHERE image_id=?", (i,))}


def test_prompt_contains_caption_and_section_context_of_the_image(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=3, caption="Figure 7. Unique-caption-xyz", section_path="Unique-section-abc")
    conn.commit()
    client = FakeClient()
    run(conn, lib, client)
    assert "Unique-caption-xyz" in client.calls[0] and "Unique-section-abc" in client.calls[0]


def test_second_run_is_a_noop_and_never_calls_the_model(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=5); add_real(conn, lib, 2, seed=6)
    conn.commit()
    run(conn, lib, FakeClient())
    again = FakeClient()
    assert run(conn, lib, again) is True and again.calls == []


def test_higher_level_reanalyzes_images_done_at_lower_level(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=5)
    conn.commit()
    run(conn, lib, FakeClient(), level=1)
    assert row(conn, 1)["analysis_level"] == 1
    client = FakeClient()
    run(conn, lib, client, level=3)
    assert len(client.calls) == 1 and row(conn, 1)["analysis_level"] == 3
    again = FakeClient()
    run(conn, lib, again, level=1)                               # понижать уровень не нужно
    assert again.calls == [] and row(conn, 1)["analysis_level"] == 3


# --------------------------------------------------------------------------- ручные правки и фильтры
def test_manually_reviewed_images_are_never_overwritten_by_the_model(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=5); add_real(conn, lib, 2, seed=6)
    conn.commit()
    db.apply_image_edit(conn, 1, {"subject": "hands", "kind": "study_sketch"})
    conn.commit()
    client = FakeClient()
    run(conn, lib, client, reanalyze_below=1.0, level=3)
    assert len(client.calls) == 1
    r = row(conn, 1)
    assert (r["subject"], r["kind"], r["tags_source"], r["reviewed"]) == ("hands", "study_sketch", "manual", 1)


def _six_images(conn, lib):
    for i in range(1, 7):
        add_real(conn, lib, i, seed=i * 3, usable=0 if i == 2 else 1)
    conn.commit()


def test_limit_restricts_number_of_images_sent_to_the_model(env):
    conn, lib = env
    _six_images(conn, lib)
    c = FakeClient()
    run(conn, lib, c, limit=2)
    assert len(c.calls) == 2 and [row(conn, i)["analyzed"] for i in range(1, 7)] == [1, 1, 0, 0, 0, 0]


def test_page_range_is_zero_based_inclusive_and_limits_analysis(env):
    conn, lib = env
    _six_images(conn, lib)
    c = FakeClient()
    run(conn, lib, c, first=3, last=4)                           # страницы 4–5
    assert [row(conn, i)["analyzed"] for i in range(1, 7)] == [0, 0, 0, 1, 1, 0] and len(c.calls) == 2


def test_only_usable_skips_images_marked_unusable(env):
    conn, lib = env
    _six_images(conn, lib)
    c = FakeClient()
    run(conn, lib, c, only_usable=True)
    assert len(c.calls) == 5 and row(conn, 2)["analyzed"] == 0


def test_only_subject_filter_selects_by_existing_tags(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=1, subject="nose"); add_real(conn, lib, 2, seed=2, subject="hands")
    conn.commit()
    db.rebuild_tags(conn, 1); db.rebuild_tags(conn, 2)
    conn.commit()
    c = FakeClient()
    run(conn, lib, c, only_subject="hands")
    assert len(c.calls) == 1 and row(conn, 2)["analyzed"] == 1 and row(conn, 1)["analyzed"] == 0


def test_only_subject_value_with_sql_metacharacters_is_parametrized(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=1); conn.commit()
    c = FakeClient()
    run(conn, lib, c, only_subject="x') OR 1=1 --")
    assert c.calls == [] and conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 1


# --------------------------------------------------------------------------- локальный отсев
def test_trivial_images_are_tagged_by_rules_without_calling_the_model(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=1, w=30, h=30)                    # tiny
    add_real(conn, lib, 2, seed=2, w=2000, h=100)                 # line
    Image.new("RGB", (160, 160), (250, 250, 250)).save(lib / "images" / "1" / "3.jpg")
    conn.execute("INSERT INTO images(id,book_id,page,file,w,h,bbox,phash,analyzed,usable) VALUES(3,1,3,'images/1/3.jpg',160,160,'b3','ffff0000ffff0000',0,1)")
    add_real(conn, lib, 4, seed=4)
    conn.commit()
    c = FakeClient()
    run(conn, lib, c)
    assert len(c.calls) == 1
    for i in (1, 2, 3):
        r = row(conn, i)
        assert (r["kind"], r["usable"], r["tags_source"]) == ("decorative", 0, "rule")
    assert row(conn, 4)["tags_source"] == "llm"


def test_no_prefilter_sends_everything_to_the_model(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=1, w=30, h=30)
    conn.commit()
    c = FakeClient()
    run(conn, lib, c, no_prefilter=True)
    assert len(c.calls) == 1


def test_near_identical_images_share_one_model_call_and_copy_tags(env):
    conn, lib = env
    im = noisy(lib / "images" / "1" / "1.jpg", 9)
    for i in (1, 2, 3):
        add_real(conn, lib, i, seed=9, phash=imagestats.dhash(im))
    add_real(conn, lib, 4, seed=77)
    conn.commit()
    c = FakeClient()
    run(conn, lib, c)
    assert len(c.calls) == 2                                      # оригинал + отдельная картинка
    sources = {i: row(conn, i)["tags_source"] for i in (1, 2, 3, 4)}
    assert sorted(sources.values()) == ["dup", "dup", "llm", "llm"]
    assert row(conn, 2)["subject"] == row(conn, 1)["subject"] == "nose"


def test_no_dedupe_asks_the_model_for_every_image(env):
    conn, lib = env
    im = noisy(lib / "images" / "1" / "1.jpg", 9)
    for i in (1, 2):
        add_real(conn, lib, i, seed=9, phash=imagestats.dhash(im))
    conn.commit()
    c = FakeClient()
    run(conn, lib, c, no_dedupe=True)
    assert len(c.calls) == 2


# --------------------------------------------------------------------------- E-03: ошибки модели
def test_model_error_on_one_image_is_recorded_and_others_continue(env):
    conn, lib = env
    for i in (1, 2, 3):
        add_real(conn, lib, i, seed=i * 13, caption=f"CAPTION-{i}")
    conn.commit()
    c = FakeClient(fail={"CAPTION-2": LMStudioError("модель вернула мусор")})
    assert run(conn, lib, c) is True
    assert (row(conn, 1)["analyzed"], row(conn, 3)["analyzed"]) == (1, 1)
    bad = row(conn, 2)
    assert bad["analyzed"] == 0 and "мусор" in bad["error"]
    c2 = FakeClient()
    run(conn, lib, c2)                                            # повторный запуск доделывает только ошибочную
    assert len(c2.calls) == 1 and row(conn, 2)["analyzed"] == 1 and row(conn, 2)["error"] is None


def test_unexpected_exception_type_is_recorded_not_raised(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=1); conn.commit()
    c = FakeClient(fail={"Figure 1": KeyError("boom")})
    assert run(conn, lib, c) is True
    assert "KeyError" in row(conn, 1)["error"]


def test_unavailable_server_stops_run_returns_false_and_keeps_progress(env):
    conn, lib = env
    for i in range(1, 7):
        add_real(conn, lib, i, seed=i * 5, caption=f"CAPTION-{i}")
    conn.commit()
    c = FakeClient(fail={"CAPTION-3": LMStudioUnavailable("LM Studio не отвечает")}, on_call=lambda n: None)
    result = run(conn, lib, c, workers=1)
    assert result is False
    done = [i for i in range(1, 7) if row(conn, i)["analyzed"]]
    assert done == [1, 2]                                         # то, что успели до отказа, сохранено
    assert all(row(conn, i)["error"] is None for i in range(1, 7))
    ok = FakeClient()
    assert run(conn, lib, ok) is True and len(ok.calls) == 4


@pytest.mark.parametrize("answer", [
    {}, {"subject": ["nose"], "topics": {"a": 1}, "difficulty": float("inf"), "confidence": "high", "keywords": 5},
    {"subject": "NOSE", "kind": 7, "medium": None, "usable": "no", "description": 12345},
    {"subject": "other", "also_shows": ["hands"], "expressions": ["fear", None, 3]},
])
def test_weird_model_answers_never_crash_the_loop(env, answer):
    conn, lib = env
    add_real(conn, lib, 1, seed=1); add_real(conn, lib, 2, seed=2)
    conn.commit()
    assert run(conn, lib, FakeClient(answer=answer)) is True
    for i in (1, 2):
        r = row(conn, i)
        assert r["analyzed"] == 1 and r["subject"] in tx.SUBJECTS and r["kind"] in tx.KINDS and 0 <= r["confidence"] <= 0.9


def test_confidence_is_lowered_when_description_contradicts_subject(env):
    conn, lib = env
    add_real(conn, lib, 1, seed=1); conn.commit()
    run(conn, lib, FakeClient(answer={"subject": "nose", "description": "a mountain landscape with trees", "confidence": 1.0}))
    assert row(conn, 1)["confidence"] <= 0.4


# --------------------------------------------------------------------------- E-02: отмена
def test_cancel_saves_every_model_answer_already_received_before_stopping(env, monkeypatch):
    """Решение владельца: «Остановить» не должно выбрасывать ответы, за которые модель уже отработала."""
    conn, lib = env
    for i in range(1, 9):
        add_real(conn, lib, i, seed=i * 7)
    conn.commit()
    gate, ev = threading.Event(), threading.Event()
    client = FakeClient(on_call=lambda n: gate.wait(10) if n > 4 else None)           # 1–4 отвечают сразу, 5-й «думает»
    real_save, saved = db.save_tags, []

    def save_and_cancel(*a, **kw):
        real_save(*a, **kw)
        saved.append(a[1])
        if len(saved) == 2:
            end = time.time() + 3
            while len(client.completed) < 4 and time.time() < end:                    # ответы 3 и 4 уже получены, но ещё не сохранены
                time.sleep(0.01)
            time.sleep(0.1)
            ev.set()                                                                    # «Остановить» нажато

    monkeypatch.setattr(analyzer.db, "save_tags", save_and_cancel)
    util.set_cancel(ev)
    try:
        with pytest.raises(util.JobCancelled):
            run(conn, lib, client, workers=1)
    finally:
        util.set_cancel(None)
        gate.set()
    assert sorted(saved) == [1, 2, 3, 4]                                                # раньше сохранялись только 1 и 2
    assert conn.execute("SELECT COUNT(*) FROM images WHERE analyzed=1").fetchone()[0] == 4
    monkeypatch.undo()
    rest = FakeClient()
    assert run(conn, lib, rest) is True and len(rest.calls) == 4                         # остальное доделывается без повторной работы


# --------------------------------------------------------------------------- вспомогательные функции
@pytest.mark.parametrize("w,h,expected", [(63, 500, "tiny"), (500, 63, "tiny"), (1000, 100, "line"), (100, 1000, "line"), (200, 200, None)])
def test_trivial_reason_size_rules(tmp_path, w, h, expected):
    noisy(tmp_path / "a.jpg", 3)
    assert analyzer.trivial_reason(tmp_path / "a.jpg", w, h) == expected


def test_trivial_reason_detects_blank_and_tolerates_unreadable_file(tmp_path):
    Image.new("RGB", (200, 200), (255, 255, 255)).save(tmp_path / "blank.png")
    (tmp_path / "bad.jpg").write_bytes(b"not an image")
    assert analyzer.trivial_reason(tmp_path / "blank.png", 200, 200) == "blank"
    assert analyzer.trivial_reason(tmp_path / "bad.jpg", 200, 200) is None
    assert analyzer.trivial_reason(tmp_path / "missing.jpg", 200, 200) is None


@pytest.mark.parametrize("conf,expected_max", [(0.99, 0.9), (0.5, 0.5), (0.0, 0.0)])
def test_calibrate_caps_self_reported_confidence(conf, expected_max):
    t = tx.normalize({"subject": "nose", "topics": ["proportions"], "kind": "diagram", "confidence": conf})
    g = tx.guess_tags("nose", "", "")
    assert analyzer.calibrate(t, g) == pytest.approx(expected_max)


def test_calibrate_penalises_unknown_subject_and_book_disagreement():
    unknown = tx.normalize({"confidence": 0.9})
    assert analyzer.calibrate(unknown, tx.guess_tags("", "", "")) <= 0.3
    nose = tx.normalize({"subject": "nose", "topics": ["proportions"], "kind": "diagram", "confidence": 0.9})
    other_domain = tx.guess_tags("Mountain landscape with trees and sky", "", "")
    assert other_domain["domain"] != "figure" and other_domain["confidence"] >= 0.3
    assert analyzer.calibrate(nose, other_domain) == pytest.approx(0.9 * 0.6, abs=0.01)
    same_domain = tx.guess_tags("Anatomy of the hand and fingers", "", "")        # та же область «Человек» — штрафа нет
    assert analyzer.calibrate(nose, same_domain) == 0.9
