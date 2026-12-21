# -*- coding: utf-8 -*-
"""Перевод через локальную модель на язык, который указывает пользователь (--translate zh / ru / ja / «корейский»…).

Что переводится (--translate-what, по умолчанию всё):
  pages — страницы PDF.
          · Есть текстовый слой → переводится текст (быстро, годится любая текстовая модель).
          · Текста нет (скан, манга, текст нарисован на картинке) → страница рисуется, на ней находятся текстовые
            блоки, текст читается (OCR-движок, если установлен, иначе vision-модель по увеличенным фрагментам),
            переводится, оригинал стирается, а перевод вписывается в те же рамки: получается ПЕРЕВЕДЁННАЯ КАРТИНКА
            страницы (library/translated/…) и PDF из таких страниц (library/translations/<книга>_<язык>.pdf);
          · --translate-mode read — только прочитать и перевести текст с картинки, без правки картинки.
          Всё собирается в читалку library/translations/<книга>_<язык>.html (перевод, оригинал под спойлером) и .md.
  cards — тексты карточек библиотеки (подпись, раздел, описание, заметка из книги, подсказка, слова для поиска).
          После этого отчёт на этом языке (ru / en / 中文) показывает не только интерфейс, но и сами тексты;
  notes — конспекты (notes.py).

Всё сохраняется в базе (таблицы translations и page_translations); прерванный перевод продолжается с места
остановки, готовое повторно не переводится (--translate-refresh пересоздаст).

Защита от зацикливания: небольшие модели иногда повторяют слово десятки раз («Поза, Поза, Поза…»). Поэтому
ответы проверяются, при повторах запрос повторяется со штрафом за повторы (frequency/repeat penalty), а то, что
осталось, схлопывается (dedupe_repeats). Чтение с картинки идёт короткими фрагментами с жёстким лимитом токенов,
поэтому цикл не может «убежать» на тысячи слов.
"""
from __future__ import annotations

import json
import re
import time

from datetime import datetime
from html import escape
from pathlib import Path

from PIL import Image, ImageStat

import langs
import library_db as db
import pageimage
from util import Pool, iter_done
from lmstudio_client import LMStudio, LMStudioError, LMStudioUnavailable

MIN_TEXT_CHARS = 40       # меньше — считаем, что текстового слоя у страницы нет
CHUNK_CHARS = 2200        # размер куска текста за один запрос
CARD_BATCH = 8            # карточек в одном запросе
CARD_BATCH_CHARS = 3200
PAGE_IMG_SIDE = 1800      # размер страницы для режима read (чтение с картинки без правки)
RENDER_SIDE = 1800        # размер страницы для замены текста на картинке
PENALTY = {"frequency_penalty": 0.6, "repeat_penalty": 1.2}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ======================================================== защита от зацикливания
MAX_SAME_LINES = 4          # столько одинаковых строк подряд (со словами) считаем нормой; больше — зацикливание, остаётся две
_LOOP_RE = re.compile(r"(?s)(.{1,60}?)(?:[\s,.;:/|·•\-–]*\1){5,}")


def dedupe_repeats(text: str) -> str:
    """Схлопывает зацикливание модели: фраза, повторённая 6+ раз подряд, остаётся дважды;
    то же для строки со словами, повторённой 5+ раз подряд."""
    def _loop(m):
        if not any(ch.isalpha() for ch in m.group(1)):
            return m.group(0)               # цифры и знаки («1,000,000», «0.000000», «=====») — это не зацикливание модели
        sep = "\n" if "\n" in m.group(0) else " "
        g = m.group(1)
        core = g.strip()
        # пробелы по краям повторяемого фрагмента сохраняем, иначе слова склеиваются («Нос.Поза Поза»)
        return g[:len(g) - len(g.lstrip())] + core + sep + core + g[len(g.rstrip()):]
    t = _LOOP_RE.sub(_loop, text or "")
    lines, out, i = t.split("\n"), [], 0
    while i < len(lines):
        key, j = lines[i].strip(), i
        while key and j + 1 < len(lines) and lines[j + 1].strip() == key:
            j += 1
        # Зацикливание — это десятки одинаковых строк со словами. Короткие серии (строки таблицы «0», «0», «0», пункты списка,
        # разделители «---») — обычное содержимое страницы, их не трогаем.
        if j - i + 1 >= MAX_SAME_LINES + 1 and any(ch.isalpha() for ch in key):
            out.extend(lines[i:i + 2])
        else:
            out.extend(lines[i:j + 1])
        i = j + 1
    return "\n".join(out).strip()


def is_degenerate(text: str) -> bool:
    """Похоже ли, что модель зациклилась (много одинаковых строк или одна фраза много раз)."""
    t = (text or "").strip()
    if not t:
        return False
    lines = [ln.strip() for ln in t.split("\n") if ln.strip()]
    if len(lines) >= 8 and len(set(lines)) <= 0.4 * len(lines):
        return True
    words = t.split()
    if len(words) >= 30 and len(set(w.lower() for w in words)) / len(words) < 0.15:
        return True
    m = _LOOP_RE.search(t)
    return bool(m and any(ch.isalpha() for ch in m.group(1)) and len(m.group(0)) >= 8 * max(1, len(m.group(1))))


def _clean_translation(t: str) -> str:
    t = re.sub(r"^```[a-z]*\n?|\n?```$", "", (t or "").strip())
    return t.strip()


