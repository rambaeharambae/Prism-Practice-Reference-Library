# -*- coding: utf-8 -*-
"""Разметка картинок локальной моделью: что и в каком порядке отправляем, как ускоряем и что делаем с ответом.

Где экономится время (по убыванию вклада):
  1. Уровни анализа (prompts.py): короче ответ — меньше шагов генерации.
  2. Параллельные запросы (--workers): у небольших моделей генерация упирается в память, а не в вычисления,
     поэтому 2–4 запроса одновременно почти не замедляют друг друга (в LM Studio включите параллельные
     предсказания у модели).
  3. Не гоняем модель зря: пустые и «декоративные» картинки отсеиваются локально по размеру и
     контрасту, одинаковые картинки получают готовую разметку.
  4. Поэтапная работа: быстрый проход по всей книге, а затем полный — только по нужным предметам
     (--only-subject, --only-domain, --only-usable).
"""
from __future__ import annotations

import sys
import time
from collections import defaultdict

from pathlib import Path

from PIL import Image, ImageStat

import library_db as db
from util import Pool, iter_done, log, check_cancel
import prompts
import taxonomy as tx
from imagestats import hamming
from lmstudio_client import LMStudio, LMStudioError, LMStudioUnavailable

DUP_DISTANCE = 3   # картинки с хэшами ближе этого считаем дублями





# ------------------------------------------------------------ что размечать
def _csv(v) -> list[str]:
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


def pending_rows(conn, book_id: int, first: int, last: int, args):
    """Что размечать: ещё не размеченное, размеченное по старой схеме или на более низком уровне, чем
    запрошен, и (по желанию) неуверенное. Исправленное человеком (reviewed=1) не трогаем никогда."""
    cond = "analyzed=0 OR tax_ver<? OR COALESCE(analysis_level,0)<?"
    params: list = [tx.TAXONOMY_VERSION, args.level]
    if args.reanalyze_below is not None:
        cond += " OR (tags_source IN ('llm','dup') AND confidence<?)"
        params.append(args.reanalyze_below)
    extra, eparams = "", []
    if args.only_usable:
        extra += " AND usable=1"
    subs = _csv(args.only_subject)
    if subs:
        extra += (" AND id IN (SELECT image_id FROM image_tags WHERE facet='subject' AND value IN (%s))"
                  % ",".join("?" * len(subs)))
        eparams += subs
    doms = _csv(args.only_domain)
    if doms:
        extra += (" AND id IN (SELECT image_id FROM image_tags WHERE facet='domain' AND value IN (%s))"
                  % ",".join("?" * len(doms)))
        eparams += doms
    rows = conn.execute(
        f"SELECT * FROM images WHERE book_id=? AND reviewed=0 AND page BETWEEN ? AND ? AND ({cond}){extra} "
        "ORDER BY page,id", (book_id, first + 1, last + 1, *params, *eparams)).fetchall()
    return rows[:args.limit] if args.limit else rows


# ---------------------------------------------------------- локальный отсев
def trivial_reason(path: Path, w: int, h: int) -> str | None:
    """Картинки, которые не стоит показывать модели: крошечные, «линейки», пустые."""
    if min(w, h) < 64:
        return "tiny"
    if max(w, h) / max(1, min(w, h)) > 9:
        return "line"
    try:
        with Image.open(path) as im:
            im.draft("L", (128, 128))            # JPEG декодируется сразу в уменьшенном виде — это быстро
            g = im.convert("L")
            g.thumbnail((64, 64))
            if ImageStat.Stat(g).stddev[0] < 4:
                return "blank"
    except Exception:
        return None
    return None


def _rule_tags(reason: str) -> dict:
    return tx.normalize({"subject": "other", "topics": ["other"], "kind": "decorative", "usable": False,
                         "description": {"blank": "пустая область", "line": "линейка / разделитель",
                                         "tiny": "слишком маленькая картинка"}.get(reason, ""),
                         "confidence": 0.8})


