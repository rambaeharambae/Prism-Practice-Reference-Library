# -*- coding: utf-8 -*-
"""База библиотеки Prism Practice (SQLite): схема, миграция старых баз, запись разметки, ручные правки.

Таблицы:
  books, sections — книги и их разделы;
  images          — картинки: основная разметка лежит в колонках (быстрые фильтры и отчёт);
  image_tags      — та же разметка «по одному значению в строке» (область, предмет, тема, тип, техника,
                    ключевое слово) — по ней удобно искать: «все картинки, где есть вода», «всё про композицию».
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import taxonomy as tx
from imagestats import image_stats
from PIL import Image

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS books(
  id INTEGER PRIMARY KEY, sha1 TEXT UNIQUE, title TEXT, path TEXT, pages INTEGER, imported_at TEXT, hint TEXT);
CREATE TABLE IF NOT EXISTS sections(
  id INTEGER PRIMARY KEY, book_id INTEGER, title TEXT, level INTEGER,
  page_start INTEGER, page_end INTEGER, path TEXT);
CREATE TABLE IF NOT EXISTS images(
  id INTEGER PRIMARY KEY, book_id INTEGER, page INTEGER, unit TEXT, file TEXT, w INTEGER, h INTEGER,
  bbox TEXT, chapter TEXT, section_path TEXT, caption TEXT, context TEXT, fig_label TEXT,
  subject TEXT, domain TEXT, also_shows TEXT, topic TEXT, topics TEXT, kind TEXT, medium TEXT,
  difficulty INTEGER, usable INTEGER DEFAULT 1, description TEXT, instruction TEXT, keywords TEXT,
  confidence REAL, tags_source TEXT, analyzed INTEGER DEFAULT 0, error TEXT, reviewed INTEGER DEFAULT 0,
  embedding TEXT, palette TEXT, is_color INTEGER, hue TEXT, temperature TEXT, lightness TEXT, phash TEXT,
  tax_ver INTEGER DEFAULT 0, expressions TEXT, analysis_level INTEGER,
  UNIQUE(book_id, page, bbox));
CREATE TABLE IF NOT EXISTS image_tags(
  image_id INTEGER NOT NULL, facet TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY(image_id, facet, value));
CREATE TABLE IF NOT EXISTS page_text(
  book_id INTEGER NOT NULL, page INTEGER NOT NULL, text TEXT, PRIMARY KEY(book_id, page));
CREATE TABLE IF NOT EXISTS translations(
  kind TEXT NOT NULL, ref_id INTEGER NOT NULL, lang TEXT NOT NULL, body TEXT, model TEXT, created TEXT,
  PRIMARY KEY(kind, ref_id, lang));
CREATE TABLE IF NOT EXISTS page_translations(
  book_id INTEGER NOT NULL, page INTEGER NOT NULL, lang TEXT NOT NULL, text TEXT, source TEXT, model TEXT,
  created TEXT, orig TEXT, PRIMARY KEY(book_id, page, lang));
CREATE TABLE IF NOT EXISTS user_meta(
  image_id INTEGER PRIMARY KEY, fav INTEGER DEFAULT 0, rating INTEGER DEFAULT 0, tags TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS collections(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, color TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS collection_items(
  collection_id INTEGER NOT NULL, image_id INTEGER NOT NULL, PRIMARY KEY(collection_id, image_id));
CREATE TABLE IF NOT EXISTS notes(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL, book_id INTEGER NOT NULL, lang TEXT NOT NULL,
  title TEXT, body TEXT, pages TEXT, model TEXT, created TEXT, UNIQUE(kind, key, book_id, lang));
"""

