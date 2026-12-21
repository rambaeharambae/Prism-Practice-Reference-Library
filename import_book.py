#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prism Practice, этап 1: импорт PDF-книги в библиотеку референсов.

Что делает:
  1. Читает структуру книги (закладки PDF или заголовки по размеру шрифта).
  2. Находит на страницах иллюстрации (растровые и векторные), подпись к каждой («Рис. 2.1 …»),
     соседние абзацы и абзацы, где на рисунок ссылаются по номеру.
  3. Сохраняет вырезанные картинки, считает палитру и «отпечаток» (для поиска дублей), всё кладёт
     в SQLite (library/library.db).
  4. Отдаёт каждую картинку вместе с текстом в vision-модель LM Studio, которая размечает:
     предмет (человек, пейзаж, здание, цветовой круг…), чему учит (пропорции, композиция, цвет…),
     тип, технику, сложность, пригодность как референса, описание, «на что смотреть», ключевые слова.
  5. По желанию считает embeddings и делает интерактивный HTML-отчёт, в котором можно
     фильтровать библиотеку и исправлять разметку.

Примеры:
  python import_book.py "Anatomy.pdf" --pages 1-60 --report
  python import_book.py "Landscape.pdf" --hint "книга про акварельный пейзаж" --report
  python import_book.py --report                                  # отчёт по всей библиотеке, без PDF
  python import_book.py --apply-corrections corrections.json --report
  python import_book.py "Anatomy.pdf" --no-llm                    # только структура и грубая разметка по словам
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image

import analyzer
import langs
import library_db as db
import notes
import taxonomy as tx
import translate
from util import JobCancelled, iter_done, log, check_cancel
from imagestats import image_stats
from lmstudio_client import LMStudio, LMStudioError, LMStudioUnavailable

RENDER_DPI = 220          # повышенное разрешение для мелких подписей и сканированных страниц
MAX_SAVE_SIDE = 2800      # максимальная сторона сохранённой картинки, px
MIN_FIG_PT = 60           # минимальная сторона иллюстрации, pt
MIN_FIG_AREA = 0.02       # минимальная доля площади страницы
MIN_VECTOR_CURVES = 8     # сколько кривых должно быть в векторном рисунке

CAPTION_RE = re.compile(
    r"^\s*(?:рис(?:унок|\.)|фиг(?:ура|\.)|илл(?:юстрация|\.)|fig(?:ure|\.)|plate|табл(?:ица|\.)|table)\s*[\dIVX№]",
    re.I)
LABEL_RE = re.compile(r"(?:рис(?:унок|\.)|fig(?:ure|\.)|фиг(?:ура|\.))\s*(\d+(?:[.\-–]\d+)*)", re.I)




