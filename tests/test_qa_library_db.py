# -*- coding: utf-8 -*-
"""QA: слой БД (S-02, S-06, B-06, B-04, N-07, C-02)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

import library_db as db
import taxonomy as tx
from conftest import add_book, add_image


@pytest.fixture()
def cx(tmp_path):
    c = db.connect(tmp_path / "library.db")
    (tmp_path / "images").mkdir()
    (tmp_path / "thumbs").mkdir()
    yield c, tmp_path
    c.close()


# --------------------------------------------------------------------------- схема / подключение
def test_connect_enables_wal_and_busy_timeout_and_is_idempotent(tmp_path):
    p = tmp_path / "x.db"
    c1 = db.connect(p)
    assert c1.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert c1.execute("PRAGMA busy_timeout").fetchone()[0] == 15000
    c2 = db.connect(p)                                          # повторное подключение не ломает схему
    tables = {r[0] for r in c2.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"books", "images", "image_tags", "user_meta", "collections", "collection_items", "translations", "notes"} <= tables
    c1.close(); c2.close()


def test_connect_on_corrupted_file_raises_database_error(tmp_path):
    p = tmp_path / "bad.db"
    p.write_bytes(b"this is definitely not an sqlite database" * 50)
    with pytest.raises(sqlite3.DatabaseError):
        db.connect(p)


def test_sha1_is_unique_per_book(cx):
    c, _ = cx
    add_book(c, 1, "A")
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO books(id,title,sha1) VALUES(2,'B','sha-1')")


# --------------------------------------------------------------------------- S-06: миграция
def _legacy_db(path: Path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE books(id INTEGER PRIMARY KEY, title TEXT, path TEXT, pages INTEGER, sha1 TEXT UNIQUE);
    CREATE TABLE images(id INTEGER PRIMARY KEY, book_id INTEGER, page INTEGER, file TEXT, bbox TEXT, w INTEGER, h INTEGER,
      caption TEXT, body_part TEXT, topic TEXT, kind TEXT, usable INTEGER DEFAULT 1, analyzed INTEGER DEFAULT 0,
      confidence REAL, tags_source TEXT, description TEXT, instruction TEXT, section_path TEXT);
    INSERT INTO books VALUES(1,'Old','x.pdf',5,'s1');
    INSERT INTO images(id,book_id,page,file,bbox,body_part,topic,kind,analyzed,tags_source) VALUES
      (1,1,1,'a.jpg','b1','nose','proportions','anatomy_diagram',1,'llm'),
      (2,1,2,'b.jpg','b2','not_a_part','nope','wut',1,'llm'),
      (3,1,3,'c.jpg','b3',NULL,NULL,'figure',0,NULL);
    """)
    c.commit(); c.close()


def test_migrate_converts_legacy_body_part_schema_and_is_idempotent(tmp_path):
    _legacy_db(tmp_path / "library.db")
    c = db.connect(tmp_path / "library.db")
    r = {row["id"]: row for row in c.execute("SELECT * FROM images")}
    assert (r[1]["subject"], r[1]["topic"], r[1]["kind"], r[1]["tax_ver"]) == ("nose", "proportions", "diagram", 1)
    assert json.loads(r[1]["topics"]) == ["proportions"] and r[1]["domain"] == tx.SUBJECT_DOMAIN["nose"]
    assert (r[2]["subject"], r[2]["topic"], r[2]["kind"]) == ("other", "other", "other")         # неизвестные значения → other
    assert r[3]["subject"] is None                                                                  # без body_part не трогаем
    assert {x[0] for x in c.execute("SELECT DISTINCT image_id FROM image_tags")} == {1, 2}
    assert db.migrate(c) == 0                                                                       # повторно — ничего не делает
    before = [tuple(x) for x in c.execute("SELECT * FROM image_tags ORDER BY 1,2,3")]
    db.migrate(c); db.migrate(c)
    assert [tuple(x) for x in c.execute("SELECT * FROM image_tags ORDER BY 1,2,3")] == before
    cols = {x[1] for x in c.execute("PRAGMA table_info(images)")}
    assert set(db._NEW_IMAGE_COLUMNS) <= cols
    c.close()


# --------------------------------------------------------------------------- B-04: теги
@pytest.mark.parametrize("raw,expected", [
    ("  hello   world ", "hello world"), ("a,b;c", "a b c"), ("", ""), (None, ""), (123, "123"), ("x" * 100, "x" * 40),
    ("Тег 🎨 人体", "Тег 🎨 人体"), ("\n\t", ""), (",;", ""),
])
def test_clean_tag(raw, expected):
    assert db.clean_tag(raw) == expected


