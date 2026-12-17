# -*- coding: utf-8 -*-
"""Промпты для локальной модели и настройки уровней анализа.

Почему промпты английские и короткие: английский текст занимает в 2–3 раза меньше токенов, чем русский,
а у небольших моделей (E2B/E4B) именно разбор длинного промпта и длинный ответ съедают время.
Язык ответа (описание, подсказка, ключевые слова) задаётся отдельной строкой --text-lang.

Ответ модели — главный расход времени (каждый токен ответа = отдельный шаг генерации), поэтому
уровни различаются прежде всего тем, ЧТО мы просим написать:

  быстрый  (fast)   только категории: предмет, темы, эмоции, тип, годность. Ответ ≈ 40–60 токенов;
  средний  (medium) + техника, сложность, описание до 12 слов, 3–4 слова для поиска. ≈ 100–130 токенов;
  полный   (full)   + подробное описание и «на что смотреть при рисовании». ≈ 200–250 токенов.

Остальное (размер картинки для модели, сколько текста книги прикладывать) тоже зависит от уровня.
"""
from __future__ import annotations

import langs
import taxonomy as tx

LEVELS = {
    1: {"name": "fast", "label": "быстрый", "image_side": 512, "context_chars": 250, "max_tokens": 220, "workers": 2},
    2: {"name": "medium", "label": "средний", "image_side": 640, "context_chars": 600, "max_tokens": 420, "workers": 2},
    3: {"name": "full", "label": "полный", "image_side": 896, "context_chars": 1200, "max_tokens": 800, "workers": 2},
}

_TOPIC_GLOSS = {
    "surface_form": "volume/form shading", "values": "tonal contrast, light-dark structure",
    "depth_space": "planes, atmospheric depth", "contour_line": "line quality, outlines",
    "silhouette": "mass/shape read", "color_theory": "wheel, harmony, temperature",
    "color_mixing": "mixing, palettes, glazing", "construction": "building from basic forms",
}
_KIND_GLOSS = {
    "diagram": "labeled scheme or chart", "step_by_step": "stages of one drawing",
    "study_sketch": "sketch or study", "finished_artwork": "finished picture",
    "photo_reference": "photograph", "exercise": "practice task", "page_text": "mostly text",
    "decorative": "ornament, logo, not a reference",
}


def _subjects_block() -> str:
    lines = []
    for dkey in tx.DOMAINS:
        keys = [k for k, d in tx.SUBJECT_DOMAIN.items() if d == dkey]
        if keys:
            lines.append(f"  {dkey}: " + ", ".join(keys))
    return "\n".join(lines)


def _topics_block() -> str:
    return ", ".join(f"{k} ({_TOPIC_GLOSS[k]})" if k in _TOPIC_GLOSS else k for k in tx.TOPICS if k != "other") + ", other"