def ask_text(client: LMStudio, system: str, user: str, image=None, max_tokens: int = 1500,
             side: int | None = None) -> tuple[str, dict]:
    """Ответ текстом с защитой от зацикливания: проверка, повтор запроса со штрафом, схлопывание остатка."""
    text, meta = client.chat_text(system, user, image=image, max_tokens=max_tokens, image_side=side)
    text = _clean_translation(text)
    if is_degenerate(text):
        t2, m2 = client.chat_text(system, user, image=image, max_tokens=max(300, max_tokens // 2), image_side=side,
                                  temperature=0.4, extra=PENALTY)
        t2 = _clean_translation(t2)
        if not is_degenerate(t2):
            text, meta = t2, m2
    return dedupe_repeats(text), meta


# =============================================================== карточки
_CARD_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "caption": {"type": "string"}, "section": {"type": "string"},
                       "description": {"type": "string"}, "book_note": {"type": "string"}, "instruction": {"type": "string"},
                       "keywords": {"type": "array", "items": {"type": "string"}}},
        "required": ["id"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def _card_item(r) -> dict | None:
    item: dict = {"id": r["id"]}
    if r["caption"]:
        item["caption"] = r["caption"][:300]
    if r["section_path"]:
        item["section"] = r["section_path"][:200]
    if r["description"]:
        item["description"] = r["description"]
    if r["instruction"]:
        item["instruction"] = r["instruction"]
    if r["book_note"]:
        item["book_note"] = r["book_note"]
    kws = db.jl(r["keywords"])
    if kws:
        item["keywords"] = kws
    return item if len(item) > 1 else None


_CARD_FIELDS = ("caption", "section", "description", "book_note", "instruction")
_STRICT = (" IMPORTANT: your previous answer mixed in another language. Write every translated field ONLY in {name} — "
           "never in Chinese, English or any other language unless {name} is that language.")


def _body_ok(body: dict, code: str) -> bool:
    """Все ли поля перевода написаны знаками нужного языка (защита от «съезда» модели в китайский и т.п.)."""
    for f in _CARD_FIELDS:
        if body.get(f) and not langs.script_ok(body[f], code):
            return False
    return all(langs.script_ok(k, code) for k in body.get("keywords", []))


def _clean_body(out: dict) -> dict:
    body = {}
    for f in _CARD_FIELDS:
        if isinstance(out.get(f), str) and out[f].strip():
            body[f] = out[f].strip()
    if isinstance(out.get("keywords"), list):
        kw = [str(x).strip() for x in out["keywords"] if str(x).strip()]
        if kw:
            body["keywords"] = kw[:8]
    return body


def translate_cards(conn, client: LMStudio, args, books: list, code: str, name: str, log) -> int:
    ids = ",".join(str(b["id"]) for b in books)
    good: set[int] = set()
    bad = 0
    for r in conn.execute("SELECT ref_id, body FROM translations WHERE kind='image' AND lang=?", (code,)):
        try:
            ok = _body_ok(json.loads(r["body"]), code)
        except (TypeError, ValueError):
            ok = False
        if ok:
            good.add(r["ref_id"])
        else:
            bad += 1
    if bad:
        log(f"Карточки: {bad} переводов написаны не на «{name}» (модель съехала на другой язык) — переведу их заново.")
    rows = conn.execute(f"SELECT * FROM images WHERE book_id IN ({ids}) AND usable=1 ORDER BY book_id, page, id").fetchall()
    items, originals = [], {}
    for r in rows:
        if r["id"] in good and not args.translate_refresh:
            continue
        it = _card_item(r)
        if it:
            items.append(it)
            originals[it["id"]] = it
    if args.limit:
        items = items[:args.limit]
    if not items:
        log(f"Карточки: переводить нечего (всё уже переведено на «{name}» или у картинок нет текстов).")
        return 0
    batches, cur, size = [], [], 0
    for it in items:
        n = len(json.dumps(it, ensure_ascii=False))
        if cur and (len(cur) >= CARD_BATCH or size + n > CARD_BATCH_CHARS):
            batches.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += n
    if cur:
        batches.append(cur)
    system = (f"You translate catalog entries of an art-book reference library into {name}. For every item translate "
              f"the text fields (caption, section, description, book_note, instruction, keywords) into {name}; keywords "
              f"stay a list of short search words. Keep 'id' unchanged. Keep figure numbers, page numbers and proper "
              f"names. If a field is already in {name}, copy it unchanged. Write ONLY in {name}: never switch to another "
              f"language in the middle. "
              f'Reply with ONE JSON object {{"items": [...]}} with the same ids and fields.')
    log(f"Перевод карточек на «{name}»: {len(items)} шт., запросов: {len(batches)}.")

    def ask(batch, strict=False):
        sysm = system + (_STRICT.format(name=name) if strict else "")
        user = json.dumps({"items": batch}, ensure_ascii=False) + f"\n\nTarget language: {name}. Write every field in {name} only."
        res = client.chat_json(sysm, user, schema=_CARD_SCHEMA, max_tokens=min(3500, 260 * len(batch) + 200))
        return {int(it["id"]): _clean_body(it) for it in (res.get("items") or []) if isinstance(it, dict) and "id" in it}

    def work(batch):
        try:
            got = ask(batch)
            # поля не на том языке — повторяем только их, строже; то, что опять не вышло, не сохраняем
            redo = []
            for src in batch:
                body = got.get(src["id"], {})
                badf = [f for f in _CARD_FIELDS if body.get(f) and not langs.script_ok(body[f], code)]
                badk = "keywords" in body and not all(langs.script_ok(k, code) for k in body["keywords"])
                if badf or badk:
                    item = {"id": src["id"]}
                    for f in badf:
                        item[f] = src.get(f)
                    if badk:
                        item["keywords"] = src.get("keywords")
                    redo.append({k: v for k, v in item.items() if v})
            if redo:
                again = ask(redo, strict=True)
                for it in redo:
                    body = got.setdefault(it["id"], {})
                    for f, v in again.get(it["id"], {}).items():
                        if f == "keywords":
                            if all(langs.script_ok(k, code) for k in v):
                                body["keywords"] = v
                        elif langs.script_ok(v, code):
                            body[f] = v
            for body in got.values():                              # окончательная чистка: плохие поля не оставляем
                for f in _CARD_FIELDS:
                    if body.get(f) and not langs.script_ok(body[f], code):
                        del body[f]
                if "keywords" in body and not all(langs.script_ok(k, code) for k in body["keywords"]):
                    del body["keywords"]
            return batch, got, None
        except Exception as e:                                    # noqa: BLE001
            return batch, None, e

    n_done = 0
    t0 = time.time()
    workers = max(1, args.workers or 2)
    with Pool(workers) as ex:
        futures = [ex.submit(work, b) for b in batches]
        for k, fut in enumerate(iter_done(futures, shield=True), 1):
            batch, got, err = fut.result()
            if isinstance(err, LMStudioUnavailable):
                log(f"\n{err}")
                for f in futures:
                    f.cancel()
                break
            if err is not None:
                log(f"  [{k}/{len(batches)}] ошибка: {str(err)[:120]}")
                continue
            for src in batch:
                body = got.get(src["id"])
                if body:
                    conn.execute("INSERT OR REPLACE INTO translations(kind,ref_id,lang,body,model,created) "
                                 "VALUES('image',?,?,?,?,?)",
                                 (src["id"], code, json.dumps(body, ensure_ascii=False), client.model, _now()))
                    n_done += 1
            conn.commit()
            eta = (time.time() - t0) / k * (len(batches) - k)
            log(f"  [{k}/{len(batches)}] переведено карточек: {n_done}, осталось ~{int(eta)} с")
    return n_done


# ============================================================== конспекты
def _note_ok(body: dict, code: str) -> bool:
    texts = [p.get("text", "") for p in body.get("points", []) if isinstance(p, dict)]
    texts += list(body.get("mistakes", [])) + list(body.get("checklist", []))
    return all(langs.script_ok(str(t), code) for t in texts)


def translate_notes(conn, client: LMStudio, args, books: list, code: str, name: str, log) -> int:
    from notes import _schema as notes_schema
    ids = ",".join(str(b["id"]) for b in books)
    good = set()
    for r in conn.execute("SELECT ref_id, body FROM translations WHERE kind='note' AND lang=?", (code,)):
        try:
            if _note_ok(json.loads(r["body"]), code):
                good.add(r["ref_id"])
        except (TypeError, ValueError):
            pass
    rows = [r for r in conn.execute(f"SELECT * FROM notes WHERE book_id IN ({ids}) AND lang<>?", (code,))
            if r["id"] not in good or args.translate_refresh]
    if not rows:
        return 0
    log(f"Перевод конспектов на «{name}»: {len(rows)} шт.")
    system = (f"You translate study notes about drawing into {name}. Translate every text value of the JSON, keep the "
              f"structure, the page numbers and the number of items. Write ONLY in {name}. Reply with ONE JSON object.")
    n = 0
    for r in rows:
        try:
            res = None
            for strict in (False, True):
                res = client.chat_json(system + (_STRICT.format(name=name) if strict else ""),
                                       r["body"] + f"\n\nTarget language: {name}.", schema=notes_schema(), max_tokens=1200)
                if _note_ok(res, code):
                    break
            else:
                log(f"  конспект «{r['title']}»: модель ответила не на «{name}» — пропускаю (повторите позже)")
                continue
        except LMStudioUnavailable as e:
            log(f"\n{e}")
            break
        except LMStudioError as e:
            log(f"  конспект «{r['title']}»: ошибка {str(e)[:100]}")
            continue
        conn.execute("INSERT OR REPLACE INTO translations(kind,ref_id,lang,body,model,created) VALUES('note',?,?,?,?,?)",
                     (r["id"], code, json.dumps(res, ensure_ascii=False), client.model, _now()))
        conn.commit()
        n += 1
    return n


# =============================================================== страницы
def split_text(txt: str, size: int = CHUNK_CHARS) -> list[str]:
    """Режет текст страницы на куски по абзацам (длинные абзацы — по предложениям)."""
    parts: list[str] = []
    for para in re.split(r"\n\s*\n", txt.strip()):
        para = para.strip()
        if not para:
            continue
        if len(para) <= size:
            parts.append(para)
            continue
        cur = ""
        for sent in re.split(r"(?<=[.!?。！？])\s+", para):
            while len(sent) > size:
                if cur:
                    parts.append(cur)
                    cur = ""
                cut = sent.rfind(" ", 0, size + 1)
                if cut < size // 2:                    # пробела поблизости нет (очень длинное «слово») — режем жёстко
                    cut = size
                parts.append(sent[:cut].rstrip())
                sent = sent[cut:].lstrip()
            if cur and len(cur) + len(sent) + 1 > size:
                parts.append(cur)
                cur = ""
            cur = (cur + " " + sent).strip()
        if cur:
            parts.append(cur)
    chunks, cur = [], ""
    for p in parts:                                    # склеиваем короткие абзацы обратно в куски
        if cur and len(cur) + len(p) + 2 > size:
            chunks.append(cur)
            cur = ""
        cur = (cur + "\n\n" + p) if cur else p
    if cur:
        chunks.append(cur)
    return chunks


_NO_TEXT = {"no_text", "no text", "нет текста", "без текста", "无文字", "没有文字", "无文本", "no readable text"}


def _is_no_text(t: str) -> bool:
    low = (t or "").strip().strip("[]().!。").lower()
    return len(low) < 2 or "no_text" in low or low in _NO_TEXT


def _page_system_text(name: str) -> str:
    return (f"You translate pages of an art and drawing book into {name}. Translate faithfully and completely, in the "
            f"original order, keep paragraph breaks and lists, keep figure numbers and proper names. Translate every "
            f"sentence exactly once. Never repeat a word or phrase unless the source repeats it, and never continue "
            f"the text beyond the source. No comments or explanations. If the text is already in {name}, output it "
            f"unchanged. Output ONLY the translation.")


def _page_system_image(name: str) -> str:
    return (f"You read a page of an art and drawing book from an image. Find the readable text (paragraphs, captions, "
            f"labels, speech bubbles) in reading order and translate it into {name}. Translate each piece of text "
            f"once; ignore the drawings. Never repeat a word or phrase unless the picture repeats it. Output ONLY "
            f"the translation, without comments. If you cannot find any readable text, output exactly: NO_TEXT")


def _fallback_texts(conn, book_id: int) -> dict[int, str]:
    return {r["page"]: r["text"] or "" for r in conn.execute("SELECT page, text FROM page_text WHERE book_id=?", (book_id,))}


# ------------------------------------------------ замена текста на картинке страницы
_CROP_SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string"}, "translation": {"type": "string"}},
    "required": ["text", "translation"], "additionalProperties": False,
}
_BLOCKS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object", "properties": {"id": {"type": "integer"}, "translation": {"type": "string"}},
        "required": ["id", "translation"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def _crop_system(name: str, strict: bool = False) -> str:
    return (f"You read text from a cropped part of a book page. Reply with ONE JSON object: "
            f'{{"text": the text exactly as written in the crop (original language), "translation": that text translated '
            f"into {name}}}. Transcribe only what is clearly written; do not invent words and do not repeat any word "
            f"unless it is repeated in the picture. Keep the translation about as short as the original. If the crop "
            f"has no readable text (only drawing lines or marks), reply with empty strings. Write the translation in "
            f"{name} only." + (_STRICT.format(name=name) if strict else ""))


def _read_crop(client: LMStudio, crop: Image.Image, name: str, code: str, side: int) -> tuple[str, str]:
    """Один фрагмент → (оригинал, перевод). Перевод не на том языке или зацикленный — повтор со штрафом."""
    text = tr = ""
    for attempt in range(2):
        res, _ = client.chat_json_ex(_crop_system(name, strict=attempt > 0), "Read and translate the text in this crop.",
                                     image=crop, schema=_CROP_SCHEMA, max_tokens=350 if attempt == 0 else 200,
                                     image_side=side, extra=PENALTY if attempt else None)
        text, tr = str(res.get("text") or ""), str(res.get("translation") or "")
        if not (is_degenerate(text) or is_degenerate(tr) or (tr.strip() and not langs.script_ok(tr, code))):
            break
    else:
        if is_degenerate(text) or is_degenerate(tr) or not langs.script_ok(tr, code):
            return "", ""
    return dedupe_repeats(text), dedupe_repeats(tr)


_SHEET_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "text": {"type": "string"}, "translation": {"type": "string"}},
        "required": ["id", "text", "translation"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def _sheet_system(name: str, n: int) -> str:
    return (f"The image shows {n} numbered text fragments cut out of one book page (the red number is written in the left "
            f"margin of each fragment). For each fragment read the text exactly as written (original language) and "
            f"translate it into {name}. Reply with ONE JSON object "
            f'{{"items": [{{"id": 1, "text": "...", "translation": "..."}}]}} with one entry per fragment. Transcribe only '
            f"what is clearly written; do not invent words and do not repeat any word unless it is repeated in the "
            f"picture; keep each translation about as short as the original. If a fragment has no readable text, use "
            f"empty strings. Write translations in {name} only.")


def _blocks_via_vlm(client: LMStudio, img: Image.Image, name: str, code: str, args, log, page: int, deadline: float) -> list:
    """Встроенный поиск текстовых блоков + чтение vision-моделью. Фрагменты читаются ГРУППАМИ на одном листе
    (--vlm-batch, по умолчанию 5): один запрос вместо пяти — главная экономия времени; то, что не вышло, перечитывается
    поштучно. У страницы есть бюджет времени (--page-budget): когда он вышел, остальные блоки не трогаем."""
    t0 = time.time()
    blocks = pageimage.find_text_blocks(img)[:args.max_blocks]
    if not blocks:
        return []
    log(f"    стр. {page}: найдено блоков текста: {len(blocks)} (поиск {time.time() - t0:.1f} с), читаю…")
    W, H = img.size
    crops = []
    for b in blocks:
        x0, y0, x1, y1 = b.box
        pad = max(6, int(0.25 * b.glyph_h))
        crops.append(img.crop((max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad))))
    per = max(1, args.vlm_batch)
    read = 0
    for s in range(0, len(blocks), per):
        if time.time() > deadline:
            log(f"    стр. {page}: бюджет времени страницы вышел — остальные блоки пропущены (--page-budget)")
            break
        grp = list(range(s, min(len(blocks), s + per)))
        got: dict[int, tuple[str, str]] = {}
        if len(grp) > 1:
            try:
                sheet = pageimage.make_sheet([crops[i] for i in grp])
                res, _ = client.chat_json_ex(_sheet_system(name, len(grp)), f"Fragments: {len(grp)}", image=sheet,
                                             schema=_SHEET_SCHEMA, max_tokens=170 * len(grp) + 120, image_side=1100)
                for it in res.get("items") or []:
                    try:
                        j = int(it["id"]) - 1
                        t, tr = dedupe_repeats(str(it.get("text") or "")), dedupe_repeats(str(it.get("translation") or ""))
                    except (KeyError, ValueError, TypeError):
                        continue
                    if 0 <= j < len(grp) and not (is_degenerate(t) or is_degenerate(tr)) and (not tr.strip() or langs.script_ok(tr, code)):
                        got[grp[j]] = (t, tr)
            except LMStudioUnavailable:
                raise
            except LMStudioError:
                got = {}
        for i in grp:                                         # недочитанное и одиночные блоки — по одному
            if i not in got:
                if time.time() > deadline:
                    break
                crop = crops[i]
                if max(crop.size) < 320:                      # мелкое увеличиваем: так читается лучше
                    k = 320 / max(crop.size)
                    crop = crop.resize((round(crop.width * k), round(crop.height * k)), Image.LANCZOS)
                try:
                    got[i] = _read_crop(client, crop, name, code, 768)
                except LMStudioUnavailable:
                    raise
                except LMStudioError:
                    got[i] = ("", "")
        for i, (t, tr) in got.items():
            blocks[i].text, blocks[i].translation = t, tr
        read += len(grp)
        log(f"    стр. {page}: прочитано блоков {min(read, len(blocks))}/{len(blocks)}")
    return [b for b in blocks if b.text.strip() and b.translation.strip()]


