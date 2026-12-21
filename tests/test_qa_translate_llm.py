# -*- coding: utf-8 -*-
"""QA: translate_cards / translate_notes и analyzer.fill_* на поддельной модели (E-03, F-11, N-04)."""
from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import pytest

import analyzer
import library_db as db
import translate as tr
from conftest import add_book, add_image
from lmstudio_client import LMStudioError, LMStudioUnavailable


class FakeLM:
    model = "fake"

    def __init__(self, handler):
        self.handler, self.calls = handler, []
        self._lock = threading.Lock()

    def chat_json(self, system, user, image=None, schema=None, max_tokens=900):
        with self._lock:
            self.calls.append({"system": system, "user": user, "max_tokens": max_tokens})
            n = len(self.calls)
        return self.handler(n, system, user)

    def chat_json_ex(self, system, user, image=None, schema=None, max_tokens=900, image_side=None, extra=None):
        return self.chat_json(system, user, image, schema, max_tokens), {"seconds": 0.0}

    def ensure_model(self):
        return self.model

    def require_vision(self):
        pass


@pytest.fixture()
def env(tmp_path):
    lib = tmp_path / "lib"
    (lib / "images").mkdir(parents=True)
    conn = db.connect(lib / "library.db")
    add_book(conn, 1, "Книга")
    yield conn, lib
    conn.close()


def args(**kw):
    base = dict(translate_refresh=False, limit=0, workers=1, out="", text_lang="ru")
    base.update(kw)
    return SimpleNamespace(**base)


def sent_items(user):
    return json.loads(user.split("\n\nTarget language")[0])["items"]


def echo_translate(prefix):
    """Модель, которая «переводит» поля, добавляя префикс — для проверки, что ушло и что сохранилось."""
    def handler(n, system, user):
        out = []
        for it in sent_items(user):
            new = {"id": it["id"]}
            for f in ("caption", "section", "description", "book_note", "instruction"):
                if it.get(f):
                    new[f] = prefix + it[f]
            if it.get("keywords"):
                new["keywords"] = [prefix + k for k in it["keywords"]]
            out.append(new)
        return {"items": out}
    return handler


def stored(conn, lang="en"):
    return {r["ref_id"]: json.loads(r["body"]) for r in conn.execute("SELECT * FROM translations WHERE kind='image' AND lang=?", (lang,))}


def logs():
    box = []
    return box, box.append


def card_images(conn, lib, n=3, **extra):
    for i in range(1, n + 1):
        add_image(conn, lib, i, real_file=False, caption=f"Caption {i}", section_path="Chapter", description=f"Description {i}",
                  keywords=json.dumps([f"kw{i}"]), usable=1, **extra)
    conn.commit()


# --------------------------------------------------------------------------- translate_cards
def test_cards_are_translated_and_stored_per_language_with_model_name(env):
    conn, lib = env
    card_images(conn, lib)
    lm = FakeLM(echo_translate("EN: "))
    box, log = logs()
    assert tr.translate_cards(conn, lm, args(), [{"id": 1}], "en", "English", log) == 3
    got = stored(conn)
    assert set(got) == {1, 2, 3} and got[2]["caption"] == "EN: Caption 2" and got[2]["keywords"] == ["EN: kw2"] and got[1]["section"] == "EN: Chapter"
    assert {r["model"] for r in conn.execute("SELECT model FROM translations")} == {"fake"}
    assert stored(conn, "zh") == {}


def test_already_translated_cards_are_skipped_and_refresh_forces_them_again(env):
    conn, lib = env
    card_images(conn, lib, 2)
    tr.translate_cards(conn, FakeLM(echo_translate("A: ")), args(), [{"id": 1}], "en", "English", lambda *_: None)
    lm = FakeLM(echo_translate("B: "))
    box, log = logs()
    assert tr.translate_cards(conn, lm, args(), [{"id": 1}], "en", "English", log) == 0 and lm.calls == []
    assert any("переводить нечего" in x for x in box)
    assert tr.translate_cards(conn, lm, args(translate_refresh=True), [{"id": 1}], "en", "English", log) == 2
    assert stored(conn)[1]["caption"] == "B: Caption 1"


def test_cards_with_nothing_to_translate_and_unusable_images_never_reach_the_model(env):
    conn, lib = env
    add_image(conn, lib, 1, real_file=False, caption="", description="", usable=1)
    add_image(conn, lib, 2, real_file=False, caption="Visible", usable=1)
    add_image(conn, lib, 3, real_file=False, caption="Hidden decoration", usable=0)
    conn.commit()
    lm = FakeLM(echo_translate("E: "))
    assert tr.translate_cards(conn, lm, args(), [{"id": 1}], "en", "English", lambda *_: None) == 1
    sent = [it["id"] for c in lm.calls for it in sent_items(c["user"])]
    assert sent == [2]