def calibrate(t: dict, g: dict) -> float:
    """Небольшие модели почти всегда отвечают confidence=1.0, и фильтр «на проверку» становится бесполезным.
    Поэтому уверенность считаем сами: самооценка модели (не выше 0.9) и штрафы за явные расхождения —
    описание противоречит категории, предмет не определён, подпись и раздел книги указывают на другую область."""
    c = min(float(t["confidence"]), 0.9)
    if tx.description_conflict(t["description"], t["subject"], t["also_shows"]):
        c = min(c, 0.4)
    if t["subject"] == "other" and t["topic"] == "other" and t["kind"] == "other":
        c = min(c, 0.3)
    elif t["subject"] == "other":
        c = min(c, 0.5)
    if (g["confidence"] >= 0.3 and g["subject"] != "other"
            and g["domain"] not in tx.all_domains(t["subject"], t["also_shows"])):
        c *= 0.6
    return round(c, 2)


def copy_tags(conn, src_id: int, dst_id: int, level: int) -> None:
    t = conn.execute("SELECT * FROM images WHERE id=?", (src_id,)).fetchone()
    tags = tx.normalize({
        "subject": t["subject"], "also_shows": db.jl(t["also_shows"]), "topics": db.jl(t["topics"]),
        "expressions": db.jl(t["expressions"]), "kind": t["kind"], "medium": t["medium"],
        "difficulty": t["difficulty"], "usable": t["usable"], "description": t["description"],
        "instruction": t["instruction"], "keywords": db.jl(t["keywords"]), "confidence": t["confidence"],
        "book_note": t["book_note"] or ""})
    tags["book_note"] = None            # у дубля свой текст вокруг — заметку не копируем
    db.save_tags(conn, dst_id, tags, "dup", t["analysis_level"] or level)


