# -*- coding: utf-8 -*-
"""QA: notes.py — конспекты по главам и темам (F-11, E-03, B-04, N-04)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import library_db as db
import notes
from conftest import add_book, add_image
from lmstudio_client import LMStudioError


# --------------------------------------------------------------------------- очистка текста
@pytest.mark.parametrize("raw,expected", [
    ("по-\nлучить результат", "получить результат"),
    ("слово\n42\nдальше", "слово\nдальше"),
    ("строка\r\nвторая\rтретья", "строка\nвторая\nтретья"),
    ("a   b\t\tc", "a b c"),
    ("a\n\n\n\n\nb", "a\n\nb"),
    ("  \n  текст  \n  ", "текст"),
    ("", ""), (None, ""),
    ("Рисунок 12 на странице\n2024 год", "Рисунок 12 на странице\n2024 год"),         # числа внутри строк не трогаем
    ("12345\nтекст", "12345\nтекст"),                                                    # 5 цифр — не номер страницы
])
def test_clean_text(raw, expected):
    assert notes._clean(raw) == expected


# --------------------------------------------------------------------------- куски
def test_make_chunks_single_chunk_when_everything_fits_and_markers_are_present():
    chunks = notes.make_chunks([(3, "первая"), (4, "вторая")], 10_000)
    assert chunks == ["[p. 3]\nпервая\n\n[p. 4]\nвторая\n\n"]


def test_make_chunks_splits_by_size_without_losing_pages():
    pages = [(i, "слово " * 100) for i in range(1, 21)]
    chunks = notes.make_chunks(pages, 2500)
    assert len(chunks) > 3
    joined = "".join(chunks)
    assert [f"[p. {i}]" in joined for i in range(1, 21)] == [True] * 20
    assert all(len(c) <= 2500 + notes.MAX_PAGE_CHARS for c in chunks)
    seen = [int(m) for c in chunks for m in __import__("re").findall(r"\[p\. (\d+)\]", c)]
    assert seen == list(range(1, 21))                        # порядок и отсутствие дублей


def test_make_chunks_truncates_huge_pages_caps_chunk_count_and_handles_empty_input():
    assert notes.make_chunks([], 1000) == []
    big = notes.make_chunks([(1, "я" * 50_000)], 100_000)
    assert len(big[0]) < notes.MAX_PAGE_CHARS + 40
    many = notes.make_chunks([(i, "x" * 500) for i in range(1, 400)], 600)
    assert len(many) == notes.MAX_CHUNKS


# --------------------------------------------------------------------------- бюджет контекста
class Ctx:
    def __init__(self, ctx):
        self.ctx = ctx

    def context_length(self):
        return self.ctx


@pytest.mark.parametrize("ctx,expected", [(4096, int((4096 - 2400) * 2.4)), (32768, int((32768 - 2400) * 2.4)), (2000, 3000), (None, notes.DEFAULT_BUDGET), (0, notes.DEFAULT_BUDGET)])
def test_budget_chars_from_context_length(ctx, expected):
    assert notes.budget_chars(Ctx(ctx), SimpleNamespace(notes_chars=None), log=lambda *_: None) == expected


def test_budget_chars_explicit_option_wins():
    assert notes.budget_chars(Ctx(4096), SimpleNamespace(notes_chars=9000), log=lambda *_: None) == 9000


# --------------------------------------------------------------------------- разбор ответа модели
def test_parse_limits_counts_and_strips_blank_items():
    res = {"points": [{"text": f" пункт {i} ", "pages": [i]} for i in range(15)] + [{"text": "  "}, "junk", None],
           "mistakes": [f"m{i}" for i in range(10)] + ["", "  "], "checklist": [f"c{i}" for i in range(12)]}
    out = notes._parse(res)
    assert len(out["points"]) == 10 and out["points"][0] == {"text": "пункт 0", "pages": [0]}
    assert len(out["mistakes"]) == 6 and len(out["checklist"]) == 7


@pytest.mark.parametrize("res", [
    {}, {"points": None}, {"points": "text"}, {"points": [{"text": "a", "pages": 5}]}, {"points": [{"text": "a", "pages": "3-5"}]},
    {"points": [{"text": "a", "pages": ["²", "x", "٣", None, 4.5, "7"]}]}, {"points": [{"text": 5, "pages": [1]}]},
    {"mistakes": 5}, {"checklist": "one"}, {"mistakes": {"a": 1}},
])
def test_parse_tolerates_wrong_json_types_from_the_model(res):
    out = notes._parse(res)
    assert set(out) == {"points", "mistakes", "checklist"}
    for p in out["points"]:
        assert all(isinstance(x, int) for x in p["pages"])


def test_parse_keeps_valid_page_numbers_only():
    out = notes._parse({"points": [{"text": "a", "pages": [1, "2", "x", 3]}]})
    assert out["points"][0]["pages"] == [1, 2, 3]


def test_lang_clean_drops_items_in_wrong_script_and_counts_them():
    body = {"points": [{"text": "Нос состоит из плоскостей", "pages": []}, {"text": "鼻子由平面构成", "pages": []}],
            "mistakes": ["Ошибка", "错误"], "checklist": ["Проверить", "检查"]}
    out, bad = notes._lang_clean(body, "ru")
    assert bad == 3 and [p["text"] for p in out["points"]] == ["Нос состоит из плоскостей"] and out["mistakes"] == ["Ошибка"] and out["checklist"] == ["Проверить"]


# --------------------------------------------------------------------------- разрезание и слияние
@pytest.mark.parametrize("chunk", [
    "[p. 1]\n" + "a" * 100 + "\n\n[p. 2]\n" + "b" * 100 + "\n\n[p. 3]\n" + "c" * 100,
    "без маркеров " * 50, "[p. 1]\nодна страница " * 3, "x", "xy",
])
def test_split_chunk_halves_are_nonempty_and_lossless(chunk):
    a, b = notes._split_chunk(chunk)
    assert a + b == chunk and (len(chunk) < 2 or (a and b))


def test_split_chunk_prefers_page_marker_nearest_to_the_middle():
    chunk = "[p. 1]\n" + "a" * 50 + "[p. 2]\n" + "b" * 50 + "[p. 3]\n" + "c" * 400
    a, b = notes._split_chunk(chunk)
    assert b.startswith("[p. 2]") or b.startswith("[p. 3]")


def test_merge_deduplicates_case_insensitively_preserving_first_occurrence():
    a = {"points": [{"text": "Нос", "pages": [1]}], "mistakes": ["Ошибка"], "checklist": ["Шаг"]}
    b = {"points": [{"text": "нос", "pages": [9]}, {"text": "Глаз", "pages": []}], "mistakes": ["ОШИБКА", "Другая"], "checklist": ["шаг"]}
    m = notes._merge([a, b])
    assert [p["text"] for p in m["points"]] == ["Нос", "Глаз"] and m["points"][0]["pages"] == [1]
    assert m["mistakes"] == ["Ошибка", "Другая"] and m["checklist"] == ["Шаг"]
    assert notes._merge([]) == {"points": [], "mistakes": [], "checklist": []}


# --------------------------------------------------------------------------- summarize на поддельной модели
class FakeLM:
    def __init__(self, handler):
        self.handler, self.calls = handler, []

    def chat_json(self, system, user, image=None, schema=None, max_tokens=900):
        self.calls.append(user)
        return self.handler(len(self.calls), system, user)


GOOD = {"points": [{"text": "Нос состоит из плоскостей", "pages": [1]}], "mistakes": ["Слишком тёмная тень"], "checklist": ["Проверить пропорции"]}


def test_summarize_single_chunk_returns_parsed_body():
    lm = FakeLM(lambda n, s, u: GOOD)
    body = notes.summarize(lm, "нос", "Книга", ["[p. 1]\nтекст"], "Russian", "ru", log=lambda *_: None)
    assert body["points"][0]["text"] == "Нос состоит из плоскостей" and len(lm.calls) == 1
    assert "Topic: нос" in lm.calls[0] and "(Write in Russian only.)" in lm.calls[0]


def test_wrong_language_answer_is_retried_with_stricter_prompt_and_bad_items_dropped_when_still_wrong():
    bad = {"points": [{"text": "鼻子由平面构成", "pages": []}], "mistakes": ["错误"], "checklist": []}
    systems = []
    lm = FakeLM(lambda n, s, u: (systems.append(s), bad if n == 1 else {**GOOD, "points": GOOD["points"] + bad["points"]})[1])
    body = notes.summarize(lm, "нос", "Книга", ["[p. 1]\nтекст"], "Russian", "ru", log=lambda *_: None)
    assert len(lm.calls) == 2 and systems[1] != systems[0] and len(systems[1]) > len(systems[0])
    assert [p["text"] for p in body["points"]] == ["Нос состоит из плоскостей"]


def test_context_overflow_splits_chunk_in_half_until_it_fits():
    def handler(n, s, u):
        text = u.split("Text:\n", 1)[1]
        if len(text) > 3000:
            raise LMStudioError("Context size has been exceeded (n_ctx=4096)")
        return {"points": [{"text": f"Пункт {len(text)}", "pages": []}], "mistakes": [], "checklist": []}

    lm = FakeLM(handler)
    chunk = "[p. 1]\n" + "я" * 5000 + "\n\n[p. 2]\n" + "я" * 5000
    logs = []
    body = notes.summarize(lm, "нос", "Книга", [chunk], "Russian", "ru", log=logs.append)
    assert len(body["points"]) >= 2 and any("режу кусок пополам" in x for x in logs)
    assert max(len(c.split("Text:\n", 1)[1]) for c in lm.calls[-2:]) <= 3000


def test_context_overflow_on_small_chunk_gives_actionable_error():
    lm = FakeLM(lambda n, s, u: (_ for _ in ()).throw(LMStudioError("keep from the initial prompt exceeds n_ctx")))
    with pytest.raises(LMStudioError, match="Context Length"):
        notes.summarize(lm, "нос", "Книга", ["короткий кусок"], "Russian", "ru", log=lambda *_: None)
    assert len(lm.calls) == 1


def test_other_model_errors_are_not_mistaken_for_context_overflow():
    lm = FakeLM(lambda n, s, u: (_ for _ in ()).throw(LMStudioError("HTTP 500: crashed")))
    with pytest.raises(LMStudioError, match="HTTP 500"):
        notes.summarize(lm, "x", "y", ["z" * 6000], "Russian", "ru", log=lambda *_: None)


def test_many_chunks_trigger_reduce_step_and_failure_of_reduce_falls_back_to_truncation():

    def handler(n, s, u):
        if u.startswith("Topic: нос\n\nNotes (JSON)"):
            raise LMStudioError("reduce failed")
        return {"points": [{"text": f"Пункт {n}-{i}", "pages": []} for i in range(6)], "mistakes": [], "checklist": []}

    lm = FakeLM(handler)
    body = notes.summarize(lm, "нос", "Книга", ["a", "b"], "Russian", "ru", log=lambda *_: None)
    assert len(body["points"]) == 8 and len(lm.calls) == 3


# --------------------------------------------------------------------------- Markdown и загрузка
def test_render_markdown_sections_images_and_language_headings():
    items = [{"book_title": "Книга", "body": {"points": [{"text": "Пункт", "pages": [3, 1, 3]}], "mistakes": ["Ошибка"], "checklist": ["Шаг"]},
              "images": [(1, "images/1/a.jpg")]}]
    md = notes.render_markdown("Нос", items, "ru")
    assert md.startswith("# Нос") and "## Книга" in md and "![стр. 1](../images/1/a.jpg)" in md
    assert "- Пункт (стр. 1, 3)" in md and "- Ошибка" in md and "- [ ] Шаг" in md and "**Что запомнить**" in md
    assert "**Key points**" in notes.render_markdown("T", items, "en") and "**Key points**" in notes.render_markdown("T", items, "xx")
    assert "要点" in notes.render_markdown("T", items, "zh")
    assert notes.render_markdown("Пусто", [], "ru").strip() == "# Пусто"


@pytest.fixture()
def nb(tmp_path):
    lib = tmp_path / "lib"
    (lib / "notes").mkdir(parents=True)
    conn = db.connect(lib / "library.db")
    add_book(conn, 1, "Книга")
    yield conn, lib
    conn.close()


def add_note(conn, nid_lang="ru", body=None, key="nose", pages="[1]"):
    conn.execute("INSERT INTO notes(kind,key,book_id,lang,title,body,pages,created) VALUES('subject',?,1,?,?,?,?,datetime('now'))",
                 (key, nid_lang, "Нос", json.dumps(body if body is not None else GOOD, ensure_ascii=False) if not isinstance(body, str) else body, pages))
    conn.commit()


def test_refresh_markdown_writes_file_with_images_and_removes_it_when_notes_are_gone(nb):
    conn, lib = nb
    add_image(conn, lib, 1, page=1, real_file=False)
    add_note(conn)
    notes.refresh_markdown(conn, lib / "notes", "subject", "nose")
    md = (lib / "notes" / "subject_nose.md").read_text(encoding="utf-8")
    assert "Нос состоит из плоскостей" in md and "images/1/1.jpg" in md
    conn.execute("DELETE FROM notes")
    conn.commit()
    notes.refresh_markdown(conn, lib / "notes", "subject", "nose")
    assert not (lib / "notes" / "subject_nose.md").exists()
    notes.refresh_markdown(conn, lib / "notes", "subject", "nose")              # повторно — без ошибки


@pytest.mark.parametrize("key", ["../../evil", "a/b\\c", "нос/глаз", "", "x" * 300])
def test_refresh_markdown_file_name_cannot_escape_notes_dir(nb, key):
    conn, lib = nb
    add_note(conn, key=key)
    notes.refresh_markdown(conn, lib / "notes", "subject", key)
    written = [p for p in lib.rglob("*.md")]
    assert written and all(p.parent == lib / "notes" for p in written)


def test_load_notes_returns_bodies_with_translations_and_skips_corrupt_rows(nb):
    conn, lib = nb
    add_note(conn)
    add_note(conn, key="eyes", body="{not json")
    add_note(conn, key="mouth", body="[]")
    add_note(conn, key="ears", body="null")
    nid = conn.execute("SELECT id FROM notes WHERE key='nose'").fetchone()[0]
    conn.execute("INSERT INTO translations(kind,ref_id,lang,body) VALUES('note',?,'en',?)", (nid, json.dumps({"points": []})))
    conn.execute("INSERT INTO translations(kind,ref_id,lang,body) VALUES('note',?,'zh','{broken')", (nid,))
    conn.commit()
    got = notes.load_notes(conn)
    assert [n["key"] for n in got] == ["nose"]
    assert got[0]["tr"] == {"en": {"points": []}} and got[0]["points"][0]["text"] == "Нос состоит из плоскостей" and got[0]["bookTitle"] == "Книга"


def test_keys_for_all_orders_subjects_by_popularity_and_ignores_other(nb):
    conn, lib = nb
    for i, subj in enumerate(["nose", "nose", "nose", "eyes", "eyes", "other", "mouth"], 1):
        add_image(conn, lib, i, real_file=False, subject=subj, usable=1)
        db.rebuild_tags(conn, i)
    add_image(conn, lib, 99, real_file=False, subject="hands", usable=0)
    db.rebuild_tags(conn, 99)
    conn.commit()
    books = [{"id": 1}]
    assert notes._keys_for(conn, books, "all") == ["nose", "eyes", "mouth"]
    assert notes._keys_for(conn, books, " Nose , EYES,, ") == ["nose", "eyes"]
    assert notes._keys_for(conn, books, "") == [] and notes._keys_for(conn, [], "all") == []