def test_limit_and_batching_split_requests(env):
    conn, lib = env
    card_images(conn, lib, 20)
    lm = FakeLM(echo_translate("E: "))
    assert tr.translate_cards(conn, lm, args(limit=17), [{"id": 1}], "en", "English", lambda *_: None) == 17
    assert len(lm.calls) == 3 and sorted(len(sent_items(c["user"])) for c in lm.calls) == [1, 8, 8]


def test_russian_cards_with_chinese_leak_are_retried_strictly_and_fixed(env):
    conn, lib = env
    card_images(conn, lib, 2)

    def handler(n, system, user):
        items = sent_items(user)
        if n == 1:
            return {"items": [{"id": 1, "caption": "Подпись 1", "description": "Описание 1"},
                              {"id": 2, "caption": "Подпись 2", "description": "这是中文描述"}]}
        assert "mixed in another language" in system                               # второй запрос — строгий
        assert [it["id"] for it in items] == [2] and set(items[0]) == {"id", "description"}   # повторяются только плохие поля
        return {"items": [{"id": 2, "description": "Описание 2"}]}

    lm = FakeLM(handler)
    assert tr.translate_cards(conn, lm, args(), [{"id": 1}], "ru", "Russian", lambda *_: None) == 2
    got = stored(conn, "ru")
    assert got[2] == {"caption": "Подпись 2", "description": "Описание 2"} and len(lm.calls) == 2


def test_fields_that_stay_in_wrong_script_after_retry_are_dropped_not_stored(env):
    conn, lib = env
    card_images(conn, lib, 1)
    lm = FakeLM(lambda n, s, u: {"items": [{"id": 1, "caption": "Подпись", "description": "还是中文", "keywords": ["关键词", "нос"]}]})
    assert tr.translate_cards(conn, lm, args(), [{"id": 1}], "ru", "Russian", lambda *_: None) == 1
    body = stored(conn, "ru")[1]
    assert body == {"caption": "Подпись"} and len(lm.calls) == 2


def test_previously_stored_translation_in_wrong_language_is_redone(env):
    conn, lib = env
    card_images(conn, lib, 1)
    conn.execute("INSERT INTO translations(kind,ref_id,lang,body) VALUES('image',1,'ru',?)", (json.dumps({"caption": "中文标题"}, ensure_ascii=False),))
    conn.commit()
    box, log = logs()
    lm = FakeLM(lambda n, s, u: {"items": [{"id": 1, "caption": "Подпись"}]})
    assert tr.translate_cards(conn, lm, args(), [{"id": 1}], "ru", "Russian", log) == 1
    assert stored(conn, "ru")[1] == {"caption": "Подпись"} and any("съехала" in x for x in box)


def test_model_answer_with_foreign_unknown_or_malformed_ids_is_ignored(env):
    conn, lib = env
    card_images(conn, lib, 2)
    answer = {"items": [{"id": 1, "caption": "One"}, {"id": 999, "caption": "Ghost"}, "junk", {"caption": "no id"}, {"id": 2, "caption": ""}]}
    assert tr.translate_cards(conn, FakeLM(lambda *a: answer), args(), [{"id": 1}], "en", "English", lambda *_: None) == 1
    assert set(stored(conn)) == {1}


@pytest.mark.parametrize("answer", [{}, {"items": None}, {"items": []}, {"items": [{"id": "abc", "caption": "x"}]}])
def test_malformed_model_answers_do_not_crash_translation(env, answer):
    conn, lib = env
    card_images(conn, lib, 1)
    box, log = logs()
    assert tr.translate_cards(conn, FakeLM(lambda *a: answer), args(), [{"id": 1}], "en", "English", log) == 0
    assert stored(conn) == {}


def test_error_in_one_batch_does_not_stop_the_others(env):
    conn, lib = env
    card_images(conn, lib, 10)
    base = echo_translate("E: ")

    def handler(n, s, u):
        ids = [it["id"] for it in sent_items(u)]
        if 1 in ids:
            raise LMStudioError("модель вернула мусор")
        return base(n, s, u)

    box, log = logs()
    assert tr.translate_cards(conn, FakeLM(handler), args(), [{"id": 1}], "en", "English", log) == 2
    assert set(stored(conn)) == {9, 10} and any("ошибка" in x for x in box)


def test_unavailable_server_aborts_translation_and_keeps_what_was_saved(env):
    conn, lib = env
    card_images(conn, lib, 20)
    base = echo_translate("E: ")

    def handler(n, s, u):
        if n >= 2:
            raise LMStudioUnavailable("LM Studio не отвечает")
        return base(n, s, u)

    box, log = logs()
    done = tr.translate_cards(conn, FakeLM(handler), args(), [{"id": 1}], "en", "English", log)
    assert done == 8 and len(stored(conn)) == 8 and any("не отвечает" in x for x in box)