def test_rebuild_tags_creates_all_facets_and_replaces_old(cx):
    c, lib = cx
    add_book(c)
    add_image(c, lib, 1, subject="nose", domain="figure", topic="gesture", topics=json.dumps(["gesture", "proportions"]),
              kind="diagram", medium="ink", expressions=json.dumps(["fear"]), also_shows=json.dumps(["eyes"]))
    db.rebuild_tags(c, 1)
    got = {(f, v) for f, v in c.execute("SELECT facet,value FROM image_tags WHERE image_id=1")}
    assert {("subject", "nose"), ("subject", "eyes"), ("topic", "gesture"), ("topic", "proportions"), ("kind", "diagram"),
            ("medium", "ink"), ("expression", "fear")} <= got
    c.execute("UPDATE images SET subject='hands', topics='[]', topic='other' WHERE id=1")
    db.rebuild_tags(c, 1)
    got2 = {(f, v) for f, v in c.execute("SELECT facet,value FROM image_tags WHERE image_id=1")}
    assert ("subject", "nose") not in got2 and ("subject", "hands") in got2
    db.rebuild_tags(c, 999)                                   # несуществующая картинка — без ошибки


# --------------------------------------------------------------------------- apply_image_edit
def test_apply_image_edit_returns_false_for_missing_image_or_bad_payload(cx):
    c, lib = cx
    add_book(c); add_image(c, lib, 1)
    assert db.apply_image_edit(c, 999, {"subject": "nose"}) is False
    assert db.apply_image_edit(c, 1, "not a dict") is False
    assert db.apply_image_edit(c, 1, None) is False


@pytest.mark.parametrize("value,expected", [(0, 1), (1, 1), (2, 2), (3, 3), (7, 3), (-4, 1), ("2", 2), ("x", 2), (2.9, 2), (None, None), ("", None)])
def test_apply_image_edit_difficulty_is_clamped_to_1_3(cx, value, expected):
    c, lib = cx
    add_book(c); add_image(c, lib, 1, difficulty=2)
    db.apply_image_edit(c, 1, {"difficulty": value})
    assert c.execute("SELECT difficulty FROM images WHERE id=1").fetchone()[0] == expected


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), 1e999])
def test_apply_image_edit_survives_non_finite_difficulty(cx, value):
    c, lib = cx
    add_book(c); add_image(c, lib, 1, difficulty=2)
    assert db.apply_image_edit(c, 1, {"difficulty": value}) is True
    assert c.execute("SELECT difficulty FROM images WHERE id=1").fetchone()[0] == 2


def test_apply_image_edit_decorative_kind_forces_unusable_and_marks_reviewed(cx):
    c, lib = cx
    add_book(c); add_image(c, lib, 1, usable=1)
    db.apply_image_edit(c, 1, {"kind": "decorative", "usable": True, "expressions": ["fear", "nope", "anger", "joy", "x"]})
    r = c.execute("SELECT * FROM images WHERE id=1").fetchone()
    assert (r["usable"], r["reviewed"], r["tags_source"], r["confidence"]) == (0, 1, "manual", 1.0)
    assert all(e in tx.EXPRESSIONS for e in json.loads(r["expressions"])) and len(json.loads(r["expressions"])) <= 3


def test_apply_image_edit_topic_change_keeps_secondary_topics_and_caps_at_three(cx):
    c, lib = cx
    add_book(c); add_image(c, lib, 1, topic="gesture", topics=json.dumps(["gesture", "proportions", "construction", "other"]))
    db.apply_image_edit(c, 1, {"topic": "proportions"})
    assert json.loads(c.execute("SELECT topics FROM images WHERE id=1").fetchone()[0])[:2] == ["proportions", "gesture"]
    assert len(json.loads(c.execute("SELECT topics FROM images WHERE id=1").fetchone()[0])) <= 3


# --------------------------------------------------------------------------- set_user / existing_image_ids
def test_set_user_semantics_none_keeps_values_and_rating_is_clamped(cx):
    c, lib = cx
    add_book(c); add_image(c, lib, 1)
    db.set_user(c, [1], fav=True, rating=4, add_tags=["a"], note="n")
    db.set_user(c, [1], rating=99)
    row = db.user_map(c)[1]
    assert row == {"fav": 1, "rate": 5, "ut": ["a"], "un": "n"}
    db.set_user(c, [1], rating=-3, fav=False, note="")
    assert db.user_map(c)[1] == {"fav": 0, "rate": 0, "ut": ["a"], "un": ""}


def test_set_user_truncates_note_and_skips_nonexistent_images(cx):
    c, lib = cx
    add_book(c); add_image(c, lib, 1)
    db.set_user(c, [1, 404], note="я" * 5000)
    assert len(db.user_map(c)[1]["un"]) == 4000 and 404 not in db.user_map(c)


