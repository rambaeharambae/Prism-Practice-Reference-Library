# -*- coding: utf-8 -*-
"""QA: поиск и объединение дубликатов (B-03, N-06, S-03, S-04, PERF-01, F-07)."""
from __future__ import annotations

import json
import random
import time

import pytest

import duplicate_search as ds
import library_db as db
from conftest import add_book, add_image


@pytest.fixture()
def env(tmp_path):
    lib = tmp_path / "lib"
    for d in ("images", "thumbs"):
        (lib / d).mkdir(parents=True)
    conn = db.connect(lib / "library.db")
    add_book(conn, 1, "A")
    add_book(conn, 2, "B")
    yield conn, lib
    conn.close()


def hx(v: int) -> str:
    return f"{v:016x}"


def flip(rnd: random.Random, value: int, k: int) -> int:
    for bit in rnd.sample(range(64), k):
        value ^= 1 << bit
    return value


def reference_groups(hashes: list[int], threshold: int) -> set[frozenset[int]]:
    """Эталон: тот же консервативный «complete-link», но полным перебором."""
    groups: list[list[int]] = []
    of: dict[int, int] = {}
    for idx, h in enumerate(hashes):
        nb = {j for j in range(idx) if bin(hashes[j] ^ h).count("1") <= threshold}
        chosen = None
        for g in sorted({of[n] for n in nb}):
            if all(m in nb for m in groups[g]):
                chosen = g
                break
        if chosen is None:
            chosen = len(groups)
            groups.append([])
        groups[chosen].append(idx)
        of[idx] = chosen
    return {frozenset(g) for g in groups if len(g) >= 2}


# --------------------------------------------------------------------------- PERF-01: эквивалентность алгоритма
@pytest.mark.parametrize("threshold", [0, 1, 4, 8, 9, 12, 16, 32])
@pytest.mark.parametrize("seed", [1, 2])
def test_find_groups_matches_bruteforce_reference(env, threshold, seed):
    conn, lib = env
    rnd = random.Random(seed * 100 + threshold)
    values = []
    for _ in range(40):
        base = rnd.getrandbits(64)
        values.append(base)
        for k in rnd.sample([0, 1, 2, 3, 5, 8, 9, 12, 16], 4):
            values.append(flip(rnd, base, k))
    rnd.shuffle(values)
    for i, v in enumerate(values, 1):
        add_image(conn, lib, i, book_id=1, page=i, phash=hx(v), real_file=False)
    conn.commit()
    got = ds.find_groups(conn, lib, threshold=threshold, batch_size=7)
    got_sets = {frozenset(r["id"] - 1 for r in g) for g in got["groups"]}
    assert got_sets == reference_groups(values, threshold)
    assert got["checked"] == len(values) and got["threshold"] == threshold


def test_find_groups_is_complete_link_not_transitive(env):
    conn, lib = env
    a = 0
    b = (1 << 8) - 1                 # расстояние a–b = 8
    c = ((1 << 16) - 1)              # a–c = 16, b–c = 8
    for i, v in enumerate((a, b, c), 1):
        add_image(conn, lib, i, phash=hx(v), page=i, real_file=False)
    conn.commit()
    groups = ds.find_groups(conn, lib, threshold=8)["groups"]
    assert sorted(sorted(r["id"] for r in g) for g in groups) == [[1, 2]]       # c не присоединяется «цепочкой»


def test_find_groups_ignores_missing_or_malformed_hashes(env):
    conn, lib = env
    values = ["", None, "zz", "g" * 16, "1" * 17, "0x" + "ab" * 8, "AB" * 8, "ab" * 8]
    for i, v in enumerate(values, 1):
        add_image(conn, lib, i, phash=v, page=i, real_file=False)
    conn.commit()
    ids = sorted(sorted(r["id"] for r in g) for g in ds.find_groups(conn, lib, threshold=0)["groups"])
    assert ids == [[6, 7, 8]]                                                  # 0x-префикс и регистр не важны


def test_find_groups_book_filter_and_recommended_keeper(env):
    conn, lib = env
    for i, (book, page) in enumerate([(1, 1), (1, 2), (2, 1), (2, 2)], 1):
        add_image(conn, lib, i, book_id=book, page=page, phash=hx(0xFFFF), real_file=False, w=10 * i, h=10 * i)
    conn.commit()
    all_groups = ds.find_groups(conn, lib, threshold=0)["groups"]
    assert len(all_groups) == 1 and len(all_groups[0]) == 4
    only_b = ds.find_groups(conn, lib, threshold=0, book_id=2)["groups"]
    assert [sorted(r["id"] for r in g) for g in only_b] == [[3, 4]]
    assert only_b[0][0]["id"] == 4 and only_b[0][0]["recommended_keeper"] is True      # больше пикселей → рекомендован
    assert not any(r.get("recommended_keeper") for r in only_b[0][1:])


