# -*- coding: utf-8 -*-
"""Duplicate detection and loss-aware merge operations for Prism Practice."""
from __future__ import annotations
import json
import math
import os
import shutil
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from pathlib import Path

import numpy as np

import reference_board

MULTI_FIELDS = {"also_shows", "topics", "expressions", "keywords"}
CONTENT_FIELDS = (
    "chapter", "section_path", "caption", "context", "fig_label", "subject", "domain",
    "also_shows", "topic", "topics", "kind", "medium", "difficulty", "usable",
    "description", "instruction", "keywords", "confidence", "tags_source", "analyzed",
    "error", "reviewed", "embedding", "palette", "is_color", "hue", "temperature",
    "lightness", "tax_ver", "expressions", "analysis_level", "book_note",
)
IDENTITY_FIELDS = {"id", "book_id", "page", "unit", "file", "w", "h", "bbox", "phash"}

def _json_list(value):
    if not value:
        return []
    try:
        v = json.loads(value) if isinstance(value, str) else value
        return v if isinstance(v, list) else []
    except (TypeError, ValueError):
        return []

def _hash(value):
    try:
        s = str(value).strip().lower().removeprefix("0x")
        if not s or len(s) > 16:
            return None
        return int(s, 16)
    except (TypeError, ValueError):
        return None

def _bit_count(value):
    return value.bit_count() if hasattr(int, "bit_count") else bin(value).count("1")

def _metadata_count(row):
    return sum(1 for k in CONTENT_FIELDS if row.get(k) not in (None, "", "[]", "0") and row.get(k) != 0)

def candidate_quality(row, lib: Path):
    """Deterministic recommendation tuple; confidence/analysis and usable are quality proxies."""
    path = (Path(lib) / str(row.get("file") or "")).resolve()
    size = path.stat().st_size if path.is_file() and Path(lib).resolve() in path.parents else 0
    pixels = max(0, int(row.get("w") or 0)) * max(0, int(row.get("h") or 0))
    return (
        int(bool(row.get("usable", 1))),
        int(row.get("analysis_level") or 0),
        float(row.get("confidence") or 0),
        _metadata_count(row),
        pixels,
        size,
    )

def _row_dict(row):
    return dict(row)


def _hamming_distances(values, popcount_table):
    """Vectorized uint64 popcount, with a compatibility fallback for NumPy < 2.0."""
    bitwise_count = getattr(np, "bitwise_count", None)
    if callable(bitwise_count):
        return bitwise_count(values)
    byte_values = values.view(np.uint8).reshape(-1, 8)
    return popcount_table[byte_values].sum(axis=1)


class _MultiIndex:
    """Multi-index hashing for complete Hamming-radius candidate retrieval.

    Splitting a 64-bit hash into radius+1 disjoint segments guarantees that
    every pair within the requested radius shares at least one full segment.
    NumPy performs candidate verification in vectorized byte-popcount batches.
    """
    def __init__(self, expected_count: int, radius: int):
        self.radius = int(radius)
        size = max(0, int(expected_count))
        self.values = np.zeros(size, dtype=np.uint64)
        self._seen = np.zeros(size, dtype=np.uint32)
        self._stamp = 0
        self.buckets = []
        self.parts = []
        part_count = self.radius + 1
        base, extra = divmod(64, part_count)
        offset = 0
        for part_no in range(part_count):
            width = base + (1 if part_no < extra else 0)
            mask = (1 << width) - 1
            self.parts.append((offset, mask))
            self.buckets.append(defaultdict(list))
            offset += width
        self._popcount = np.fromiter((i.bit_count() for i in range(256)), dtype=np.uint8, count=256)

    def add(self, value: int, index: int) -> None:
        self.values[index] = np.uint64(value)
        for buckets, (shift, mask) in zip(self.buckets, self.parts):
            buckets[(value >> shift) & mask].append(index)

    def query(self, value: int):
        self._stamp += 1
        stamp = self._stamp
        candidate_parts = []
        for buckets, (shift, mask) in zip(self.buckets, self.parts):
            matches = buckets.get((value >> shift) & mask)
            if not matches:
                continue
            indexes = np.asarray(matches, dtype=np.intp)
            unseen = indexes[self._seen[indexes] != stamp]
            if unseen.size:
                self._seen[unseen] = stamp
                candidate_parts.append(unseen)
        if not candidate_parts:
            return []
        if len(candidate_parts) == 1 and self.radius == 0:
            return candidate_parts[0].tolist()
        candidates = candidate_parts[0] if len(candidate_parts) == 1 else np.concatenate(candidate_parts)
        differences = np.bitwise_xor(self.values[candidates], np.uint64(value))
        distances = _hamming_distances(differences, self._popcount)
        return candidates[distances <= self.radius].tolist()