# --------------------------------------------------------------------------- translate_notes
GOOD_RU = {"points": [{"text": "Нос состоит из плоскостей", "pages": [3]}], "mistakes": ["Слишком тёмная тень"], "checklist": ["Проверить пропорции"]}
GOOD_EN = {"points": [{"text": "The nose is built from planes", "pages": [3]}], "mistakes": ["Shadow too dark"], "checklist": ["Check proportions"]}


def add_note(conn, lang="ru", body=GOOD_RU, book=1, key="nose"):
    conn.execute("INSERT INTO notes(kind,key,book_id,lang,title,body,pages,created) VALUES('subject',?,?,?,?,?,'[3]',datetime('now'))",
                 (key, book, lang, "Нос", json.dumps(body, ensure_ascii=False)))
    conn.commit()


def test_notes_are_translated_once_and_skipped_when_good_translation_exists(env):
    conn, lib = env
    add_note(conn)
    lm = FakeLM(lambda *a: GOOD_EN)
    assert tr.translate_notes(conn, lm, args(), [{"id": 1}], "en", "English", lambda *_: None) == 1
    row = conn.execute("SELECT * FROM translations WHERE kind='note'").fetchone()
    assert json.loads(row["body"]) == GOOD_EN and row["lang"] == "en"
    assert tr.translate_notes(conn, lm, args(), [{"id": 1}], "en", "English", lambda *_: None) == 0 and len(lm.calls) == 1
    assert tr.translate_notes(conn, lm, args(translate_refresh=True), [{"id": 1}], "en", "English", lambda *_: None) == 1


def test_notes_already_in_target_language_are_not_translated(env):
    conn, lib = env
    add_note(conn, lang="en", body=GOOD_EN)
    lm = FakeLM(lambda *a: GOOD_EN)
    assert tr.translate_notes(conn, lm, args(), [{"id": 1}], "en", "English", lambda *_: None) == 0 and lm.calls == []


def test_note_translation_in_wrong_script_is_retried_then_skipped(env):
    conn, lib = env
    add_note(conn)
    chinese = {"points": [{"text": "鼻子由平面构成", "pages": [3]}], "mistakes": [], "checklist": []}
    lm = FakeLM(lambda n, s, u: chinese)
    box, log = logs()
    assert tr.translate_notes(conn, lm, args(), [{"id": 1}], "en", "English", log) == 0
    assert len(lm.calls) == 2 and "mixed in another language" in lm.calls[1]["system"]
    assert conn.execute("SELECT COUNT(*) FROM translations").fetchone()[0] == 0 and any("пропускаю" in x for x in box)
    lm2 = FakeLM(lambda n, s, u: chinese if n == 1 else GOOD_EN)
    assert tr.translate_notes(conn, lm2, args(), [{"id": 1}], "en", "English", log) == 1


def test_notes_model_errors_and_unavailable_server(env):
    conn, lib = env
    add_note(conn, key="nose"); add_note(conn, key="eyes"); add_note(conn, key="mouth")

    def handler(n, s, u):
        if n == 1:
            raise LMStudioError("плохой ответ")
        if n == 3:
            raise LMStudioUnavailable("не отвечает")
        return GOOD_EN

    box, log = logs()
    assert tr.translate_notes(conn, FakeLM(handler), args(), [{"id": 1}], "en", "English", log) == 1
    assert conn.execute("SELECT COUNT(*) FROM translations").fetchone()[0] == 1


# --------------------------------------------------------------------------- analyzer.fill_expressions
def face_images(conn, lib):
    add_image(conn, lib, 1, subject="face_expression", usable=1, analyzed=1, topics=json.dumps(["expression"]))
    add_image(conn, lib, 2, subject="landscape", usable=1, analyzed=1, topics=json.dumps(["perspective"]))
    add_image(conn, lib, 3, subject="eyes", usable=1, analyzed=1, topics=json.dumps(["anatomy"]))
    add_image(conn, lib, 4, subject="eyes", usable=1, analyzed=0)                    # не размечена — не трогаем
    conn.commit()


