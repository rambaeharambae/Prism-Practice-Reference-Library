# -*- coding: utf-8 -*-
"""Сервер приложения Prism Practice: слушает только 127.0.0.1 и отдаёт окну интерфейс (папка ui/) и данные библиотеки.

Безопасность: сервер доступен только с этого компьютера; каждый запрос должен нести cookie-токен, выданный при открытии
окна, и правильный заголовок Host — сторонний сайт в браузере не сможет ни прочитать библиотеку, ни запустить задачу.
"""
from __future__ import annotations

import json
import mimetypes
import os
import platform
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import reference_board as reference_board_mod
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from PIL import Image

import jobs as jobs_mod
import duplicate_jobs as duplicate_jobs_mod
import langs
import library_db as db
import taxonomy as tx
import practice as practice_mod
import update_checker
from lmstudio_client import LMStudio, LMStudioError, LMStudioUnavailable

VERSION = "1.5.1"
DEFAULTS = {
    "lm_url": "http://localhost:1234/v1", "model": "", "embed_model": "", "workers": 2, "level": "medium",
    "text_lang": "ru", "ui_lang": "en", "theme": "dark", "ocr": "auto", "ocr_lang": "en", "font": "",
    "thumb": 230, "layout": "masonry", "titles": True,
    "skip_update_check": False, "update_last_check": 0,
}
_FILE_DIRS = {"images", "pages", "translated", "translations", "notes", "thumbs", "duplicate_archive"}
_MIME = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
         ".svg": "image/svg+xml", ".json": "application/json; charset=utf-8", ".md": "text/markdown; charset=utf-8",
         ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
         ".webp": "image/webp", ".woff2": "font/woff2"}
_PAGES_RE = re.compile(r"^\d+(?:\s*-\s*\d+)?$")


class ApiError(Exception):
    def __init__(self, msg: str, code: int = 400):
        super().__init__(msg)
        self.code = code


BULK_LIMIT = 5000        # картинок за один запрос массового удаления/правки; сверх лимита сервер сообщает об обрезке


def _bulk_ids(raw) -> tuple[list[int], int]:
    """Список номеров картинок из запроса → (первые BULK_LIMIT штук, сколько было запрошено)."""
    try:
        ids = [int(x) for x in (raw or [])]
    except (TypeError, ValueError, OverflowError):
        raise ApiError("Некорректные номера картинок.") from None
    return ids[:BULK_LIMIT], len(ids)


def _truncation_info(requested: int) -> dict:
    """Что добавить в ответ, если запрошено больше BULK_LIMIT: интерфейс покажет предупреждение."""
    return {"truncated": True, "requested": requested, "limit": BULK_LIMIT} if requested > BULK_LIMIT else {}


def _int_arg(value, what: str = "номер") -> int:
    """Число из адреса или параметра запроса: мусор — это 400, а не «500 Internal Server Error»."""
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        raise ApiError(f"Некорректный {what}.", 400) from None


