# -*- coding: utf-8 -*-
"""QA: translate.py — чистые функции, читалка и PDF (F-11, B-04, SEC-06, E-05)."""
from __future__ import annotations

import random
import re
import time

import pytest
from PIL import Image

import library_db as db
import translate as tr
from conftest import add_book


# --------------------------------------------------------------------------- защита от зацикливания
@pytest.mark.parametrize("text", [
    "Population: 1,000,000 people", "Total 1000000 units", "0.000000 result", "Версия 2.0000000 вышла", "Телефон 8-800-000-0000",
    "10000000000", "Сумма: 1 000 000 000", "====== заголовок ======", "Оглавление ........ 5", "Обычное предложение. Ещё одно.",
])
def test_dedupe_repeats_never_alters_numbers_punctuation_or_normal_text(text):
    assert tr.dedupe_repeats(text) == text


@pytest.mark.parametrize("text,expected", [
    ("Поза Поза Поза Поза Поза Поза Поза Поза", "Поза Поза"),
    ("ha ha ha ha ha ha ha", "ha ha"),
    ("a-a-a-a-a-a-a", "a a"),
    ("Нос. " + "Поза, " * 10 + "конец", "Нос. Поза Поза, конец"),
])
def test_dedupe_repeats_collapses_runaway_phrases_to_two_copies(text, expected):
    assert tr.dedupe_repeats(text) == expected


def test_dedupe_repeats_collapses_long_runs_of_identical_lines_with_words():
    assert tr.dedupe_repeats("x\nx\nx\nx\nx\ny") == "x\nx\ny"                # 5 подряд — зацикливание
    assert tr.dedupe_repeats("Поза\n" * 30) == "Поза\nПоза"
    assert tr.dedupe_repeats("a\n\n\n\nb") == "a\n\n\n\nb"                   # пустые строки не считаются повтором


@pytest.mark.parametrize("text", [
    "Ряд A\n0\n0\n0\n0\nРяд B", "Ряд A\n0\n0\n0\n0\n0\n0\n0\n0\nРяд B", "Нет\nНет\nНет\nНет", "- Пропорции\n- Пропорции\n- Пропорции",
    "Часть 1\n---\n---\n---\n---\n---\n---\nЧасть 2", "1\n1\n1\n1\n1\n1",
])
def test_short_series_and_lines_without_words_are_never_collapsed(text):
    # решение владельца (по рекомендации QA): строки таблиц, пункты списков и разделители — обычное содержимое страницы
    assert tr.dedupe_repeats(text) == text


def test_identical_lines_with_words_are_collapsed_only_from_the_fifth_repeat():
    assert tr.dedupe_repeats("Нет\n" * 4).count("Нет") == 4
    assert tr.dedupe_repeats("Нет\n" * 5).count("Нет") == 2 and tr.MAX_SAME_LINES == 4


@pytest.mark.parametrize("text", ["", None, "   \n  "])
def test_dedupe_repeats_handles_empty_input(text):
    assert tr.dedupe_repeats(text) == ""


def test_dedupe_repeats_is_idempotent_and_never_longer():
    rnd = random.Random(3)
    words = ["нос", "глаз", "ear", "1000000", "—", "Поза", "x"]
    for _ in range(200):
        t = " ".join(rnd.choice(words) for _ in range(rnd.randrange(0, 60)))
        once = tr.dedupe_repeats(t)
        assert tr.dedupe_repeats(once) == once and len(once) <= len(t.strip())


def test_dedupe_repeats_is_fast_on_large_and_adversarial_input():
    rnd = random.Random(1)
    big = "".join(rnd.choice("abcdefghij ") for _ in range(200_000))
    adversarial = ("a" * 59 + "b") * 5000
    t0 = time.time()
    tr.dedupe_repeats(big); tr.dedupe_repeats(adversarial); tr.dedupe_repeats("слово " * 50_000)
    assert time.time() - t0 < 5


@pytest.mark.parametrize("text,expected", [
    ("", False), (None, False), ("Нормальный текст без повторов, просто длинный текст.", False),
    ("Поза\n" * 12, True), ("слово " * 40, True), ("Поза " * 20, True),
    ("1000000000000", False), ("Таблица\n0\n0\n0\n0\n1\n2\n3\n4", False),
])
def test_is_degenerate(text, expected):
    assert tr.is_degenerate(text) is expected