# ----------------------------------------------------------------- главный цикл
def analyze_book(conn, client: LMStudio, book, args, first: int, last: int) -> bool:
    """Размечает картинки книги. False — если сервер перестал отвечать (прогресс при этом сохранён)."""
    level = args.level
    cfg = prompts.LEVELS[level]
    rows = pending_rows(conn, book["id"], first, last, args)
    if not rows:
        log("Нечего анализировать: всё уже размечено на этом уровне или выше.")
        return True
    legacy = sum(1 for r in rows if r["analyzed"] and (r["tax_ver"] or 0) < tx.TAXONOMY_VERSION)
    if legacy:
        log(f"{legacy} картинок размечены по старой схеме (только части тела) — размечаю заново по новой.")
    upgrade = sum(1 for r in rows if r["analyzed"] and (r["tax_ver"] or 0) >= tx.TAXONOMY_VERSION
                  and (r["analysis_level"] or 0) < level)
    if upgrade:
        log(f"{upgrade} картинок размечены на более низком уровне — дорабатываю до уровня «{cfg['label']}».")

    model = client.ensure_model()
    client.require_vision()
    side = args.image_side or cfg["image_side"]
    workers = max(1, args.workers or cfg["workers"])
    system = prompts.system_prompt(level, args.text_lang, book["hint"] or book["title"])
    schema = tx.reference_schema(level)
    out_dir = Path(args.out)
    log(f"Разметка моделью «{model}», уровень «{cfg['label']}»: {len(rows)} картинок "
        f"(картинка для модели {side} px, параллельных запросов: {workers}).")

    # --- 1. что не нужно отправлять в модель: пустое, дубли
    known = [(r["phash"], r["id"]) for r in conn.execute(
        "SELECT phash, id FROM images WHERE analyzed=1 AND tags_source IN ('llm','manual') AND tax_ver>=? "
        "AND COALESCE(analysis_level,0)>=? AND phash IS NOT NULL", (tx.TAXONOMY_VERSION, level))]
    send, followers, batch = [], defaultdict(list), []
    n_rule = n_dup = 0
    for r in rows:
        reason = trivial_reason(out_dir / r["file"], r["w"] or 0, r["h"] or 0) if not args.no_prefilter else None
        if reason:
            db.save_tags(conn, r["id"], _rule_tags(reason), "rule", level)
            n_rule += 1
            continue
        if r["phash"] and not args.no_dedupe:
            twin = next((i for h, i in known if i != r["id"] and hamming(h, r["phash"]) <= DUP_DISTANCE), None)
            if twin:
                copy_tags(conn, twin, r["id"], level)
                n_dup += 1
                continue
            prim = next((i for h, i in batch if hamming(h, r["phash"]) <= DUP_DISTANCE), None)
            if prim:
                followers[prim].append(r["id"])      # получит разметку, когда будет готов «оригинал»
                continue
            batch.append((r["phash"], r["id"]))
        send.append(r)
    conn.commit()
    if n_rule or n_dup or sum(len(v) for v in followers.values()):
        log(f"Без модели: пустых/декоративных {n_rule}, дублей {n_dup + sum(len(v) for v in followers.values())}. "
            f"В модель уйдёт {len(send)}.")

    # --- 2. запросы к модели (в нескольких потоках; записываем в базу только из главного потока)
    def work(r):
        try:
            with Image.open(out_dir / r["file"]) as im:
                im.load()
                res, meta = client.chat_json_ex(system, prompts.user_text(r, level), image=im, schema=schema,
                                                max_tokens=cfg["max_tokens"], image_side=side)
            return r, res, meta, None
        except Exception as e:                                   # noqa: BLE001 — разбираем в главном потоке
            return r, None, None, e

    done = errors = 0
    p_tok = c_tok = 0
    t0 = time.time()
    stop = False
    if send:
        with Pool(workers) as ex:
            futures = [ex.submit(work, r) for r in send]
            for k, fut in enumerate(iter_done(futures, shield=True), 1):
                r, res, meta, err = fut.result()
                if isinstance(err, LMStudioUnavailable):
                    log(f"\n{err}\nПрогресс сохранён — запустите команду ещё раз, и разметка продолжится.")
                    for f in futures:
                        f.cancel()
                    stop = True
                    break
                if err is not None:
                    errors += 1
                    msg = str(err) if isinstance(err, LMStudioError) else f"{type(err).__name__}: {err}"
                    conn.execute("UPDATE images SET error=? WHERE id=?", (msg[:300], r["id"]))
                    conn.commit()
                    log(f"  [{k}/{len(send)}] стр. {r['page']}: ошибка — {msg[:120]}")
                    continue
                t = tx.normalize(res)
                g = tx.guess_tags(r["caption"], r["section_path"], r["context"])
                t["confidence"] = calibrate(t, g)
                db.save_tags(conn, r["id"], t, "llm", level)
                for fid in followers.get(r["id"], []):
                    copy_tags(conn, r["id"], fid, level)
                conn.commit()
                done += 1
                p_tok += meta["prompt_tokens"]
                c_tok += meta["completion_tokens"]
                eta = (time.time() - t0) / k * (len(send) - k)
                extra = ("+" + ", ".join(tx.SUBJECTS[s] for s in t["also_shows"]) + " ") if t["also_shows"] else ""
                emo = (" · " + ", ".join(tx.EXPRESSIONS[e] for e in t["expressions"])) if t["expressions"] else ""
                log(f"  [{k}/{len(send)}] стр. {r['page']}: {tx.SUBJECTS[t['subject']]} {extra}/ "
                    f"{', '.join(tx.TOPICS[x] for x in t['topics'])}{emo} "
                    f"(уверенность {t['confidence']:.2f}), осталось ~{int(eta)} с")

    elapsed = time.time() - t0
    log(f"Размечено моделью: {done}, ошибок: {errors}, за {int(elapsed)} с.")
    if done:
        per = elapsed / done
        log(f"В среднем {per:.1f} с на картинку; токенов на запрос: промпт ~{p_tok // done}, ответ ~{c_tok // done}.")
        if level > 1 and c_tok // done > 110:
            log("Подсказка: время в основном уходит на текст ответа. «--level fast» сокращает его в 3–4 раза; "
                "потом нужные предметы можно доработать: --level full --only-subject nose,mouth.")
        if workers == 1 and per > 3:
            log("Подсказка: попробуйте --workers 3 (и включите параллельные запросы у модели в LM Studio).")
    return not stop