# ----------------------------------------------------------------- геометрия
def overlap_1d(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def gap_1d(a0, a1, b0, b1):
    return max(0.0, max(a0, b0) - min(a1, b1))


@dataclass
class Block:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float


def page_blocks(page) -> list[Block]:
    """Склеивает слова в строки, строки — в абзацы (с учётом колонок)."""
    words = page.extract_words(extra_attrs=["size"], x_tolerance=1.5, y_tolerance=3)
    if not words:
        return []
    words.sort(key=lambda w: (w["top"], w["x0"]))
    lines: list[list[dict]] = []
    for w in words:
        if lines and abs(w["top"] - lines[-1][0]["top"]) <= 0.5 * max(w["size"], 1):
            lines[-1].append(w)
        else:
            lines.append([w])
    segs: list[Block] = []
    for ln in lines:
        ln.sort(key=lambda w: w["x0"])
        cur = [ln[0]]
        groups = []
        for w in ln[1:]:
            if w["x0"] - cur[-1]["x1"] > 2.5 * max(w["size"], 1):   # разрыв = другая колонка
                groups.append(cur)
                cur = [w]
            else:
                cur.append(w)
        groups.append(cur)
        for g in groups:
            segs.append(Block(
                text=" ".join(w["text"] for w in g),
                x0=min(w["x0"] for w in g), x1=max(w["x1"] for w in g),
                top=min(w["top"] for w in g), bottom=max(w["bottom"] for w in g),
                size=sum(w["size"] for w in g) / len(g)))
    segs.sort(key=lambda s: (s.top, s.x0))
    blocks: list[Block] = []
    for s in segs:
        target, best = None, 1e9
        for b in blocks:
            gap = s.top - b.bottom
            if gap < -2 or gap > 0.9 * max(s.size, b.size):
                continue
            if abs(s.size - b.size) > 1.5:
                continue
            ov = overlap_1d(s.x0, s.x1, b.x0, b.x1)
            if ov < 0.3 * min(s.x1 - s.x0, b.x1 - b.x0):
                continue
            if gap < best:
                target, best = b, gap
        if target is None:
            blocks.append(s)
        else:
            target.text += " " + s.text
            target.x0, target.x1 = min(target.x0, s.x0), max(target.x1, s.x1)
            target.bottom = max(target.bottom, s.bottom)
    return blocks


def merge_rects(rects, pad):
    """Склеивает пересекающиеся (с запасом pad) прямоугольники [x0, top, x1, bottom, {objid}]."""
    rects = [[r[0], r[1], r[2], r[3], set(r[4])] for r in rects]
    changed = True
    while changed:
        changed = False
        out = []
        while rects:
            r = rects.pop()
            for o in out:
                if r[0] - pad <= o[2] and o[0] - pad <= r[2] and r[1] - pad <= o[3] and o[1] - pad <= r[3]:
                    o[0], o[1] = min(o[0], r[0]), min(o[1], r[1])
                    o[2], o[3] = max(o[2], r[2]), max(o[3], r[3])
                    o[4] = o[4] | r[4]
                    changed = True
                    break
            else:
                out.append(r)
        rects = out
    return rects


@dataclass
class PageInfo:
    index: int
    width: float
    height: float
    n_chars: int
    blocks: list = field(default_factory=list)
    figures: list = field(default_factory=list)   # [x0, top, x1, bottom, {objid}]
    vectors: list = field(default_factory=list)   # то же, но найдено по векторным контурам
    scanned: bool = False
    full_page_pic: bool = False                    # картинка на всю страницу (скан с текстовым слоем или полноформатная работа)


def vector_regions(page, W: float, H: float, existing: list) -> list:
    """Векторные рисунки: кластеры кривых и наклонных линий. Таблицы и рамки (прямые линии, прямоугольники)
    не считаются. Кластеры, лежащие на растровых картинках, пропускаются."""
    objs = []
    for c in getattr(page, "curves", []) or []:
        x0, x1, top, bottom = c["x0"], c["x1"], c["top"], c["bottom"]
        if x1 - x0 > 0.9 * W and bottom - top > 0.9 * H:
            continue
        objs.append([x0, top, x1, bottom, {("c", len(objs))}, 1])
    for ln in getattr(page, "lines", []) or []:
        w, h = abs(ln["x1"] - ln["x0"]), abs(ln["bottom"] - ln["top"])
        if min(w, h) < 2:         # горизонтальная или вертикальная линия — рамка/таблица/подчёркивание
            continue
        objs.append([ln["x0"], ln["top"], ln["x1"], ln["bottom"], {("l", len(objs))}, 0])
    if len(objs) < MIN_VECTOR_CURVES or len(objs) > 12000:   # слишком сложная страница — не тратим время
        return []
    kind_of = {next(iter(o[4])): o[5] for o in objs}
    clusters = merge_rects([o[:5] for o in objs], 8)
    out = []
    for cl in clusters:
        n_curves = sum(kind_of.get(i, 0) for i in cl[4])
        w, h = cl[2] - cl[0], cl[3] - cl[1]
        if n_curves < MIN_VECTOR_CURVES or w < MIN_FIG_PT or h < MIN_FIG_PT:
            continue
        if w * h < 0.01 * W * H:
            continue
        area = w * h
        if any(overlap_1d(cl[0], cl[2], f[0], f[2]) * overlap_1d(cl[1], cl[3], f[1], f[3]) > 0.5 * min(area, (f[2] - f[0]) * (f[3] - f[1]))
               for f in existing):
            continue
        out.append([max(0.0, cl[0]), max(0.0, cl[1]), min(W, cl[2]), min(H, cl[3]), set()])
    return out


def analyze_page(page, index: int, use_vector: bool = True) -> PageInfo:
    W, H = float(page.width), float(page.height)
    n_chars = len(page.chars)
    raw = []
    for im in page.images:
        x0, x1 = max(0.0, im["x0"]), min(W, im["x1"])
        top, bottom = max(0.0, im["top"]), min(H, im["bottom"])
        if x1 - x0 < MIN_FIG_PT or bottom - top < MIN_FIG_PT:
            continue
        oid = getattr(im.get("stream"), "objid", None)
        raw.append([x0, top, x1, bottom, {oid} if oid is not None else set()])
    figs = merge_rects(raw, 6)
    area = W * H
    big = any((f[2] - f[0]) * (f[3] - f[1]) >= 0.92 * area for f in figs)
    scanned = n_chars < 20 and any((f[2] - f[0]) * (f[3] - f[1]) >= 0.6 * area for f in figs)
    keep = []
    for f in figs:
        a = (f[2] - f[0]) * (f[3] - f[1])
        if a < MIN_FIG_AREA * area:
            continue
        if f[3] < 0.07 * H or f[1] > 0.93 * H:          # колонтитул / логотип в углу
            continue
        # картинка на всю страницу: если текста почти нет — это полноформатная работа, а не фон под текстом
        if not scanned and a >= 0.92 * area and n_chars >= 200:
            continue
        keep.append(f)
    keep.sort(key=lambda f: (round(f[1] / 20), f[0]))   # сверху вниз, слева направо
    vec = vector_regions(page, W, H, figs) if use_vector else []
    vec.sort(key=lambda f: (round(f[1] / 20), f[0]))
    info = PageInfo(index, W, H, n_chars, blocks=page_blocks(page) if n_chars else [],
                    figures=keep, vectors=vec, scanned=scanned, full_page_pic=big)
    flush = getattr(page, "flush_cache", None)
    if flush:
        flush()
    return info


def _worker_pages(job):
    """Работа одного процесса: свои страницы PDF → PageInfo. Верхнего уровня, чтобы работало на Windows (spawn)."""
    pdf_path, idxs, use_vector = job
    out = {}
    with pdfplumber.open(pdf_path) as pl:
        for i in idxs:
            out[i] = analyze_page(pl.pages[i], i, use_vector)
    return out


def read_pages(pdf_path: Path, pl, lo: int, hi: int, args) -> dict:
    """Читает страницы lo..hi. В книге от 40 страниц — в нескольких процессах (--jobs): разбор страниц
    pdfplumber'ом идёт на процессоре и хорошо делится; если процессы не запустились, читаем по одной."""
    idxs = list(range(lo, hi + 1))
    jobs = args.jobs or 1
    if jobs > 1 and len(idxs) >= 40:
        try:
            size = max(10, -(-len(idxs) // (jobs * 4)))
            parts = [idxs[k:k + size] for k in range(0, len(idxs), size)]
            infos: dict[int, PageInfo] = {}
            ex = ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn"))
            try:
                futs = [ex.submit(_worker_pages, (str(pdf_path), part, not args.no_vector)) for part in parts]
                for f in iter_done(futs):
                    infos.update(f.result())
                    log(f"  …{len(infos)}/{len(idxs)} (процессов: {jobs})")
            finally:
                ex.shutdown(wait=False, cancel_futures=True)
            return infos
        except JobCancelled:
            raise
        except Exception as e:                      # noqa: BLE001 — любая поломка пула: читаем последовательно
            log(f"Параллельное чтение не удалось ({type(e).__name__}: {str(e)[:80]}), читаю по одной странице…")
    infos = {}
    for i in idxs:
        infos[i] = analyze_page(pl.pages[i], i, use_vector=not args.no_vector)
        if (i - lo + 1) % 25 == 0:
            log(f"  …{i - lo + 1}/{len(idxs)}")
    return infos


def body_font_size(infos: dict) -> float:
    pairs = sorted((b.size, len(b.text)) for p in infos.values() for b in p.blocks)
    total = sum(w for _, w in pairs)
    if not total:
        return 10.0
    acc = 0
    for s, w in pairs:
        acc += w
        if acc >= total / 2:
            return s
    return pairs[-1][0]


def read_toc(doc) -> list[tuple[int, int, str]]:
    """[(page_index, level, title)] из закладок PDF (pypdfium2 4.x и 5.x)."""
    items = []
    try:
        for it in doc.get_toc():
            if hasattr(it, "get_title"):
                title = (it.get_title() or "").strip()
                dest = it.get_dest()
                pi = dest.get_index() if dest is not None else None
            else:
                title = (getattr(it, "title", "") or "").strip()
                pi = getattr(it, "page_index", None)
            if title and pi is not None:
                items.append((int(pi), int(it.level), title))
    except Exception:
        pass
    return items


def detect_headings(infos: dict, body: float) -> list[tuple[int, int, str]]:
    out = []
    for i in sorted(infos):
        for b in infos[i].blocks:
            if b.size >= 1.25 * body and len(b.text) <= 90 and not CAPTION_RE.match(b.text):
                out.append((i, 0 if b.size >= 1.6 * body else 1, b.text.strip()))
    return out


def breadcrumb(toc, page_index: int) -> tuple[str, str]:
    stack: list[tuple[int, str]] = []
    for pi, lvl, title in toc:
        if pi > page_index:
            continue
        while stack and stack[-1][0] >= lvl:
            stack.pop()
        stack.append((lvl, title))
    if not stack:
        return "", ""
    return " > ".join(t for _, t in stack), stack[0][1]


# ------------------------------------------------------- подпись и контекст
def find_caption(fig, blocks) -> Block | None:
    strong, weak = None, None
    for b in blocks:
        ov = overlap_1d(fig[0], fig[2], b.x0, b.x1)
        if ov < 0.3 * min(fig[2] - fig[0], b.x1 - b.x0):
            continue
        below = b.top - fig[3]
        above = fig[1] - b.bottom
        if -4 <= below <= 45:
            dist = abs(below)
        elif -4 <= above <= 30:
            dist = abs(above) + 5
        else:
            continue
        if CAPTION_RE.match(b.text):
            if strong is None or dist < strong[0]:
                strong = (dist, b)
        elif -4 <= below <= 45 and len(b.text) <= 200:
            if weak is None or dist < weak[0]:
                weak = (dist, b)
    if strong:
        return strong[1]
    return weak[1] if weak else None


def norm_label(s: str) -> str:
    return re.sub(r"[\-–]", ".", s)


def find_context(fig, blocks, caption, body, neighbours, label) -> str:
    cand = []
    for b in blocks:
        if b is caption or len(b.text) < 40 or b.size > 1.15 * body:
            continue
        vg = gap_1d(fig[1], fig[3], b.top, b.bottom)
        hg = gap_1d(fig[0], fig[2], b.x0, b.x1)
        cand.append((vg + hg, b))
    cand.sort(key=lambda t: t[0])
    near = sorted((b for _, b in cand[:3]), key=lambda b: (b.top, b.x0))
    parts = []
    if label:
        mentions = []
        for blks in neighbours:
            for b in blks:
                if b is caption or CAPTION_RE.match(b.text):
                    continue
                for m in LABEL_RE.finditer(b.text):
                    if norm_label(m.group(1)) == label:
                        mentions.append(b.text)
                        break
        parts += [t[:500] for t in mentions[:2]]
    parts += [b.text for b in near]
    seen, out = set(), []
    for t in parts:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return "\n".join(out)[:1200]


# ------------------------------------------------------------------- книга
def file_sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_pages(spec, n):
    if not spec:
        return 0, n - 1
    m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", spec)
    if not m:
        raise SystemExit("--pages: формат «5» или «1-60»")
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    a, b = max(1, a), min(n, b)
    if a > b:
        raise SystemExit(f"--pages: в книге {n} страниц")
    return a - 1, b - 1


def render_page_image(doc, i: int) -> Image.Image:
    page = doc[i]
    try:
        return page.render(scale=RENDER_DPI / 72).to_pil().convert("RGB")
    finally:
        page.close()


def make_book_hint(title: str, toc: list, user_hint: str | None) -> str:
    """Короткая «справка о книге» для модели: название, главы верхнего уровня и пожелание пользователя.
    Помогает модели понять, о чём книга (пейзаж? анатомия? цвет?), и не гадать по каждой картинке заново."""
    parts = [f"название: «{title}»"]
    tops = []
    for _, lvl, t in toc:
        if lvl == 0 and t not in tops and len(t) <= 80:
            tops.append(t)
    if tops:
        parts.append("главы: " + "; ".join(tops[:12]))
    if user_hint:
        parts.append("о книге: " + user_hint.strip())
    return ". ".join(parts)[:700]


# ------------------------------------------------------------- извлечение
def extract_book(conn, book_id: int, pdf_path: Path, args) -> None:
    out_dir = Path(args.out)
    img_dir = out_dir / "images" / str(book_id)
    img_dir.mkdir(parents=True, exist_ok=True)

    pl = pdfplumber.open(str(pdf_path))
    doc = pdfium.PdfDocument(str(pdf_path))
    n = len(pl.pages)
    first, last = parse_pages(args.pages, n)
    lo, hi = max(0, first - 1), min(n - 1, last + 1)

    log(f"Читаю текст и картинки: страницы {lo + 1}–{hi + 1} из {n}…")
    infos = read_pages(pdf_path, pl, lo, hi, args)

    # Скан с текстовым слоем (OCR): на каждой странице одна картинка во весь лист. Без этой проверки
    # режим auto не нашёл бы в такой книге ни одной иллюстрации.
    with_figs = [p for p in infos.values() if p.full_page_pic]
    if args.mode == "auto" and len(infos) >= 3 and len(with_figs) >= 0.5 * len(infos):
        for p in with_figs:
            p.scanned = True
        log(f"Похоже, это скан: на {len(with_figs)} из {len(infos)} страниц картинка занимает весь лист. "
            f"Каждая страница будет одной единицей разметки.")

    body = body_font_size(infos)
    toc = read_toc(doc)
    toc_src = "закладки PDF"
    if not toc:
        toc = detect_headings(infos, body)
        toc_src = "заголовки по размеру шрифта"
    log(f"Разделов найдено: {len(toc)} ({toc_src}).")

    conn.execute("DELETE FROM sections WHERE book_id=?", (book_id,))
    stack, rows = [], []
    for pi, lvl, title in toc:
        while stack and stack[-1][0] >= lvl:
            stack.pop()
        stack.append((lvl, title))
        rows.append([title, lvl, pi + 1, n, " > ".join(t for _, t in stack)])
    for k, row in enumerate(rows):
        for nxt in rows[k + 1:]:
            if nxt[1] <= row[1]:
                row[3] = max(row[2], nxt[2])
                break
    conn.executemany("INSERT INTO sections(book_id,title,level,page_start,page_end,path) VALUES(?,?,?,?,?,?)",
                     [(book_id, *r) for r in rows])
    hint = make_book_hint(conn.execute("SELECT title FROM books WHERE id=?", (book_id,)).fetchone()["title"],
                          toc, args.hint)
    conn.execute("UPDATE books SET hint=? WHERE id=?", (hint, book_id))

    # объекты-картинки, повторяющиеся на многих страницах = логотипы/декор
    obj_pages = defaultdict(set)
    for i, info in infos.items():
        for f in info.figures:
            for o in f[4]:
                obj_pages[o].add(i)
    thr = max(4, int(0.04 * len(infos)))
    decor = {o for o, ps in obj_pages.items() if len(ps) >= thr}

    new_units = skipped_scans = 0
    for i in range(first, last + 1):
        if (i - first) % 20 == 0:
            log(f"  …страницы {i - first + 1}/{last - first + 1}")
        info = infos[i]
        if info.blocks:   # текст страницы пригодится для конспектов (notes.py), PDF для этого перечитывать не придётся
            conn.execute("INSERT OR REPLACE INTO page_text(book_id,page,text) VALUES(?,?,?)",
                         (book_id, i + 1, "\n\n".join(b.text for b in info.blocks)))
        units: list[tuple[str, list | None]] = []
        if info.scanned:
            if args.mode == "figures":
                skipped_scans += 1
            else:
                units.append(("page", None))
        elif args.mode == "pages":
            units.append(("page", None))
        else:
            for f in info.figures:
                if f[4] and all(o in decor for o in f[4]):
                    continue
                units.append(("figure", f))
            for f in info.vectors:
                units.append(("vector", f))
        if not units:
            continue

        img = render_page_image(doc, i)
        sx, sy = img.width / info.width, img.height / info.height
        path_txt, chapter = breadcrumb(toc, i)
        neighbours = [infos[j].blocks for j in (i - 1, i, i + 1) if j in infos]

        for k, (unit, f) in enumerate(units, 1):
            if unit == "page":
                crop, bbox, caption, label = img, "page", "", ""
                context = "\n".join(b.text for b in info.blocks)[:1200]   # у скана без текстового слоя пусто
                fname = f"p{i + 1:04d}_page.jpg"
            else:
                pad = 3
                box = (max(0, int((f[0] - pad) * sx)), max(0, int((f[1] - pad) * sy)),
                       min(img.width, int((f[2] + pad) * sx)), min(img.height, int((f[3] + pad) * sy)))
                crop = img.crop(box)
                cap = find_caption(f, info.blocks)
                caption = cap.text[:400] if cap else ""
                m = LABEL_RE.search(caption) if CAPTION_RE.match(caption) else None
                label = norm_label(m.group(1)) if m else ""
                context = find_context(f, info.blocks, cap, body, neighbours, label)
                bbox = ",".join(f"{v:.1f}" for v in f[:4])
                fname = f"p{i + 1:04d}_{k}.jpg"
            side = max(crop.size)
            if side > MAX_SAVE_SIDE:
                r = MAX_SAVE_SIDE / side
                crop = crop.resize((round(crop.width * r), round(crop.height * r)), Image.LANCZOS)
            # Страницы сохраняем с более высоким качеством: они используются как полноразмерные превью
            # и могут содержать мелкий текст. Для обычных вырезок достаточно чуть меньшего качества.
            crop.save(img_dir / fname, "JPEG", quality=94 if unit == "page" else 91, subsampling=0 if unit == "page" else 1)
            g = tx.guess_tags(caption, path_txt, context)
            cur = conn.execute(
                """INSERT OR IGNORE INTO images(book_id,page,unit,file,w,h,bbox,chapter,section_path,caption,
                   context,fig_label,subject,domain,also_shows,topic,topics,expressions,kind,medium,difficulty,
                   usable,keywords,confidence,tags_source,analyzed,tax_ver)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)""",
                (book_id, i + 1, unit, f"images/{book_id}/{fname}", crop.width, crop.height, bbox, chapter,
                 path_txt, caption, context, label, g["subject"], g["domain"], "[]", g["topic"],
                 json.dumps(g["topics"]), json.dumps(g["expressions"]), "other", "unknown", None, 1, "[]",
                 g["confidence"], "heuristic", tx.TAXONOMY_VERSION))
            if cur.rowcount:
                new_units += 1
                db.save_stats(conn, cur.lastrowid, image_stats(crop))
                db.rebuild_tags(conn, cur.lastrowid)
        conn.commit()
    conn.commit()
    log(f"Новых картинок в библиотеке: {new_units}.")
    if skipped_scans:
        log(f"Пропущено страниц-сканов: {skipped_scans} (используйте --mode auto или pages).")
    if not new_units and not skipped_scans and any(p.full_page_pic for p in infos.values()):
        log("Картинок не найдено, но на страницах есть изображения на весь лист (похоже на скан с текстовым слоем). "
            "Запустите с --mode auto или --mode pages.")
    pl.close()


# ------------------------------------------------------------- embeddings и статистика
def embed_book(conn, client: LMStudio, book_id: int) -> None:
    rows = conn.execute("SELECT id,section_path,caption,description,subject,topics,expressions,keywords,instruction FROM images "
                        "WHERE book_id=? AND analyzed=1 AND embedding IS NULL", (book_id,)).fetchall()
    if not rows:
        return
    log(f"Считаю embeddings: {len(rows)} шт.")
    for s in range(0, len(rows), 16):
        chunk = rows[s:s + 16]
        texts = []
        for r in chunk:
            topics = ", ".join(tx.TOPICS.get(t, t) for t in db.jl(r["topics"]))
            emo = ", ".join(tx.EXPRESSIONS.get(e, e) for e in db.jl(r["expressions"]))
            texts.append(f"{r['section_path'] or ''}. {r['caption'] or ''}. {r['description'] or ''}. "
                         f"{tx.SUBJECTS.get(r['subject'], '')}; {topics}; {emo}; {', '.join(db.jl(r['keywords']))}. "
                         f"{r['instruction'] or ''}")
        vecs = client.embed(texts)
        for r, v in zip(chunk, vecs):
            conn.execute("UPDATE images SET embedding=? WHERE id=?", (json.dumps([round(x, 5) for x in v]), r["id"]))
        conn.commit()


prompts_labels = tx.LEVEL_LABELS


def print_stats(conn, book_id: int | None) -> None:
    where, params = ("WHERE book_id=?", (book_id,)) if book_id else ("", ())
    total = conn.execute(f"SELECT COUNT(*) FROM images {where}", params).fetchone()[0]
    llm = conn.execute(f"SELECT COUNT(*) FROM images {where + (' AND' if where else 'WHERE')} analyzed=1 "
                       f"AND tax_ver>=?", (*params, tx.TAXONOMY_VERSION)).fetchone()[0]
    log(f"\nИтого в библиотеке{' по этой книге' if book_id else ''}: {total} картинок, "
        f"размечено по новой схеме: {llm}.")
    q = (f"SELECT domain, subject, COUNT(*) c FROM images {where + (' AND' if where else 'WHERE')} usable=1 "
         f"GROUP BY domain, subject ORDER BY domain, c DESC")
    by_dom: dict[str, list] = defaultdict(list)
    for r in conn.execute(q, params):
        by_dom[r["domain"] or "other"].append((r["subject"], r["c"]))
    for d in tx.DOMAINS:
        if d in by_dom:
            log(f"  {tx.DOMAINS[d]} — {sum(c for _, c in by_dom[d])}")
            for s, c in by_dom[d][:6]:
                log(f"      {tx.SUBJECTS.get(s, s):<34} {c}")
    lv = {r["l"]: r["c"] for r in conn.execute(
        f"SELECT analysis_level l, COUNT(*) c FROM images {where + (' AND' if where else 'WHERE')} analyzed=1 "
        f"GROUP BY analysis_level", params)}
    if lv:
        log("  Уровни разметки: " + ", ".join(
            f"{prompts_labels.get(k, 'не указан')} — {v}" for k, v in sorted(lv.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))))
    sub = " AND image_id IN (SELECT id FROM images WHERE book_id=?)" if book_id else ""
    emo = conn.execute("SELECT value, COUNT(*) c FROM image_tags WHERE facet='expression'" + sub +
                       " GROUP BY value ORDER BY c DESC", params).fetchall()
    if emo:
        log("  Эмоции: " + ", ".join(f"{tx.EXPRESSIONS.get(r['value'], r['value'])} — {r['c']}" for r in emo[:8]))


# ------------------------------------------------------------------- main
def make_client(args) -> LMStudio:
    return LMStudio(args.lm_url, model=args.model, embed_model=args.embed_model,
                    timeout=args.timeout, image_side=args.image_side or 768)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Импорт PDF-книги в библиотеку референсов Prism Practice",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("pdf", nargs="?", help="PDF-книга (не нужен для --report, --apply-corrections, --notes, --chapter, --translate cards/notes)")
    ap.add_argument("--out", default="library", help="папка библиотеки (по умолчанию ./library)")
    ap.add_argument("--title", help="название книги (по умолчанию имя файла)")
    ap.add_argument("--hint", help="одна фраза о книге для модели, например «акварельный пейзаж, уроки для начинающих»")
    ap.add_argument("--pages", help="диапазон страниц, например 1-60 (для пробы на куске книги)")
    ap.add_argument("--mode", choices=["auto", "figures", "pages"], default="auto",
                    help="auto: иллюстрации, а сканы — страницами; figures: только иллюстрации; pages: каждая страница целиком")
    ap.add_argument("--no-vector", action="store_true", help="не искать векторные рисунки")
    ap.add_argument("--translate-cards-to", metavar="LANG", help="после импорта перевести подписи и описания карточек на язык интерфейса (ru/en/zh)")
    ap.add_argument("--jobs", type=int, help="процессов для чтения PDF (по умолчанию до 4; с 1 — без параллельности)")
    ap.add_argument("--skip-extract", action="store_true", help="не перечитывать PDF, только разметка/отчёт")

    g = ap.add_argument_group("анализ моделью")
    g.add_argument("--no-llm", action="store_true", help="без модели: структура и грубая разметка по словам")
    g.add_argument("--level", choices=["fast", "medium", "full"], default=None,
                   help="fast — только категории (самый быстрый); medium — + техника, сложность, короткое описание "
                        "и слова; full — + подробное описание и «на что смотреть». По умолчанию medium. Для книги, "
                        "которая уже в библиотеке, вместе с --translate-cards-to уровень нужно задать явно, иначе "
                        "картинки не дорабатываются и выполняется только перевод карточек")
    g.add_argument("--workers", type=int, help="параллельных запросов к модели (по умолчанию 2; 3–4 быстрее, если в "
                                               "LM Studio включены параллельные предсказания)")
    g.add_argument("--text-lang", default="ru", metavar="ЯЗЫК",
                   help="язык, на котором модель пишет описания, подсказки и конспекты: ru, en, zh, ja, ko… или название "
                        "(«китайский»). По умолчанию ru; en быстрее — английский короче в токенах")
    g.add_argument("--lm-url", default="http://localhost:1234/v1")
    g.add_argument("--model", help="имя модели в LM Studio (по умолчанию загруженная vision-модель)")
    g.add_argument("--embed-model", help="имя embedding-модели в LM Studio (необязательно)")
    g.add_argument("--timeout", type=float, default=300)
    g.add_argument("--image-side", type=int,
                   help="длинная сторона картинки, которую видит модель, px (по умолчанию по уровню: 512/640/896)")
    g.add_argument("--reanalyze", action="store_true",
                   help="заново разметить всё размеченное (в пределах --pages); исправленное вручную не трогается")
    g.add_argument("--reanalyze-below", type=float, metavar="X",
                   help="заново разметить только то, где уверенность ниже X (например 0.5)")
    g.add_argument("--only-usable", action="store_true", help="размечать только то, что годится как референс")
    g.add_argument("--only-subject", metavar="КЛЮЧИ", help="только эти предметы (через запятую): nose,mouth,hands…")
    g.add_argument("--only-domain", metavar="КЛЮЧИ", help="только эти области: figure,nature,architecture,theory…")
    g.add_argument("--no-dedupe", action="store_true", help="не копировать разметку у одинаковых картинок")
    g.add_argument("--no-prefilter", action="store_true", help="показывать модели и пустые/мелкие картинки")
    g.add_argument("--limit", type=int, help="разметить не более N картинок за запуск")

    n = ap.add_argument_group("конспекты по тексту книги")
    n.add_argument("--notes", metavar="КЛЮЧИ",
                   help="конспект «на что обратить внимание» по предметам/темам: nose,head,landscape,composition… "
                        "или all (все предметы, по которым есть картинки)")
    n.add_argument("--chapter", action="append", metavar="НАЗВАНИЕ",
                   help="конспект главы по части её названия (можно повторять): --chapter Нос --chapter Рот")
    g.add_argument("--fill-expressions", action="store_true",
                   help="без PDF: определить эмоции у ранее размеченных картинок (быстрый проход)")
    g.add_argument("--fill-book-notes", action="store_true",
                   help="без PDF: добавить карточкам заметку «что сказано в книге» по тексту рядом (текстовый запрос, быстро)")
    n.add_argument("--notes-refresh", action="store_true", help="пересоздать уже готовые конспекты")
    n.add_argument("--notes-chars", type=int, metavar="N",
                   help="сколько знаков текста книги отдавать модели за один запрос (по умолчанию — по длине контекста, "
                        "заданной у модели в LM Studio; чем больше контекст, тем больше глава помещается целиком)")

    t = ap.add_argument_group("перевод через модель")
    t.add_argument("--translate", metavar="ЯЗЫК",
                   help="перевести на язык: zh, ru, en, ja, ko, de… или название («китайский», «Japanese»). "
                        "Переводит страницы PDF, тексты карточек и конспекты (см. --translate-what)")
    t.add_argument("--translate-what", default="all", metavar="СПИСОК",
                   help="что переводить: pages, cards, notes через запятую или all (по умолчанию). Страницы берутся "
                        "из PDF в команде и ограничиваются --pages")
    t.add_argument("--translate-mode", choices=["auto", "text", "render", "read", "image"], default="auto",
                   help="страницы: auto — текстовый слой переводится текстом, а страницы-картинки (скан, манга) — с заменой "
                        "текста прямо на картинке; text — только текстовый слой; render — всегда менять текст на картинке; "
                        "read (image) — прочитать и перевести текст с картинки, не правя её")
    t.add_argument("--ocr", choices=["auto", "easyocr", "tesseract", "rapidocr", "vlm"], default="auto",
                   help="чем находить и читать текст на картинке страницы: auto — первый установленный из easyocr, "
                        "tesseract, rapidocr, иначе vlm (встроенный поиск блоков + чтение vision-моделью)")
    t.add_argument("--ocr-lang", default="en", metavar="ЯЗЫКИ",
                   help="язык текста НА СТРАНИЦЕ для OCR-движков, через запятую: ko,en  ja,en  ch_sim,en  ru,en (по умолчанию en)")
    t.add_argument("--font", metavar="ФАЙЛ", help="шрифт для вписывания перевода в картинку (.ttf/.ttc), если автоподбор не нашёл подходящий")
    t.add_argument("--render-side", type=int, default=2400, help="размер страницы при замене текста на картинке, px (по умолчанию 2400)")
    t.add_argument("--max-blocks", type=int, default=30, help="не больше N текстовых блоков на страницу (по умолчанию 30)")
    t.add_argument("--vlm-batch", type=int, default=5,
                   help="сколько фрагментов текста vision-модель читает за один запрос (лист из фрагментов); 1 — по одному")
    t.add_argument("--page-budget", type=int, default=150,
                   help="сколько секунд тратить на чтение текста одной страницы (по умолчанию 150), потом остальное пропускается")
    t.add_argument("--translate-refresh", action="store_true", help="перевести заново уже переведённое")
    ap.add_argument("--book-id", type=int, metavar="N",
                    help="работать с книгой, которая уже в библиотеке, по её номеру (без PDF в команде); так запускает окно приложения")
    ap.add_argument("--reimport", action="store_true",
                    help="для книги, которая уже в библиотеке: снова извлечь картинки и разметить (по умолчанию при "
                         "--notes/--chapter/--translate этого не делается)")
    ap.add_argument("--apply-corrections", metavar="FILE", help="применить corrections.json, скачанный из отчёта")
    ap.add_argument("--report", action="store_true", help="сделать report.html (по всей библиотеке)")
    ap.add_argument("--report-lang", choices=["ru", "en", "zh"], default="ru",
                    help="язык отчёта по умолчанию (в самом отчёте переключается кнопкой; теги в en и zh — английские)")
    return ap


def main() -> int:
    try:
        return _main()
    except KeyboardInterrupt:
        print("\nПрервано (Ctrl+C). Всё, что уже сохранено, остаётся в библиотеке — запустите ту же команду ещё раз, "
              "и работа продолжится с места остановки.", flush=True)
        os._exit(130)          # не ждём запросы к модели, которые ещё выполняются


def run_argv(argv: list[str]) -> int:
    """Выполняет «команду» так же, как из консоли, но без перехвата Ctrl+C и закрытия потоков — для окна приложения."""
    return _main(argv, from_app=True)


def _main(argv: list[str] | None = None, from_app: bool = False) -> int:
    if not from_app:
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass
    ap = build_parser()
    args = ap.parse_args(argv)
    args.level_explicit = args.level is not None            # уровень выбрал пользователь, а не подставлен по умолчанию
    args.level = tx.LEVEL_NAMES[args.level or "medium"]
    if args.jobs is None:
        args.jobs = min(4, os.cpu_count() or 1)
    if args.workers is not None and args.workers < 1:
        ap.error("--workers должно быть не меньше 1")
    if not (args.pdf or args.book_id or args.report or args.apply_corrections or args.notes or args.chapter
            or args.fill_expressions or args.fill_book_notes or args.translate):
        ap.error("укажите PDF-файл или --book-id / --report / --apply-corrections / --notes / --chapter / --translate / "
                 "--fill-expressions / --fill-book-notes")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = db.connect(out_dir / "library.db")
    try:
        return _run(args, conn, out_dir)
    finally:
        conn.close()


def _run(args, conn, out_dir: Path) -> int:
    n = conn.execute("SELECT COUNT(*) FROM images WHERE tax_ver<? AND analyzed=1", (tx.TAXONOMY_VERSION,)).fetchone()[0]
    if n:
        log(f"В библиотеке {n} картинок с разметкой по старой схеме — она сохранена и переведена в новые категории; "
            f"при запуске с моделью такие картинки будут размечены заново.")
    fixed = db.backfill_stats(conn, out_dir)
    if fixed:
        log(f"Посчитал палитру и отпечатки для {fixed} ранее импортированных картинок.")

    if args.apply_corrections:
        ok, bad = db.apply_corrections(conn, Path(args.apply_corrections))
        log(f"Правки применены: {ok}" + (f", пропущено: {bad}" if bad else "") + ".")

    book = None
    client = None
    pdf_path = None
    first = last = 0
    row = None
    if args.pdf:
        pdf_path = Path(args.pdf)
        if not pdf_path.is_file():
            raise SystemExit(f"Файл не найден: {pdf_path}")
        sha = file_sha1(pdf_path)
        row = conn.execute("SELECT * FROM books WHERE sha1=?", (sha,)).fetchone()
        try:
            with pdfplumber.open(str(pdf_path)) as _pl:
                n_pages = len(_pl.pages)
        except Exception as e:                                   # noqa: BLE001 — битый, не-PDF или запароленный файл
            detail = type(e).__name__ + (f": {e}" if str(e) else "")
            raise SystemExit(f"Не удалось открыть PDF «{pdf_path.name}»: файл повреждён, это не PDF или он защищён "
                             f"паролем ({detail[:120]})") from None
        if row is None:
            conn.execute("INSERT INTO books(sha1,title,path,pages,imported_at) VALUES(?,?,?,?,?)",
                         (sha, args.title or pdf_path.stem, str(pdf_path.resolve()), n_pages,
                          datetime.now().isoformat(timespec="seconds")))
            conn.commit()
        else:
            if args.title:
                conn.execute("UPDATE books SET title=? WHERE id=?", (args.title, row["id"]))
            if not (row["path"] and Path(row["path"]).is_file()):         # файл переехал: храним путь, по которому PDF реально лежит
                conn.execute("UPDATE books SET path=? WHERE id=?", (str(pdf_path.resolve()), row["id"]))
            conn.commit()
        book = conn.execute("SELECT * FROM books WHERE sha1=?", (sha,)).fetchone()
    elif args.book_id:
        book = row = conn.execute("SELECT * FROM books WHERE id=?", (args.book_id,)).fetchone()
        if book is None:
            raise SystemExit(f"В библиотеке нет книги с номером {args.book_id}.")
        if book["path"] and Path(book["path"]).is_file():
            pdf_path = Path(book["path"])
        if args.title:
            conn.execute("UPDATE books SET title=? WHERE id=?", (args.title, book["id"]))
            conn.commit()
            book = conn.execute("SELECT * FROM books WHERE id=?", (book["id"],)).fetchone()

    if book is not None:
        if args.pdf:
            conn.execute("UPDATE books SET import_mode=?, import_no_vector=? WHERE id=?",
                         (args.mode, int(bool(args.no_vector)), book["id"]))
            conn.commit()
            book = conn.execute("SELECT * FROM books WHERE id=?", (book["id"],)).fetchone()
        log(f"Книга: «{book['title']}», страниц: {book['pages']}.")

        # Книга уже в библиотеке, а просят конспект/перевод — картинки заново не извлекаем и не размечаем
        # Перевод карточек без явного --level не должен молча запускать дообработку картинок на уровне по умолчанию:
        # дообработка — осознанный выбор пользователя (--level fast|medium|full).
        translate_only = bool(args.translate_cards_to) and not args.level_explicit and not args.pdf and not args.reanalyze
        maintenance = (row is not None and not args.reimport
                       and bool(args.notes or args.chapter or args.translate or args.fill_expressions or args.fill_book_notes
                                or translate_only))
        if maintenance and translate_only and not (args.notes or args.chapter or args.translate or args.fill_expressions
                                                   or args.fill_book_notes):
            log("Уровень разметки не выбран (--level): картинки не дорабатываю, перевожу только карточки.")
        elif maintenance:
            log("Книга уже в библиотеке: извлечение и разметку пропускаю (чтобы выполнить их снова — добавьте --reimport).")

        can_extract = pdf_path is not None and (args.pdf or args.reimport) and not args.skip_extract and not maintenance
        if can_extract:
            extract_book(conn, book["id"], pdf_path, args)
            book = conn.execute("SELECT * FROM books WHERE id=?", (book["id"],)).fetchone()
        elif args.hint:
            hint = make_book_hint(book["title"], [(p, l, t) for t, l, p in
                                  conn.execute("SELECT title, level, page_start FROM sections WHERE book_id=?",
                                               (book["id"],))], args.hint)
            conn.execute("UPDATE books SET hint=? WHERE id=?", (hint, book["id"]))
            conn.commit()
            book = conn.execute("SELECT * FROM books WHERE id=?", (book["id"],)).fetchone()

        first, last = parse_pages(args.pages, book["pages"])
        if args.reanalyze:
            conn.execute("UPDATE images SET analyzed=0, embedding=NULL WHERE book_id=? AND reviewed=0 "
                         "AND page BETWEEN ? AND ?", (book["id"], first + 1, last + 1))
            conn.commit()
        if not args.no_llm and not maintenance:
            client = make_client(args)
            try:
                ok = analyzer.analyze_book(conn, client, book, args, first, last)
                if ok:
                    analyzer.fill_expressions(conn, client, None, args)
                    analyzer.fill_book_notes(conn, client, None, args)
                    if args.embed_model:
                        embed_book(conn, client, book["id"])
            except LMStudioUnavailable as e:
                log(f"\n{e}")
            except LMStudioError as e:
                log(f"\nОшибка LM Studio: {e}")
        if not maintenance:
            print_stats(conn, book["id"])
    elif args.report or args.apply_corrections:
        print_stats(conn, None)

    if (args.fill_expressions or args.fill_book_notes) and not args.no_llm:
        client = client or make_client(args)
        try:
            if args.fill_expressions:
                analyzer.fill_expressions(conn, client, None, args)
            if args.fill_book_notes:
                analyzer.fill_book_notes(conn, client, None, args)
        except LMStudioUnavailable as e:
            log(f"\n{e}")
        except LMStudioError as e:
            log(f"\nОшибка LM Studio: {e}")

    if args.notes or args.chapter:
        books = [book] if book else conn.execute("SELECT * FROM books ORDER BY id").fetchall()
        client = client or make_client(args)
        try:
            notes.run(conn, client, args, books, log)
        except LMStudioUnavailable as e:
            log(f"\n{e}")
        except LMStudioError as e:
            log(f"\nОшибка LM Studio: {e}")

    if args.translate:
        books = [book] if book else conn.execute("SELECT * FROM books ORDER BY id").fetchall()
        client = client or make_client(args)
        try:
            translate.run(conn, client, args, books, book, pdf_path, first, last, log)
        except LMStudioUnavailable as e:
            log(f"\n{e}")
        except LMStudioError as e:
            log(f"\nОшибка LM Studio: {e}")

    if args.translate_cards_to and book:
        code, name = langs.resolve(args.translate_cards_to)
        try:
            client = client or make_client(args)
            # Reuse the module imported at file scope. A function-local import here
            # makes `translate` local throughout _run(), breaking translate.run().
            translate.translate_cards(conn, client, args, [book], code, name, log)
        except LMStudioUnavailable as e:
            log(f"\nНе удалось перевести подписи карточек: {e}")
        except LMStudioError as e:
            log(f"\nОшибка перевода подписей карточек: {e}")

    # report.html собирается по запросу (--report) и сам обновляется после действий, которые меняют библиотеку
    # (конспекты, переводы, правки, заметки), если отчёт уже есть
    changed = bool(args.pdf or args.notes or args.chapter or args.translate or args.apply_corrections
                   or args.fill_expressions or args.fill_book_notes or args.translate_cards_to)
    if args.report or (changed and (out_dir / "report.html").exists()):
        from report import build_report
        p = build_report(conn, out_dir, book["id"] if book else None, args.report_lang)
        log(f"\nОтчёт {'обновлён' if not args.report else 'готов'}: {p.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