def _translate_texts(client: LMStudio, texts: list[str], name: str, code: str) -> list[str]:
    """Перевод блоков, прочитанных OCR: пачками, с общим контекстом страницы; ответ не на том языке — повтор."""
    sysm = (f"You translate text blocks taken from one page of an art and drawing book into {name}. Each item is one block "
            f"(its lines belong together). Translate each item exactly once and keep the translation about as short as "
            f"the original, because it must fit back into the same frame. Never repeat words unless the source repeats "
            f"them. If an item is not real text (noise, stray marks), return an empty string. Write ONLY in {name}. "
            f'Reply with ONE JSON object {{"items": [{{"id": ..., "translation": "..."}}]}} with the same ids.')
    out = [""] * len(texts)
    for s in range(0, len(texts), 20):
        ids = list(range(s, min(len(texts), s + 20)))
        for attempt in range(2):
            items = [{"id": i, "text": texts[i]} for i in ids if not out[i]]
            if not items:
                break
            res, _ = client.chat_json_ex(sysm + (_STRICT.format(name=name) if attempt else ""),
                                         json.dumps({"items": items}, ensure_ascii=False) + f"\n\nTarget language: {name}.",
                                         schema=_BLOCKS_SCHEMA, max_tokens=min(3500, 140 * len(items) + 200),
                                         extra=PENALTY if attempt else None)
            for it in res.get("items") or []:
                try:
                    i, tr = int(it["id"]), dedupe_repeats(str(it.get("translation") or ""))
                except (KeyError, ValueError, TypeError):
                    continue
                if i in ids and tr and langs.script_ok(tr, code) and not is_degenerate(tr):
                    out[i] = tr
    return out