def system_prompt(level: int, text_lang: str = "ru", book_hint: str = "") -> str:
    """Системный промпт. Он одинаков для всех картинок книги, поэтому сервер может не разбирать его заново
    (кэш префикса); всё, что меняется от картинки к картинке, идёт в сообщении пользователя."""
    lang = langs.resolve(text_lang)[1]
    parts = [
        "You catalog images from drawing and painting books for an artist's reference library. "
        "Look at the image and the book text, then reply with ONE JSON object and nothing else.",
        "",
        "subject: the MAIN thing the artist studies in this picture (not what the text merely mentions). One of:",
        _subjects_block(),
        "also_shows: up to 2 other important subjects, [] if none.",
        "  Landscape with a small person: subject=landscape, also_shows=[full_body]. "
        "Portrait in front of a building: subject=head, also_shows=[building].",
        "Rules for subject: a whole person (standing, sitting, lying) = full_body even if limbs are visible; "
        "only one body part in focus = that part; several people = figure_group; people in a setting where the "
        "story matters = scene. Sheets of faces showing emotions = face_expression (if only mouths or eyes are "
        "studied, use mouth or eyes). Cubes, spheres, squares = basic_forms; color wheel or swatches = color_chart; "
        "gray steps = value_scale; horizon and vanishing-point schemes = perspective_grid; layout or thumbnail "
        "schemes = composition_diagram.",
        f"topics: 1-3 skills this image teaches, most important first, from: {_topics_block()}.",
        "expressions: emotions visible on faces (0-3) from: " + ", ".join(tx.EXPRESSIONS) +
        ". Use [] if there is no face or no clear emotion.",
        "kind: " + ", ".join(f"{k} ({_KIND_GLOSS[k]})" if k in _KIND_GLOSS else k for k in tx.KINDS) + ".",
    ]
    if level >= 2:
        parts.append("medium: " + ", ".join(tx.MEDIUMS) + ".")
        parts.append("difficulty: 1 simple shapes, 2 medium, 3 complex.")
    parts.append("usable: false for decoration, logos, tables, mostly text. "
                 "confidence: 0..1; lower it if the caption or text contradicts the image (trust the image).")
    spec = ("Be concrete: name the pose, view, number of figures, objects and technique; no filler such as "
            "'illustrating' or 'demonstrating'.")
    if level == 2:
        parts.append(f"description: what exactly is drawn, max 14 words. {spec} keywords: 3-4 short search words. "
                     f"book_note: what the BOOK TEXT (caption, nearby text) says about this image — concrete facts, rules, "
                     f"numbers, names or advice taken from that text, max 20 words; empty string if the text says "
                     f"nothing about it. Write them in {lang}.")
    elif level >= 3:
        parts.append(f"description: what exactly is drawn, max 25 words. {spec} keywords: 3-6 short search words "
                     f"(not category names). "
                     f"book_note: what the BOOK TEXT (caption, nearby text) says about this image — concrete facts, rules, "
                     f"numbers, names or advice taken from that text, max 40 words; empty string if the text says "
                     f"nothing about it. "
                     f"instruction: one concrete tip, preferably from the book text; otherwise name what exactly to look "
                     f"at in this image (avoid generic phrases like 'pay attention to'). Write them in {lang}.")
    if level >= 2:
        parts.append("Write description first, then the categories.")
    if book_hint:
        parts += ["", f"About the book: {book_hint}"]
    return "\n".join(parts)


def user_text(row, level: int) -> str:
    """Что меняется от картинки к картинке: раздел, страница, подпись и текст рядом."""
    cfg = LEVELS[level]
    if row["unit"] == "page":
        what = "whole page" if row["context"] else "scanned page (read the text on it)"
    elif row["unit"] == "vector":
        what = "vector drawing cropped from the page"
    else:
        what = "illustration cropped from the page"
    ctx = (row["context"] or "").strip()[:cfg["context_chars"]]
    lines = [f"Section: {row['section_path'] or '-'}", f"Page: {row['page']} ({what})",
             f"Caption: {row['caption'] or '-'}"]
    if ctx:
        lines.append(f"Nearby text: {ctx}")
    return "\n".join(lines)


# ---------------------------------------------------------------- только эмоции
def expressions_prompt() -> str:
    return ("Look at the image from a drawing book. List the facial expressions (emotions) shown on the faces, "
            "0 to 3, most prominent first, from: " + ", ".join(tx.EXPRESSIONS) +
            '. Reply with ONE JSON object {"expressions": [...]}. Use [] if there is no face or no clear emotion.')


def expressions_schema() -> dict:
    return {
        "type": "object",
        "properties": {"expressions": {"type": "array", "items": {"type": "string", "enum": list(tx.EXPRESSIONS)},
                                       "maxItems": 3}},
        "required": ["expressions"],
        "additionalProperties": False,
    }


# ------------------------------------------------- «что сказано в книге» для уже размеченных картинок
def book_notes_prompt(lang_name: str) -> str:
    return ("For each item write what the BOOK TEXT says about its image: concrete facts, rules, numbers, names or "
            "advice taken from the caption and nearby text, at most 25 words, no filler. Use ONLY the given text. "
            f"Write in {lang_name}. If the text says nothing about the image, use an empty string. "
            'Reply with ONE JSON object {"items": [{"id": ..., "book_note": "..."}]} with the same ids.')


def book_notes_schema() -> dict:
    return {
        "type": "object",
        "properties": {"items": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "integer"}, "book_note": {"type": "string"}},
            "required": ["id", "book_note"], "additionalProperties": False}}},
        "required": ["items"], "additionalProperties": False,
    }
