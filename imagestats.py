# -*- coding: utf-8 -*-
"""Локальный анализ картинки без модели: палитра, цветная/чёрно-белая, тёплая/холодная, светлая/тёмная,
перцептивный хэш (для поиска дублей).

Это дёшево, не зависит от LM Studio и даёт то, что модель оценивает плохо, — например, честные цвета
для изучения палитры.
"""
from __future__ import annotations

import colorsys

from PIL import Image, ImageChops, ImageStat

# подписи: [по-русски, по-английски, по-китайски]
HUE_NAMES = {
    "red": ["Красный", "Red", "红色"], "orange": ["Оранжевый", "Orange", "橙色"], "yellow": ["Жёлтый", "Yellow", "黄色"],
    "green": ["Зелёный", "Green", "绿色"], "cyan": ["Бирюзовый", "Cyan", "青色"], "blue": ["Синий", "Blue", "蓝色"],
    "purple": ["Фиолетовый", "Purple", "紫色"], "magenta": ["Розовый", "Magenta", "洋红色"],
    "neutral": ["Нейтральная гамма", "Neutral", "中性色调"],
}
TEMP_NAMES = {
    "warm": ["Тёплая", "Warm", "暖色"], "cool": ["Холодная", "Cool", "冷色"], "mixed": ["Смешанная", "Mixed", "混合色调"],
    "neutral": ["Без цвета", "Neutral", "无彩色"],
}
LIGHT_NAMES = {"dark": ["Тёмная", "Dark", "暗调"], "mid": ["Средняя", "Medium", "中间调"], "light": ["Светлая", "Light", "亮调"]}


def hue_family(deg: float) -> str:
    deg %= 360
    if deg < 15 or deg >= 345:
        return "red"
    if deg < 45:
        return "orange"
    if deg < 70:
        return "yellow"
    if deg < 165:
        return "green"
    if deg < 200:
        return "cyan"
    if deg < 255:
        return "blue"
    if deg < 300:
        return "purple"
    return "magenta"


def _temperature(deg: float) -> str:
    deg %= 360
    if deg < 70 or deg >= 330:
        return "warm"
    if 150 <= deg < 270:
        return "cool"
    return "mixed"   # зелёный/фиолетовый — зависит от оттенка, считаем средним


def dhash(img: Image.Image) -> str:
    """64-битный разностный хэш (16 hex-символов): похожие картинки дают близкие значения."""
    g = img.convert("L").resize((9, 8), Image.LANCZOS)
    # getdata() объявлен устаревшим (Pillow 13) и будет удалён в Pillow 14; requirements допускает Pillow>=10 — поддерживаем оба API
    px = list(g.get_flattened_data() if hasattr(g, "get_flattened_data") else g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    try:
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    except (TypeError, ValueError):
        return 64


def image_stats(img: Image.Image, n_colors: int = 5) -> dict:
    """{'palette': [[hex, доля], …], 'is_color': 0/1, 'hue': ключ, 'temperature': ключ,
        'lightness': ключ, 'phash': hex}"""
    im = img.convert("RGB")
    im.thumbnail((96, 96))
    total = max(1, im.width * im.height)

    # --- цветность: доля заметно насыщенных и не слишком тёмных пикселей
    h, s, v = im.convert("HSV").split()
    ms = s.point(lambda x: 255 if x > 45 else 0)
    mv = v.point(lambda x: 255 if x > 40 else 0)
    colorful = ImageChops.darker(ms, mv).histogram()[255] / total
    is_color = colorful > 0.06

    # --- светлота
    mean_l = ImageStat.Stat(im.convert("L")).mean[0]
    lightness = "dark" if mean_l < 85 else ("light" if mean_l > 170 else "mid")

    # --- палитра (медианное сечение), доли по числу пикселей
    q = im.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette() or []
    counts = sorted(q.getcolors() or [], reverse=True)
    palette, chroma = [], []
    for cnt, idx in counts:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        share = cnt / total
        palette.append(["#%02x%02x%02x" % (r, g, b), round(share, 3)])
        hh, ss, vv = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if ss > 0.22 and 0.15 < vv < 0.97:
            chroma.append((share * ss, hh * 360))
    palette = palette[:n_colors]

    if is_color and chroma:
        chroma.sort(reverse=True)
        hue = hue_family(chroma[0][1])
        warm = sum(w for w, d in chroma if _temperature(d) == "warm")
        cool = sum(w for w, d in chroma if _temperature(d) == "cool")
        tot = warm + cool + sum(w for w, d in chroma if _temperature(d) == "mixed")
        if tot and warm / tot > 0.6:
            temp = "warm"
        elif tot and cool / tot > 0.6:
            temp = "cool"
        else:
            temp = "mixed"
    else:
        hue, temp = "neutral", "neutral"
    return {
        "palette": palette,
        "is_color": 1 if (is_color and chroma) else 0,
        "hue": hue,
        "temperature": temp,
        "lightness": lightness,
        "phash": dhash(img),
    }