# -------------------------------------------------------------------- эмоции
def fill_expressions(conn, client: LMStudio, book_id: int | None, args) -> int:
    """Добавляет эмоции картинкам, размеченным до появления этого признака. Для картинок, где лицо
    невозможно (пейзаж, схема перспективы…), модель не нужна. Для остальных — крошечный запрос
    (ответ ~10 токенов), поэтому проход быстрый."""
    rows = conn.execute("SELECT * FROM images WHERE analyzed=1 AND expressions IS NULL"
                        + (" AND book_id=?" if book_id else ""), (book_id,) if book_id else ()).fetchall()
    if not rows:
        return 0
    cand = [r for r in rows if r["subject"] in tx.HEAD_REGION or "expression" in db.jl(r["topics"])]
    cand_ids = {r["id"] for r in cand}
    for r in rows:
        if r["id"] not in cand_ids:
            db.set_expressions(conn, r["id"], [])
    conn.commit()
    if not cand:
        log(f"Эмоции: у {len(rows)} картинок лиц быть не может (пейзаж, схемы, предметы…), модель не нужна.")
        return 0
    client.ensure_model()
    client.require_vision()
    log(f"Определяю эмоции на лицах: {len(cand)} картинок (быстрый проход).")
    out_dir = Path(args.out)
    system, schema = prompts.expressions_prompt(), prompts.expressions_schema()
    workers = max(1, args.workers or 2)

    def work(r):
        try:
            with Image.open(out_dir / r["file"]) as im:
                im.load()
                res, _ = client.chat_json_ex(system, "Image from a drawing book.", image=im, schema=schema,
                                             max_tokens=60, image_side=512)
            return r, res, None
        except Exception as e:                                   # noqa: BLE001
            return r, None, e

    n = 0
    with Pool(workers) as ex:
        futures = [ex.submit(work, r) for r in cand]
        for fut in iter_done(futures, shield=True):
            r, res, err = fut.result()
            if isinstance(err, LMStudioUnavailable):
                log(f"\n{err}")
                for f in futures:
                    f.cancel()
                break
            if err is not None:
                continue
            db.set_expressions(conn, r["id"], tx.normalize({"expressions": res.get("expressions")})["expressions"])
            conn.commit()
            n += 1
    log(f"Эмоции определены для {n} картинок.")
    return n


# ------------------------------------------------------------ «что сказано в книге»
def fill_book_notes(conn, client: LMStudio, book_id: int | None, args) -> int:
    """Добавляет заметку «что сказано в книге» картинкам, размеченным без неё (быстрый уровень и старые библиотеки).
    Запрос текстовый, без картинок, по несколько картинок за раз — это быстро. Если у картинки нет подписи и
    текста рядом, заметка пустая (и больше не запрашивается)."""
    import json
    import langs
    rows = conn.execute("SELECT id, caption, section_path, context FROM images WHERE analyzed=1 AND usable=1 "
                        "AND book_note IS NULL" + (" AND book_id=?" if book_id else ""),
                        (book_id,) if book_id else ()).fetchall()
    if not rows:
        return 0
    todo, empty = [], 0
    for r in rows:
        if len((r["caption"] or "").strip()) + len((r["context"] or "").strip()) < 50:
            conn.execute("UPDATE images SET book_note='' WHERE id=?", (r["id"],))
            empty += 1
        else:
            todo.append(r)
    conn.commit()
    if not todo:
        return 0
    lang_name = langs.resolve(args.text_lang)[1]
    client.ensure_model()
    log(f"Заметки «что сказано в книге»: {len(todo)} картинок (по тексту рядом), без текста: {empty}.")
    system, schema = prompts.book_notes_prompt(lang_name), prompts.book_notes_schema()
    batches = [todo[i:i + 5] for i in range(0, len(todo), 5)]
    workers = max(1, args.workers or 2)

    def work(batch):
        items = [{"id": r["id"], "caption": (r["caption"] or "")[:250], "section": (r["section_path"] or "")[:120],
                  "text": (r["context"] or "")[:600]} for r in batch]
        try:
            res = client.chat_json(system, json.dumps({"items": items}, ensure_ascii=False), schema=schema,
                                   max_tokens=60 * len(batch) + 100)
            return batch, res, None
        except Exception as e:                                   # noqa: BLE001
            return batch, None, e

    n = 0
    with Pool(workers) as ex:
        futures = [ex.submit(work, b) for b in batches]
        for fut in iter_done(futures, shield=True):
            batch, res, err = fut.result()
            if isinstance(err, LMStudioUnavailable):
                log(f"\n{err}")
                for f in futures:
                    f.cancel()
                break
            if err is not None:
                continue
            got = {int(it["id"]): str(it.get("book_note") or "").strip()[:400]
                   for it in (res.get("items") or []) if isinstance(it, dict) and str(it.get("id", "")).isdecimal() and str(it.get("id", "")).isascii()}
            for r in batch:
                if r["id"] in got:
                    conn.execute("UPDATE images SET book_note=? WHERE id=?", (got[r["id"]], r["id"]))
                    n += 1
            conn.commit()
    log(f"Заметок добавлено: {n}.")
    return n