@pytest.mark.parametrize("threshold,expected", [(-5, 0), (0, 0), ("7", 7), (32, 32), (500, 32), (True, 1)])
def test_find_groups_threshold_is_clamped_to_0_32(env, threshold, expected):
    assert ds.find_groups(*env, threshold=threshold)["threshold"] == expected


@pytest.mark.parametrize("threshold", ["abc", None, "", [1], "1.5"])
def test_find_groups_rejects_non_integer_threshold(env, threshold):
    with pytest.raises(ValueError):
        ds.find_groups(*env, threshold=threshold)


@pytest.mark.parametrize("book", ["abc", "1; DROP TABLE images", [1]])
def test_find_groups_rejects_bad_book_id(env, book):
    with pytest.raises(ValueError):
        ds.find_groups(*env, threshold=8, book_id=book)


def test_find_groups_on_large_input_finishes_quickly(env):
    conn, lib = env
    rnd = random.Random(5)
    conn.executemany("INSERT INTO images(id,book_id,page,file,bbox,phash,w,h) VALUES(?,?,?,?,?,?,?,?)",
                     [(i, 1, i, f"images/1/{i}.jpg", f"b{i}", hx(rnd.getrandbits(64)), 10, 10) for i in range(1, 3001)])
    conn.commit()
    t0 = time.time()
    res = ds.find_groups(conn, lib, threshold=8)
    assert res["checked"] == 3000 and time.time() - t0 < 20


def test_cancel_event_stops_find_groups(env):
    import threading
    conn, lib = env
    for i in range(1, 30):
        add_image(conn, lib, i, phash=hx(i), page=i, real_file=False)
    conn.commit()
    ev = threading.Event()
    ev.set()
    with pytest.raises(ds.DuplicateScanCancelled):
        ds.find_groups(conn, lib, threshold=8, cancel_event=ev)


# --------------------------------------------------------------------------- merge: данные
def _two_images(conn, lib, **dup_extra):
    add_image(conn, lib, 1, page=1, phash=hx(1), w=100, h=100, keywords=json.dumps(["a"]))
    add_image(conn, lib, 2, page=2, phash=hx(1), w=50, h=50, keywords=json.dumps(["b"]), **dup_extra)
    conn.commit()


def test_merge_unions_user_state_tags_collections_and_translations(env):
    conn, lib = env
    _two_images(conn, lib, description="описание дубликата")
    db.set_user(conn, [1], fav=False, rating=2, add_tags=["k"], note="n1")
    db.set_user(conn, [2], fav=True, rating=5, add_tags=["d"], note="n2")
    c1 = db.collection_create(conn, "C1")
    c2 = db.collection_create(conn, "C2")
    db.collection_set(conn, c1, [1], True)
    db.collection_set(conn, c2, [2], True)
    for iid, lang in ((1, "en"), (2, "en"), (2, "zh")):
        conn.execute("INSERT INTO translations(kind,ref_id,lang,body) VALUES('image',?,?,?)", (iid, lang, f'{{"from":{iid}}}'))
    db.rebuild_tags(conn, 1); db.rebuild_tags(conn, 2)
    conn.commit()
    res = ds.merge_images(conn, lib, 1, [2])
    assert res == {"ok": True, "keeper_id": 1, "merged": [2], "archived": 1}
    assert conn.execute("SELECT COUNT(*) FROM images WHERE id=2").fetchone()[0] == 0
    u = db.user_map(conn)[1]
    assert u["fav"] == 1 and u["rate"] == 5 and set(u["ut"]) == {"k", "d"} and "n1" in u["un"] and "n2" in u["un"]
    assert sorted(db.collection_members(conn)[1]) == sorted([c1, c2])
    tr = {(r["lang"], r["body"]) for r in conn.execute("SELECT lang,body FROM translations WHERE kind='image' AND ref_id=1")}
    assert tr == {("en", '{"from":1}'), ("zh", '{"from":2}')}                         # у хранителя уже был en — не перезаписан
    keeper = conn.execute("SELECT description, keywords FROM images WHERE id=1").fetchone()
    assert keeper["description"] == "описание дубликата" and set(json.loads(keeper["keywords"])) == {"a", "b"}
    for t in ("user_meta", "image_tags", "collection_items"):
        assert conn.execute(f"SELECT COUNT(*) FROM {t} WHERE image_id=2").fetchone()[0] == 0, t
    assert conn.execute("SELECT COUNT(*) FROM translations WHERE ref_id=2").fetchone()[0] == 0