class _BKTree:
    """Burkhard-Keller tree for exact Hamming-radius candidate lookup."""
    def __init__(self):
        self.root = None

    def add(self, value, index):
        if self.root is None:
            self.root = [value, [index], {}]
            return
        node = self.root
        while True:
            distance = _bit_count(value ^ node[0])
            if distance == 0:
                node[1].append(index)
                return
            child = node[2].get(distance)
            if child is None:
                node[2][distance] = [value, [index], {}]
                return
            node = child

    def query(self, value, radius):
        if self.root is None:
            return []
        found, stack = [], [self.root]
        while stack:
            node = stack.pop()
            distance = _bit_count(value ^ node[0])
            if distance <= radius:
                found.extend(node[1])
            low, high = distance - radius, distance + radius
            for edge, child in node[2].items():
                if low <= edge <= high:
                    stack.append(child)
        return found


def _quality_for_row(args):
    row, lib = args
    row["url"] = f"/thumb/{int(row['id'])}?s=480"
    row["file_exists"] = _safe_file(lib, row.get("file")) is not None
    row["quality"] = list(candidate_quality(row, lib))
    return row


class DuplicateScanCancelled(Exception):
    """Raised when a duplicate-index or search operation is cancelled."""


_DUPLICATE_INDEX_VERSION = "1"


