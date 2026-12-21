# -*- coding: utf-8 -*-
"""QA: полный конвейер import_book.run_argv с поддельной моделью — разметка, конспекты, перевод, отчёт (F-08, E-03, S-01)."""
from __future__ import annotations

import contextlib
import io
import json
import threading

import pytest

import import_book
import library_db as db
from lmstudio_client import LMStudioUnavailable


META = {"seconds": 0.0, "prompt_tokens": 100, "completion_tokens": 20, "retries": 0}      # как у настоящего клиента


class FakeModel:
    model = "fake-vlm"
    model_type = "vlm"
    base = "http://fake/v1"

    def __init__(self, unavailable_on=None):
        self.calls = {"analysis": 0, "json": 0}
        self.unavailable_on = unavailable_on
        self._lock = threading.Lock()

    def ensure_model(self):
        if self.unavailable_on == "ensure":
            raise LMStudioUnavailable("LM Studio не отвечает")
        return self.model

    def require_vision(self):
        pass

    def context_length(self):
        return None

    def chat_json_ex(self, system, user, image=None, schema=None, max_tokens=900, image_side=None, extra=None):
        with self._lock:
            self.calls["analysis"] += 1
        if self.unavailable_on == "analysis":
            raise LMStudioUnavailable("LM Studio не отвечает")
        if schema and "expressions" in schema.get("properties", {}) and "subject" not in schema["properties"]:
            return {"expressions": ["fear"]}, META
        return {"subject": "nose", "topics": ["proportions"], "kind": "diagram", "confidence": 0.8, "description": "Нос в профиль",
                "usable": True}, META

    def chat_json(self, system, user, image=None, schema=None, max_tokens=900):
        with self._lock:
            self.calls["json"] += 1
        if user.startswith('{"items"'):
            items = json.loads(user.split("\n\nTarget language")[0])["items"]
            if "translate catalog entries" in system:                               # перевод карточек
                return {"items": [{"id": it["id"], "caption": "EN " + (it.get("caption") or "")} for it in items]}
            return {"items": [{"id": it["id"], "book_note": "Автор советует начинать с простых форм"} for it in items]}   # заметки «что сказано в книге»
        return {"points": [{"text": "Нос состоит из плоскостей", "pages": [1]}], "mistakes": ["Тень слишком тёмная"], "checklist": ["Проверить пропорции"]}


@pytest.fixture()
def fake(monkeypatch):
    m = FakeModel()
    monkeypatch.setattr(import_book, "make_client", lambda args: m)
    return m


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = import_book.run_argv(argv)
    return rc, out.getvalue()


def conn_of(lib):
    return db.connect(lib / "library.db")