def test_existing_image_ids_handles_duplicates_empty_and_large_input(cx):
    c, lib = cx
    add_book(c)
    c.executemany("INSERT INTO images(id,book_id,page,file,bbox) VALUES(?,?,?,?,?)", [(i, 1, i, f"f{i}", f"b{i}") for i in range(1, 1001)])
    c.commit()
    assert db.existing_image_ids(c, []) == set()
    assert db.existing_image_ids(c, [1, 1, 1, 5000]) == {1}
    assert db.existing_image_ids(c, range(1, 1201)) == set(range(1, 1001))        # > одного чанка, без «too many SQL variables»


# --------------------------------------------------------------------------- подборки
def test_collections_lifecycle_and_membership_rules(cx):
    c, lib = cx
    add_book(c)
    for i in (1, 2):
        add_image(c, lib, i)
    cid = db.collection_create(c, "  A   b ", "#fff")
    assert db.collections_list(c) == [{"id": cid, "name": "A b", "color": "#fff", "count": 0}]
    db.collection_set(c, cid, [1, 2, 2, 999], True)                       # дубль и несуществующая картинка
    assert db.collections_list(c)[0]["count"] == 2 and db.collection_members(c) == {1: [cid], 2: [cid]}
    db.collection_set(c, cid, [1], False)
    assert db.collection_members(c) == {2: [cid]}
    with pytest.raises(ValueError):
        db.collection_set(c, 12345, [1], True)
    db.collection_update(c, cid, "   ", None)                              # пустое имя не затирает старое
    assert db.collections_list(c)[0]["name"] == "A b"
    db.collection_delete(c, cid)
    assert db.collections_list(c) == [] and c.execute("SELECT COUNT(*) FROM collection_items").fetchone()[0] == 0


@pytest.mark.parametrize("name", ["", "   ", None])
def test_collection_create_rejects_empty_name(cx, name):
    with pytest.raises(ValueError):
        db.collection_create(cx[0], name)


def test_collection_name_is_truncated_to_60_chars(cx):
    cid = db.collection_create(cx[0], "я" * 200)
    assert len(db.collections_list(cx[0])[0]["name"]) == 60 and cid


# --------------------------------------------------------------------------- удаление картинок
def _bulk_images(c, n):
    add_book(c)
    c.executemany("INSERT INTO images(id,book_id,page,file,bbox) VALUES(?,?,?,?,?)", [(i, 1, i, f"images/1/{i}.jpg", f"b{i}") for i in range(1, n + 1)])
    c.commit()


@pytest.mark.parametrize("n", [1, 399, 400, 401, 801, 5000])
def test_delete_images_handles_chunk_boundaries_and_sqlite_variable_limit(cx, n):
    c, lib = cx
    _bulk_images(c, n)
    c.executemany("INSERT INTO user_meta(image_id,fav) VALUES(?,1)", [(i,) for i in range(1, n + 1)])
    c.commit()
    assert db.delete_images(c, lib, list(range(1, n + 1))) == n
    for t in ("images", "user_meta"):
        assert c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0, t


def test_delete_images_keeps_duplicate_hash_index_in_sync_via_triggers(cx):
    import duplicate_search
    c, lib = cx
    _bulk_images(c, 5)
    duplicate_search.ensure_duplicate_index(c)
    assert c.execute("SELECT COUNT(*) FROM duplicate_hash_index").fetchone()[0] == 5
    db.delete_images(c, lib, [1, 2])
    assert [r[0] for r in c.execute("SELECT image_id FROM duplicate_hash_index ORDER BY 1")] == [3, 4, 5]
    db.delete_book(c, lib, 1)
    assert c.execute("SELECT COUNT(*) FROM duplicate_hash_index").fetchone()[0] == 0


def test_delete_images_ignores_missing_ids_dedupes_and_returns_real_count(cx):
    c, lib = cx
    _bulk_images(c, 3)
    assert db.delete_images(c, lib, [1, 1, 2, 777]) == 2
    assert db.delete_images(c, lib, []) == 0
    assert [r[0] for r in c.execute("SELECT id FROM images")] == [3]


def test_delete_images_thumbnail_glob_does_not_touch_other_ids(cx):
    c, lib = cx
    _bulk_images(c, 11)
    for name in ("1_240.jpg", "1_480.jpg", "11_240.jpg", "10_240.jpg"):
        (lib / "thumbs" / name).write_bytes(b"x")
    db.delete_images(c, lib, [1])
    assert sorted(p.name for p in (lib / "thumbs").iterdir()) == ["10_240.jpg", "11_240.jpg"]