def render_page(client: LMStudio, img: Image.Image, name: str, code: str, engine: str, args, font, log, page: int) -> tuple:
    """Картинка страницы → (переведённая картинка | None, блоки, перевод текстом, оригинал текстом)."""
    deadline = time.time() + max(20, args.page_budget)
    if engine == "vlm":
        blocks = _blocks_via_vlm(client, img, name, code, args, log, page, deadline)
    else:
        t0 = time.time()
        blocks = pageimage.ocr_blocks(img, engine, args.ocr_lang)[:args.max_blocks]
        log(f"    стр. {page}: OCR ({engine}) нашёл блоков текста: {len(blocks)} за {time.time() - t0:.1f} с, перевожу…")
        if blocks:
            for b, tr in zip(blocks, _translate_texts(client, [b.text for b in blocks], name, code)):
                b.translation = tr
        blocks = [b for b in blocks if b.text.strip() and b.translation.strip()]
    if not blocks:
        return None, [], "", ""
    blocks = pageimage.sort_reading_order(blocks, img.size[1])
    out = pageimage.erase_blocks(img, blocks)
    out = pageimage.typeset_blocks(out, blocks, font)
    return out, blocks, "\n\n".join(b.translation for b in blocks), "\n\n".join(b.text for b in blocks)


def translate_pages(conn, client: LMStudio, args, book, pdf_path: Path | None, code: str, name: str,
                    first: int, last: int, log) -> int:
    from notes import ensure_page_text
    import pypdfium2 as pdfium
    ensure_page_text(conn, book, log)
    texts = _fallback_texts(conn, book["id"])
    done = {r[0] for r in conn.execute("SELECT page FROM page_translations WHERE book_id=? AND lang=?", (book["id"], code))}
    mode = {"image": "read"}.get(args.translate_mode, args.translate_mode)
    pages = [p for p in range(first + 1, last + 2) if args.translate_refresh or p not in done]
    if args.limit:
        pages = pages[:args.limit]
    if not pages:
        log(f"Страницы: переводить нечего (всё уже переведено на «{name}»).")
        return 0

    def kind_of(p: int) -> str:
        if mode in ("text", "read", "render"):
            return mode
        return "text" if len(texts.get(p, "").strip()) >= MIN_TEXT_CHARS else "render"      # auto

    kinds = {p: kind_of(p) for p in pages}
    path = Path(pdf_path) if pdf_path else Path(book["path"] or "")
    need_doc = any(k in ("render", "read") for k in kinds.values())
    doc = pdfium.PdfDocument(str(path)) if (need_doc and path.is_file()) else None
    if need_doc and doc is None:
        log(f"PDF не найден по пути {path} — страницы без текстового слоя перевести нельзя.")
        kinds = {p: ("skip" if k in ("render", "read") else k) for p, k in kinds.items()}
    font = engine = None
    if any(k == "render" for k in kinds.values()):
        font = pageimage.find_font(code, args.font)
        if font is None:
            log(f"Не найден шрифт для языка «{name}», поэтому вписать перевод в картинку нельзя. Укажите файл шрифта: "
                f"--font C:\\Windows\\Fonts\\arial.ttf (для китайского — msyh.ttc, для корейского — malgun.ttf). "
                f"Пока страницы будут прочитаны и переведены текстом (режим read).")
            kinds = {p: ("read" if k == "render" else k) for p, k in kinds.items()}
        else:
            engine = pageimage.pick_engine(args.ocr, args.ocr_lang, log)
    if any(k in ("render", "read") for k in kinds.values()):
        client.ensure_model()
        if engine in (None, "vlm") or any(k == "read" for k in kinds.values()):
            client.require_vision()                  # чтение с картинки без OCR-движка требует vision-модель
    cnt = {k: sum(1 for v in kinds.values() if v == k) for k in ("text", "render", "read", "skip")}
    log(f"Перевод страниц на «{name}»: {len(pages)} шт. (текст: {cnt['text']}, замена текста на картинке: {cnt['render']}, "
        f"чтение с картинки: {cnt['read']}).")
    if engine:
        log(f"  Где искать текст на картинке: {'встроенный поиск + vision-модель' if engine == 'vlm' else engine} "
            f"(язык оригинала для OCR: {args.ocr_lang}; меняется --ocr-lang ko,en)")
    out_dir = Path(args.out)
    orig_dir = out_dir / "pages" / str(book["id"])
    tr_dir = out_dir / "translated" / str(book["id"]) / code
    workers = max(1, args.workers or 2)
    sys_text, sys_img = _page_system_text(name), _page_system_image(name)
    read_side = args.image_side or PAGE_IMG_SIDE

    def prepare(p: int):
        """Главный поток: что и как переводить на странице p (pdfium не любит потоки — рисуем здесь)."""
        kind = kinds[p]
        if kind == "text":
            return kind, texts.get(p, "").strip(), None
        if kind == "skip" or doc is None:
            return "skip", "", None
        page = doc[p - 1]
        try:
            side = args.render_side if kind == "render" else read_side
            scale = min(4.0, side / max(page.get_width(), page.get_height()))
            img = page.render(scale=scale).to_pil().convert("RGB")
        finally:
            page.close()
        g = img.convert("L")
        g.thumbnail((64, 64))
        if ImageStat.Stat(g).stddev[0] < 4:
            return "blank", "", None
        orig_dir.mkdir(parents=True, exist_ok=True)
        img.save(orig_dir / f"p{p:04d}.jpg", "JPEG", quality=93, subsampling=0)
        return kind, "", img

    def work(p, kind, txt, img):
        if kind == "render":
            log(f"  стр. {p}: начинаю (замена текста на картинке)…")
        try:
            if kind == "text":
                out, trunc = [], False
                wrong = False
                for chunk in split_text(txt):
                    t, meta = ask_text(client, sys_text, chunk, max_tokens=min(4096, 400 + len(chunk)))
                    if t and not langs.script_ok(t, code):          # модель съехала на другой язык — ещё раз, строже
                        t, meta = ask_text(client, sys_text + _STRICT.format(name=name), chunk + f"\n\n(Target language: {name}.)",
                                           max_tokens=min(4096, 400 + len(chunk)))
                        wrong = wrong or not langs.script_ok(t, code)
                    out.append(t)
                    trunc = trunc or meta["truncated"]
                return {"p": p, "kind": kind, "text": "\n\n".join(x for x in out if x), "trunc": trunc, "wrong": wrong}
            if kind == "read":
                t, meta = ask_text(client, sys_img, "Translate the text on this page.", image=img, max_tokens=1200, side=read_side)
                return {"p": p, "kind": kind, "text": "" if _is_no_text(t) else t, "trunc": meta["truncated"]}
            out_img, blocks, text, orig = render_page(client, img, name, code, engine, args, font, log, p)
            return {"p": p, "kind": kind, "text": text, "orig": orig, "img": out_img, "blocks": len(blocks),
                    "overflow": sum(1 for b in blocks if b.overflow)}
        except Exception as e:                                    # noqa: BLE001
            return {"p": p, "kind": kind, "err": e}

    def save(p, kind, text, orig=""):
        conn.execute("INSERT OR REPLACE INTO page_translations(book_id,page,lang,text,source,model,created,orig) "
                     "VALUES(?,?,?,?,?,?,?,?)", (book["id"], p, code, text, kind, client.model, _now(), orig))

    n, k, t0, stop = 0, 0, time.time(), False
    step = max(2, workers * 3)
    for s in range(0, len(pages), step):
        batch = pages[s:s + step]
        tasks = []
        for p in batch:
            kind, txt, img = prepare(p)
            if kind in ("skip", "blank") or (kind == "text" and not txt):
                save(p, kind, "")
                continue
            tasks.append((p, kind, txt, img))
        conn.commit()
        with Pool(workers) as ex:
            futs = [ex.submit(work, *t) for t in tasks]
            for fut in iter_done(futs, shield=True):                         # по мере готовности — видно, что работа идёт
                r = fut.result()
                p, kind, err = r["p"], r["kind"], r.get("err")
                k += 1
                if isinstance(err, LMStudioUnavailable):
                    log(f"\n{err}\nПрогресс сохранён — запустите команду ещё раз, перевод продолжится.")
                    stop = True
                    for f in futs:
                        f.cancel()
                    break
                if err is not None:
                    log(f"  стр. {p}: ошибка — {str(err)[:140]}")
                    continue
                if r.get("img") is not None:
                    tr_dir.mkdir(parents=True, exist_ok=True)
                    r["img"].save(tr_dir / f"p{p:04d}.jpg", "JPEG", quality=94, subsampling=0)
                save(p, kind, r["text"], r.get("orig", ""))
                conn.commit()
                n += 1
                if kind == "render":
                    note = (f"блоков текста: {r['blocks']}" + (f", не поместились: {r['overflow']}" if r["overflow"] else "")
                            if r["blocks"] else "текст не найден")
                    log(f"  стр. {p} (замена на картинке): {note}")
                else:
                    log(f"  стр. {p} ({'текст' if kind == 'text' else 'с картинки'}): {len(r['text'])} симв."
                        + (" — ответ оборван по лимиту токенов" if r.get("trunc") else "")
                        + (f" — ВНИМАНИЕ: ответ не на «{name}», повторите перевод этой страницы" if r.get("wrong") else ""))
        if stop:
            break
        seen = s + len(batch)
        eta = (time.time() - t0) / seen * (len(pages) - seen)
        log(f"  …{seen}/{len(pages)} страниц, осталось ~{int(eta)} с")
    if doc is not None:
        doc.close()
    log(f"Страниц переведено: {n}, за {int(time.time() - t0)} с.")
    return n


