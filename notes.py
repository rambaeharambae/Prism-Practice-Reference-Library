# -*- coding: utf-8 -*-
"""Конспекты: краткий пересказ того, на что обратить внимание, когда рисуешь выбранную часть тела
(или предмет, или тему), — по тексту самой книги, через локальную модель.

Как это работает:
  1. Берём ключ: нос (nose), голова (head), пейзаж (landscape), композиция (composition)… либо произвольный
     запрос по названию главы (--chapter "Нос").
  2. Находим в книге страницы, где об этом говорится: разделы с подходящим заголовком (сильнее всего),
     страницы с картинками этого предмета, страницы, где слово встречается несколько раз.
  3. Текст разбивается на куски; для каждого модель выписывает тезисы со страницами, частые ошибки и
     вопросы для самопроверки. Если кусков несколько, тезисы сводятся в один конспект.
  4. Результат лежит в базе (таблица notes), в library/notes/<ключ>.md и показывается в report.html,
     когда в фильтре выбран этот предмет или тема.

Текстовой модели достаточно — картинки здесь не нужны. Конспект опирается только на текст книги
(модель просят ничего не добавлять от себя), номера страниц сохраняются.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import langs
import library_db as db
import taxonomy as tx
from lmstudio_client import LMStudio, LMStudioError, LMStudioUnavailable

MAX_PAGE_CHARS = 9000       # сколько текста брать с одной страницы
MAX_KEY_PAGES = 90          # не больше страниц на один предмет/тему (глава берётся целиком, но не вся книга)
MAX_CHAPTER_PAGES = 120
MAX_CHUNKS = 10             # если текст не влезает в контекст, он режется на куски и сводится
DEFAULT_BUDGET = 12000      # знаков текста за запрос, если длину контекста модели узнать не удалось


_SYSTEM = (
    "You help an artist learn from a drawing book. Below is a whole chapter (or several chapters) of the book on the "
    "given topic. Extract what matters when drawing it. Reply with ONE JSON object: "
    "points = up to 8 key points that together cover the chapter, one clear sentence each, with the page numbers where "
    "the book says it (page markers look like [p. 12]); "
    "mistakes = up to 5 common mistakes to avoid (only if the text mentions them); "
    "checklist = up to 6 short questions the artist can ask about their own drawing. "
    "Use ONLY information from the text; do not add anything from yourself; do not repeat points. "
    "If the text says nothing useful about the topic, return empty lists. Write in {lang} only.")
_REDUCE = (
    "You merge notes about one drawing topic taken from different parts of a book. Reply with ONE JSON object "
    "with the same fields: points (at most 8, remove duplicates, keep page numbers), mistakes (at most 5), "
    "checklist (at most 6). Do not add new facts. Write in {lang} only.")


def _schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "points": {"type": "array", "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "pages": {"type": "array", "items": {"type": "integer"}}},
                "required": ["text", "pages"], "additionalProperties": False}},
            "mistakes": {"type": "array", "items": {"type": "string"}},
            "checklist": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["points", "mistakes", "checklist"],
        "additionalProperties": False,
    }


# ------------------------------------------------------------ текст книги
def _clean(text: str) -> str:
    t = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"-\n(?=\w)", "", t)                                    # переносы слов
    t = "\n".join(ln for ln in t.split("\n") if not re.fullmatch(r"\s*\d{1,4}\s*", ln))   # номера страниц
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def ensure_page_text(conn, book, log=print) -> int:
    """Достаёт из PDF текст страниц, которых ещё нет в базе (для библиотек, импортированных старой версией).
    Нужен PDF по сохранённому пути. Возвращает, сколько страниц добавлено."""
    have = {r[0] for r in conn.execute("SELECT page FROM page_text WHERE book_id=?", (book["id"],))}
    missing = [p for p in range(1, (book["pages"] or 0) + 1) if p not in have]
    if not missing:
        return 0
    path = Path(book["path"] or "")
    if not path.is_file():
        log(f"  PDF «{book['title']}» не найден по пути {path} — беру только уже сохранённый текст.")
        return 0
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(path))
    n = 0
    for p in missing:
        try:
            page = doc[p - 1]
            tp = page.get_textpage()
            txt = tp.get_text_range()
            tp.close()
            page.close()
        except Exception:
            continue
        conn.execute("INSERT OR REPLACE INTO page_text(book_id,page,text) VALUES(?,?,?)", (book["id"], p, _clean(txt)))
        n += 1
    conn.commit()
    doc.close()
    return n


def _section_pages(s) -> range:
    """Страницы раздела. У главы верхнего уровня граница — начало следующей главы, а она обычно открывается с новой
    страницы, поэтому эту страницу не берём; у вложенных разделов граница страница общая (раздел может кончаться посреди неё)."""
    start, end = s["page_start"], s["page_end"] or s["page_start"]
    if s["level"] == 0 and end > start:
        end -= 1
    return range(start, end + 1)


def _leaf_most(sections: list) -> list:
    """Из подходящих разделов оставляет самые конкретные: если подошли и глава, и её подраздел, берём подраздел."""
    out = []
    for s in sections:
        nested = any(o is not s and o["level"] > s["level"] and o["page_start"] >= s["page_start"]
                     and o["page_end"] <= s["page_end"] for o in sections)
        if not nested:
            out.append(s)
    return out


def page_texts(conn, bid: int, prefer_lang: str = "") -> dict[int, str]:
    """Текст страниц: из текстового слоя PDF, а если его нет (скан, манга) — из перевода страниц, который
    прочитала модель с картинки (--translate … --translate-what pages). Любой язык подходит: конспект
    пишется на языке --text-lang независимо от языка источника."""
    texts = {r["page"]: r["text"] or "" for r in conn.execute("SELECT page, text FROM page_text WHERE book_id=?", (bid,))}
    rows = conn.execute("SELECT page, lang, text FROM page_translations WHERE book_id=? AND COALESCE(text,'')<>'' "
                        "ORDER BY CASE WHEN lang=? THEN 0 ELSE 1 END", (bid, prefer_lang)).fetchall()
    seen = set()
    for r in rows:
        if r["page"] in seen:
            continue
        seen.add(r["page"])
        if len((texts.get(r["page"]) or "").strip()) < 40:
            texts[r["page"]] = r["text"]
    return texts


def collect_pages(conn, book, key: str | None, query: str | None, prefer_lang: str = "",
                  budget: int = DEFAULT_BUDGET) -> tuple[list[tuple[int, str]], str]:
    """Страницы книги по теме. Берётся ВСЯ глава (раздел с подходящим заголовком — например «Волосы») целиком, чтобы
    конспект видел главу как единое целое; если в контекст модели она не влезает, текст режется на куски (make_chunks).
    Если места остаётся много, добавляются страницы по смыслу (с картинками этой темы и частыми упоминаниями)."""
    bid = book["id"]
    texts = page_texts(conn, bid, prefer_lang)
    secs = conn.execute("SELECT * FROM sections WHERE book_id=? ORDER BY page_start", (bid,)).fetchall()
    how = []
    if query:   # глава по названию
        q = query.lower()
        matched = [s for s in secs if q in (s["title"] or "").lower() or q in (s["path"] or "").lower()]
        matched = _leaf_most(matched) if len(matched) > 1 else matched
        pages: list[int] = []
        for s in matched:
            pages += list(_section_pages(s))
        pages = sorted(set(p for p in pages if texts.get(p, "").strip()))[:MAX_CHAPTER_PAGES]
        if pages:
            how.append(f"разделы по запросу «{query}»: " + "; ".join(s["title"] for s in matched[:4]) + f" — целиком, {len(pages)} стр.")
        return [(p, texts[p]) for p in pages], "; ".join(how)

    rx = tx.patterns_for(key)
    if rx is None:
        return [], ""
    matched = _leaf_most([s for s in secs if rx.search(s["title"] or "")])
    chapter: set[int] = set()
    for s in matched:
        chapter.update(_section_pages(s))
    chapter_pages = sorted(p for p in chapter if texts.get(p, "").strip())[:MAX_KEY_PAGES]
    if matched:
        how.append("глава целиком: " + "; ".join(s["title"] for s in matched[:4]) + f" — {len(chapter_pages)} стр.")
    used = sum(min(len(texts[p]), MAX_PAGE_CHARS) for p in chapter_pages)

    # дополнительные страницы по смыслу — только пока в запрос помещается (глава может быть короткой или её нет)
    scores: dict[int, float] = defaultdict(float)
    facet = "subject" if tx.key_kind(key) == "subject" else "topic"
    img_pages = conn.execute(
        "SELECT i.page, COUNT(*) c FROM images i JOIN image_tags t ON t.image_id=i.id "
        "WHERE i.book_id=? AND i.usable=1 AND t.facet=? AND t.value=? GROUP BY i.page", (bid, facet, key)).fetchall()
    for r in img_pages:
        scores[r["page"]] += 2 * min(r["c"], 3)
    for p, txt in texts.items():
        hits = len(rx.findall(txt))
        if hits >= 2:
            scores[p] += 0.5 * min(hits, 6)
    extra = [p for p in scores if p not in chapter and texts.get(p, "").strip()]
    extra.sort(key=lambda p: (-scores[p], p))
    added = []
    for p in extra:
        size = min(len(texts[p]), MAX_PAGE_CHARS)
        if used + size > budget:
            continue
        added.append(p)
        used += size
    if added:
        how.append(f"ещё по смыслу (картинки и упоминания): {len(added)} стр.")
    chosen = sorted(set(chapter_pages) | set(added))
    return [(p, texts[p]) for p in chosen], "; ".join(how)


def make_chunks(pages: list[tuple[int, str]], size: int) -> list[str]:
    """Страницы → куски текста до size знаков с маркерами [p. N]. Если всё помещается — кусок один (глава целиком)."""
    chunks, cur = [], ""
    for p, txt in pages:
        piece = f"[p. {p}]\n{_clean(txt)[:MAX_PAGE_CHARS]}\n\n"
        if cur and len(cur) + len(piece) > size:
            chunks.append(cur)
            cur = ""
        cur += piece
    if cur.strip():
        chunks.append(cur)
    return chunks[:MAX_CHUNKS]


def budget_chars(client: LMStudio, args, log=print) -> int:
    """Сколько знаков текста можно отдать модели за один запрос: --notes-chars или по длине контекста в LM Studio."""
    if getattr(args, "notes_chars", None):
        return int(args.notes_chars)
    ctx = client.context_length()
    if ctx:
        chars = int(max(3000, (ctx - 2400) * 2.4))        # запас на промпт и ответ; ~2.4 знака на токен — с запасом для кириллицы
        log(f"  Контекст модели в LM Studio: {ctx} токенов → за один запрос можно отдать до ~{chars} знаков текста. "
            f"Чтобы брать главу целиком, увеличьте Context Length в настройках загрузки модели (16384–32768).")
        return chars
    return DEFAULT_BUDGET


# ------------------------------------------------------------ вызовы модели
class _ContextOverflow(LMStudioError):
    pass


_STRICT_NOTE = (" IMPORTANT: your previous answer mixed in another language. Write EVERYTHING only in {lang} — never in "
                "Chinese, English or any other language unless {lang} is that language.")


def _list(v) -> list:
    """Модель иногда отдаёт число или строку вместо массива — это не должно ронять разбор."""
    return v if isinstance(v, list) else []


def _parse(res: dict) -> dict:
    return {
        "points": [{"text": str(p.get("text", "")).strip(),
                    "pages": [int(x) for x in _list(p.get("pages")) if str(x).isdecimal() and str(x).isascii()]}
                   for p in _list(res.get("points")) if isinstance(p, dict) and str(p.get("text", "")).strip()][:10],
        "mistakes": [str(x).strip() for x in _list(res.get("mistakes")) if str(x).strip()][:6],
        "checklist": [str(x).strip() for x in _list(res.get("checklist")) if str(x).strip()][:7],
    }


def _lang_clean(body: dict, code: str) -> tuple[dict, int]:
    """Выбрасывает пункты не на том языке; возвращает (очищенное, сколько выброшено)."""
    bad = 0
    out = {"points": [], "mistakes": [], "checklist": []}
    for p in body["points"]:
        if langs.script_ok(p["text"], code):
            out["points"].append(p)
        else:
            bad += 1
    for f in ("mistakes", "checklist"):
        for x in body[f]:
            if langs.script_ok(x, code):
                out[f].append(x)
            else:
                bad += 1
    return out, bad


def _ask(client: LMStudio, system: str, user: str, max_tokens: int, lang_name: str, lang_code: str) -> dict:
    """Запрос к модели с проверкой языка (при «съезде» — повтор строже) и понятной ошибкой переполнения контекста."""
    body = {"points": [], "mistakes": [], "checklist": []}
    for attempt in range(2):
        try:
            res = client.chat_json(system + (_STRICT_NOTE.format(lang=lang_name) if attempt else ""),
                                   user + f"\n\n(Write in {lang_name} only.)", image=None, schema=_schema(), max_tokens=max_tokens)
        except LMStudioError as e:
            if re.search(r"context|n_ctx|too long|exceed|keep from the initial prompt", str(e), re.I):
                raise _ContextOverflow(str(e)) from e
            raise
        body, bad = _lang_clean(_parse(res), lang_code)
        if not bad:
            break
    return body


def _split_chunk(chunk: str) -> tuple[str, str]:
    marks = [m.start() for m in re.finditer(r"\[p\. \d+\]", chunk)]
    mid = len(chunk) // 2
    cut = min(marks, key=lambda i: abs(i - mid)) if len(marks) > 1 else mid
    if cut <= 0 or cut >= len(chunk):
        cut = mid
    return chunk[:cut], chunk[cut:]


def _merge(parts: list[dict]) -> dict:
    merged = {"points": [], "mistakes": [], "checklist": []}
    seen = set()
    for r in parts:
        for p in r["points"]:
            k = p["text"].lower()
            if k not in seen:
                seen.add(k)
                merged["points"].append(p)
        for f in ("mistakes", "checklist"):
            for x in r[f]:
                if x.lower() not in {y.lower() for y in merged[f]}:
                    merged[f].append(x)
    return merged


def _summarize_chunk(client, label, title, chunk, lang_name, lang_code, log, depth=0) -> dict:
    try:
        return _ask(client, _SYSTEM.format(lang=lang_name), f"Topic: {label}\nBook: {title}\n\nText:\n{chunk}", 1100,
                    lang_name, lang_code)
    except _ContextOverflow:
        if depth >= 4 or len(chunk) < 2500:
            raise LMStudioError("Текст главы не помещается в контекст модели. Увеличьте Context Length в LM Studio "
                                "или задайте меньший --notes-chars.")
        log(f"    контекст модели переполнен — режу кусок пополам ({len(chunk)} знаков)")
        a, b = _split_chunk(chunk)
        return _merge([_summarize_chunk(client, label, title, a, lang_name, lang_code, log, depth + 1),
                       _summarize_chunk(client, label, title, b, lang_name, lang_code, log, depth + 1)])


def summarize(client: LMStudio, label: str, title: str, chunks: list[str], lang_name: str, lang_code: str = "ru",
              log=print) -> dict:
    parts = [_summarize_chunk(client, label, title, c, lang_name, lang_code, log) for c in chunks]
    merged = _merge(parts)
    if len(parts) > 1 and (len(merged["points"]) > 8 or len(merged["checklist"]) > 6):
        try:
            merged = _ask(client, _REDUCE.format(lang=lang_name),
                          f"Topic: {label}\n\nNotes (JSON):\n" + json.dumps(merged, ensure_ascii=False), 1100, lang_name, lang_code)
        except LMStudioError:
            merged["points"] = merged["points"][:8]
    return merged


# ------------------------------------------------------------------ вывод
_H = {
    "ru": {"points": "Что запомнить", "mistakes": "Частые ошибки", "checklist": "Проверьте в своём рисунке", "p": "стр."},
    "en": {"points": "Key points", "mistakes": "Common mistakes", "checklist": "Check in your drawing", "p": "p."},
    "zh": {"points": "要点", "mistakes": "常见错误", "checklist": "自检清单", "p": "页"},
}


def _pages_str(pages, lang):
    h = _H.get(lang, _H["en"])
    return f" ({h['p']} {', '.join(str(p) for p in sorted(set(pages)))})" if pages else ""


def render_markdown(title: str, items: list[dict], lang: str) -> str:
    h = _H.get(lang, _H["en"])
    out = [f"# {title}", ""]
    for it in items:
        b = it["body"]
        out += [f"## {it['book_title']}", ""]
        if it.get("images"):                      # картинки, на которые опирается конспект (пути от library/notes/)
            out += ["  ".join(f"![{h['p']} {pg}](../{fn})" for pg, fn in it["images"]), ""]
        if b["points"]:
            out += [f"**{h['points']}**", ""] + [f"- {p['text']}{_pages_str(p['pages'], lang)}" for p in b["points"]] + [""]
        if b["mistakes"]:
            out += [f"**{h['mistakes']}**", ""] + [f"- {m}" for m in b["mistakes"]] + [""]
        if b["checklist"]:
            out += [f"**{h['checklist']}**", ""] + [f"- [ ] {c}" for c in b["checklist"]] + [""]
    return "\n".join(out)


def refresh_markdown(conn, out_dir: Path, kind: str, key: str) -> None:
    """Пересобирает общий Markdown-конспект после удаления одной из его языковых/книжных версий."""
    out_dir = Path(out_dir)
    rows = conn.execute("SELECT n.*, b.title AS book_title FROM notes n JOIN books b ON b.id=n.book_id "
                        "WHERE n.kind=? AND n.key=? ORDER BY n.created DESC", (kind, key)).fetchall()
    fn = re.sub(r"[^\w\-]+", "_", key, flags=re.U).strip("_") or "notes"
    if len(fn) > 80:                                   # длинное название главы: иначе «File name too long» (Windows — уже при 260 в пути)
        fn = fn[:80] + "_" + hashlib.md5(key.encode("utf-8")).hexdigest()[:6]
    path = out_dir / f"{kind}_{fn}.md"
    if not rows:
        path.unlink(missing_ok=True)
        return
    lang = rows[0]["lang"]
    chosen = [r for r in rows if r["lang"] == lang]
    items = []
    for r in chosen:
        try:
            body = json.loads(r["body"])
        except (TypeError, ValueError):
            continue
        if not isinstance(body, dict):
            continue
        pages = sorted({int(p) for pt in body.get("points", []) for p in (pt.get("pages") or [])})
        if not pages:
            pages = db.jl(r["pages"])
        images = []
        if pages:
            marks = ",".join("?" * len(pages))
            images = [(im["page"], im["file"]) for im in conn.execute(
                f"SELECT page,file FROM images WHERE book_id=? AND usable=1 AND page IN ({marks}) ORDER BY page,id LIMIT 16",
                (r["book_id"], *pages))]
        items.append({"book_title": r["book_title"], "body": body, "images": images})
    if items:
        path.write_text(render_markdown(rows[0]["title"], items, lang), encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


def load_notes(conn) -> list[dict]:
    """Все конспекты для встраивания в отчёт (с переводами из таблицы translations)."""
    tr: dict[int, dict] = {}
    for r in conn.execute("SELECT ref_id, lang, body FROM translations WHERE kind='note'"):
        try:
            tr.setdefault(r["ref_id"], {})[r["lang"]] = json.loads(r["body"])
        except (TypeError, ValueError):
            continue
    out = []
    for r in conn.execute("SELECT n.*, b.title AS book_title FROM notes n JOIN books b ON b.id=n.book_id "
                          "ORDER BY n.kind, n.key, b.title"):
        try:
            body = json.loads(r["body"])
        except (TypeError, ValueError):
            continue
        if not isinstance(body, dict):                  # повреждённая запись не должна ломать всю библиотеку и отчёт
            continue
        out.append({"id": r["id"], "kind": r["kind"], "key": r["key"], "book": r["book_id"], "bookTitle": r["book_title"],
                    "lang": r["lang"], "title": r["title"], "pages": db.jl(r["pages"]),
                    "points": body.get("points", []), "mistakes": body.get("mistakes", []),
                    "checklist": body.get("checklist", []), "tr": tr.get(r["id"], {})})
    return out


# ------------------------------------------------------------------ запуск
def _keys_for(conn, books, spec: str) -> list[str]:
    spec = (spec or "").strip()
    if spec.lower() == "all":
        ids = ",".join(str(b["id"]) for b in books)
        rows = conn.execute(f"SELECT t.value v, COUNT(*) c FROM image_tags t JOIN images i ON i.id=t.image_id "
                            f"WHERE t.facet='subject' AND i.usable=1 AND i.book_id IN ({ids}) "
                            f"GROUP BY t.value ORDER BY c DESC").fetchall()
        return [r["v"] for r in rows if r["v"] != "other"]
    keys = []
    for k in spec.split(","):
        k = k.strip().lower()
        if k:
            keys.append(k)
    return keys


def run(conn, client: LMStudio, args, books: list, log=print) -> None:
    """Делает конспекты по --notes (предметы/темы) и --chapter (главы по названию)."""
    lang, lang_name = langs.resolve(args.text_lang)
    out_dir = Path(args.out) / "notes"
    out_dir.mkdir(parents=True, exist_ok=True)
    if not books:
        log("В библиотеке нет книг — сначала импортируйте PDF.")
        return
    for b in books:
        added = ensure_page_text(conn, b, log)
        if added:
            log(f"Прочитал текст страниц из PDF «{b['title']}»: {added}.")
        texts = page_texts(conn, b["id"], lang)
        have = sum(1 for t in texts.values() if len((t or "").strip()) >= 40)
        if (b["pages"] or 0) and have < 0.1 * b["pages"]:
            log(f"  В «{b['title']}» почти нет текста (страницы — картинки, у PDF нет текстового слоя). Конспект строится "
                f"по тексту, поэтому сначала пусть модель прочитает страницы: "
                f"python import_book.py \"{Path(b['path'] or b['title']).name}\" --translate {lang} --translate-what pages --pages 1-40")

    jobs: list[tuple[str, str, str]] = []      # (kind, key, подпись)
    if args.notes:
        for k in _keys_for(conn, books, args.notes):
            kind = tx.key_kind(k)
            if kind is None:
                log(f"Неизвестный ключ «{k}» — допустимы предметы и темы из taxonomy.py (например nose, head, "
                    f"landscape, composition) или all.")
                continue
            jobs.append((kind, k, tx.label_of(k)))
    for q in (args.chapter or []):
        jobs.append(("chapter", q.strip().lower(), q.strip()))
    if not jobs:
        return

    client.ensure_model()
    log(f"Конспекты: {len(jobs)} шт., модель «{client.model}», язык: {lang_name}.")
    budget = budget_chars(client, args, log)
    by_key: dict[tuple, list] = defaultdict(list)
    for kind, key, label in jobs:
        for b in books:
            exists = conn.execute("SELECT 1 FROM notes WHERE kind=? AND key=? AND book_id=? AND lang=?",
                                  (kind, key, b["id"], lang)).fetchone()
            if exists and not args.notes_refresh:
                log(f"  «{label}» — «{b['title']}»: уже есть (--notes-refresh пересоздаст)")
                continue
            pages, how = collect_pages(conn, b, key if kind != "chapter" else None, key if kind == "chapter" else None, lang, budget)
            if not pages:
                log(f"  «{label}» — «{b['title']}»: в книге не нашлось подходящего текста")
                continue
            chunks = make_chunks(pages, budget)
            total = sum(len(c) for c in chunks)
            log(f"  «{label}» — «{b['title']}»: {len(pages)} стр., {total} знаков, запросов к модели: {len(chunks)}"
                f"{' (глава целиком в одном запросе)' if len(chunks) == 1 else ''} ({how})")
            try:
                body = summarize(client, label, b["title"], chunks, lang_name, lang, log)
            except LMStudioUnavailable as e:
                log(f"\n{e}")
                return
            except LMStudioError as e:
                log(f"    ошибка модели: {str(e)[:150]}")
                continue
            if not (body["points"] or body["mistakes"] or body["checklist"]):
                log("    модель не нашла в тексте полезного по этой теме")
                continue
            conn.execute(
                "INSERT OR REPLACE INTO notes(kind,key,book_id,lang,title,body,pages,model,created) VALUES(?,?,?,?,?,?,?,?,?)",
                (kind, key, b["id"], lang, label, json.dumps(body, ensure_ascii=False),
                 json.dumps([p for p, _ in pages]), client.model, datetime.now().isoformat(timespec="seconds")))
            conn.commit()
            used = sorted({pg for pt in body["points"] for pg in pt["pages"]}) or [p for p, _ in pages]
            imgs = conn.execute(
                f"SELECT page, file FROM images WHERE book_id=? AND usable=1 AND page IN ({','.join('?' * len(used))}) "
                f"ORDER BY page, id LIMIT 16", (b["id"], *used)).fetchall()
            by_key[(kind, key, label)].append({"book_title": b["title"], "body": body,
                                               "images": [(r["page"], r["file"]) for r in imgs]})
            for p in body["points"][:6]:
                log(f"      • {p['text']}{_pages_str(p['pages'], lang)}")
    for (kind, key, label), items in by_key.items():
        fn = re.sub(r"[^\w\-]+", "_", key, flags=re.U).strip("_") or "notes"
        (out_dir / f"{kind}_{fn}.md").write_text(render_markdown(label, items, lang), encoding="utf-8")
    if by_key:
        log(f"Конспекты сохранены: {out_dir.resolve()} (и показываются в report.html при выборе предмета).")