def test_full_pipeline_imports_analyzes_and_enriches_cards(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    rc, out = run([str(mixed_pdf), "--out", str(lib), "--level", "fast", "--workers", "2", "--report"])
    assert rc == 0 and "Отчёт готов" in out and (lib / "report.html").is_file()
    c = conn_of(lib)
    rows = c.execute("SELECT * FROM images").fetchall()
    assert len(rows) == 6 and all(r["analyzed"] == 1 and r["subject"] == "nose" and r["tags_source"] in ("llm", "dup") for r in rows)
    assert all(r["expressions"] is not None for r in rows) and all(r["book_note"] is not None for r in rows)
    assert fake.calls["analysis"] >= 1
    c.close()


def test_pipeline_is_resumable_second_run_does_not_ask_model_again(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    run([str(mixed_pdf), "--out", str(lib), "--level", "fast"])
    before = dict(fake.calls)
    run([str(mixed_pdf), "--out", str(lib), "--level", "fast"])
    assert fake.calls["analysis"] == before["analysis"]


def test_unavailable_model_still_imports_pictures_and_exits_normally(tmp_path, mixed_pdf, monkeypatch):
    monkeypatch.setattr(import_book, "make_client", lambda args: FakeModel(unavailable_on="analysis"))
    lib = tmp_path / "lib"
    rc, out = run([str(mixed_pdf), "--out", str(lib), "--level", "fast"])
    assert rc == 0 and "LM Studio не отвечает" in out
    c = conn_of(lib)
    assert c.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 6 and c.execute("SELECT COUNT(*) FROM images WHERE analyzed=1").fetchone()[0] == 0
    c.close()


def test_unavailable_model_at_model_selection_is_reported_not_raised(tmp_path, mixed_pdf, monkeypatch):
    monkeypatch.setattr(import_book, "make_client", lambda args: FakeModel(unavailable_on="ensure"))
    rc, out = run([str(mixed_pdf), "--out", str(tmp_path / "lib"), "--level", "fast"])
    assert rc == 0 and "не отвечает" in out


def test_no_llm_never_creates_a_client(tmp_path, mixed_pdf, monkeypatch):
    monkeypatch.setattr(import_book, "make_client", lambda args: (_ for _ in ()).throw(AssertionError("клиент не нужен")))
    assert run([str(mixed_pdf), "--out", str(tmp_path / "lib"), "--no-llm"])[0] == 0


def test_notes_for_subject_are_generated_stored_and_written_as_markdown(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    run([str(mixed_pdf), "--out", str(lib), "--level", "fast"])
    rc, out = run(["--book-id", "1", "--out", str(lib), "--notes", "nose"])
    assert rc == 0 and "извлечение и разметку пропускаю" in out
    c = conn_of(lib)
    note = c.execute("SELECT * FROM notes").fetchone()
    assert (note["kind"], note["key"], note["lang"]) == ("subject", "nose", "ru") and json.loads(note["body"])["points"][0]["text"]
    assert (lib / "notes" / "subject_nose.md").is_file()
    c.close()
    rc, out = run(["--book-id", "1", "--out", str(lib), "--notes", "nose"])               # повтор: уже есть
    c = conn_of(lib)
    assert c.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 1
    c.close()


def test_translate_cards_to_language_stores_translations_and_refreshes_existing_report(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    run([str(mixed_pdf), "--out", str(lib), "--level", "fast", "--report"])
    first_report = (lib / "report.html").read_text(encoding="utf-8")
    rc, out = run(["--book-id", "1", "--out", str(lib), "--level", "fast", "--translate-cards-to", "en"])      # флаг работает «после разметки»
    assert rc == 0
    c = conn_of(lib)
    assert c.execute("SELECT COUNT(*) FROM translations WHERE kind='image' AND lang='en'").fetchone()[0] == 6
    c.close()
    refreshed = (lib / "report.html").read_text(encoding="utf-8")
    assert "Отчёт обновлён" in out and "EN Figure" in refreshed and "EN Figure" not in first_report


def test_maintenance_run_does_not_touch_manual_edits(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    run([str(mixed_pdf), "--out", str(lib), "--level", "fast"])
    c = conn_of(lib)
    db.apply_image_edit(c, 1, {"subject": "hands"})
    c.commit(); c.close()
    run(["--book-id", "1", "--out", str(lib), "--fill-expressions", "--fill-book-notes"])
    run([str(mixed_pdf), "--out", str(lib), "--level", "full", "--reanalyze"])
    c = conn_of(lib)
    assert c.execute("SELECT subject, tags_source, reviewed FROM images WHERE id=1").fetchone()[:] == ("hands", "manual", 1)
    c.close()


# --------------------------------------------------------------------------- решение владельца: уровень дообработки выбирается явно
def test_translate_cards_to_for_existing_book_without_level_does_not_reanalyze_images(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    run([str(mixed_pdf), "--out", str(lib), "--level", "fast"])
    before = fake.calls["analysis"]
    rc, out = run(["--book-id", "1", "--out", str(lib), "--translate-cards-to", "en"])
    assert rc == 0 and fake.calls["analysis"] == before                         # модель для разметки не вызывалась
    assert "Уровень разметки не выбран (--level)" in out and "Перевод карточек" in out
    c = conn_of(lib)
    assert c.execute("SELECT COUNT(*) FROM translations WHERE kind='image' AND lang='en'").fetchone()[0] == 6
    assert c.execute("SELECT MIN(analysis_level) FROM images").fetchone()[0] == 1       # разметка осталась «быстрой»
    c.close()


def test_translate_cards_to_with_explicit_level_reanalyzes_at_that_level_then_translates(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    run([str(mixed_pdf), "--out", str(lib), "--level", "fast"])
    before = fake.calls["analysis"]
    rc, out = run(["--book-id", "1", "--out", str(lib), "--level", "full", "--translate-cards-to", "en"])
    assert rc == 0 and fake.calls["analysis"] > before and "дорабатываю до уровня" in out
    c = conn_of(lib)
    assert c.execute("SELECT MIN(analysis_level) FROM images").fetchone()[0] == 3
    assert c.execute("SELECT COUNT(*) FROM translations WHERE kind='image' AND lang='en'").fetchone()[0] == 6
    c.close()


def test_import_of_a_pdf_still_defaults_to_the_medium_level(tmp_path, mixed_pdf, fake):
    lib = tmp_path / "lib"
    run([str(mixed_pdf), "--out", str(lib)])
    c = conn_of(lib)
    assert {r[0] for r in c.execute("SELECT analysis_level FROM images")} == {2}
    c.close()


def test_level_option_is_unset_in_parser_until_the_user_chooses_it():
    ap = import_book.build_parser()
    assert ap.parse_args(["--book-id", "1"]).level is None
    assert ap.parse_args(["--book-id", "1", "--level", "full"]).level == "full"