# колонки, которых нет в базах, созданных старой версией программы
_NEW_IMAGE_COLUMNS = {
    "subject": "TEXT", "domain": "TEXT", "also_shows": "TEXT", "topics": "TEXT", "medium": "TEXT",
    "keywords": "TEXT", "palette": "TEXT", "is_color": "INTEGER", "hue": "TEXT", "temperature": "TEXT",
    "lightness": "TEXT", "phash": "TEXT", "tax_ver": "INTEGER DEFAULT 0",
    "expressions": "TEXT", "analysis_level": "INTEGER", "book_note": "TEXT",
}
_NEW_PT_COLUMNS = {"orig": "TEXT"}
_NEW_BOOK_COLUMNS = {
    "hint": "TEXT",
    # Сохраняем параметры извлечения, чтобы повторный запуск после остановки
    # продолжал импорт тем же способом, а не менял режим на auto.
    "import_mode": "TEXT DEFAULT 'auto'",
    "import_no_vector": "INTEGER DEFAULT 0",
}

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_images_subject ON images(domain, subject, usable);
CREATE INDEX IF NOT EXISTS idx_images_book ON images(book_id, page);
CREATE INDEX IF NOT EXISTS idx_images_phash ON images(phash);
CREATE INDEX IF NOT EXISTS idx_tags_lookup ON image_tags(facet, value);
"""


def jl(s) -> list:
    """Список из JSON-строки в колонке (пусто/мусор → [])."""
    if not s:
        return []
    try:
        v = json.loads(s)
        return v if isinstance(v, list) else []
    except (TypeError, ValueError):
        return []


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=15)
    conn.row_factory = sqlite3.Row
    try:                                       # WAL: окно приложения читает базу, пока в ней пишет задача
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    except sqlite3.DatabaseError:
        pass
    conn.execute("PRAGMA busy_timeout=15000")
    conn.executescript(SCHEMA_SQL)
    migrate(conn)
    conn.executescript(INDEX_SQL)
    return conn


# ------------------------------------------------------------------ миграция
def _columns(conn, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def migrate(conn: sqlite3.Connection) -> int:
    """Достраивает недостающие колонки и переводит старую разметку (body_part) в новую.
    Возвращает, сколько картинок переведено со старой схемы."""
    cols = _columns(conn, "images")
    for name, decl in _NEW_IMAGE_COLUMNS.items():
        if name not in cols:
            conn.execute(f"ALTER TABLE images ADD COLUMN {name} {decl}")
    ptcols = _columns(conn, "page_translations")
    for name, decl in _NEW_PT_COLUMNS.items():
        if name not in ptcols:
            conn.execute(f"ALTER TABLE page_translations ADD COLUMN {name} {decl}")
    bcols = _columns(conn, "books")
    for name, decl in _NEW_BOOK_COLUMNS.items():
        if name not in bcols:
            conn.execute(f"ALTER TABLE books ADD COLUMN {name} {decl}")
    conn.commit()

    cols = _columns(conn, "images")
    moved = 0
    if "body_part" in cols:
        rows = conn.execute("SELECT id, body_part, topic, kind FROM images "
                            "WHERE subject IS NULL AND body_part IS NOT NULL").fetchall()
        for r in rows:
            subject = r["body_part"] if r["body_part"] in tx.SUBJECTS else "other"
            topic = r["topic"] if r["topic"] in tx.TOPICS else "other"
            kind = tx.OLD_KIND_MAP.get(r["kind"], r["kind"])
            kind = kind if kind in tx.KINDS else "other"
            conn.execute("UPDATE images SET subject=?, domain=?, topic=?, topics=?, kind=?, tax_ver=1 WHERE id=?",
                         (subject, tx.SUBJECT_DOMAIN[subject], topic, json.dumps([topic]), kind, r["id"]))
            rebuild_tags(conn, r["id"])
            moved += 1
        conn.commit()
    # разметка версии 2 была «полной» (с описанием и инструкцией) — считаем её третьим уровнем
    conn.execute("UPDATE images SET analysis_level=3 WHERE analysis_level IS NULL AND analyzed=1 AND tax_ver>=2 "
                 "AND tags_source IN ('llm','dup','manual')")
    conn.commit()
    return moved


# ---------------------------------------------------------------- теги
def rebuild_tags(conn: sqlite3.Connection, image_id: int) -> None:
    """Пересобирает image_tags из колонок картинки."""
    r = conn.execute("SELECT subject, also_shows, topic, topics, kind, medium, keywords, expressions "
                     "FROM images WHERE id=?", (image_id,)).fetchone()
    conn.execute("DELETE FROM image_tags WHERE image_id=?", (image_id,))
    if r is None or not r["subject"]:
        return
    also = [s for s in jl(r["also_shows"]) if s in tx.SUBJECTS]
    pairs = [("subject", s) for s in [r["subject"], *also]]
    pairs += [("domain", d) for d in tx.all_domains(r["subject"], also)]
    pairs += [("topic", t) for t in (jl(r["topics"]) or ([r["topic"]] if r["topic"] else []))]
    if r["kind"]:
        pairs.append(("kind", r["kind"]))
    if r["medium"]:
        pairs.append(("medium", r["medium"]))
    pairs += [("expression", e) for e in jl(r["expressions"]) if e in tx.EXPRESSIONS]
    pairs += [("keyword", k) for k in jl(r["keywords"])]
    conn.executemany("INSERT OR IGNORE INTO image_tags(image_id,facet,value) VALUES(?,?,?)",
                     [(image_id, f, v) for f, v in pairs])


def save_tags(conn: sqlite3.Connection, image_id: int, t: dict, source: str, level: int | None = None) -> None:
    """Записывает разметку (результат tx.normalize) и помечает картинку размеченной.
    level — уровень анализа (1 быстрый, 2 средний, 3 полный)."""
    conn.execute(
        """UPDATE images SET subject=?, domain=?, also_shows=?, topic=?, topics=?, expressions=?, kind=?, medium=?,
           difficulty=?, usable=?, description=?, instruction=?, keywords=?, confidence=?, tags_source=?,
           analyzed=1, error=NULL, tax_ver=?, analysis_level=?,
           book_note=CASE WHEN ? IS NULL THEN book_note ELSE ? END WHERE id=?""",
        (t["subject"], t["domain"], json.dumps(t["also_shows"]), t["topic"], json.dumps(t["topics"]),
         json.dumps(t.get("expressions", [])), t["kind"], t["medium"], t["difficulty"], t["usable"],
         t["description"], t["instruction"], json.dumps(t["keywords"], ensure_ascii=False), t["confidence"],
         source, tx.TAXONOMY_VERSION, level, t.get("book_note"), t.get("book_note"), image_id))
    rebuild_tags(conn, image_id)


def set_expressions(conn: sqlite3.Connection, image_id: int, exprs: list[str]) -> None:
    exprs = [e for e in exprs if e in tx.EXPRESSIONS][:3]
    conn.execute("UPDATE images SET expressions=? WHERE id=?", (json.dumps(exprs), image_id))
    rebuild_tags(conn, image_id)


def save_stats(conn: sqlite3.Connection, image_id: int, st: dict) -> None:
    conn.execute("UPDATE images SET palette=?, is_color=?, hue=?, temperature=?, lightness=?, phash=? WHERE id=?",
                 (json.dumps(st["palette"]), st["is_color"], st["hue"], st["temperature"], st["lightness"],
                  st["phash"], image_id))


def backfill_stats(conn: sqlite3.Connection, out_dir: Path) -> int:
    """Считает палитру и хэш для картинок, у которых их ещё нет (например, импортированных старой версией)."""
    rows = conn.execute("SELECT id, file FROM images WHERE phash IS NULL").fetchall()
    n = 0
    for r in rows:
        p = out_dir / r["file"]
        if not p.is_file():
            continue
        try:
            with Image.open(p) as im:
                save_stats(conn, r["id"], image_stats(im))
            n += 1
        except Exception:
            continue
        if n % 100 == 0:
            conn.commit()
    conn.commit()
    return n


# ------------------------------------------------------------- ручные правки
def apply_image_edit(conn: sqlite3.Connection, iid: int, c: dict) -> bool:
    """Ручная правка разметки одной картинки: subject, topic, kind, medium, difficulty, usable, expressions.
    Исправленное помечается как проверенное человеком (reviewed=1) и больше не перезаписывается моделью."""
    r = conn.execute("SELECT * FROM images WHERE id=?", (iid,)).fetchone()
    if r is None or not isinstance(c, dict):
        return False
    subject = c.get("subject", r["subject"])
    subject = subject if subject in tx.SUBJECTS else (r["subject"] or "other")
    topic = c.get("topic", r["topic"])
    topic = topic if topic in tx.TOPICS else (r["topic"] or "other")
    kind = c.get("kind", r["kind"])
    kind = kind if kind in tx.KINDS else (r["kind"] or "other")
    medium = c.get("medium", r["medium"])
    medium = medium if medium in tx.MEDIUMS else (r["medium"] or "unknown")
    diff = r["difficulty"]
    if "difficulty" in c:
        if c["difficulty"] in (None, ""):
            diff = None
        else:
            try:
                diff = min(3, max(1, int(c["difficulty"])))
            except (TypeError, ValueError, OverflowError):        # OverflowError: Infinity / 1e999
                pass
    if "expressions" in c and isinstance(c["expressions"], list):
        exprs = [e for e in c["expressions"] if e in tx.EXPRESSIONS][:3]
    else:
        exprs = jl(r["expressions"])
    usable = 1 if tx._as_bool(c.get("usable", r["usable"]), True) else 0
    if kind in ("decorative", "page_text"):
        usable = 0
    also = [x for x in jl(r["also_shows"]) if x != subject]
    topics = [topic] + [t for t in jl(r["topics"]) if t != topic and t != "other"]
    conn.execute(
        """UPDATE images SET subject=?, domain=?, also_shows=?, topic=?, topics=?, expressions=?, kind=?,
           medium=?, difficulty=?, usable=?, confidence=1.0, tags_source='manual', analyzed=1, reviewed=1,
           error=NULL, tax_ver=?, analysis_level=COALESCE(analysis_level, 3) WHERE id=?""",
        (subject, tx.SUBJECT_DOMAIN[subject], json.dumps(also), topic, json.dumps(topics[:3]),
         json.dumps(exprs), kind, medium, diff, usable, tx.TAXONOMY_VERSION, iid))
    rebuild_tags(conn, iid)
    return True


def apply_corrections(conn: sqlite3.Connection, path: Path) -> tuple[int, int]:
    """Применяет файл правок из отчёта: {"corrections": {"<id>": {subject, topic, kind, difficulty, usable}}}.
    Возвращает (применено, пропущено)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    corr = data.get("corrections", data) if isinstance(data, dict) else {}
    ok = bad = 0
    for sid, c in corr.items():
        try:
            iid = int(sid)
        except ValueError:
            bad += 1
            continue
        if apply_image_edit(conn, iid, c):
            ok += 1
        else:
            bad += 1
    conn.commit()
    return ok, bad