@pytest.mark.parametrize("raw,expected", [("```\nтекст\n```", "текст"), ("```markdown\nтекст\n```", "текст"), ("  текст  ", "текст"), (None, ""), ("``` ```", "")])
def test_clean_translation_strips_code_fences(raw, expected):
    assert tr._clean_translation(raw) == expected


class FakeLM:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def chat_text(self, system, user, image=None, max_tokens=1500, image_side=None, temperature=None, extra=None):
        self.calls.append({"max_tokens": max_tokens, "temperature": temperature, "extra": extra})
        return self.answers.pop(0), {"truncated": False}


def test_ask_text_retries_with_penalty_when_model_loops_and_uses_the_better_answer():
    lm = FakeLM("Поза " * 50, "Нормальный ответ.")
    text, _ = tr.ask_text(lm, "s", "u")
    assert text == "Нормальный ответ." and len(lm.calls) == 2
    assert lm.calls[1]["extra"] == tr.PENALTY and lm.calls[1]["temperature"] == 0.4 and lm.calls[1]["max_tokens"] == 750


def test_ask_text_collapses_leftover_loop_when_retry_is_also_bad():
    lm = FakeLM("Поза " * 50, "Поза " * 60)
    text, _ = tr.ask_text(lm, "s", "u")
    assert text == "Поза Поза" and len(lm.calls) == 2


def test_ask_text_does_not_retry_for_a_good_answer():
    lm = FakeLM("```\nХорошо\n```")
    assert tr.ask_text(lm, "s", "u")[0] == "Хорошо" and len(lm.calls) == 1


# --------------------------------------------------------------------------- split_text
def _words(s):
    return re.findall(r"\S+", s)