def test_merge_archives_source_file_and_full_row_for_manual_restore(env):
    conn, lib = env
    _two_images(conn, lib)
    ds.merge_images(conn, lib, 1, [2])
    assert (lib / "images" / "1" / "1.jpg").is_file() and not (lib / "images" / "1" / "2.jpg").exists()
    arch = conn.execute("SELECT * FROM duplicate_merge_archive").fetchall()
    assert len(arch) == 1 and arch[0]["keeper_id"] == 1 and arch[0]["source_id"] == 2
    assert (lib / arch[0]["archived_file"]).is_file()
    payload = json.loads(arch[0]["payload"])
    assert payload["image"]["id"] == 2 and payload["image"]["file"] == "images/1/2.jpg"


def test_merge_does_not_move_a_file_shared_with_the_keeper_or_other_rows(env):
    conn, lib = env
    add_image(conn, lib, 1, page=1, phash=hx(1))
    conn.execute("INSERT INTO images(id,book_id,page,file,bbox,phash,w,h) VALUES(2,1,2,'images/1/1.jpg','b2',?,10,10)", (hx(1),))
    conn.commit()
    ds.merge_images(conn, lib, 1, [2])
    assert (lib / "images" / "1" / "1.jpg").is_file()


def test_merge_removes_cached_thumbnails_of_merged_images_only(env):
    conn, lib = env
    _two_images(conn, lib)
    for n in ("1_240.jpg", "2_240.jpg", "2_480.jpg", "12_240.jpg"):
        (lib / "thumbs" / n).write_bytes(b"x")
    ds.merge_images(conn, lib, 1, [2])
    assert sorted(p.name for p in (lib / "thumbs").iterdir()) == ["12_240.jpg", "1_240.jpg"]


# --------------------------------------------------------------------------- S-03: повторное объединение
def test_second_merge_of_same_pair_is_rejected_and_changes_nothing(env):
    conn, lib = env
    _two_images(conn, lib)
    ds.merge_images(conn, lib, 1, [2])
    snapshot = ([tuple(r) for r in conn.execute("SELECT * FROM images")], conn.execute("SELECT COUNT(*) FROM duplicate_merge_archive").fetchone()[0])
    with pytest.raises(ValueError, match="больше не существуют"):
        ds.merge_images(conn, lib, 1, [2])
    assert ([tuple(r) for r in conn.execute("SELECT * FROM images")], conn.execute("SELECT COUNT(*) FROM duplicate_merge_archive").fetchone()[0]) == snapshot


def test_merge_of_several_duplicates_keeps_unions_from_all_of_them(env):
    conn, lib = env
    add_image(conn, lib, 1, page=1, phash=hx(1))
    for i, kw in ((2, "b"), (3, "c"), (4, "d")):
        add_image(conn, lib, i, page=i, phash=hx(1), keywords=json.dumps([kw]))
    conn.commit()
    ds.merge_images(conn, lib, 1, [2, 3, 3, 4])                       # повтор id в списке — один раз
    assert set(json.loads(conn.execute("SELECT keywords FROM images WHERE id=1").fetchone()[0])) == {"b", "c", "d"}
    assert conn.execute("SELECT COUNT(*) FROM duplicate_merge_archive").fetchone()[0] == 3


# --------------------------------------------------------------------------- S-04: откат при сбое
def test_failure_in_the_middle_of_merge_rolls_back_db_and_restores_files(env, monkeypatch):
    conn, lib = env
    _two_images(conn, lib)
    db.set_user(conn, [1], rating=1, add_tags=["x"])
    db.set_user(conn, [2], rating=4, add_tags=["y"])
    before_images = [tuple(r) for r in conn.execute("SELECT * FROM images ORDER BY id")]
    before_user = [tuple(r) for r in conn.execute("SELECT * FROM user_meta ORDER BY image_id")]

    def boom(values):
        raise RuntimeError("сбой при слиянии тегов")

    monkeypatch.setattr(ds, "_merge_json_lists", boom)
    with pytest.raises(RuntimeError):
        ds.merge_images(conn, lib, 1, [2])
    assert [tuple(r) for r in conn.execute("SELECT * FROM images ORDER BY id")] == before_images
    assert [tuple(r) for r in conn.execute("SELECT * FROM user_meta ORDER BY image_id")] == before_user
    assert (lib / "images" / "1" / "2.jpg").is_file()                              # файл вернулся на место
    assert not list((lib / "duplicate_archive").iterdir())
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "duplicate_merge_archive" in tables:
        assert conn.execute("SELECT COUNT(*) FROM duplicate_merge_archive").fetchone()[0] == 0
    assert not conn.in_transaction
    monkeypatch.undo()
    assert ds.merge_images(conn, lib, 1, [2])["ok"] is True                        # после сбоя повтор проходит