# ------------------------------------------------- избранное, рейтинг, свои теги, заметки, подборки
def clean_tag(t) -> str:
    t = " ".join(str(t or "").replace(",", " ").replace(";", " ").split())
    return t[:40]


def user_map(conn: sqlite3.Connection) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for r in conn.execute("SELECT image_id, fav, rating, tags, note FROM user_meta"):
        out[r["image_id"]] = {"fav": r["fav"] or 0, "rate": r["rating"] or 0, "ut": jl(r["tags"]), "un": r["note"] or ""}
    return out


def existing_image_ids(conn: sqlite3.Connection, ids) -> set[int]:
    """Какие из номеров действительно есть в таблице images (чтобы не плодить «сирот» в связанных таблицах)."""
    ids = list(dict.fromkeys(int(i) for i in ids))
    found: set[int] = set()
    for k in range(0, len(ids), 400):
        chunk = ids[k:k + 400]
        found.update(r[0] for r in conn.execute(
            f"SELECT id FROM images WHERE id IN ({','.join('?' * len(chunk))})", chunk))
    return found


def set_user(conn: sqlite3.Connection, ids: list[int], fav=None, rating=None, add_tags=(), remove_tags=(), note=None) -> None:
    """Избранное / рейтинг 0–5 / свои теги / заметка для набора картинок. None — не менять.
    Несуществующие номера картинок пропускаются."""
    add = [t for t in (clean_tag(x) for x in add_tags) if t]
    rem = {clean_tag(x).lower() for x in remove_tags if clean_tag(x)}
    present = existing_image_ids(conn, ids)
    for iid in (i for i in ids if i in present):
        r = conn.execute("SELECT fav, rating, tags, note FROM user_meta WHERE image_id=?", (iid,)).fetchone()
        cur_tags = jl(r["tags"]) if r else []
        tags = [t for t in cur_tags if t.lower() not in rem]
        for t in add:
            if t.lower() not in {x.lower() for x in tags}:
                tags.append(t)
        new_fav = int(bool(fav)) if fav is not None else (r["fav"] if r else 0)
        new_rate = max(0, min(5, int(rating))) if rating is not None else (r["rating"] if r else 0)
        new_note = str(note)[:4000] if note is not None else (r["note"] if r else "")
        conn.execute("INSERT OR REPLACE INTO user_meta(image_id, fav, rating, tags, note) VALUES(?,?,?,?,?)",
                     (iid, new_fav or 0, new_rate or 0, json.dumps(tags, ensure_ascii=False), new_note or ""))
    conn.commit()