@pytest.mark.parametrize("size", [50, 120, 500, 2000])
def test_split_text_chunks_respect_size_and_lose_no_words(size):
    rnd = random.Random(size)
    vocab = ["нос", "глаза", "пропорции", "Конструкция.", "Эскиз!", "why?", "人体结构。", "x" * 30]
    for _ in range(40):
        paras = [" ".join(rnd.choice(vocab) for _ in range(rnd.randrange(1, 60))) for _ in range(rnd.randrange(1, 6))]
        text = "\n\n".join(paras)
        chunks = tr.split_text(text, size)
        assert all(0 < len(c) <= size for c in chunks), [len(c) for c in chunks]
        if not any(len(w) > size // 2 for w in _words(text)):
            assert _words(" ".join(chunks)) == _words(text)


@pytest.mark.parametrize("text", ["", "   ", "\n\n\n"])
def test_split_text_of_blank_input_is_empty(text):
    assert tr.split_text(text) == []


def test_split_text_keeps_short_text_in_single_chunk_and_splits_overlong_word():
    assert tr.split_text("Короткий абзац.\n\nВторой абзац.") == ["Короткий абзац.\n\nВторой абзац."]
    chunks = tr.split_text("a" * 1000, 300)
    assert [len(c) for c in chunks] == [300, 300, 300, 100]


@pytest.mark.parametrize("t,expected", [
    ("NO_TEXT", True), ("no text", True), ("[Нет текста]", True), ("(без текста)", True), ("无文字", True), ("No readable text.", True),
    ("", True), (None, True), ("a", True), ("Нос", False), ("The nose has no texture", False),
])
def test_is_no_text(t, expected):
    assert tr._is_no_text(t) is expected


# --------------------------------------------------------------------------- карточки
def test_card_item_requires_at_least_one_translatable_field_and_truncates():
    row = {"id": 5, "caption": "c" * 500, "section_path": "s" * 500, "description": "", "instruction": None, "book_note": "",
           "keywords": "[]"}
    item = tr._card_item(row)
    assert len(item["caption"]) == 300 and len(item["section"]) == 200 and set(item) == {"id", "caption", "section"}
    assert tr._card_item({**row, "caption": "", "section_path": ""}) is None


def test_clean_body_keeps_only_known_nonempty_string_fields_and_caps_keywords():
    out = {"caption": " Подпись ", "section": "", "description": 5, "evil": "x", "keywords": [" a ", "", "b", None] + [f"k{i}" for i in range(20)]}
    body = tr._clean_body(out)
    assert body["caption"] == "Подпись" and "section" not in body and "description" not in body and "evil" not in body
    assert body["keywords"][:3] == ["a", "b", "None"] and len(body["keywords"]) == 8


@pytest.mark.parametrize("body,code,expected", [
    ({"caption": "Нос в профиль", "keywords": ["нос"]}, "ru", True),
    ({"caption": "Нос в профиль 鼻子"}, "ru", False),
    ({"caption": "Nose in profile", "keywords": ["nose", "鼻"]}, "en", False),
    ({"caption": "侧面的鼻子", "keywords": ["鼻子"]}, "zh", True),
    ({"caption": "Nose"}, "zh", False),
    ({}, "ru", True),
])
def test_body_ok_detects_wrong_script_in_fields_and_keywords(body, code, expected):
    assert tr._body_ok(body, code) is expected


def test_note_ok_checks_points_mistakes_and_checklist():
    good = {"points": [{"text": "Нос состоит из плоскостей"}, "junk"], "mistakes": ["Ошибка"], "checklist": ["Проверить"]}
    assert tr._note_ok(good, "ru") is True
    assert tr._note_ok({**good, "mistakes": ["Ошибка 错误示范"]}, "ru") is False
    assert tr._note_ok({}, "ru") is True


# --------------------------------------------------------------------------- читалка
@pytest.fixture()
def rdr(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    conn = db.connect(lib / "library.db")
    add_book(conn, 1, "Книга <b>&</b>")
    yield conn, lib
    conn.close()


def book(conn):
    return conn.execute("SELECT * FROM books WHERE id=1").fetchone()


def add_tr(conn, page, text, source="text", orig=""):
    conn.execute("INSERT INTO page_translations(book_id,page,lang,text,source,orig) VALUES(1,?,?,?,?,?)", (page, "en", text, source, orig))
    conn.commit()


def test_reader_escapes_all_user_and_model_text(rdr):
    conn, lib = rdr
    evil = '<script>alert(1)</script> <img src=x onerror=alert(2)> "q" & \'s\''
    add_tr(conn, 1, evil, orig=evil)
    conn.execute("UPDATE books SET title=?", (evil,))
    conn.commit()
    html = tr.export_reader(conn, book(conn), "en", evil, lib).read_text(encoding="utf-8")
    assert "<script" not in html.lower() and "<img" not in html.lower()           # ни одного настоящего тега из чужого текста
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html and "&quot;q&quot;" in html and "&amp;" in html


def test_reader_structure_images_rtl_and_paragraphs(rdr):
    conn, lib = rdr
    (lib / "pages" / "1").mkdir(parents=True); (lib / "translated" / "1" / "en").mkdir(parents=True)
    Image.new("RGB", (10, 10)).save(lib / "pages" / "1" / "p0001.jpg"); Image.new("RGB", (10, 10)).save(lib / "pages" / "1" / "p0002.jpg")
    Image.new("RGB", (10, 10)).save(lib / "translated" / "1" / "en" / "p0001.jpg")
    add_tr(conn, 1, "Line one\nline two\n\nSecond paragraph", source="render", orig="Оригинал")
    add_tr(conn, 2, "", source="text")
    html = tr.export_reader(conn, book(conn), "en", "English", lib).read_text(encoding="utf-8")
    assert 'src="../translated/1/en/p0001.jpg"' in html and 'src="../pages/1/p0002.jpg"' in html
    assert "<p>Line one<br>line two</p>" in html and "<p>Second paragraph</p>" in html
    assert '<p class="empty">—</p>' in html and "original page" in html and "original text" in html
    assert html.count("<section") == 2 and 'href="#p1"' in html and 'dir="rtl"' not in html


def test_reader_for_rtl_language_sets_direction_and_returns_none_without_rows(rdr):
    conn, lib = rdr
    assert tr.export_reader(conn, book(conn), "en", "English", lib) is None
    conn.execute("INSERT INTO page_translations(book_id,page,lang,text,source) VALUES(1,1,'ar','مرحبا','text')")
    conn.commit()
    html = tr.export_reader(conn, book(conn), "ar", "Arabic", lib).read_text(encoding="utf-8")
    assert 'dir="rtl"' in html and 'lang="ar"' in html


def test_reader_writes_markdown_twin_and_stable_file_name(rdr):
    conn, lib = rdr
    add_tr(conn, 3, "Hello")
    p = tr.export_reader(conn, book(conn), "en", "English", lib)
    assert p.name == tr.reader_name("Книга <b>&</b>", "en") and p.parent == lib / "translations"
    md = p.with_suffix(".md").read_text(encoding="utf-8")
    assert "## p. 3" in md and "Hello" in md


def test_reader_with_hundreds_of_pages_limits_navigation_links(rdr):
    conn, lib = rdr
    conn.executemany("INSERT INTO page_translations(book_id,page,lang,text,source) VALUES(1,?,?,?,?)", [(i, "en", f"t{i}", "text") for i in range(1, 501)])
    conn.commit()
    html = tr.export_reader(conn, book(conn), "en", "English", lib).read_text(encoding="utf-8")
    assert html.count("<section") == 500 and html.count('<a href="#p') == 400


# --------------------------------------------------------------------------- PDF из JPEG
def _jpegs(tmp_path, specs):
    out = []
    for i, (mode, size) in enumerate(specs):
        p = tmp_path / f"p{i}.jpg"
        Image.new(mode, size, 128 if mode == "L" else (200, 30, 30)).save(p, "JPEG")
        out.append(p)
    return out


def test_write_pdf_from_jpegs_produces_a_valid_pdf_with_page_sizes_scaled_to_a4(tmp_path):
    pdfium = pytest.importorskip("pypdfium2")
    files = _jpegs(tmp_path, [("RGB", (600, 800)), ("L", (500, 300)), ("RGB", (100, 100))])
    out = tmp_path / "out.pdf"
    tr.write_pdf_from_jpegs(files, out)
    doc = pdfium.PdfDocument(str(out))
    assert len(doc) == 3
    sizes = [doc[i].get_size() for i in range(3)]
    assert sizes[0] == pytest.approx((631.5, 842), abs=0.1) and sizes[1] == pytest.approx((842, 505.2), abs=0.1) and sizes[2] == pytest.approx((842, 842), abs=0.1)
    bitmap = doc[0].render(scale=0.2).to_pil()
    assert bitmap.getpixel((bitmap.width // 2, bitmap.height // 2))[0] > 150           # красная картинка видна на странице


def test_written_pdf_can_be_reimported_by_the_application_itself(tmp_path):
    import pdfplumber
    files = _jpegs(tmp_path, [("RGB", (300, 400))] * 2)
    out = tmp_path / "out.pdf"
    tr.write_pdf_from_jpegs(files, out)
    with pdfplumber.open(out) as pl:
        assert len(pl.pages) == 2


def test_export_pdf_is_none_without_rendered_pages_and_uses_original_for_untranslated(rdr):
    conn, lib = rdr
    assert tr.export_pdf(conn, book(conn), "en", lib) is None
    (lib / "pages" / "1").mkdir(parents=True); (lib / "translated" / "1" / "en").mkdir(parents=True)
    Image.new("RGB", (60, 80), (10, 200, 10)).save(lib / "pages" / "1" / "p0001.jpg", "JPEG")
    Image.new("RGB", (60, 80), (200, 10, 10)).save(lib / "pages" / "1" / "p0002.jpg", "JPEG")
    Image.new("RGB", (60, 80), (10, 10, 200)).save(lib / "translated" / "1" / "en" / "p0002.jpg", "JPEG")
    add_tr(conn, 1, "same page", source="render")
    add_tr(conn, 2, "translated", source="render")
    out = tr.export_pdf(conn, book(conn), "en", lib)
    assert out is not None and out.suffix == ".pdf" and out.is_file()
    pdfium = pytest.importorskip("pypdfium2")
    assert len(pdfium.PdfDocument(str(out))) == 2


# --------------------------------------------------------------------------- прочее
def test_fallback_texts_returns_text_layer_by_page(rdr):
    conn, lib = rdr
    conn.execute("INSERT INTO page_text(book_id,page,text) VALUES(1,2,'two')")
    conn.commit()
    got = tr._fallback_texts(conn, 1)
    assert got == {2: "two"} or got.get(2) == "two"
