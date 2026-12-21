# -*- coding: utf-8 -*-
"""Persistence helpers for reference boards. Board items reference library image IDs; files are never copied."""
from __future__ import annotations
import math
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS reference_boards(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, theme TEXT NOT NULL DEFAULT 'dark',
 created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS reference_board_items(
 id INTEGER PRIMARY KEY, board_id INTEGER NOT NULL REFERENCES reference_boards(id) ON DELETE CASCADE,
 image_id INTEGER REFERENCES images(id) ON DELETE CASCADE, item_type TEXT NOT NULL DEFAULT 'image',
 note_text TEXT NOT NULL DEFAULT '', x REAL NOT NULL DEFAULT 0, y REAL NOT NULL DEFAULT 0,
 w REAL NOT NULL DEFAULT 240, z INTEGER NOT NULL DEFAULT 0,
 mirror INTEGER NOT NULL DEFAULT 0, grayscale INTEGER NOT NULL DEFAULT 0,
 original_size INTEGER NOT NULL DEFAULT 0,
 created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(board_id, image_id)
);
CREATE INDEX IF NOT EXISTS idx_board_items_board ON reference_board_items(board_id, z);
"""

def ensure_schema(conn):
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    # Additive migrations keep existing user libraries compatible with upgrades.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(reference_board_items)")}
    migrations = {
        "mirror": "INTEGER NOT NULL DEFAULT 0",
        "grayscale": "INTEGER NOT NULL DEFAULT 0",
        "original_size": "INTEGER NOT NULL DEFAULT 0",
    }
    for name, declaration in migrations.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE reference_board_items ADD COLUMN {name} {declaration}")

def list_boards(conn):
    ensure_schema(conn)
    rows=conn.execute("""SELECT b.id,b.name,b.theme,b.created,b.updated,COUNT(i.id) item_count
      FROM reference_boards b LEFT JOIN reference_board_items i ON i.board_id=b.id
      GROUP BY b.id ORDER BY b.updated DESC,b.id DESC""").fetchall()
    return [dict(r) for r in rows]

def create_board(conn, name):
    name=" ".join(str(name or "").split())[:120]
    if not name: raise ValueError("Укажите название доски.")
    cur=conn.execute("INSERT INTO reference_boards(name) VALUES(?)",(name,))
    conn.commit()
    return int(cur.lastrowid)

def board_data(conn, board_id):
    b=conn.execute("SELECT * FROM reference_boards WHERE id=?",(board_id,)).fetchone()
    if b is None: raise KeyError("Доска не найдена.")
    items=conn.execute("""SELECT i.id,i.image_id,i.item_type,i.note_text,i.x,i.y,i.w,i.z,
      i.mirror,i.grayscale,i.original_size,
      im.file,im.w image_w,im.h image_h,im.caption,im.description,im.subject,bo.title book_title,im.page
      FROM reference_board_items i LEFT JOIN images im ON im.id=i.image_id
      LEFT JOIN books bo ON bo.id=im.book_id WHERE i.board_id=? ORDER BY i.z,i.id""",(board_id,)).fetchall()
    return {"board":dict(b),"items":[dict(r) for r in items]}

ADD_LIMIT = 500      # новых картинок за один запрос; остаток добавляется повтором того же действия


def pending_images(conn, board_id, image_ids):
    """Картинки из запроса, которые есть в библиотеке и ещё не лежат на доске (в порядке запроса)."""
    if not isinstance(image_ids, (list, tuple)): raise ValueError("Не выбраны изображения.")
    clean={}
    for raw in image_ids:
        try: iid=int(raw)
        except (TypeError,ValueError,OverflowError): continue
        if 0<iid<2**63: clean[iid]=None
    if not clean: raise ValueError("Не выбраны изображения.")
    ids=list(clean)
    valid=set()
    for i in range(0,len(ids),500):                       # не упереться в лимит переменных SQLite
        chunk=ids[i:i+500]
        valid.update(r[0] for r in conn.execute("SELECT id FROM images WHERE id IN (%s)" % ",".join("?"*len(chunk)),chunk))
    if not valid: raise ValueError("Изображения не найдены в библиотеке.")
    present={r[0] for r in conn.execute("SELECT image_id FROM reference_board_items WHERE board_id=? AND image_id IS NOT NULL",(board_id,))}
    return [i for i in ids if i in valid and i not in present]


def add_items(conn, board_id, image_ids):
    if conn.execute("SELECT 1 FROM reference_boards WHERE id=?",(board_id,)).fetchone() is None:
        raise KeyError("Доска не найдена.")
    clean=pending_images(conn,board_id,image_ids)[:ADD_LIMIT]
    maxz=conn.execute("SELECT COALESCE(MAX(z),0) FROM reference_board_items WHERE board_id=?",(board_id,)).fetchone()[0]
    added=[]
    for iid in clean:
        cur=conn.execute("""INSERT OR IGNORE INTO reference_board_items(board_id,image_id,x,y,w,z)
          VALUES(?,?,?, ?,240,?)""",(board_id,iid,(len(added)%4)*270,(len(added)//4)*300,maxz+len(added)+1))
        if cur.rowcount: added.append(iid)
    conn.execute("UPDATE reference_boards SET updated=CURRENT_TIMESTAMP WHERE id=?",(board_id,))
    conn.commit()
    return added

def update_board(conn, board_id, payload):
    if conn.execute("SELECT 1 FROM reference_boards WHERE id=?",(board_id,)).fetchone() is None: raise KeyError("Доска не найдена.")
    fields=[]
    vals=[]
    if "name" in payload:
        name=" ".join(str(payload["name"] or "").split())[:120]
        if not name: raise ValueError("Название доски не может быть пустым.")
        fields.append("name=?"); vals.append(name)
    if "theme" in payload:
        theme=str(payload["theme"])
        if theme not in ("dark","light"): raise ValueError("Некорректная тема.")
        fields.append("theme=?"); vals.append(theme)
    if fields:
        vals.append(board_id); conn.execute("UPDATE reference_boards SET "+",".join(fields)+",updated=CURRENT_TIMESTAMP WHERE id=?",vals); conn.commit()

def update_item(conn, board_id, item_id, payload):
    allowed={"x":(-100000,100000),"y":(-100000,100000),"w":(80,20000),"z":(-1000000,1000000)}
    sets=[]; vals=[]
    for key,(lo,hi) in allowed.items():
        if key in payload:
            try: value=float(payload[key])
            except (TypeError,ValueError,OverflowError): raise ValueError("Некорректное положение элемента.")
            if not math.isfinite(value) or not lo<=value<=hi: raise ValueError("Значение элемента вне допустимого диапазона.")
            sets.append(key+"=?"); vals.append(value)
    for key in ("mirror", "grayscale", "original_size"):
        if key in payload:
            value=payload[key]
            if value not in (True, False, 0, 1): raise ValueError("Некорректное значение преобразования изображения.")
            sets.append(key+"=?"); vals.append(1 if bool(value) else 0)
    if "note_text" in payload:
        sets.append("note_text=?"); vals.append(str(payload["note_text"] or "")[:5000])
    if not sets: return
    vals.extend([item_id,board_id])
    cur=conn.execute("UPDATE reference_board_items SET "+",".join(sets)+" WHERE id=? AND board_id=?",vals)
    if not cur.rowcount: raise KeyError("Элемент доски не найден.")
    conn.execute("UPDATE reference_boards SET updated=CURRENT_TIMESTAMP WHERE id=?",(board_id,)); conn.commit()

def add_note(conn, board_id, x=0, y=0, text=""):
    if conn.execute("SELECT 1 FROM reference_boards WHERE id=?",(board_id,)).fetchone() is None: raise KeyError("Доска не найдена.")
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Некорректное положение заметки.")
    if not (math.isfinite(x) and math.isfinite(y) and -100000 <= x <= 100000 and -100000 <= y <= 100000):
        raise ValueError("Положение заметки вне допустимых границ.")
    z=conn.execute("SELECT COALESCE(MAX(z),0)+1 FROM reference_board_items WHERE board_id=?",(board_id,)).fetchone()[0]
    cur=conn.execute("""INSERT INTO reference_board_items(board_id,item_type,note_text,x,y,w,z)
      VALUES(?,'note',?,?,?,280,?)""",(board_id,str(text if text is not None else "")[:5000],x,y,z))
    conn.commit(); return int(cur.lastrowid)

def delete_item(conn, board_id, item_id):
    cur=conn.execute("DELETE FROM reference_board_items WHERE id=? AND board_id=?",(item_id,board_id))
    if not cur.rowcount: raise KeyError("Элемент доски не найден.")
    conn.execute("UPDATE reference_boards SET updated=CURRENT_TIMESTAMP WHERE id=?",(board_id,)); conn.commit()


def restore_item(conn, board_id, item):
    """Restore a previously removed board item from a client-held snapshot."""
    if conn.execute("SELECT 1 FROM reference_boards WHERE id=?", (board_id,)).fetchone() is None:
        raise KeyError("Доска не найдена.")
    if not isinstance(item, dict):
        raise ValueError("Некорректные данные элемента.")
    item_type = str(item.get("item_type") or "image")
    if item_type not in ("image", "note"):
        raise ValueError("Некорректный тип элемента.")
    image_id = item.get("image_id") if item_type == "image" else None
    if item_type == "image":
        try: image_id = int(image_id)
        except (TypeError, ValueError, OverflowError): raise ValueError("Исходное изображение недоступно.")
        if not 0 < image_id < 2**63: raise ValueError("Исходное изображение недоступно.")
        if not conn.execute("SELECT 1 FROM images WHERE id=?", (image_id,)).fetchone():
            raise ValueError("Исходное изображение больше не существует в библиотеке.")
    def number(key, default, lo, hi):
        try: value = float(item.get(key, default))
        except (TypeError, ValueError, OverflowError): raise ValueError("Некорректные данные элемента.")
        if not math.isfinite(value) or not lo <= value <= hi:
            raise ValueError("Данные элемента вне допустимого диапазона.")
        return value
    x = number("x", 0, -100000, 100000)
    y = number("y", 0, -100000, 100000)
    w = number("w", 280 if item_type == "note" else 240, 80, 20000)
    z = int(number("z", 0, -1000000, 1000000))
    note_text = str(item.get("note_text") or "")[:5000] if item_type == "note" else ""
    mirror = 1 if item.get("mirror") else 0
    grayscale = 1 if item.get("grayscale") else 0
    original_size = 1 if item.get("original_size") else 0
    if item_type == "image":
        existing = conn.execute("SELECT id FROM reference_board_items WHERE board_id=? AND image_id=?",
                                (board_id, image_id)).fetchone()
    else:
        existing = None
    if existing:
        restored_id = int(existing[0])
        conn.execute("""UPDATE reference_board_items SET item_type=?,note_text=?,x=?,y=?,w=?,z=?,
          mirror=?,grayscale=?,original_size=? WHERE id=? AND board_id=?""",
          (item_type,note_text,x,y,w,z,mirror,grayscale,original_size,restored_id,board_id))
    else:
        cur = conn.execute("""INSERT INTO reference_board_items
          (board_id,image_id,item_type,note_text,x,y,w,z,mirror,grayscale,original_size)
          VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
          (board_id,image_id,item_type,note_text,x,y,w,z,mirror,grayscale,original_size))
        restored_id = int(cur.lastrowid)
    conn.execute("UPDATE reference_boards SET updated=CURRENT_TIMESTAMP WHERE id=?", (board_id,))
    conn.commit()
    return restored_id


def transfer_image(conn, source_id, keeper_id):
    """При объединении дублей переносит ссылки досок на оставшуюся картинку; возвращает прежние элементы (для архива).
    Работает внутри транзакции вызывающего и сам не коммитит."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reference_board_items'").fetchone():
        return []
    rows = [dict(r) for r in conn.execute("SELECT * FROM reference_board_items WHERE image_id=?", (source_id,))]
    # на доске, где оставшаяся картинка уже есть, вторая ссылка не создаётся
    conn.execute("UPDATE OR IGNORE reference_board_items SET image_id=? WHERE image_id=?", (keeper_id, source_id))
    conn.execute("DELETE FROM reference_board_items WHERE image_id=?", (source_id,))
    return rows


def delete_board(conn, board_id):
    cur=conn.execute("DELETE FROM reference_boards WHERE id=?",(board_id,))
    if not cur.rowcount: raise KeyError("Доска не найдена.")
    conn.commit()