def _check_cancel(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise DuplicateScanCancelled("Поиск дубликатов отменён.")


def ensure_duplicate_index(conn: sqlite3.Connection, batch_size: int = 2048,
                            cancel_event=None, progress_callback=None):
    """Create and incrementally maintain a persistent SQLite fingerprint index.

    Triggers keep the index synchronized with image inserts, hash updates and
    deletes. A version marker is written only after the initial backfill commits.
    """
    try:
        batch_size = max(1, min(16384, int(batch_size)))
    except (TypeError, ValueError):
        batch_size = 2048
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS duplicate_hash_index(
            image_id INTEGER PRIMARY KEY, phash TEXT, book_id INTEGER,
            page INTEGER, file TEXT, w INTEGER, h INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_duplicate_hash_index_hash
            ON duplicate_hash_index(phash);
        CREATE INDEX IF NOT EXISTS idx_duplicate_hash_index_book_page
            ON duplicate_hash_index(book_id, page, image_id);
        CREATE TABLE IF NOT EXISTS duplicate_index_meta(
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS duplicate_hash_index_ai AFTER INSERT ON images BEGIN
            INSERT OR REPLACE INTO duplicate_hash_index(image_id,phash,book_id,page,file,w,h)
            VALUES(NEW.id,NEW.phash,NEW.book_id,NEW.page,NEW.file,NEW.w,NEW.h);
        END;
        CREATE TRIGGER IF NOT EXISTS duplicate_hash_index_au
        AFTER UPDATE OF phash,book_id,page,file,w,h ON images BEGIN
            INSERT OR REPLACE INTO duplicate_hash_index(image_id,phash,book_id,page,file,w,h)
            VALUES(NEW.id,NEW.phash,NEW.book_id,NEW.page,NEW.file,NEW.w,NEW.h);
        END;
        CREATE TRIGGER IF NOT EXISTS duplicate_hash_index_ad AFTER DELETE ON images BEGIN
            DELETE FROM duplicate_hash_index WHERE image_id=OLD.id;
        END;
    """)
    version = conn.execute("SELECT value FROM duplicate_index_meta WHERE key='version'").fetchone()
    if version and version[0] == _DUPLICATE_INDEX_VERSION:
        return {"ready": True, "rebuilt": False,
                "indexed": int(conn.execute("SELECT COUNT(*) FROM duplicate_hash_index").fetchone()[0])}

    conn.execute("DELETE FROM duplicate_hash_index")
    conn.commit()
    total = int(conn.execute("SELECT COUNT(*) FROM images").fetchone()[0])
    last_id = 0
    done = 0
    while True:
        _check_cancel(cancel_event)
        batch = conn.execute(
            "SELECT id,phash,book_id,page,file,w,h FROM images WHERE id>? ORDER BY id LIMIT ?",
            (last_id, batch_size),
        ).fetchall()
        if not batch:
            break
        conn.executemany(
            "INSERT OR REPLACE INTO duplicate_hash_index(image_id,phash,book_id,page,file,w,h) VALUES(?,?,?,?,?,?,?)",
            [tuple(r) for r in batch],
        )
        last_id = int(batch[-1]["id"] if isinstance(batch[-1], sqlite3.Row) else batch[-1][0])
        done += len(batch)
        conn.commit()
        if progress_callback:
            progress_callback("Построение индекса", done, total)
    _check_cancel(cancel_event)
    conn.execute("INSERT OR REPLACE INTO duplicate_index_meta(key,value) VALUES('version',?)",
                 (_DUPLICATE_INDEX_VERSION,))
    conn.commit()
    return {"ready": True, "rebuilt": True,
            "indexed": int(conn.execute("SELECT COUNT(*) FROM duplicate_hash_index").fetchone()[0])}


def find_groups(conn: sqlite3.Connection, lib: Path, threshold: int = 8, book_id=None,
                workers: int | None = None, batch_size: int = 2048,
                cancel_event=None, progress_callback=None):
    """Find complete-link duplicate groups using a persistent BK-tree source index.

    Only compact fingerprint rows are scanned. Full image records are loaded for
    duplicate groups only. SQLite access remains on the calling thread.
    """
    try:
        threshold = int(threshold)
    except (TypeError, ValueError):
        raise ValueError("Порог должен быть целым числом.")
    threshold = max(0, min(32, threshold))
    try:
        batch_size = max(1, min(16384, int(batch_size)))
    except (TypeError, ValueError):
        batch_size = 2048
    ensure_duplicate_index(conn, batch_size=batch_size, cancel_event=cancel_event)
    sql = """SELECT x.image_id AS id, x.phash, x.book_id, x.page, b.title AS book_title
             FROM duplicate_hash_index x LEFT JOIN books b ON b.id=x.book_id
             WHERE COALESCE(x.phash,'')<>''"""
    args = []
    if book_id not in (None, ""):
        try:
            args.append(int(book_id))
        except (TypeError, ValueError):
            raise ValueError("Некорректный номер книги.")
        sql += " AND x.book_id=?"
    sql += " ORDER BY x.book_id,x.page,x.image_id"
    total = int(conn.execute("SELECT COUNT(*) FROM duplicate_hash_index WHERE COALESCE(phash,'')<>''" +
                             (" AND book_id=?" if args else ""), args).fetchone()[0])
    cursor = conn.execute(sql, args)
    rows = []
    try:
        while True:
            _check_cancel(cancel_event)
            batch = cursor.fetchmany(batch_size)
            if not batch:
                break
            rows.extend(_row_dict(r) for r in batch)
            if progress_callback:
                progress_callback("Чтение индекса", len(rows), total)
    finally:
        cursor.close()

    candidate_index = _MultiIndex(len(rows), threshold) if threshold <= 8 else _BKTree()
    groups = []
    group_for_index = {}
    for idx, row in enumerate(rows):
        if idx % 256 == 0:
            _check_cancel(cancel_event)
            if progress_callback:
                progress_callback("Сопоставление хэшей", idx, total)
        value = _hash(row.get("phash"))
        if value is None:
            continue
        candidates = candidate_index.query(value) if threshold <= 8 else candidate_index.query(value, threshold)
        neighbours = set(candidates)
        candidate_groups = sorted({group_for_index[n] for n in neighbours})
        selected = None
        # Preserve conservative complete-link behavior; no transitive chaining.
        for group_id in candidate_groups:
            members = groups[group_id]
            if all(member in neighbours for member in members):
                selected = group_id
                break
        if selected is None:
            selected = len(groups)
            groups.append([])
        groups[selected].append(idx)
        group_for_index[idx] = selected
        candidate_index.add(value, idx)
    _check_cancel(cancel_event)

    if workers is None:
        worker_count = min(8, os.cpu_count() or 2)
    else:
        worker_count = max(1, min(16, int(workers)))
    result = []
    duplicate_groups = [indexes for indexes in groups if len(indexes) >= 2]
    title_by_id = {int(row["id"]): row.get("book_title") for row in rows}
    for group_no, indexes in enumerate(duplicate_groups, 1):
        _check_cancel(cancel_event)
        ids = [int(rows[i]["id"]) for i in indexes]
        full = _load_images(conn, ids)
        group = [full[i] for i in ids if i in full]
        for row in group:
            row["book_title"] = title_by_id.get(int(row["id"]))
        if worker_count > 1 and len(group) >= 128:
            with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="dup-meta") as pool:
                group = list(pool.map(_quality_for_row, ((r, lib) for r in group)))
        else:
            group = [_quality_for_row((r, lib)) for r in group]
        group.sort(key=lambda r: tuple(r["quality"]), reverse=True)
        group[0]["recommended_keeper"] = True
        result.append(group)
        if progress_callback:
            progress_callback("Оценка найденных групп", group_no, len(duplicate_groups))
    result.sort(key=lambda g: (-len(g), str(g[0].get("book_title") or ""), int(g[0]["page"] or 0)))
    _check_cancel(cancel_event)
    return {"groups": result, "checked": len(rows), "threshold": threshold}

def _safe_file(lib, rel):
    base = Path(lib).resolve()
    if not rel:
        return None
    p = (base / str(rel)).resolve()
    return p if base in p.parents and p.is_file() else None

def _load_images(conn, ids):
    out = {}
    for start in range(0, len(ids), 500):
        part = ids[start:start + 500]
        marks = ",".join("?" for _ in part)
        rows = conn.execute(
            f"SELECT i.*,b.title AS book_title FROM images i LEFT JOIN books b ON b.id=i.book_id WHERE i.id IN ({marks})",
            part,
        ).fetchall()
        out.update({int(r["id"]): dict(r) for r in rows})
    return out

def _validate_merge(conn, lib, keeper_id, duplicate_ids):
    try:
        keeper_id = int(keeper_id)
        ids = list(dict.fromkeys(int(x) for x in duplicate_ids))
    except (TypeError, ValueError):
        raise ValueError("Некорректные ID изображений.")
    if keeper_id <= 0 or not ids or len(ids) > 100 or any(x <= 0 for x in ids):
        raise ValueError("Нужно выбрать оригинал и от 1 до 100 дубликатов.")
    if keeper_id in ids:
        raise ValueError("Оригинал не может одновременно быть дубликатом.")
    rows = _load_images(conn, [keeper_id] + ids)
    if len(rows) != len(ids) + 1:
        raise ValueError("Одно или несколько изображений больше не существуют.")
    keeper = rows[keeper_id]
    if any(rows[x]["book_id"] != keeper["book_id"] for x in ids):
        raise ValueError("Объединение между разными книгами запрещено: оно потеряло бы привязку к странице и книге.")
    return keeper, [rows[x] for x in ids]

def preview_merge(conn, lib: Path, keeper_id, duplicate_ids):
    keeper, duplicates = _validate_merge(conn, lib, keeper_id, duplicate_ids)
    um = conn.execute("SELECT * FROM user_meta WHERE image_id=?", (keeper_id,)).fetchone()
    user = dict(um) if um else {}
    dup_users = {int(r["image_id"]): dict(r) for r in conn.execute(
        "SELECT * FROM user_meta WHERE image_id IN (%s)" % ",".join("?" for _ in duplicates),
        [r["id"] for r in duplicates])}
    tags = conn.execute("SELECT image_id,facet,value FROM image_tags WHERE image_id IN (%s)" %
                        ",".join("?" for _ in [keeper] + duplicates), [keeper_id] + [r["id"] for r in duplicates]).fetchall()
    collections = conn.execute("SELECT image_id,collection_id FROM collection_items WHERE image_id IN (%s)" %
                               ",".join("?" for _ in [keeper] + duplicates), [keeper_id] + [r["id"] for r in duplicates]).fetchall()
    translations = conn.execute("SELECT ref_id,lang FROM translations WHERE kind='image' AND ref_id IN (%s)" %
                                ",".join("?" for _ in duplicates), [r["id"] for r in duplicates]).fetchall()
    return {
        "keeper": {"id": keeper_id, "page": keeper["page"], "book_title": keeper.get("book_title"),
                   "file": keeper["file"], "w": keeper["w"], "h": keeper["h"],
                   "quality": list(candidate_quality(keeper, lib))},
        "duplicates": [{"id": r["id"], "page": r["page"], "file": r["file"], "w": r["w"], "h": r["h"],
                        "quality": list(candidate_quality(r, lib))} for r in duplicates],
        "will_merge": {
            "image_tags": len(tags), "collection_links": len(collections),
            "user_notes": sum(1 for u in [user, *dup_users.values()] if u.get("note")),
            "translations": len(translations),
            "metadata_fields": [k for k in CONTENT_FIELDS if any(r.get(k) not in (None, "", "[]") for r in duplicates) and keeper.get(k) in (None, "", "[]")],
        },
        "warning": "Оригинал остаётся в библиотеке. Исходные файлы дубликатов и полный снимок их записей сохраняются в duplicate_archive для восстановления вручную.",
    }

def _merge_json_lists(values):
    out, seen = [], set()
    for value in values:
        for item in _json_list(value):
            marker = json.dumps(item, ensure_ascii=False, sort_keys=True)
            if marker not in seen:
                seen.add(marker); out.append(item)
    return json.dumps(out, ensure_ascii=False)

_MERGED_NOTE_LABEL = {"ru": "[Из объединённого изображения #{}]", "en": "[From merged image #{}]", "zh": "[来自已合并图片 #{}]"}

def _merge_text_notes(values, lang="ru"):
    template = _MERGED_NOTE_LABEL.get(lang, _MERGED_NOTE_LABEL["ru"])
    out, seen = [], set()
    for label, value in values:
        value = str(value or "").strip()
        if value and value not in seen:
            seen.add(value)
            out.append((template.format(label) + "\n" if label else "") + value)
    return "\n\n".join(out)

def merge_images(conn: sqlite3.Connection, lib: Path, keeper_id, duplicate_ids, lang="ru"):
    """Merge DB metadata transactionally; preserve original files and source rows in archive."""
    lib = Path(lib).resolve()
    keeper, duplicates = _validate_merge(conn, lib, keeper_id, duplicate_ids)
    keeper_id = int(keeper_id)
    dup_ids = [int(r["id"]) for r in duplicates]
    archive_dir = lib / "duplicate_archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    moved = []
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Revalidate under write lock to avoid stale preview / concurrent edits.
        keeper, duplicates = _validate_merge(conn, lib, keeper_id, dup_ids)
        for dup in duplicates:
            # Refresh keeper after each source so unions from earlier sources are retained.
            keeper = dict(conn.execute("SELECT * FROM images WHERE id=?", (keeper_id,)).fetchone())
            did = int(dup["id"])
            user = conn.execute("SELECT * FROM user_meta WHERE image_id=?", (did,)).fetchone()
            tags = [dict(x) for x in conn.execute("SELECT facet,value FROM image_tags WHERE image_id=?", (did,))]
            cols = [int(x[0]) for x in conn.execute("SELECT collection_id FROM collection_items WHERE image_id=?", (did,))]
            trans = [dict(x) for x in conn.execute("SELECT lang,body,model,created FROM translations WHERE kind='image' AND ref_id=?", (did,))]
            source = dict(dup)
            payload = {"image": source, "user_meta": dict(user) if user else None,
                       "image_tags": tags, "collections": cols, "translations": trans,
                       "reference_boards": reference_board.transfer_image(conn, did, keeper_id)}
            src = _safe_file(lib, dup.get("file"))
            archived_rel = ""
            if src and str(dup.get("file") or "") != str(keeper.get("file") or ""):
                # Never move the keeper's file; also avoid moving files still referenced elsewhere.
                refs = conn.execute("SELECT COUNT(*) FROM images WHERE file=? AND id NOT IN (%s)" %
                                    ",".join("?" for _ in [keeper_id] + dup_ids),
                                    [dup["file"], keeper_id, *dup_ids]).fetchone()[0]
                if not refs:
                    target = archive_dir / f"{int(time.time()*1000)}_{did}_{src.name}"
                    n = 1
                    while target.exists():
                        target = archive_dir / f"{int(time.time()*1000)}_{did}_{n}_{src.name}"; n += 1
                    os.replace(src, target)
                    moved.append((target, src))
                    archived_rel = str(target.relative_to(lib))
            conn.execute("""CREATE TABLE IF NOT EXISTS duplicate_merge_archive(
                id INTEGER PRIMARY KEY, keeper_id INTEGER NOT NULL, source_id INTEGER NOT NULL,
                payload TEXT NOT NULL, archived_file TEXT, created TEXT NOT NULL)""")
            conn.execute("INSERT INTO duplicate_merge_archive(keeper_id,source_id,payload,archived_file,created) VALUES(?,?,?,?,datetime('now'))",
                         (keeper_id, did, json.dumps(payload, ensure_ascii=False, default=str), archived_rel))
            # Fill missing scalar fields; union JSON list fields. Keeper identity stays unchanged.
            sets, vals = [], []
            for field in CONTENT_FIELDS:
                if field not in dup.keys():
                    continue
                old, new = keeper.get(field), dup.get(field)
                if field in MULTI_FIELDS:
                    merged = _merge_json_lists([old, new])
                    if merged != (old or "[]"):
                        sets.append(f"{field}=?"); vals.append(merged)
                elif old in (None, "", 0) and new not in (None, "", 0):
                    sets.append(f"{field}=?"); vals.append(new)
            if sets:
                conn.execute("UPDATE images SET " + ",".join(sets) + " WHERE id=?", [*vals, keeper_id])
            # Transfer normalized tags and collection membership.
            conn.execute("INSERT OR IGNORE INTO image_tags(image_id,facet,value) SELECT ?,facet,value FROM image_tags WHERE image_id=?", (keeper_id,did))
            conn.execute("INSERT OR IGNORE INTO collection_items(collection_id,image_id) SELECT collection_id,? FROM collection_items WHERE image_id=?", (keeper_id,did))
            # Merge user-owned state without dropping either side.
            users = [dict(x) for x in conn.execute("SELECT * FROM user_meta WHERE image_id IN (?,?)", (keeper_id,did))]
            if users:
                fav = max(int(x.get("fav") or 0) for x in users)
                rating = max(int(x.get("rating") or 0) for x in users)
                tags_out = _merge_json_lists([x.get("tags") for x in users])
                notes = _merge_text_notes([(x.get("image_id"), x.get("note")) for x in users], lang)
                conn.execute("INSERT OR REPLACE INTO user_meta(image_id,fav,rating,tags,note) VALUES(?,?,?,?,?)",
                             (keeper_id,fav,rating,tags_out,notes))
            # Transfer translations only where keeper has no translation; conflicting versions
            # remain recoverable in the archive payload.
            conn.execute("""INSERT OR IGNORE INTO translations(kind,ref_id,lang,body,model,created)
                            SELECT kind,?,lang,body,model,created FROM translations WHERE kind='image' AND ref_id=?""",
                         (keeper_id,did))
            # Remove source references and row; source file is already safely archived.
            conn.execute("DELETE FROM image_tags WHERE image_id=?", (did,))
            conn.execute("DELETE FROM user_meta WHERE image_id=?", (did,))
            conn.execute("DELETE FROM collection_items WHERE image_id=?", (did,))
            conn.execute("DELETE FROM translations WHERE kind='image' AND ref_id=?", (did,))
            conn.execute("DELETE FROM images WHERE id=?", (did,))
        conn.commit()
        # Thumbnails are derived cache entries; remove them after successful commit.
        thumb_dir = lib / "thumbs"
        if thumb_dir.is_dir():
            for did in dup_ids:
                for thumb in thumb_dir.glob(f"{did}_*.jpg"):
                    try:
                        thumb.unlink(missing_ok=True)
                    except OSError:
                        pass
    except Exception:
        conn.rollback()
        for target, original in reversed(moved):
            try:
                original.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() and not original.exists():
                    os.replace(target, original)
            except OSError:
                pass
        raise
    return {"ok": True, "keeper_id": keeper_id, "merged": dup_ids, "archived": len(dup_ids)}
