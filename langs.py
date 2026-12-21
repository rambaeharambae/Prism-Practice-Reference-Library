# -*- coding: utf-8 -*-
"""Языки: пользователь может указать код (zh, ja), название по-русски («китайский») или по-английски («Japanese»).

В отчёте переключаются ru / en / zh, поэтому для них код фиксирован (русский → ru, 中文 → zh и т.д.).
Остальные языки работают для перевода страниц и для текстов, которые пишет модель.
"""
from __future__ import annotations

import re

LANG_NAMES = {
    "ru": "Russian", "en": "English", "zh": "Simplified Chinese", "zh-tw": "Traditional Chinese",
    "ja": "Japanese", "ko": "Korean", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
    "pt": "Portuguese", "tr": "Turkish", "uk": "Ukrainian", "pl": "Polish", "cs": "Czech", "nl": "Dutch",
    "ar": "Arabic", "he": "Hebrew", "fa": "Persian", "vi": "Vietnamese", "th": "Thai", "id": "Indonesian",
    "hi": "Hindi",
}
_ALIASES = {
    "русский": "ru", "russian": "ru", "рус": "ru",
    "английский": "en", "english": "en", "анг": "en",
    "китайский": "zh", "chinese": "zh", "中文": "zh", "简体中文": "zh", "zh-cn": "zh", "zh-hans": "zh", "zh_cn": "zh",
    "繁體中文": "zh-tw", "traditional chinese": "zh-tw", "zh-hant": "zh-tw", "zh_tw": "zh-tw",
    "японский": "ja", "japanese": "ja", "日本語": "ja", "jp": "ja",
    "корейский": "ko", "korean": "ko", "한국어": "ko", "kr": "ko",
    "немецкий": "de", "german": "de", "deutsch": "de",
    "французский": "fr", "french": "fr", "français": "fr",
    "испанский": "es", "spanish": "es", "español": "es",
    "итальянский": "it", "italian": "it",
    "португальский": "pt", "portuguese": "pt",
    "турецкий": "tr", "turkish": "tr",
    "украинский": "uk", "ukrainian": "uk",
    "польский": "pl", "polish": "pl",
    "чешский": "cs", "czech": "cs",
    "нидерландский": "nl", "голландский": "nl", "dutch": "nl",
    "арабский": "ar", "arabic": "ar",
    "иврит": "he", "hebrew": "he",
    "персидский": "fa", "persian": "fa",
    "вьетнамский": "vi", "vietnamese": "vi",
    "тайский": "th", "thai": "th",
    "индонезийский": "id", "indonesian": "id",
    "хинди": "hi", "hindi": "hi",
}
RTL = {"ar", "he", "fa"}


def resolve(value: str | None) -> tuple[str, str]:
    """('zh', 'Simplified Chinese') по любому написанию. Неизвестное название передаётся модели как есть."""
    raw = (value or "ru").strip() or "ru"                    # строка из одних пробелов — как пустая
    key = raw.lower()
    if key in LANG_NAMES:
        return key, LANG_NAMES[key]
    if key in _ALIASES:
        code = _ALIASES[key]
        return code, LANG_NAMES[code]
    code = re.sub(r"[^\w\-]+", "", key, flags=re.U)[:12] or "x"
    return code, raw


# ------------------------------------------------------------------ проверка языка ответа
_CYRILLIC_LANGS = {"ru", "uk", "bg", "sr", "be", "kk", "mk"}


def script_stats(text: str) -> dict:
    n = cjk = kana = hang = cyr = 0
    for c in text or "":
        if not c.isalpha():
            continue
        n += 1
        o = ord(c)
        if 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF:
            cjk += 1
        elif 0x3040 <= o <= 0x30FF:
            kana += 1
        elif 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF:
            hang += 1
        elif 0x0400 <= o <= 0x04FF:
            cyr += 1
    return {"n": n, "cjk": cjk, "kana": kana, "hang": hang, "cyr": cyr}


def script_ok(text: str, code: str) -> bool:
    """Написан ли текст знаками нужного языка. Небольшие модели иногда «съезжают» в китайский или английский посреди
    перевода — такой ответ нельзя класть в базу. Короткие строки и имена собственные не придираемся."""
    s = script_stats(text)
    n = s["n"]
    if n == 0:
        return True
    asian = s["cjk"] + s["kana"] + s["hang"]
    code = (code or "").lower()
    if code in ("zh", "zh-tw"):
        return n < 3 or s["cjk"] / n >= 0.3
    if code == "ja":
        return n < 3 or (s["cjk"] + s["kana"]) / n >= 0.3
    if code == "ko":
        return n < 3 or s["hang"] / n >= 0.3
    if code in _CYRILLIC_LANGS:
        return asian / n < 0.05 and (n < 8 or s["cyr"] / n >= 0.5)
    return asian / n < 0.05 and s["cyr"] / n < 0.1