def collections_list(conn: sqlite3.Connection) -> list[dict]:
    return [{"id": r["id"], "name": r["name"], "color": r["color"] or "", "count": r["c"]} for r in conn.execute(
        "SELECT c.id, c.name, c.color, COUNT(i.image_id) c FROM collections c "
        "LEFT JOIN collection_items i ON i.collection_id=c.id GROUP BY c.id ORDER BY c.name COLLATE NOCASE")]


def collection_create(conn: sqlite3.Connection, name: str, color: str = "") -> int:
    name = " ".join(str(name or "").split())[:60]
    if not name:
        raise ValueError("пустое название подборки")
    cur = conn.execute("INSERT INTO collections(name, color, created) VALUES(?,?,datetime('now'))", (name, str(color or "")))
    conn.commit()
    return cur.lastrowid


def collection_update(conn: sqlite3.Connection, cid: int, name: str | None = None, color: str | None = None) -> None:
    if name is not None:
        name = " ".join(str(name).split())[:60]
        if name:
            conn.execute("UPDATE collections SET name=? WHERE id=?", (name, cid))
    if color is not None:
        conn.execute("UPDATE collections SET color=? WHERE id=?", (str(color), cid))
    conn.commit()


def collection_delete(conn: sqlite3.Connection, cid: int) -> None:
    conn.execute("DELETE FROM collection_items WHERE collection_id=?", (cid,))
    conn.execute("DELETE FROM collections WHERE id=?", (cid,))
    conn.commit()