def test_two_connections_cannot_merge_the_same_pair_twice(env):
    conn, lib = env
    _two_images(conn, lib)
    other = db.connect(lib / "library.db")
    try:
        ds.merge_images(conn, lib, 1, [2])
        with pytest.raises(ValueError):
            ds.merge_images(other, lib, 1, [2])
    finally:
        other.close()


# --------------------------------------------------------------------------- N-06: некорректные запросы
@pytest.mark.parametrize("keeper,dups", [
    (1, []), (1, [1]), (0, [2]), (-1, [2]), (1, [0]), (1, [-2]), ("a", [2]), (1, ["b"]), (None, [2]), (1, None), (1, [999]), (999, [2]),
    (1, list(range(2, 103))),
])
def test_merge_validation_rejects_bad_requests_without_side_effects(env, keeper, dups):
    conn, lib = env
    _two_images(conn, lib)
    for fn in (ds.merge_images, ds.preview_merge):
        with pytest.raises((ValueError, TypeError)):
            fn(conn, lib, keeper, dups)
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 2 and (lib / "images" / "1" / "2.jpg").is_file()


def test_merge_across_books_is_forbidden(env):
    conn, lib = env
    add_image(conn, lib, 1, book_id=1, phash=hx(1)); add_image(conn, lib, 2, book_id=2, phash=hx(1))
    conn.commit()
    with pytest.raises(ValueError, match="разными книгами"):
        ds.merge_images(conn, lib, 1, [2])


def test_preview_does_not_modify_anything_and_reports_counts(env):
    conn, lib = env
    _two_images(conn, lib, description="x")
    db.set_user(conn, [2], note="note", add_tags=["t"])
    db.rebuild_tags(conn, 2)
    before = [tuple(r) for r in conn.execute("SELECT * FROM images")]
    pv = ds.preview_merge(conn, lib, 1, [2])
    assert pv["will_merge"]["user_notes"] == 1 and "description" in pv["will_merge"]["metadata_fields"]
    assert [tuple(r) for r in conn.execute("SELECT * FROM images")] == before and (lib / "images" / "1" / "2.jpg").is_file()


def test_merge_never_touches_files_outside_library(env, tmp_path):
    conn, lib = env
    victim = tmp_path / "victim.jpg"
    victim.write_bytes(b"precious")
    add_image(conn, lib, 1, page=1, phash=hx(1))
    conn.execute("INSERT INTO images(id,book_id,page,file,bbox,phash,w,h) VALUES(2,1,2,?,'b2',?,10,10)", ("../victim.jpg", hx(1)))
    conn.commit()
    ds.merge_images(conn, lib, 1, [2])
    assert victim.read_bytes() == b"precious"


# --------------------------------------------------------------------------- API
def test_api_merge_conflict_codes_and_threshold_validation(server, app, lib):
    conn = db.connect(app.db_path)
    add_book(conn, 1, "A")
    add_image(conn, lib, 1, page=1, phash=hx(1)); add_image(conn, lib, 2, page=2, phash=hx(1))
    conn.commit()
    status, resp = server.json("POST", "/api/duplicates/merge", {"keeper_id": 1, "duplicate_ids": [2]})
    assert status == 200 and resp["ok"]
    status, resp = server.json("POST", "/api/duplicates/merge", {"keeper_id": 1, "duplicate_ids": [2]})
    assert status in (400, 409) and resp["error"]
    for body in ({}, {"keeper_id": "x", "duplicate_ids": [1]}, {"keeper_id": 1, "duplicate_ids": "2"}, {"keeper_id": 1, "duplicate_ids": [1]}):
        assert 400 <= server.json("POST", "/api/duplicates/merge", body)[0] < 500, body
        assert 400 <= server.json("POST", "/api/duplicates/preview", body)[0] < 500, body
    for body in ({"threshold": "abc"}, {"threshold": [1]}, {"threshold": None, "book_id": "x"}, {"book_id": {"a": 1}}):
        status, _ = server.json("POST", "/api/duplicates/tasks", body)
        assert 400 <= status < 500, body
    conn.close()