# ================================================================ PDF из страниц-картинок
def write_pdf_from_jpegs(jpgs: list[Path], out: Path) -> None:
    """Собирает PDF из готовых JPEG без перекодирования и без загрузки всех страниц в память."""
    offsets: dict[int, int] = {}
    with open(out, "wb") as f:
        f.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

        def add(num: int, body: bytes) -> None:
            offsets[num] = f.tell()
            f.write(f"{num} 0 obj\n".encode() + body + b"\nendobj\n")

        kids = []
        for i, p in enumerate(jpgs):
            base = 3 + i * 3
            with Image.open(p) as im:
                w, h = im.size
                gray = im.mode == "L"
            k = 842.0 / max(w, h)                                  # длинная сторона страницы — как у A4
            pw, ph = w * k, h * k
            data = Path(p).read_bytes()
            add(base + 2, (f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace "
                           f"{'/DeviceGray' if gray else '/DeviceRGB'} /BitsPerComponent 8 /Filter /DCTDecode "
                           f"/Length {len(data)} >>\nstream\n").encode() + data + b"\nendstream")
            content = f"q {pw:.2f} 0 0 {ph:.2f} 0 0 cm /Im0 Do Q".encode()
            add(base + 1, f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")
            add(base, (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw:.2f} {ph:.2f}] /Contents {base + 1} 0 R "
                       f"/Resources << /XObject << /Im0 {base + 2} 0 R >> >> >>").encode())
            kids.append(f"{base} 0 R")
        add(2, f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(jpgs)} >>".encode())
        add(1, b"<< /Type /Catalog /Pages 2 0 R >>")
        total = 3 + len(jpgs) * 3
        xref = f.tell()
        f.write(f"xref\n0 {total}\n".encode() + b"0000000000 65535 f \n")
        for num in range(1, total):
            f.write(f"{offsets[num]:010d} 00000 n \n".encode())
        f.write(f"trailer\n<< /Size {total} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())


# ======================================================== читалка (HTML + MD)
_READER_CSS = """
:root{color-scheme:light dark;--line:#8885}
body{font-family:system-ui,-apple-system,"Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;max-width:920px;margin:0 auto;padding:16px;line-height:1.55}
h1{font-size:20px;overflow-wrap:anywhere}
section{border-top:1px solid var(--line);padding:10px 0 14px}
h2{font-size:15px;margin:0 0 8px;opacity:.7}
section img{max-width:100%;height:auto;border:1px solid var(--line);border-radius:4px;background:#fff;margin:4px 0 10px;display:block}
p{margin:.5em 0;overflow-wrap:anywhere}
details{margin-top:8px;opacity:.8;font-size:13px}
details p{overflow-wrap:anywhere}
.nav{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:13px;margin:8px 0 12px}
.empty{opacity:.5}
"""


def _paras(text: str) -> str:
    out = []
    for para in re.split(r"\n\s*\n", (text or "").strip()):
        if para.strip():
            out.append("<p>" + escape(para.strip()).replace("\n", "<br>") + "</p>")
    return "\n".join(out)


def reader_name(title: str, code: str) -> str:
    safe = re.sub(r"[^\w\-]+", "_", title or "book", flags=re.U).strip("_")[:60] or "book"
    return f"{safe}_{code}.html"


def export_reader(conn, book, code: str, name: str, out_dir: Path) -> Path | None:
    rows = conn.execute("SELECT page, text, source, orig FROM page_translations WHERE book_id=? AND lang=? ORDER BY page",
                        (book["id"], code)).fetchall()
    if not rows:
        return None
    orig = _fallback_texts(conn, book["id"])
    tdir = Path(out_dir) / "translations"
    tdir.mkdir(parents=True, exist_ok=True)
    rtl = ' dir="rtl"' if code in langs.RTL else ""
    secs, md = [], [f"# {book['title']} — {name}", ""]
    for r in rows:
        p = r["page"]
        o_img = Path(out_dir) / "pages" / str(book["id"]) / f"p{p:04d}.jpg"
        t_img = Path(out_dir) / "translated" / str(book["id"]) / code / f"p{p:04d}.jpg"
        shown = ""
        if t_img.is_file():                                            # страница с заменённым текстом
            shown = f'<img loading="lazy" src="../translated/{book["id"]}/{code}/p{p:04d}.jpg" alt="">'
        elif o_img.is_file():
            shown = f'<img loading="lazy" src="../pages/{book["id"]}/p{p:04d}.jpg" alt="">'
        body = _paras(r["text"]) if (r["text"] or "").strip() else '<p class="empty">—</p>'
        orig_text = (r["orig"] or "").strip() or (orig.get(p, "").strip() if r["source"] == "text" else "")
        extra = ""
        if t_img.is_file() and o_img.is_file():
            extra += f'<details><summary>original page</summary><img loading="lazy" src="../pages/{book["id"]}/p{p:04d}.jpg" alt=""></details>'
        if orig_text:
            extra += f"<details><summary>original text</summary>{_paras(orig_text)}</details>"
        secs.append(f'<section id="p{p}"><h2>p. {p}</h2>{shown}<div{rtl}>{body}</div>{extra}</section>')
        md += [f"## p. {p}", "", (r["text"] or "").strip() or "—", ""]
    nav = " ".join(f'<a href="#p{r["page"]}">{r["page"]}</a>' for r in rows[:400])
    html = (f'<!doctype html><html lang="{code}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(book["title"])} — {escape(name)}</title>'
            f'<style>{_READER_CSS}</style></head><body><h1>{escape(book["title"])} — {escape(name)}</h1>'
            f'<div class="nav">{nav}</div>{"".join(secs)}</body></html>')
    path = tdir / reader_name(book["title"], code)
    path.write_text(html, encoding="utf-8")
    path.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
    return path


def export_pdf(conn, book, code: str, out_dir: Path) -> Path | None:
    """PDF из страниц с заменённым текстом (страницы без найденного текста — оригинальные)."""
    rows = conn.execute("SELECT page FROM page_translations WHERE book_id=? AND lang=? AND source='render' ORDER BY page",
                        (book["id"], code)).fetchall()
    files = []
    for r in rows:
        t = Path(out_dir) / "translated" / str(book["id"]) / code / f"p{r['page']:04d}.jpg"
        o = Path(out_dir) / "pages" / str(book["id"]) / f"p{r['page']:04d}.jpg"
        if t.is_file():
            files.append(t)
        elif o.is_file():
            files.append(o)
    if not any("translated" in str(f) for f in files):
        return None
    out = Path(out_dir) / "translations" / reader_name(book["title"], code).replace(".html", ".pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    write_pdf_from_jpegs(files, out)
    return out


# ===================================================================== запуск
def run(conn, client: LMStudio, args, books: list, pdf_book, pdf_path: Path | None, first: int, last: int,
        log=print) -> None:
    code, name = langs.resolve(args.translate)
    what = {w.strip().lower() for w in (args.translate_what or "all").split(",") if w.strip()}
    if "all" in what:
        what = {"pages", "cards", "notes"}
    unknown = what - {"pages", "cards", "notes"}
    if unknown:
        log(f"Неизвестные значения --translate-what: {', '.join(sorted(unknown))} (допустимо: pages, cards, notes, all).")
        what -= unknown
    if "pages" in what and pdf_book is None:
        if (args.translate_what or "all").strip().lower() != "all":
            log("Чтобы перевести страницы, укажите PDF в команде (и при желании --pages 10-30).")
        what.discard("pages")
    if not books:
        log("В библиотеке нет книг — сначала импортируйте PDF.")
        return
    if not what:
        return
    client.ensure_model()
    log(f"Перевод на «{name}» ({code}), модель «{client.model}»: {', '.join(sorted(what))}.")
    if "cards" in what:
        translate_cards(conn, client, args, books, code, name, log)
    if "notes" in what:
        n = translate_notes(conn, client, args, books, code, name, log)
        if n:
            log(f"Конспектов переведено: {n}.")
    if "pages" in what and pdf_book is not None:
        translate_pages(conn, client, args, pdf_book, pdf_path, code, name, first, last, log)
    for b in ([pdf_book] if pdf_book is not None else books):
        p = export_reader(conn, b, code, name, Path(args.out))
        if p:
            log(f"Читалка с переводом «{b['title']}»: {p.resolve()}")
        pdf = export_pdf(conn, b, code, Path(args.out))
        if pdf:
            log(f"PDF со страницами, где текст заменён переводом: {pdf.resolve()}")
    if code not in ("ru", "en", "zh"):
        log("Подпись: в report.html переключатель языков ru / en / 中文; тексты на других языках видны в читалке.")