def collection_set(conn: sqlite3.Connection, cid: int, ids: list[int], add: bool) -> None:
    if conn.execute("SELECT 1 FROM collections WHERE id=?", (cid,)).fetchone() is None:
        raise ValueError("нет такой подборки")
    present = existing_image_ids(conn, ids) if add else None      # в подборку попадают только существующие картинки
    for iid in ids:
        if add:
            if iid not in present:
                continue
            conn.execute("INSERT OR IGNORE INTO collection_items(collection_id, image_id) VALUES(?,?)", (cid, iid))
        else:
            conn.execute("DELETE FROM collection_items WHERE collection_id=? AND image_id=?", (cid, iid))
    conn.commit()


def collection_members(conn: sqlite3.Connection) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for r in conn.execute("SELECT collection_id, image_id FROM collection_items"):
        out.setdefault(r["image_id"], []).append(r["collection_id"])
    return out


# ------------------------------------------------------------------------ удаление
def delete_images(conn: sqlite3.Connection, out_dir: Path, image_ids: list[int]) -> int:
    """Удаляет выбранные изображения и все связанные записи/файлы, не затрагивая исходный PDF."""
    out = Path(out_dir).resolve()
    ids = list(dict.fromkeys(int(x) for x in image_ids))[:5000]
    if not ids:
        return 0
    rows = []
    for part in _chunks(ids):
        marks = ",".join("?" * len(part))
        rows.extend(conn.execute(f"SELECT id,file FROM images WHERE id IN ({marks})", part).fetchall())
    found = [int(r["id"]) for r in rows]
    for part in _chunks(found):
        marks = ",".join("?" * len(part))
        for table, col in (("image_tags", "image_id"), ("user_meta", "image_id"),
                           ("collection_items", "image_id")):
            conn.execute(f"DELETE FROM {table} WHERE {col} IN ({marks})", part)
        conn.execute(f"DELETE FROM translations WHERE kind='image' AND ref_id IN ({marks})", part)
        conn.execute(f"DELETE FROM images WHERE id IN ({marks})", part)
    conn.commit()

    for r in rows:
        f = (out / str(r["file"])).resolve()
        if out in f.parents:
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass
        for thumb in (out / "thumbs").glob(f"{int(r['id'])}_*.jpg"):
            try:
                thumb.unlink(missing_ok=True)
            except OSError:
                pass
    return len(found)