def test_fill_expressions_skips_model_for_non_faces_and_normalizes_answers(env):
    conn, lib = env
    face_images(conn, lib)
    lm = FakeLM(lambda n, s, u: {"expressions": ["fear", "nonsense", "anger", "joy", "contempt"]})
    assert analyzer.fill_expressions(conn, lm, None, SimpleNamespace(out=str(lib), workers=2)) == 2
    expr = {r["id"]: json.loads(r["expressions"]) if r["expressions"] is not None else None for r in conn.execute("SELECT id, expressions FROM images")}
    assert expr[2] == [] and expr[4] is None
    assert expr[1] == expr[3] and expr[1][:2] == ["fear", "anger"] and len(expr[1]) <= 3
    again = FakeLM(lambda *a: {"expressions": ["joy"]})
    assert analyzer.fill_expressions(conn, again, None, SimpleNamespace(out=str(lib), workers=1)) == 0 and again.calls == []


@pytest.mark.parametrize("answer", [{}, {"expressions": None}, {"expressions": "fear"}, {"expressions": [None, 5, ["fear"]]}])
def test_fill_expressions_tolerates_wrong_answer_shapes(env, answer):
    conn, lib = env
    face_images(conn, lib)
    analyzer.fill_expressions(conn, FakeLM(lambda *a: answer), None, SimpleNamespace(out=str(lib), workers=1))


def test_fill_expressions_continues_after_single_image_error_and_stops_when_unavailable(env):
    conn, lib = env
    face_images(conn, lib)
    calls = []

    def flaky(n, s, u):
        calls.append(n)
        if n == 1:
            raise LMStudioError("bad")
        return {"expressions": ["joy"]}

    assert analyzer.fill_expressions(conn, FakeLM(flaky), None, SimpleNamespace(out=str(lib), workers=1)) == 1
    conn.execute("UPDATE images SET expressions=NULL WHERE analyzed=1")
    conn.commit()
    down = FakeLM(lambda *a: (_ for _ in ()).throw(LMStudioUnavailable("down")))
    assert analyzer.fill_expressions(conn, down, None, SimpleNamespace(out=str(lib), workers=1)) == 0


def test_fill_expressions_with_only_non_face_images_needs_no_model(env):
    conn, lib = env
    add_image(conn, lib, 1, subject="landscape", usable=1, analyzed=1, topics="[]")
    conn.commit()

    class NoModel:
        def ensure_model(self):
            raise AssertionError("модель не нужна")

    assert analyzer.fill_expressions(conn, NoModel(), None, SimpleNamespace(out=str(lib), workers=1)) == 0
    assert conn.execute("SELECT expressions FROM images WHERE id=1").fetchone()[0] == "[]"


# --------------------------------------------------------------------------- analyzer.fill_book_notes
def test_fill_book_notes_marks_textless_images_empty_and_saves_model_notes(env):
    conn, lib = env
    add_image(conn, lib, 1, real_file=False, analyzed=1, usable=1, caption="", context="")
    add_image(conn, lib, 2, real_file=False, analyzed=1, usable=1, caption="Figure 2. Nose profile", context="x" * 80)
    add_image(conn, lib, 3, real_file=False, analyzed=1, usable=1, caption="Figure 3. Eyes", context="y" * 80)
    add_image(conn, lib, 4, real_file=False, analyzed=0, usable=1, caption="z" * 80)
    conn.commit()

    def handler(n, s, u):
        return {"items": [{"id": it["id"], "book_note": f"Заметка {it['id']} " + "п" * 500} for it in json.loads(u)["items"]]}

    lm = FakeLM(handler)
    assert analyzer.fill_book_notes(conn, lm, None, SimpleNamespace(workers=1, text_lang="ru")) == 2
    notes = {r["id"]: r["book_note"] for r in conn.execute("SELECT id, book_note FROM images")}
    assert notes[1] == "" and notes[4] is None and len(notes[2]) == 400 and notes[3].startswith("Заметка 3")
    assert analyzer.fill_book_notes(conn, FakeLM(handler), None, SimpleNamespace(workers=1, text_lang="ru")) == 0


def test_fill_book_notes_ignores_garbage_ids_and_survives_errors(env):
    conn, lib = env
    for i in (1, 2):
        add_image(conn, lib, i, real_file=False, analyzed=1, usable=1, caption="c" * 60)
    conn.commit()
    garbage = {"items": [{"id": "²", "book_note": "bad"}, {"id": "abc"}, {"id": None}, "junk", {"id": 1, "book_note": None}, {"id": 2, "book_note": "ok"}]}
    assert analyzer.fill_book_notes(conn, FakeLM(lambda *a: garbage), None, SimpleNamespace(workers=1, text_lang="ru")) == 2
    row = {r["id"]: r["book_note"] for r in conn.execute("SELECT id, book_note FROM images")}
    assert row == {1: "", 2: "ok"}
    conn.execute("UPDATE images SET book_note=NULL")
    conn.commit()
    err = FakeLM(lambda *a: (_ for _ in ()).throw(LMStudioError("x")))
    assert analyzer.fill_book_notes(conn, err, None, SimpleNamespace(workers=1, text_lang="ru")) == 0
