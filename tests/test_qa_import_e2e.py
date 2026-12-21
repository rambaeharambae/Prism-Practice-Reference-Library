# -*- coding: utf-8 -*-
"""QA: сквозной импорт PDF → БД → отчёт, без LM Studio (F-08, S-01, E-05, B-04, C-03)."""
from __future__ import annotations

import contextlib
import io
import shutil
from pathlib import Path

import pytest
from PIL import Image

import import_book
import library_db as db


def run_import(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = import_book.run_argv(argv)
    return rc, out.getvalue()


def sha_rows(lib):
    c = db.connect(lib / "library.db")
    try:
        return c.execute("SELECT * FROM books").fetchall(), c.execute("SELECT * FROM images ORDER BY id").fetchall()
    finally:
        c.close()


@pytest.fixture()
def lib(tmp_path):
    return tmp_path / "lib"


# --------------------------------------------------------------------------- F-08
def test_import_mixed_pdf_extracts_figures_captions_sections_and_heuristic_tags(lib, mixed_pdf):
    rc, out = run_import([str(mixed_pdf), "--out", str(lib), "--no-llm", "--workers", "2"])
    assert rc == 0 and "Новых картинок в библиотеке: 6" in out
    books, images = sha_rows(lib)
    assert len(books) == 1 and books[0]["title"] == "mixed" and books[0]["pages"] == 3 and len(books[0]["sha1"]) == 40
    assert Path(books[0]["path"]) == mixed_pdf.resolve()
    assert len(images) == 6 and sorted({r["page"] for r in images}) == [1, 2, 3]
    for r in images:
        f = lib / r["file"]
        assert f.is_file() and r["w"] > 100 and r["h"] > 100 and len(r["phash"]) == 16
        assert Image.open(f).size == (r["w"], r["h"])
        assert r["subject"] == "nose" and r["analyzed"] == 0 and r["domain"] == "figure"
        assert r["section_path"].startswith("Chapter") and r["caption"].startswith("Figure")
    c = db.connect(lib / "library.db")
    assert [x[0] for x in c.execute("SELECT title FROM sections ORDER BY id")] == [f"Chapter {i}: The nose" for i in (1, 2, 3)]
    assert c.execute("SELECT COUNT(DISTINCT image_id) FROM image_tags").fetchone()[0] == 6
    c.close()


def test_import_scanned_pdf_makes_each_page_one_unit(lib, raster_pdf):
    rc, out = run_import([str(raster_pdf), "--out", str(lib), "--no-llm"])
    books, images = sha_rows(lib)
    assert rc == 0 and "скан" in out and len(images) == 3 and [r["page"] for r in images] == [1, 2, 3]


def test_import_page_range_limits_extraction(lib, mixed_pdf):
    run_import([str(mixed_pdf), "--out", str(lib), "--no-llm", "--pages", "2-3"])
    _, images = sha_rows(lib)
    assert sorted({r["page"] for r in images}) == [2, 3]


def test_import_pages_mode_makes_one_unit_per_page(lib, mixed_pdf):
    run_import([str(mixed_pdf), "--out", str(lib), "--no-llm", "--mode", "pages"])
    _, images = sha_rows(lib)
    assert len(images) == 3


def test_import_custom_title_and_unicode_filename(lib, tmp_path, raster_pdf):
    uni = tmp_path / "Анатомия 人体 🎨.pdf"
    shutil.copy(raster_pdf, uni)
    run_import([str(uni), "--out", str(lib), "--no-llm"])
    books, _ = sha_rows(lib)
    assert books[0]["title"] == "Анатомия 人体 🎨"
    shutil.copy(raster_pdf, tmp_path / "other.pdf")
    # тот же файл (sha1) с новым названием → переименование, а не вторая книга
    run_import([str(tmp_path / "other.pdf"), "--out", str(lib), "--no-llm", "--title", "Новое название"])
    books, _ = sha_rows(lib)
    assert len(books) == 1 and books[0]["title"] == "Новое название"


@pytest.mark.parametrize("title", ["-Anatomy", "--out", "x" * 300, "название с «кавычками» и \"двойными\""])
def test_title_option_survives_dash_prefixed_and_long_values(lib, raster_pdf, title):
    parser = import_book.build_parser()
    args = parser.parse_args([str(raster_pdf), f"--title={title}"])
    assert args.title == title


# --------------------------------------------------------------------------- S-01
def test_reimport_of_same_pdf_is_idempotent(lib, mixed_pdf):
    run_import([str(mixed_pdf), "--out", str(lib), "--no-llm"])
    before = sha_rows(lib)
    rc, out = run_import([str(mixed_pdf), "--out", str(lib), "--no-llm"])
    after = sha_rows(lib)
    assert rc == 0 and len(after[0]) == 1 and len(after[1]) == len(before[1]) == 6
    assert [r["id"] for r in after[1]] == [r["id"] for r in before[1]]


def test_forced_reimport_does_not_duplicate_images_and_keeps_manual_edits(lib, mixed_pdf):
    run_import([str(mixed_pdf), "--out", str(lib), "--no-llm"])
    c = db.connect(lib / "library.db")
    db.apply_image_edit(c, 1, {"subject": "hands", "kind": "study_sketch"})
    db.set_user(c, [1], fav=True, rating=4, note="моя заметка")
    c.commit(); c.close()
    run_import([str(mixed_pdf), "--out", str(lib), "--no-llm", "--reimport"])
    _, images = sha_rows(lib)
    assert len(images) == 6
    c = db.connect(lib / "library.db")
    r = c.execute("SELECT * FROM images WHERE id=1").fetchone()
    assert (r["subject"], r["reviewed"]) == ("hands", 1) and db.user_map(c)[1] == {"fav": 1, "rate": 4, "ut": [], "un": "моя заметка"}
    c.close()


def test_same_pdf_moved_to_new_location_updates_stored_path_when_old_file_is_gone(lib, tmp_path, raster_pdf):
    old = tmp_path / "old_place.pdf"
    shutil.copy(raster_pdf, old)
    run_import([str(old), "--out", str(lib), "--no-llm"])
    new = tmp_path / "new_place.pdf"
    old.rename(new)
    run_import([str(new), "--out", str(lib), "--no-llm"])
    books, images = sha_rows(lib)
    assert len(books) == 1 and len(images) == 3 and Path(books[0]["path"]) == new.resolve()


def test_same_pdf_copied_elsewhere_keeps_original_path_while_it_still_exists(lib, tmp_path, raster_pdf):
    a = tmp_path / "a.pdf"; shutil.copy(raster_pdf, a)
    b = tmp_path / "b.pdf"; shutil.copy(raster_pdf, b)
    run_import([str(a), "--out", str(lib), "--no-llm"])
    run_import([str(b), "--out", str(lib), "--no-llm"])
    books, _ = sha_rows(lib)
    assert len(books) == 1 and Path(books[0]["path"]) == a.resolve()


def test_two_different_books_get_separate_image_directories(lib, tmp_path, raster_pdf, mixed_pdf):
    run_import([str(raster_pdf), "--out", str(lib), "--no-llm"])
    run_import([str(mixed_pdf), "--out", str(lib), "--no-llm"])
    books, images = sha_rows(lib)
    assert len(books) == 2 and {r["book_id"] for r in images} == {b["id"] for b in books}
    assert all(r["file"].startswith(f"images/{r['book_id']}/") for r in images)


# --------------------------------------------------------------------------- E-05: плохие файлы
@pytest.mark.parametrize("content", [b"", b"plain text, not a pdf", bytes(range(256)) * 20, b"%PDF-1.4\n%garbage\n"])
def test_unreadable_pdf_is_reported_clearly_and_leaves_no_junk(lib, tmp_path, content):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(content)
    with pytest.raises(SystemExit) as e:
        run_import([str(bad), "--out", str(lib), "--no-llm"])
    assert "Не удалось открыть PDF «bad.pdf»" in str(e.value.code)
    books, images = sha_rows(lib)
    assert books == [] and images == []
    assert not (lib / "images").exists() or not any((lib / "images").iterdir())


def test_password_protected_pdf_is_reported_clearly(lib, tmp_path):
    pytest.importorskip("reportlab")
    from reportlab.lib import pdfencrypt
    from reportlab.pdfgen import canvas
    p = tmp_path / "locked.pdf"
    cv = canvas.Canvas(str(p), encrypt=pdfencrypt.StandardEncryption("pw", canPrint=1))
    cv.drawString(100, 700, "secret"); cv.save()
    with pytest.raises(SystemExit) as e:
        run_import([str(p), "--out", str(lib), "--no-llm"])
    assert "защищён паролем" in str(e.value.code)
    assert sha_rows(lib)[0] == []


def test_missing_pdf_and_missing_book_id_exit_with_message(lib, tmp_path):
    with pytest.raises(SystemExit) as e:
        run_import([str(tmp_path / "nope.pdf"), "--out", str(lib), "--no-llm"])
    assert "Файл не найден" in str(e.value.code)
    with pytest.raises(SystemExit) as e:
        run_import(["--out", str(lib), "--book-id", "99", "--no-llm"])
    assert "нет книги" in str(e.value.code)


@pytest.mark.parametrize("argv", [[], ["--bogus"], ["x.pdf", "--mode", "weird"], ["x.pdf", "--level", "ultra"], ["--report-lang", "de"]])
def test_cli_usage_errors_exit_with_code_2(argv):
    with pytest.raises(SystemExit) as e:
        run_import(argv)
    assert e.value.code == 2


def test_pdf_with_zero_extractable_figures_does_not_crash(lib, tmp_path):
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas
    p = tmp_path / "textonly.pdf"
    cv = canvas.Canvas(str(p))
    cv.drawString(72, 700, "Just a line of text, no pictures here.")
    cv.save()
    rc, _ = run_import([str(p), "--out", str(lib), "--no-llm"])
    books, images = sha_rows(lib)
    assert rc == 0 and len(books) == 1 and images == []


# --------------------------------------------------------------------------- C-03: ленивые зависимости
def test_modules_import_without_optional_ocr_packages():
    import subprocess
    import sys
    code = ("import sys\n"
            "for m in ('easyocr','torch','pytesseract','rapidocr_onnxruntime','cv2'): sys.modules[m] = None\n"
            "import import_book, translate, pageimage, notes, report, analyzer, server\n"
            "print('ok')")
    root = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-500:]


def test_ui_javascript_files_have_valid_syntax():
    import shutil as sh
    import subprocess
    node = sh.which("node")
    if not node:
        pytest.skip("node не установлен")
    root = Path(__file__).resolve().parents[1] / "ui"
    for f in sorted(root.glob("*.js")):
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, f"{f.name}: {r.stderr[:300]}"