def delete_note(conn: sqlite3.Connection, note_id: int) -> dict | None:
    """Удаляет конспект целиком для книги (все его языковые версии и переводы)."""
    r = conn.execute("SELECT kind,key,book_id FROM notes WHERE id=?", (int(note_id),)).fetchone()
    if r is None:
        return None
    ids = [x[0] for x in conn.execute("SELECT id FROM notes WHERE kind=? AND key=? AND book_id=?",
                                      (r["kind"], r["key"], r["book_id"]))]
    for part in _chunks(ids):
        marks = ",".join("?" * len(part))
        conn.execute(f"DELETE FROM translations WHERE kind='note' AND ref_id IN ({marks})", part)
    conn.execute("DELETE FROM notes WHERE kind=? AND key=? AND book_id=?",
                 (r["kind"], r["key"], r["book_id"]))
    conn.commit()
    return {"kind": r["kind"], "key": r["key"], "book": r["book_id"], "deleted": len(ids)}


# ------------------------------------------------------------------------ удаление книги
def _chunks(seq: list, n: int = 400):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def delete_book(conn: sqlite3.Connection, out_dir: Path, book_id: int) -> dict:
    """Убирает книгу из библиотеки вместе с картинками, переводами, конспектами и файлами. PDF-файл не трогает."""
    import shutil
    from translate import reader_name
    out = Path(out_dir)
    book = conn.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
    if book is None:
        raise ValueError("нет такой книги")
    ids = [r[0] for r in conn.execute("SELECT id FROM images WHERE book_id=?", (book_id,))]
    langs_ = [r[0] for r in conn.execute("SELECT DISTINCT lang FROM page_translations WHERE book_id=?", (book_id,))]
    note_ids = [r[0] for r in conn.execute("SELECT id FROM notes WHERE book_id=?", (book_id,))]
    for part in _chunks(ids):
        q = ",".join("?" * len(part))
        conn.execute(f"DELETE FROM image_tags WHERE image_id IN ({q})", part)
        conn.execute(f"DELETE FROM user_meta WHERE image_id IN ({q})", part)
        conn.execute(f"DELETE FROM collection_items WHERE image_id IN ({q})", part)
        conn.execute(f"DELETE FROM translations WHERE kind='image' AND ref_id IN ({q})", part)
    for part in _chunks(note_ids):
        q = ",".join("?" * len(part))
        conn.execute(f"DELETE FROM translations WHERE kind='note' AND ref_id IN ({q})", part)
    for table in ("notes", "images", "sections", "page_text", "page_translations"):
        conn.execute(f"DELETE FROM {table} WHERE book_id=?", (book_id,))
    conn.execute("DELETE FROM books WHERE id=?", (book_id,))
    conn.commit()
    for sub in ("images", "pages", "translated"):
        shutil.rmtree(out / sub / str(book_id), ignore_errors=True)
    for iid in ids:
        for f in (out / "thumbs").glob(f"{iid}_*.jpg"):
            try:
                f.unlink()
            except OSError:
                pass
    for code in langs_:
        for ext in (".html", ".md", ".pdf"):
            f = out / "translations" / reader_name(book["title"], code).replace(".html", ext)
            if f.is_file():
                try:
                    f.unlink()
                except OSError:
                    pass
    return {"images": len(ids), "notes": len(note_ids)}