def test_delete_images_never_unlinks_files_outside_library(cx, tmp_path):
    c, lib = cx
    add_book(c)
    victim = tmp_path.parent / "victim_outside.txt"
    victim.write_text("keep me")
    c.execute("INSERT INTO images(id,book_id,page,file,bbox) VALUES(1,1,1,?,'b')", (f"../{victim.name}",))
    c.commit()
    try:
        db.delete_images(c, lib, [1])
        assert victim.read_text() == "keep me"
    finally:
        victim.unlink(missing_ok=True)


def test_delete_images_removes_translations_and_tags(cx):
    c, lib = cx
    add_book(c); add_image(c, lib, 1); db.rebuild_tags(c, 1)
    c.execute("INSERT INTO translations(kind,ref_id,lang,body) VALUES('image',1,'en','{}')")
    c.commit()
    db.delete_images(c, lib, [1])
    assert c.execute("SELECT COUNT(*) FROM translations").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM image_tags").fetchone()[0] == 0


# --------------------------------------------------------------------------- удаление книги / конспектов
def test_delete_book_unknown_id_raises(cx):
    with pytest.raises(ValueError):
        db.delete_book(cx[0], cx[1], 42)


def test_delete_book_cleans_every_related_table_and_directory(cx):
    c, lib = cx
    add_book(c, 1, "Моя книга 人体"); add_book(c, 2, "Other")
    add_image(c, lib, 1, book_id=1); add_image(c, lib, 2, book_id=2)
    c.execute("INSERT INTO page_text(book_id,page,text) VALUES(1,1,'t')")
    c.execute("INSERT INTO page_translations(book_id,page,lang,text,source) VALUES(1,1,'en','x','llm')")
    c.execute("INSERT INTO notes(kind,key,book_id,lang,title,body,created) VALUES('subject','nose',1,'ru','T','B',datetime('now'))")
    nid = c.execute("SELECT id FROM notes").fetchone()[0]
    c.execute("INSERT INTO translations(kind,ref_id,lang,body) VALUES('note',?, 'en','{}')", (nid,))
    c.commit()
    (lib / "translations").mkdir()
    from translate import reader_name
    for ext in (".html", ".md", ".pdf"):
        (lib / "translations" / reader_name("Моя книга 人体", "en").replace(".html", ext)).write_text("x")
    res = db.delete_book(c, lib, 1)
    assert res == {"images": 1, "notes": 1}
    for t, col in (("images", "book_id"), ("page_text", "book_id"), ("page_translations", "book_id"), ("notes", "book_id")):
        assert c.execute(f"SELECT COUNT(*) FROM {t} WHERE {col}=1").fetchone()[0] == 0, t
    assert c.execute("SELECT COUNT(*) FROM translations").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM images WHERE book_id=2").fetchone()[0] == 1
    assert not list((lib / "translations").iterdir()) and (lib / "images" / "2" / "2.jpg").exists()


def test_delete_note_unknown_returns_none(cx):
    assert db.delete_note(cx[0], 12345) is None


# --------------------------------------------------------------------------- C-02: имена файлов читалок
@pytest.mark.parametrize("title", ["CON", "NUL.txt", "a/b\\c:d*e?f\"g<h>i|j", "../../etc/passwd", "", None, "   ", "x" * 500,
                                   "Анатомия 人体 🎨", "name.html", "..", "a\x00b"])
def test_reader_name_is_always_a_safe_single_path_component(title):
    from translate import reader_name
    name = reader_name(title, "en")
    assert name.endswith("_en.html")
    assert "/" not in name and "\\" not in name and ":" not in name and "\x00" not in name and ".." not in name
    assert len(name) <= 60 + len("_en.html") and Path(name).name == name
    assert name.count(".") == 1                                  # единственная точка — перед расширением


# --------------------------------------------------------------------------- состояние практики после удаления картинок
def test_practice_task_survives_deletion_of_its_reference_images(cx):
    import practice
    c, lib = cx
    add_book(c)
    for i in range(1, 4):
        add_image(c, lib, i, subject="nose", usable=1)
    practice.ensure_schema(c)
    task = practice.create_task(c, {"mode": "random", "duration_sec": 60, "rounds": 3})
    row = c.execute("SELECT * FROM practice_tasks WHERE id=?", (task["id"],)).fetchone()
    assert len(practice._task_dict(c, lib, row)["references"]) == 3
    db.delete_images(c, lib, [1, 2, 3])
    shown = practice._task_dict(c, lib, c.execute("SELECT * FROM practice_tasks WHERE id=?", (task["id"],)).fetchone())
    assert shown["references"] == []                  # удалённые картинки пропадают из ссылок, а не ломают выдачу
    assert practice.start_task(c, task["id"])["session_id"]