def open_in_os(path: Path) -> None:
    """Открывает папку или файл системной программой."""
    if sys.platform.startswith("win"):
        os.startfile(str(path))                                    # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class App:
    def __init__(self, lib_dir: Path, ui_dir: Path, runner=None):
        self.lib = Path(lib_dir).resolve()
        self.ui = Path(ui_dir).resolve()
        self.lib.mkdir(parents=True, exist_ok=True)
        for sub in ("images", "pdfs", "thumbs"):
            (self.lib / sub).mkdir(exist_ok=True)
        self.db_path = self.lib / "library.db"
        db.connect(self.db_path).close()                          # схема и миграция один раз при запуске
        _pc = sqlite3.connect(str(self.db_path), timeout=15)
        try:
            practice_mod.ensure_schema(_pc)
            reference_board_mod.ensure_schema(_pc)
        finally:
            _pc.close()
        self.settings_path = self.lib / "settings.json"
        self.settings = dict(DEFAULTS)
        try:
            self.settings.update({k: v for k, v in json.loads(self.settings_path.read_text(encoding="utf-8")).items()
                                  if k in DEFAULTS})
        except (OSError, ValueError):
            pass
        if runner is None:
            import import_book
            runner = import_book.run_argv
        self.jobs = jobs_mod.JobManager(runner)
        self.duplicate_jobs = duplicate_jobs_mod.DuplicateScanManager(self.db_path, self.lib)
        self.practice_tracker = practice_mod.ActivityTracker(self.db_path)
        self.token = secrets.token_hex(16)
        self.port = 0
        self.last_ping = time.time()
        self.pinged = False
        self.httpd: ThreadingHTTPServer | None = None
        self._thumb_lock = threading.Lock()
        self._update_check_lock = threading.Lock()

    def close(self) -> None:
        """Stop application-owned background workers when the local server exits."""
        self.practice_tracker.stop()
        self.duplicate_jobs.close()

    def practice_busy(self) -> bool:
        """Keep the local server alive while a timed drawing-practice session is active."""
        try:
            with sqlite3.connect(str(self.db_path), timeout=3) as c:
                row = c.execute("SELECT 1 FROM practice_sessions WHERE status='active' LIMIT 1").fetchone()
                return row is not None
        except sqlite3.Error:
            return False

    # ------------------------------------------------------------ база
    def conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(str(self.db_path), timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA busy_timeout=15000")
        practice_mod.ensure_schema(c)
        reference_board_mod.ensure_schema(c)
        return c

    # ------------------------------------------------------------ настройки
    def save_settings(self, patch: dict) -> dict:
        clean: dict = {}
        for k, v in (patch or {}).items():
            if k not in DEFAULTS:
                continue
            d = DEFAULTS[k]
            if isinstance(d, bool):
                if isinstance(v, (bool, int)):                         # строка "false" — это не False; такие значения игнорируем, как и прочий мусор
                    clean[k] = bool(v)
            elif isinstance(d, int):
                try:
                    clean[k] = int(v)
                except (TypeError, ValueError, OverflowError):     # OverflowError: {"workers": Infinity}
                    continue
            else:
                clean[k] = str(v or "").strip()
        if "workers" in clean:
            clean["workers"] = max(1, min(12, clean["workers"]))
        if "thumb" in clean:
            clean["thumb"] = max(120, min(520, clean["thumb"]))
        if clean.get("level") not in (None, "fast", "medium", "full"):
            clean.pop("level")
        if clean.get("theme") not in (None, "dark", "light"):
            clean.pop("theme")
        if clean.get("layout") not in (None, "masonry", "grid"):
            clean.pop("layout")
        if clean.get("ui_lang") not in (None, "ru", "en", "zh"):
            clean.pop("ui_lang")
        if clean.get("ocr") not in (None, "auto", "easyocr", "tesseract", "rapidocr", "vlm"):
            clean.pop("ocr")
        if "lm_url" in clean and not re.match(r"^https?://", clean["lm_url"]):
            clean.pop("lm_url")
        self.settings.update(clean)
        tmp = self.settings_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.settings, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.settings_path)
        return self.settings

    # ------------------------------------------------------------ данные для окна
    def rows(self, conn, only_id: int | None = None, only_ids=None) -> list[dict]:
        import report
        rows = report._rows(conn, only_id=only_id, only_ids=only_ids)
        um, cm = db.user_map(conn), db.collection_members(conn)
        for r in rows:
            u = um.get(r["id"])
            r["fav"] = u["fav"] if u else 0
            r["rate"] = u["rate"] if u else 0
            r["ut"] = u["ut"] if u else []
            r["un"] = u["un"] if u else ""
            r["cols"] = cm.get(r["id"], [])
        return rows

    def library(self) -> dict:
        import report
        from notes import load_notes
        conn = self.conn()
        try:
            rows = self.rows(conn)
            counts: dict[int, int] = {}
            for r in rows:
                counts[r["book"]] = counts.get(r["book"], 0) + 1
            tr_langs: dict[int, list[str]] = {}
            for r in conn.execute("SELECT DISTINCT book_id, lang FROM page_translations"):
                tr_langs.setdefault(r["book_id"], []).append(r["lang"])
            with_text = {r[0] for r in conn.execute("SELECT DISTINCT book_id FROM page_text WHERE COALESCE(text,'')<>''")}
            books = []
            for b in conn.execute("SELECT * FROM books ORDER BY title COLLATE NOCASE, id"):
                path = b["path"] or ""
                books.append({"id": b["id"], "title": b["title"], "pages": b["pages"], "path": path,
                              "exists": bool(path) and Path(path).is_file(), "imported": b["imported_at"] or "",
                              "hint": b["hint"] or "", "count": counts.get(b["id"], 0),
                              "langs": sorted(tr_langs.get(b["id"], [])), "has_text": b["id"] in with_text})
            return {"books": books, "rows": rows, "notes": load_notes(conn), "collections": db.collections_list(conn),
                    "readers": report._readers(conn, self.lib)}
        finally:
            conn.close()

    # ------------------------------------------------------------ миниатюры
    def thumb(self, iid: int, size: int) -> Path | None:
        size = 240 if size <= 300 else (480 if size <= 600 else (960 if size <= 1200 else 1600))
        conn = self.conn()
        try:
            r = conn.execute("SELECT file FROM images WHERE id=?", (iid,)).fetchone()
        finally:
            conn.close()
        if r is None:
            return None
        src = (self.lib / r["file"]).resolve()
        if not src.is_file() or self.lib not in src.parents:
            return None
        dst = self.lib / "thumbs" / f"{iid}_{size}.jpg"
        if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime:
            return dst
        with self._thumb_lock:
            if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime:
                return dst
            tmp = dst.with_suffix(".tmp")
            try:
                with Image.open(src) as im:
                    im.draft("RGB", (size * 2, size * 2))
                    im = im.convert("RGB")
                    im.thumbnail((size, size), Image.LANCZOS)
                    im.save(tmp, "JPEG", quality=92, subsampling=0)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                tmp.unlink(missing_ok=True)                    # битый файл картинки: миниатюры нет, это не ошибка сервера
                return None
            os.replace(tmp, dst)
        return dst

    # ------------------------------------------------------------ задачи
    def build_argv(self, kind: str, p: dict) -> tuple[list[str], str]:
        s = self.settings
        if not isinstance(p, dict):
            raise ApiError("Параметры задачи должны быть объектом.")
        conn = self.conn()
        try:
            def book_of(v) -> dict | None:
                try:
                    bid = int(v)
                except (TypeError, ValueError, OverflowError):
                    return None
                r = conn.execute("SELECT * FROM books WHERE id=?", (bid,)).fetchone()
                if r is None:
                    raise ApiError("Книга не найдена в библиотеке.")
                return r

            def pages_arg(v) -> list[str]:
                v = str(v or "").strip()
                if not v:
                    return []
                if not _PAGES_RE.match(v):
                    raise ApiError("Диапазон страниц: число или «5-40».")
                return ["--pages", v.replace(" ", "")]

            # Значения, которые вводит пользователь, передаём как «--флаг=значение»: иначе argparse
            # принимает строку, начинающуюся с «-» (например, подсказку «-Anatomy»), за отдельный флаг.
            workers = max(1, min(12, _int_arg(p.get("workers") or s["workers"], "параметр workers")))
            common = ["--out", str(self.lib), f"--lm-url={s['lm_url']}", "--workers", str(workers)]
            if s["model"]:
                common.append(f"--model={s['model']}")
            if s["embed_model"]:
                common.append(f"--embed-model={s['embed_model']}")
            text_lang = str(p.get("text_lang") or s["text_lang"] or "ru")
            level = str(p.get("level") or s["level"])
            if level not in ("none", "fast", "medium", "full"):
                raise ApiError("Неизвестный уровень анализа.")

            if kind == "import":
                pdf = Path(str(p.get("pdf") or ""))
                if not pdf.is_file():
                    raise ApiError("PDF-файл не найден: " + str(pdf))
                argv = [str(pdf), *common, f"--text-lang={text_lang}"]
                argv += ["--no-llm"] if level == "none" else ["--level", level]
                if p.get("title"):
                    argv.append(f"--title={str(p['title'])[:200]}")
                if p.get("hint"):
                    argv.append(f"--hint={str(p['hint'])[:400]}")
                if p.get("mode") in ("auto", "figures", "pages"):
                    argv += ["--mode", p["mode"]]
                if p.get("no_vector"):
                    argv.append("--no-vector")
                if p.get("translate_cards_to") in ("ru", "en", "zh"):
                    argv += ["--translate-cards-to", p["translate_cards_to"]]
                argv += pages_arg(p.get("pages"))
                return argv, f"Импорт: {pdf.stem}"
            if kind == "resume":
                b = book_of(p.get("book"))
                if b is None:
                    raise ApiError("Не выбрана книга.")
                pdf = Path(str(b["path"] or ""))
                if not pdf.is_file():
                    raise ApiError("Исходный PDF не найден по сохранённому пути: " + str(pdf))
                argv = [str(pdf), *common, f"--text-lang={text_lang}"]
                argv += ["--no-llm"] if level == "none" else ["--level", level]
                mode = b["import_mode"] if "import_mode" in b.keys() else "auto"
                if mode in ("auto", "figures", "pages"):
                    argv += ["--mode", mode]
                no_vector = bool(b["import_no_vector"]) if "import_no_vector" in b.keys() else False
                if no_vector:
                    argv.append("--no-vector")
                if p.get("translate_cards_to") in ("ru", "en", "zh"):
                    argv += ["--translate-cards-to", p["translate_cards_to"]]
                return argv, f"Продолжить импорт: {b['title']}"
            if kind == "analyze":
                b = book_of(p.get("book"))
                if b is None:
                    raise ApiError("Не выбрана книга.")
                argv = ["--book-id", str(b["id"]), *common, f"--text-lang={text_lang}", "--level", "medium" if level == "none" else level]
                argv += pages_arg(p.get("pages"))
                if p.get("reanalyze"):
                    argv.append("--reanalyze")
                if p.get("below") not in (None, ""):
                    try:
                        argv += ["--reanalyze-below", str(float(p["below"]))]
                    except (TypeError, ValueError):
                        raise ApiError("Порог уверенности — число от 0 до 1.")
                if p.get("only_usable"):
                    argv.append("--only-usable")
                for key, flag in (("subjects", "--only-subject"), ("domains", "--only-domain")):
                    vals = [v for v in (p.get(key) or []) if re.fullmatch(r"[a-z_]+", str(v))]
                    if vals:
                        argv += [flag, ",".join(vals)]
                return argv, f"Разметка: {b['title']}"
            if kind == "translate":
                lang = str(p.get("lang") or "").strip()
                if not lang:
                    raise ApiError("Не выбран язык перевода.")
                what = [w for w in (p.get("what") or ["pages", "cards", "notes"]) if w in ("pages", "cards", "notes")]
                if not what:
                    raise ApiError("Выберите, что переводить.")
                b = book_of(p.get("book"))
                if "pages" in what and b is None:
                    raise ApiError("Страницы переводятся для выбранной книги — выберите книгу.")
                if "pages" in what and not (b["path"] and Path(b["path"]).is_file()):
                    raise ApiError("PDF-файл книги не найден по сохранённому пути — страницы перевести нельзя.")
                argv = [*common, f"--translate={lang}", "--translate-what", ",".join(what), f"--text-lang={text_lang}"]
                if b is not None:
                    argv = ["--book-id", str(b["id"])] + argv
                if p.get("mode") in ("auto", "text", "render", "read"):
                    argv += ["--translate-mode", p["mode"]]
                ocr = str(p.get("ocr") or s["ocr"])
                if ocr in ("auto", "easyocr", "tesseract", "rapidocr", "vlm"):
                    argv += ["--ocr", ocr]
                argv.append(f"--ocr-lang={p.get('ocr_lang') or s['ocr_lang'] or 'en'}")
                if p.get("font") or s["font"]:
                    argv.append(f"--font={p.get('font') or s['font']}")
                if p.get("refresh"):
                    argv.append("--translate-refresh")
                if "pages" in what:
                    argv += pages_arg(p.get("pages"))
                return argv, f"Перевод → {lang}" + (f": {b['title']}" if b else "")
            if kind == "notes":
                keys = [k for k in (p.get("keys") or []) if re.fullmatch(r"[a-z_]+", str(k)) and (tx.key_kind(k) or k == "all")]
                chapters = [str(c).strip()[:120] for c in (p.get("chapters") or []) if str(c).strip()]
                if not keys and not chapters:
                    raise ApiError("Выберите предметы или темы (или укажите название главы).")
                b = book_of(p.get("book"))
                argv = [*common, f"--text-lang={text_lang}"]
                if b is not None:
                    argv = ["--book-id", str(b["id"])] + argv
                if keys:
                    argv += ["--notes", ",".join(keys)]
                for c in chapters:
                    argv.append(f"--chapter={c}")
                if p.get("refresh"):
                    argv.append("--notes-refresh")
                if p.get("chars"):
                    try:
                        argv += ["--notes-chars", str(int(p["chars"]))]
                    except (TypeError, ValueError, OverflowError):
                        pass
                return argv, "Конспекты: " + ", ".join((tx.label_of(k) if k != "all" else "все") for k in keys[:4] + chapters[:2])
            if kind == "fix":
                return [*common, f"--text-lang={text_lang}", "--fill-expressions", "--fill-book-notes"], "Дополнить эмоции и заметки «в книге»"
            if kind == "report":
                return ["--out", str(self.lib), "--report"], "HTML-отчёт для обмена"
            raise ApiError("Неизвестный тип задачи.")
        finally:
            conn.close()

    # ------------------------------------------------------------ LM Studio
    def lm_info(self, url: str | None = None) -> dict:
        url = (url or self.settings["lm_url"]).strip()
        c = LMStudio(url, timeout=6)
        try:
            ids = c.list_models()
            try:
                detailed = {m["id"]: m for m in c._detailed_models()}
            except LMStudioError:
                detailed = {}
            models = [{"id": i, "type": (detailed.get(i) or {}).get("type") or ("embeddings" if "embed" in i.lower() else ""),
                       "loaded": (detailed.get(i) or {}).get("state") == "loaded",
                       "context": (detailed.get(i) or {}).get("loaded_context_length") or 0} for i in ids]
            return {"ok": True, "models": models, "url": url}
        except LMStudioUnavailable as e:
            # Клиентское приложение переводит код ошибки на выбранный язык интерфейса.
            return {"ok": False, "models": [], "error_code": "unavailable", "error_detail": str(e), "url": url}
        except LMStudioError as e:
            return {"ok": False, "models": [], "error_code": "service_error", "error_detail": str(e), "url": url}
        except Exception as e:                                   # noqa: BLE001
            return {"ok": False, "models": [], "error_code": "unknown",
                    "error_detail": f"{type(e).__name__}: {e}", "url": url}

    def system(self, ocr_lang: str | None = None, refresh: bool = False) -> dict:
        key = (ocr_lang or self.settings.get("ocr_lang") or "en").strip()
        cached = getattr(self, "_sys_cache", None)
        if not refresh and cached and cached[0] == key and time.time() - cached[1] < 20:
            return cached[2]
        res = self._system(key, deep=refresh)
        self._sys_cache = (key, time.time(), res)
        return res

    def _system(self, ocr_lang: str, deep: bool = False) -> dict:
        import pageimage
        mods = {}
        for m in ("pdfplumber", "pypdfium2", "PIL", "numpy", "requests", "tkinter"):
            try:
                __import__(m)
                mods[m] = True
            except Exception:                                    # noqa: BLE001
                mods[m] = False
        fonts = {}
        for code in ("ru", "en", "zh", "ja", "ko"):
            f = pageimage.find_font(code)
            fonts[code] = f.path if f else ""
        return {"version": VERSION, "python": sys.version.split()[0], "python_executable": sys.executable,
                "python_prefix": sys.prefix, "platform": platform.platform(), "modules": mods,
                "ocr": pageimage.engine_status(ocr_lang, deep=deep), "fonts": fonts,
                "library": str(self.lib), "tesseract": pageimage.tesseract_cmd() or ""}

    # ------------------------------------------------------------ выбор файла
    def pick_file(self, kind: str) -> dict:
        lang = str(self.settings.get("ui_lang") or "ru")
        pick_pdf, pick_font, pick_any, all_files, fonts = {
            "en": ("Choose a PDF book", "Choose a font file", "Choose a file", "All files", "Fonts"),
            "zh": ("选择 PDF 书籍", "选择字体文件", "选择文件", "所有文件", "字体"),
        }.get(lang, ("Выберите PDF-книгу", "Выберите файл шрифта", "Выберите файл", "Все файлы", "Шрифты"))
        title = {"pdf": pick_pdf, "font": pick_font}.get(kind, pick_any)
        types = {"pdf": f"[('PDF', '*.pdf'), ('{all_files}', '*.*')]",
                 "font": f"[('{fonts}', '*.ttf *.ttc *.otf'), ('{all_files}', '*.*')]"}.get(kind, f"[('{all_files}', '*.*')]")
        code = ("import tkinter as tk\nfrom tkinter import filedialog\nr = tk.Tk()\nr.withdraw()\n"
                "r.attributes('-topmost', True)\n"
                f"p = filedialog.askopenfilename(title={title!r}, filetypes={types})\n"
                "print(p or '')\n")
        try:
            res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=900)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"path": "", "error": f"диалог выбора файла недоступен ({type(e).__name__})"}
        if res.returncode != 0:
            return {"path": "", "error": "диалог выбора файла недоступен (нет tkinter) — перетащите файл в окно"}
        return {"path": res.stdout.strip().splitlines()[-1] if res.stdout.strip() else ""}

    def pages(self, book: int, lang: str) -> dict:
        conn = self.conn()
        try:
            langs_ = [r[0] for r in conn.execute("SELECT DISTINCT lang FROM page_translations WHERE book_id=?", (book,))]
            out = []
            if lang:
                for r in conn.execute("SELECT page, text, source, orig FROM page_translations WHERE book_id=? AND lang=? ORDER BY page",
                                      (book, lang)):
                    t = self.lib / "translated" / str(book) / lang / f"p{r['page']:04d}.jpg"
                    o = self.lib / "pages" / str(book) / f"p{r['page']:04d}.jpg"
                    out.append({"page": r["page"], "source": r["source"], "text": r["text"] or "", "orig": r["orig"] or "",
                                "t": f"translated/{book}/{lang}/p{r['page']:04d}.jpg?v={int(t.stat().st_mtime)}" if t.is_file() else "",
                                "o": f"pages/{book}/p{r['page']:04d}.jpg?v={int(o.stat().st_mtime)}" if o.is_file() else ""})
            return {"langs": langs_, "pages": out}
        finally:
            conn.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "PrismPractice/" + VERSION
    protocol_version = "HTTP/1.1"
    app: App

    # --- служебное
    def log_message(self, *a):                                    # тишина в консоли
        pass

    def _send(self, code: int, body: bytes, ctype: str, headers: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                   {"Cache-Control": "no-store"})

    def _content_length(self) -> int:
        """Длина тела запроса. Нечисловое или отрицательное значение — 400 (и закрытие соединения: границы тела неизвестны)."""
        raw = (self.headers.get("Content-Length") or "").strip()
        if not raw:
            return 0
        if not (raw.isascii() and raw.isdigit()):
            self.close_connection = True
            raise ApiError("Некорректный заголовок Content-Length.", 400)
        return int(raw)

    def _body(self) -> dict:
        n = self._content_length()
        if n > 8_000_000:
            raise ApiError("Слишком большой запрос.", 413)
        raw = self.rfile.read(n) if n else b""
        self._consumed = True
        if not raw:
            return {}
        try:
            v = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ApiError("Некорректный JSON.")
        return v if isinstance(v, dict) else {}

    def _host_ok(self) -> bool:
        """Host должен быть адресом самого приложения: иначе это DNS-rebinding со стороннего сайта."""
        host = (self.headers.get("Host") or "").lower()
        port = self.app.port
        return host in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _auth(self) -> bool:
        port = self.app.port
        if not self._host_ok():
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            return False
        cookie = self.headers.get("Cookie") or ""
        return f"dt={self.app.token}" in [c.strip() for c in cookie.split(";")]

    # --- маршрутизация
    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _drain(self) -> None:
        """Дочитывает тело запроса, если обработчик его не читал: иначе остаток («{}») на постоянном соединении
        превращается в «начало следующего запроса» и браузер получает ошибку 501."""
        if self._consumed:
            return
        self._consumed = True
        try:
            n = self._content_length()
        except ApiError:
            return
        if n <= 0:
            return
        if n > 64_000_000:
            self.close_connection = True
            return
        try:
            while n > 0:
                chunk = self.rfile.read(min(1 << 20, n))
                if not chunk:
                    break
                n -= len(chunk)
        except OSError:
            self.close_connection = True

    def _dispatch(self, method: str) -> None:
        self._consumed = False
        try:
            self._route(method)
        finally:
            self._drain()

    def _route(self, method: str) -> None:
        try:
            u = urlparse(self.path)
            path, q = u.path, parse_qs(u.query)
            if method == "GET" and path in ("/", "/index.html", "/ping") and not self._host_ok():
                return self._json({"error": "forbidden"}, 403)      # токен и путь к библиотеке — только своему окну
            if method == "GET" and path in ("/", "/index.html"):
                return self._index()
            if method == "GET" and path.startswith("/ui/"):
                return self._static(path[4:])
            if method == "GET" and path == "/ping":                 # без токена: приложение узнаёт, что оно уже запущено
                return self._json({"app": "prism_practice", "library": str(self.app.lib)})
            if not self._auth():
                return self._json({"error": "forbidden"}, 403)
            self.app.last_ping, self.app.pinged = time.time(), True
            if method == "GET" and path.startswith("/files/"):
                return self._file(unquote(path[7:]))
            if method == "GET" and path.startswith("/thumb/"):
                return self._thumb(path[7:], q)
            if path.startswith("/api/"):
                return self._api(method, path[5:], q)
            self._json({"error": "not found"}, 404)
        except ApiError as e:
            self._json({"error": str(e)}, e.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:                                       # noqa: BLE001
            try:
                self._json({"error": f"{type(e).__name__}: {e}"}, 500)
            except Exception:                                        # noqa: BLE001
                pass

    # --- статика
    def _index(self) -> None:
        body = (self.app.ui / "index.html").read_bytes()
        self._send(200, body, "text/html; charset=utf-8",
                   {"Cache-Control": "no-store", "Set-Cookie": f"dt={self.app.token}; Path=/; HttpOnly; SameSite=Strict"})

    def _static(self, rel: str) -> None:
        f = (self.app.ui / rel).resolve()
        if self.app.ui not in f.parents or not f.is_file():
            return self._json({"error": "not found"}, 404)
        self._send(200, f.read_bytes(), _MIME.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                   {"Cache-Control": "no-cache"})

    def _file(self, rel: str) -> None:
        parts = Path(rel).parts
        if not parts or parts[0] not in _FILE_DIRS:
            return self._json({"error": "not found"}, 404)
        f = (self.app.lib / rel).resolve()
        top = (self.app.lib / parts[0]).resolve()          # «images/../library.db» не должен выходить из разрешённой папки
        if self.app.lib not in f.parents or top not in f.parents or not f.is_file():
            return self._json({"error": "not found"}, 404)
        self._serve_file(f)

    def _serve_file(self, f: Path) -> None:
        st = f.stat()
        etag = f'"{int(st.st_mtime)}-{st.st_size}"'
        ctype = _MIME.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.end_headers()
            return
        rng = self.headers.get("Range")
        data_start, data_end, code = 0, st.st_size - 1, 200
        headers = {"ETag": etag, "Cache-Control": "private, max-age=0, must-revalidate", "Accept-Ranges": "bytes"}
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    data_start = int(m.group(1))
                    data_end = int(m.group(2)) if m.group(2) else st.st_size - 1
                else:
                    data_start = max(0, st.st_size - int(m.group(2)))
                data_end = min(data_end, st.st_size - 1)
                if data_start > data_end:
                    return self._send(416, b"", ctype, {"Content-Range": f"bytes */{st.st_size}"})
                code = 206
                headers["Content-Range"] = f"bytes {data_start}-{data_end}/{st.st_size}"
        length = data_end - data_start + 1
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(f, "rb") as fh:
            fh.seek(data_start)
            left = length
            while left > 0:
                chunk = fh.read(min(262144, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def _thumb(self, tail: str, q: dict) -> None:
        try:
            iid = int(tail.split(".")[0])
        except ValueError:
            raise ApiError("bad id", 404)
        size = _int_arg((q.get("s") or ["480"])[0] or 480, "размер миниатюры")
        f = self.app.thumb(iid, size)
        if f is None:
            return self._json({"error": "not found"}, 404)
        self._serve_file(f)

    # --- API
    def _api(self, method: str, path: str, q: dict) -> None:
        app = self.app
        parts = [p for p in path.split("/") if p]
        head = parts[0] if parts else ""

        if head == "ping":
            app.last_ping, app.pinged = time.time(), True
            state = {"ok": True, "busy": app.jobs.busy()}
            if "activity" in q:                  # окно .exe перед закрытием: без выгрузки всей практики
                state["practice"] = app.practice_busy()
            return self._json(state)
        if head == "bootstrap" and method == "GET":
            from imagestats import HUE_NAMES, LIGHT_NAMES, TEMP_NAMES
            return self._json({"version": VERSION, "settings": app.settings, "taxonomy": tx.taxonomy_for_js(),
                               "colors": {"hue": HUE_NAMES, "temp": TEMP_NAMES, "light": LIGHT_NAMES},
                               "languages": langs.LANG_NAMES, "library": str(app.lib)})
        if head == "library" and method == "GET":
            return self._json(app.library())
        if head == "boards":
            conn = app.conn()
            try:
                if method == "GET" and len(parts) == 1:
                    return self._json({"boards": reference_board_mod.list_boards(conn)})
                if method == "POST" and len(parts) == 1:
                    try:
                        bid = reference_board_mod.create_board(conn, self._body().get("name"))
                    except ValueError as e:
                        raise ApiError(str(e))
                    return self._json(reference_board_mod.board_data(conn, bid))
                if len(parts) >= 2:
                    try: bid = int(parts[1])
                    except ValueError: raise ApiError("Некорректный ID доски.")
                    if not -2**63 <= bid < 2**63: raise ApiError("Некорректный ID доски.")
                    if len(parts) == 2 and method == "GET":
                        try: return self._json(reference_board_mod.board_data(conn, bid))
                        except KeyError as e: raise ApiError(str(e), 404)
                    if len(parts) == 2 and method == "POST":
                        try:
                            reference_board_mod.update_board(conn, bid, self._body())
                            return self._json(reference_board_mod.board_data(conn, bid))
                        except (KeyError, ValueError) as e: raise ApiError(str(e), 404 if isinstance(e, KeyError) else 400)
                    if len(parts) == 2 and method == "DELETE":
                        try: reference_board_mod.delete_board(conn, bid)
                        except KeyError as e: raise ApiError(str(e), 404)
                        return self._json({"ok": True})
                    if len(parts) == 3 and parts[2] == "restore" and method == "POST":
                        try:
                            restored_id = reference_board_mod.restore_item(conn, bid, self._body().get("item") or {})
                            return self._json({"item_id": restored_id, **reference_board_mod.board_data(conn, bid)})
                        except (KeyError, ValueError) as e: raise ApiError(str(e), 404 if isinstance(e,KeyError) else 400)
                    if len(parts) == 3 and parts[2] == "items" and method == "POST":
                        body = self._body()
                        try:
                            if body.get("note"):
                                iid = reference_board_mod.add_note(conn, bid, body.get("x",0), body.get("y",0), body.get("note_text",""))
                                return self._json({"item_id": iid, **reference_board_mod.board_data(conn,bid)})
                            ids = body.get("image_ids") or []
                            added = reference_board_mod.add_items(conn, bid, ids)
                            left = len(reference_board_mod.pending_images(conn, bid, ids))
                            cut = {"truncated": True, "requested": len(added) + left,
                                   "limit": reference_board_mod.ADD_LIMIT} if left else {}
                            return self._json({"added": added, **cut, **reference_board_mod.board_data(conn,bid)})
                        except (KeyError, ValueError) as e: raise ApiError(str(e), 404 if isinstance(e,KeyError) else 400)
                    if len(parts) == 4 and parts[2] == "items":
                        try: item_id = int(parts[3])
                        except ValueError: raise ApiError("Некорректный ID элемента.")
                        if not -2**63 <= item_id < 2**63: raise ApiError("Некорректный ID элемента.")
                        if method == "POST":
                            try:
                                reference_board_mod.update_item(conn,bid,item_id,self._body())
                                return self._json(reference_board_mod.board_data(conn,bid))
                            except (KeyError,ValueError) as e: raise ApiError(str(e),404 if isinstance(e,KeyError) else 400)
                        if method == "DELETE":
                            try: reference_board_mod.delete_item(conn,bid,item_id)
                            except KeyError as e: raise ApiError(str(e),404)
                            return self._json({"ok":True})
            finally:
                conn.close()   
        if head == "duplicates":
            import duplicate_search
            if len(parts) >= 2 and parts[1] == "tasks":
                if method == "POST" and len(parts) == 2:
                    body = self._body()
                    try:
                        task = app.duplicate_jobs.submit(body.get("threshold", 8), body.get("book_id"))
                    except duplicate_jobs_mod.DuplicateScanBusy as e:
                        raise ApiError(str(e), 409)
                    except ValueError as e:
                        raise ApiError(str(e), 400)
                    return self._json({"task": task}, 202)
                if method == "GET" and len(parts) == 2:
                    return self._json({"tasks": app.duplicate_jobs.list()})
                if len(parts) == 3 and method == "GET":
                    try:
                        task = app.duplicate_jobs.get(int(parts[2]))
                    except (TypeError, ValueError):
                        raise ApiError("Некорректный ID задачи.", 400)
                    if task is None:
                        raise ApiError("Задача не найдена.", 404)
                    return self._json({"task": task})
                if len(parts) == 4 and method == "GET" and parts[3] == "results":
                    try:
                        result = app.duplicate_jobs.results(
                            int(parts[2]), (q.get("offset") or ["0"])[0],
                            (q.get("limit") or ["20"])[0],
                        )
                    except KeyError as e:
                        raise ApiError(str(e), 404)
                    except duplicate_jobs_mod.DuplicateScanNotReady as e:
                        raise ApiError(str(e), 409)
                    except ValueError as e:
                        raise ApiError(str(e), 400)
                    return self._json(result)
                if len(parts) == 4 and method == "POST" and parts[3] == "cancel":
                    try:
                        ok = app.duplicate_jobs.cancel(int(parts[2]))
                    except ValueError:
                        raise ApiError("Некорректный ID задачи.", 400)
                    if not ok:
                        raise ApiError("Задача не найдена или уже завершена.", 409)
                    return self._json({"ok": True})
                if len(parts) == 4 and method == "POST" and parts[3] == "resume":
                    try:
                        task = app.duplicate_jobs.resume(int(parts[2]))
                    except KeyError as e:
                        raise ApiError(str(e), 404)
                    except (ValueError, duplicate_jobs_mod.DuplicateScanBusy) as e:
                        raise ApiError(str(e), 409)
                    return self._json({"task": task}, 202)
            if method == "GET" and len(parts) == 1:
                conn = app.conn()
                try:
                    try:
                        result = duplicate_search.find_groups(conn, app.lib,
                            (q.get("threshold") or ["8"])[0], (q.get("book") or [""])[0])
                    except ValueError as e:
                        raise ApiError(str(e))
                    return self._json(result)
                finally:
                    conn.close()
            if method == "POST" and len(parts) == 2 and parts[1] == "preview":
                conn = app.conn()
                try:
                    body = self._body()
                    try:
                        return self._json(duplicate_search.preview_merge(conn, app.lib,
                            body.get("keeper_id"), body.get("duplicate_ids") or []))
                    except ValueError as e:
                        raise ApiError(str(e), 409)
                finally:
                    conn.close()
            if method == "POST" and len(parts) == 2 and parts[1] == "merge":
                if app.jobs.busy():
                    raise ApiError("Дождитесь завершения текущей задачи перед объединением.", 409)
                conn = app.conn()
                try:
                    body = self._body()
                    try:
                        return self._json(duplicate_search.merge_images(conn, app.lib,
                            body.get("keeper_id"), body.get("duplicate_ids") or [],
                            lang=str(app.settings.get("ui_lang") or "ru")))
                    except ValueError as e:
                        raise ApiError(str(e), 409)
                finally:
                    conn.close()
        if head == "updates" and method == "POST":
            body = self._body()
            force = bool(body.get("force"))
            if not force and self.app.settings.get("skip_update_check"):
                return self._json({"skipped": True, "reason": "disabled"})
            # Serialize startup/manual requests so they cannot race the 24-hour
            # timestamp and issue duplicate GitHub requests.
            with self.app._update_check_lock:
                if not force and self.app.settings.get("skip_update_check"):
                    return self._json({"skipped": True, "reason": "disabled"})
                now = int(time.time())
                try:
                    last = int(self.app.settings.get("update_last_check") or 0)
                except (TypeError, ValueError, OverflowError):
                    last = 0
                # Ignore corrupt/future timestamps rather than suppressing checks
                # indefinitely after a clock change or malformed settings file.
                if last < 0 or last > now + 86400:
                    last = 0
                if not force and last and 0 <= now - last < 86400:
                    return self._json({"skipped": True, "reason": "daily_limit"})
                try:
                    result = update_checker.check_for_update(VERSION)
                    # Persist only a completed check; network failures remain retryable.
                    self.app.save_settings({"update_last_check": int(time.time())})
                    return self._json({"checked": True, **result})
                except Exception:  # Network/API failures must never interfere with normal application use.
                    return self._json({"checked": False, "available": False})
        if head == "settings":
            if method == "POST":
                return self._json({"settings": app.save_settings(self._body())})
            return self._json({"settings": app.settings})
        if head == "lm" and method == "GET":
            return self._json(app.lm_info((q.get("url") or [None])[0]))
        if head == "system" and method == "GET":
            refresh = (q.get("refresh") or [""])[0] in ("1", "true", "yes")
            ocr_lang = (q.get("ocr_lang") or [None])[0]
            return self._json(app.system(ocr_lang=ocr_lang, refresh=refresh))
        if head == "about" and method == "GET":
            import about
            return self._json({"version": VERSION, **about.ABOUT})
        if head == "practice":
            conn = app.conn()
            try:
                if method == "GET" and len(parts) == 1:
                    return self._json(practice_mod.snapshot(conn, app.lib))
                if method == "POST" and parts[1:] == ["tasks"]:
                    payload = self._body()
                    payload["_lib"] = str(app.lib)
                    try:
                        task = practice_mod.create_task(conn, payload)
                    except ValueError as e:
                        raise ApiError(str(e))
                    return self._json({"task": task})
                if len(parts) == 4 and parts[1] == "tasks" and parts[3] == "start" and method == "POST":
                    task_id = _int_arg(parts[2])
                    try:
                        return self._json(practice_mod.start_task(conn, task_id, self.app.lib))
                    except ValueError as e:
                        raise ApiError(str(e), 409)
                if len(parts) == 4 and parts[1] == "tasks" and parts[3] == "rebuild" and method == "POST":
                    task_id = _int_arg(parts[2])
                    try:
                        return self._json({"task": practice_mod.rebuild_task(conn, app.lib, task_id)})
                    except ValueError as e:
                        raise ApiError(str(e), 409)
                if len(parts) == 3 and parts[1] == "tasks":
                    task_id = _int_arg(parts[2])
                    if method == "DELETE":
                        try:
                            practice_mod.delete_task(conn, task_id)
                        except ValueError as e:
                            raise ApiError(str(e), 409)
                        return self._json({"ok": True})
                if len(parts) == 4 and parts[1] == "sessions" and parts[3] == "heartbeat" and method == "POST":
                    body = self._body()
                    sid = _int_arg(parts[2])
                    rnd = _int_arg(body.get("current_round") or 1, "номер раунда")
                    elapsed = body.get("elapsed_seconds")
                    elapsed = _int_arg(elapsed, "параметр elapsed_seconds") if elapsed is not None else None
                    try:
                        return self._json(practice_mod.heartbeat(conn, sid, rnd, elapsed))
                    except ValueError as e:
                        raise ApiError(str(e), 409)
                if len(parts) == 4 and parts[1] == "sessions" and parts[3] == "finish" and method == "POST":
                    body = self._body()
                    sid = _int_arg(parts[2])
                    try:
                        return self._json(practice_mod.finish_session(conn, sid, bool(body.get("completed", True))))
                    except ValueError as e:
                        raise ApiError(str(e), 409)
            finally:
                conn.close()
        if head == "pick-file" and method == "POST":
            return self._json(app.pick_file(str(self._body().get("kind") or "pdf")))
        if head == "upload" and method == "POST":
            return self._upload(q)
        if head == "quit" and method == "POST":
            self._json({"ok": True})
            threading.Thread(target=app.httpd.shutdown, daemon=True).start()
            return
        if head == "reveal" and method == "POST":
            return self._reveal(self._body())

        if head == "image" and len(parts) == 2:
            if method == "POST":
                return self._image_edit(_int_arg(parts[1]), self._body())
            if method == "DELETE":
                return self._delete_images([_int_arg(parts[1])])
        if head == "images" and parts[1:] == ["bulk"]:
            if method == "POST":
                return self._bulk(self._body())
            if method == "DELETE":
                ids, requested = _bulk_ids(self._body().get("ids"))
                return self._delete_images(ids, requested)

        if head == "note" and len(parts) == 2 and method == "DELETE":
            if app.jobs.busy():
                raise ApiError("Сейчас выполняется задача — дождитесь её окончания или остановите её.", 409)
            conn = app.conn()
            try:
                result = db.delete_note(conn, _int_arg(parts[1]))
                if result is None:
                    raise ApiError("Конспект не найден.", 404)
                # Устаревший markdown-файл не должен оставаться рядом с актуальной библиотекой.
                import notes as notes_mod
                notes_mod.refresh_markdown(conn, app.lib / "notes", result["kind"], result["key"])
                return self._json({"ok": True, **result})
            finally:
                conn.close()

        if head == "collections":
            conn = app.conn()
            try:
                if method == "POST" and len(parts) == 1:
                    b = self._body()
                    try:
                        cid = db.collection_create(conn, b.get("name"), b.get("color") or "")
                    except ValueError as e:
                        raise ApiError(str(e))
                    return self._json({"id": cid, "collections": db.collections_list(conn)})
                if len(parts) == 2:
                    cid = _int_arg(parts[1])
                    if method == "POST":
                        b = self._body()
                        db.collection_update(conn, cid, b.get("name"), b.get("color"))
                    elif method == "DELETE":
                        db.collection_delete(conn, cid)
                    return self._json({"collections": db.collections_list(conn)})
            finally:
                conn.close()

        if head == "book" and len(parts) == 2:
            bid = _int_arg(parts[1])
            conn = app.conn()
            try:
                if method == "POST":
                    title = " ".join(str(self._body().get("title") or "").split())[:200]
                    if not title:
                        raise ApiError("Пустое название.")
                    conn.execute("UPDATE books SET title=? WHERE id=?", (title, bid))
                    conn.commit()
                    return self._json({"ok": True})
                if method == "DELETE":
                    if app.jobs.busy():
                        raise ApiError("Сейчас выполняется задача — дождитесь её окончания или остановите её.", 409)
                    try:
                        return self._json({"ok": True, **db.delete_book(conn, app.lib, bid)})
                    except ValueError as e:
                        raise ApiError(str(e), 404)
            finally:
                conn.close()

        if head == "pages" and method == "GET":
            return self._json(app.pages(_int_arg((q.get("book") or ["0"])[0] or 0, "номер книги"), (q.get("lang") or [""])[0]))

        if head == "jobs":
            if method == "POST" and len(parts) == 1:
                b = self._body()
                argv, title = app.build_argv(str(b.get("kind") or ""), b.get("params") or {})
                job = app.jobs.submit(str(b.get("kind")), str(b.get("title") or title)[:200], argv,
                                      locale=str(app.settings.get("ui_lang") or "ru"))
                return self._json({"job": job.to_dict()})
            if method == "GET" and len(parts) == 1:
                return self._json({"jobs": app.jobs.list()})
            if method == "GET" and len(parts) == 2:
                d = app.jobs.get(_int_arg(parts[1]), _int_arg((q.get("since") or ["0"])[0] or 0, "параметр since"))
                if d is None:
                    raise ApiError("нет такой задачи", 404)
                return self._json(d)
            if method == "POST" and len(parts) == 3 and parts[2] == "cancel":
                return self._json({"ok": app.jobs.cancel(_int_arg(parts[1]))})
            if method == "POST" and parts[1:] == ["clear"]:
                app.jobs.clear_finished()
                return self._json({"jobs": app.jobs.list()})
        raise ApiError("not found", 404)

    def _row_response(self, conn, ids: list[int]) -> dict:
        by_id = {r["id"]: r for r in self.app.rows(conn, only_ids=ids)}      # один проход, а не rows() на каждый id
        rows = [by_id[i] for i in ids if i in by_id]
        return {"rows": rows, "collections": db.collections_list(conn)}

    def _split_edit(self, b: dict) -> tuple[dict, dict]:
        cls = {k: b[k] for k in ("subject", "topic", "kind", "medium", "difficulty", "usable", "expressions") if k in b}
        user = {}
        if "fav" in b:
            user["fav"] = bool(b["fav"])
        if "rate" in b:
            try:
                user["rating"] = int(b["rate"])
            except (TypeError, ValueError):
                raise ApiError("Рейтинг — число от 0 до 5.")
        if "note" in b:
            user["note"] = str(b["note"] or "")
        if b.get("add_tags"):
            user["add_tags"] = [str(x) for x in b["add_tags"]][:30]
        if b.get("remove_tags"):
            user["remove_tags"] = [str(x) for x in b["remove_tags"]][:30]
        return cls, user

    def _delete_images(self, ids: list[int], requested: int | None = None) -> None:
        if self.app.jobs.busy():
            raise ApiError("Сейчас выполняется задача — дождитесь её окончания или остановите её.", 409)
        if not ids:
            raise ApiError("Ничего не выбрано.")
        conn = self.app.conn()
        try:
            deleted = db.delete_images(conn, self.app.lib, ids)
            if deleted:
                # Конспекты содержат ссылки на изображения; пересобираем их после удаления,
                # чтобы экспортированные Markdown-файлы не ссылались на отсутствующие картинки.
                import notes as notes_mod
                groups = conn.execute("SELECT DISTINCT kind,key FROM notes").fetchall()
                for row in groups:
                    notes_mod.refresh_markdown(conn, self.app.lib / "notes", row["kind"], row["key"])
            return self._json({"ok": True, "deleted": deleted, **_truncation_info(requested or len(ids))})
        finally:
            conn.close()

    def _image_edit(self, iid: int, b: dict) -> None:
        conn = self.app.conn()
        try:
            if conn.execute("SELECT 1 FROM images WHERE id=?", (iid,)).fetchone() is None:
                raise ApiError("Картинка не найдена.", 404)
            cls, user = self._split_edit(b)
            if cls:
                db.apply_image_edit(conn, iid, cls)
                conn.commit()
            if user:
                db.set_user(conn, [iid], **user)
            if "collections" in b and isinstance(b["collections"], list):          # полный список подборок картинки
                want = {_int_arg(x, "номер подборки") for x in b["collections"]}
                have = set(db.collection_members(conn).get(iid, []))
                for cid in want - have:
                    db.collection_set(conn, cid, [iid], True)
                for cid in have - want:
                    db.collection_set(conn, cid, [iid], False)
            self._json(self._row_response(conn, [iid]))
        finally:
            conn.close()

    def _bulk(self, b: dict) -> None:
        ids, requested = _bulk_ids(b.get("ids"))
        if not ids:
            raise ApiError("Ничего не выбрано.")
        conn = self.app.conn()
        try:
            cls, user = self._split_edit(b)
            for iid in ids:
                if cls:
                    db.apply_image_edit(conn, iid, cls)
            conn.commit()
            if user:
                db.set_user(conn, ids, **user)
            col = b.get("collection")
            if isinstance(col, dict) and col.get("id") is not None:
                try:
                    db.collection_set(conn, int(col["id"]), ids, bool(col.get("add", True)))
                except ValueError as e:
                    raise ApiError(str(e))
            self._json({**self._row_response(conn, ids), **_truncation_info(requested)})
        finally:
            conn.close()

    def _upload(self, q: dict) -> None:
        name = re.sub(r"[^\w.\- ()]+", "_", (q.get("name") or ["book.pdf"])[0], flags=re.U).strip() or "book.pdf"
        if not name.lower().endswith(".pdf"):
            raise ApiError("Нужен PDF-файл.")
        n = self._content_length()
        if n <= 0:
            raise ApiError("Пустой файл.")
        dst = self.app.lib / "pdfs" / name
        k = 1
        while dst.exists():
            dst = self.app.lib / "pdfs" / f"{Path(name).stem}_{k}.pdf"
            k += 1
        tmp = dst.with_suffix(".part")
        left = n
        with open(tmp, "wb") as f:
            while left > 0:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        self._consumed = True
        if left > 0:
            tmp.unlink(missing_ok=True)
            self.close_connection = True
            raise ApiError("Загрузка прервана.")
        os.replace(tmp, dst)
        self._json({"path": str(dst)})

    def _reveal(self, b: dict) -> None:
        what, app = str(b.get("what") or "library"), self.app
        target = app.lib
        if what in ("translations", "notes", "images", "pdfs"):
            target = app.lib / what
        elif what == "book":
            conn = app.conn()
            try:
                r = conn.execute("SELECT path FROM books WHERE id=?", (_int_arg(b.get("id") or 0, "номер книги"),)).fetchone()
            finally:
                conn.close()
            if r is None or not r["path"] or not Path(r["path"]).exists():
                raise ApiError("PDF-файл не найден.", 404)
            target = Path(r["path"]).parent
        elif what == "file":
            rel = str(b.get("path") or "")
            f = (app.lib / rel).resolve()
            if app.lib not in f.parents or not f.is_file():
                raise ApiError("Файл не найден.", 404)
            try:
                if sys.platform.startswith("win"):
                    subprocess.Popen(["explorer.exe", f"/select,{f}"])
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", str(f)])
                else:
                    open_in_os(f.parent)
            except Exception as e:  # noqa: BLE001
                raise ApiError(f"Не удалось показать файл в папке: {e}")
            return self._json({"ok": True, "path": str(f), "selected": sys.platform.startswith("win") or sys.platform == "darwin"})
        target.mkdir(parents=True, exist_ok=True)
        try:
            open_in_os(target)
        except Exception as e:                                       # noqa: BLE001
            raise ApiError(f"Не удалось открыть папку: {e}")
        self._json({"ok": True, "path": str(target)})


def make_server(app: App, port: int = 0) -> ThreadingHTTPServer:
    """Создаёт HTTP-сервер на 127.0.0.1 (port=0 — любой свободный)."""
    handler = type("BoundHandler", (Handler,), {"app": app})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    httpd.daemon_threads = True
    app.httpd = httpd
    app.port = httpd.server_address[1]
    return httpd
