# -*- coding: utf-8 -*-
"""Перевод текста прямо на картинке страницы (скан, манга, учебник): найти текст, стереть, вписать перевод.

Этапы:
  1. Где текст. Либо OCR-движок, если он установлен (EasyOCR, Tesseract, RapidOCR — они дают и рамки, и сам текст),
     либо встроенный поиск текстовых блоков по форме букв (numpy + Pillow, без установки чего-либо ещё):
     буквы — это много мелких связных пятен примерно одной высоты, стоящих рядами; линии рисунка — это
     одно большое пятно, поэтому рисунок и рамки в блоки не попадают. Тогда текст каждого блока читает vision-модель
     по увеличенному фрагменту (translate.py).
  2. Стирание: пиксели букв внутри блока закрашиваются цветом фона вокруг блока (работает на белом и на
     однотонном фоне; на сложной текстуре останется заплатка цвета фона).
  3. Вписывание: перевод переносится по словам (для китайского/японского — по знакам) и вписывается в рамку
     блока; размер шрифта подбирается так, чтобы текст поместился. Шрифт ищется среди системных под язык перевода.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import sys
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


@dataclass
class TextBlock:
    box: tuple[int, int, int, int]            # x0, y0, x1, y1 в пикселях страницы
    text: str = ""                            # оригинал (если прочитан)
    translation: str = ""
    glyph_h: float = 12.0                     # типичная высота буквы, px
    color: tuple[int, int, int] = (0, 0, 0)   # цвет текста (определяется при стирании)
    overflow: bool = False                    # перевод не поместился даже самым мелким шрифтом


# ======================================================== пятна и фильтры (numpy)
def _otsu(g: np.ndarray) -> int:
    hist = np.bincount(g.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 128
    sum_all = float((np.arange(256) * hist).sum())
    w_b = sum_b = 0.0
    best, thr = -1.0, 128
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b, m_f = sum_b / w_b, (sum_all - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > best:
            best, thr = var, t
    return thr


def box_dilate(mask: np.ndarray, rx: int, ry: int) -> np.ndarray:
    """Расширение маски прямоугольным окном (2rx+1)×(2ry+1) через интегральное изображение."""
    h, w = mask.shape
    c = np.pad(mask.astype(np.int32), ((ry + 1, ry), (rx + 1, rx))).cumsum(0).cumsum(1)
    s = (c[2 * ry + 1:2 * ry + 1 + h, 2 * rx + 1:2 * rx + 1 + w] - c[0:h, 2 * rx + 1:2 * rx + 1 + w]
         - c[2 * ry + 1:2 * ry + 1 + h, 0:w] + c[0:h, 0:w])
    return s > 0


def label_components(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """Связные пятна (8-связность) по строчным отрезкам. Возвращает [(x0, y0, x1, y1, площадь)], границы включительно."""
    h, w = mask.shape
    parent: list[int] = []

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    runs: list[tuple[int, int, int, int]] = []
    prev: list[tuple[int, int, int]] = []
    m8 = mask.astype(np.int8)
    zero = np.zeros(1, dtype=np.int8)
    for y in range(h):
        d = np.diff(np.concatenate((zero, m8[y], zero)))
        starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)    # конец — не включительно
        cur: list[tuple[int, int, int]] = []
        j = 0
        for s, e in zip(starts.tolist(), ends.tolist()):
            rid = len(parent)
            parent.append(rid)
            while j < len(prev) and prev[j][1] < s:
                j += 1
            k = j
            while k < len(prev) and prev[k][0] <= e:
                ra, rb = find(rid), find(prev[k][2])
                if ra != rb:
                    parent[ra] = rb
                k += 1
            cur.append((s, e, rid))
            runs.append((y, s, e, rid))
        prev = cur
    boxes: dict[int, list[int]] = {}
    for y, s, e, rid in runs:
        r = find(rid)
        b = boxes.get(r)
        if b is None:
            boxes[r] = [s, y, e - 1, y, e - s]
        else:
            b[0] = min(b[0], s)
            b[1] = min(b[1], y)
            b[2] = max(b[2], e - 1)
            b[3] = max(b[3], y)
            b[4] += e - s
    return [tuple(v) for v in boxes.values()]


# ================================================== встроенный поиск текстовых блоков
def _line_likeness(glyphs: list[tuple[int, int, int, int, int]]) -> float:
    """Доля букв, стоящих в рядах из ≥3 букв (у текста высокая, у случайных мелких пятен рисунка низкая)."""
    if not glyphs:
        return 0.0
    hs = sorted(g[3] - g[1] + 1 for g in glyphs)
    tol = 0.55 * hs[len(hs) // 2]
    ys = sorted(((g[1] + g[3]) / 2) for g in glyphs)
    groups, cur = [], [ys[0]]
    for y in ys[1:]:
        if y - cur[-1] <= tol:
            cur.append(y)
        else:
            groups.append(cur)
            cur = [y]
    groups.append(cur)
    return sum(len(gp) for gp in groups if len(gp) >= 3) / len(ys)


def _ring_ink(ink: np.ndarray, x0: int, y0: int, x1: int, y1: int, m: int = 5) -> float:
    """Доля «чернил» в полосе шириной m вокруг блока: у текста в рамке или пузыре вокруг чисто."""
    h, w = ink.shape
    outer = ink[max(0, y0 - m):min(h, y1 + m + 1), max(0, x0 - m):min(w, x1 + m + 1)]
    inner = ink[max(0, y0):min(h, y1 + 1), max(0, x0):min(w, x1 + 1)]
    area = outer.size - inner.size
    return float(int(outer.sum()) - int(inner.sum())) / area if area > 0 else 0.0


def find_text_blocks(img: Image.Image, max_side: int = 1400) -> list[TextBlock]:
    """Блоки текста по форме букв. Не читает текст — только находит, где он."""
    W, H = img.size
    k = min(1.0, max_side / max(W, H))
    gimg = img.convert("L")
    if k < 1:
        gimg = gimg.resize((max(1, round(W * k)), max(1, round(H * k))), Image.LANCZOS)
    g = np.asarray(gimg, dtype=np.uint8)
    h, w = g.shape
    ink = g < min(_otsu(g), 175)
    if ink.mean() > 0.40 or ink.sum() < 30:
        return []
    # растровые тона, штриховка и т.п. дают сотни тысяч отрезков и замедляют разбор — уменьшаем страницу
    n_runs = int(np.count_nonzero(np.diff(np.pad(ink, ((0, 0), (1, 0))).astype(np.int8), axis=1) == 1))
    if n_runs > 220_000:
        return find_text_blocks(img, max_side=int(max_side * 0.65)) if max_side > 700 else []
    comps = label_components(ink)
    hmax, hmin = max(24, int(0.07 * h)), max(4, int(0.004 * h))
    glyphs = []
    for c in comps:
        ch, cw = c[3] - c[1] + 1, c[2] - c[0] + 1
        if hmin <= ch <= hmax and cw <= 2.2 * hmax and c[4] >= 6 and c[4] / (ch * cw) >= 0.10:
            glyphs.append(c)
    if len(glyphs) < 3:
        return []
    hm = float(np.median([c[3] - c[1] + 1 for c in glyphs]))
    gm = np.zeros((h, w), dtype=bool)
    for c in glyphs:
        gm[c[1]:c[3] + 1, c[0]:c[2] + 1] = True
    gx = np.array([(c[0] + c[2]) / 2 for c in glyphs])
    gy = np.array([(c[1] + c[3]) / 2 for c in glyphs])

    def inside(box) -> list:
        idx = np.flatnonzero((gx >= box[0]) & (gx <= box[2]) & (gy >= box[1]) & (gy <= box[3]))
        return [glyphs[i] for i in idx]

    # 1) строки: буквы, стоящие рядом по горизонтали (слова разделены пробелами ≈ 1–2 высоты буквы)
    lines: list[TextBlock] = []
    for b in label_components(box_dilate(gm, max(3, int(2.2 * hm)), max(1, int(0.3 * hm)))):
        gl = inside(b)
        if len(gl) < 2:
            continue
        x0, y0 = min(c[0] for c in gl), min(c[1] for c in gl)
        x1, y1 = max(c[2] for c in gl), max(c[3] for c in gl)
        lines.append(TextBlock(box=(x0, y0, x1 + 1, y1 + 1)))
    # 2) блоки: близкие строки одного размера, лежащие друг под другом
    blocks: list[TextBlock] = []
    for blk in merge_lines(lines, h):
        gl = inside(blk.box)
        if len(gl) < 3 or _line_likeness(gl) < 0.7:
            continue
        x0, y0, x1, y1 = blk.box
        if (x1 - x0) < 1.5 * hm or (y1 - y0) < 0.8 * hm or (x1 - x0) * (y1 - y0) > 0.5 * w * h:
            continue
        if _ring_ink(ink, x0, y0, x1, y1) > 0.35:          # вокруг «текста» густой рисунок — это штриховка, а не буквы
            continue
        pad = 3
        blocks.append(TextBlock(
            box=(max(0, int(x0 / k) - pad), max(0, int(y0 / k) - pad), min(W, int(x1 / k) + pad), min(H, int(y1 / k) + pad)),
            glyph_h=blk.glyph_h / k))
    return sort_reading_order(blocks, H)


def sort_reading_order(blocks: list[TextBlock], page_h: int) -> list[TextBlock]:
    band = max(20, int(0.04 * page_h))
    return sorted(blocks, key=lambda b: (b.box[1] // band, b.box[0]))


# ============================================================ OCR-движки (необязательные)
_READERS: dict = {}
_LOCK = threading.Lock()
_TESS_LANG = {"ko": "kor", "en": "eng", "ja": "jpn", "zh": "chi_sim", "ch_sim": "chi_sim", "ch_tra": "chi_tra",
              "ru": "rus", "fr": "fra", "de": "deu", "es": "spa", "it": "ita", "pt": "por", "vi": "vie", "th": "tha"}
_EASY_LANG = {"zh": "ch_sim", "zh-tw": "ch_tra"}


def _parse_langs(langs: str) -> list[str]:
    return [x.strip().lower() for x in (langs or "en").replace("+", ",").split(",") if x.strip()] or ["en"]


def tesseract_cmd() -> str | None:
    """Путь к Tesseract: локальная папка программы, TESSERACT_CMD, PATH или стандартная установка."""
    env = os.environ.get("TESSERACT_CMD")
    if env and os.path.isfile(env):
        return env
    app_dir = Path(__file__).resolve().parent
    local_candidates = (
        app_dir / "tools" / "Tesseract-OCR" / "tesseract.exe",
        app_dir / "tools" / "Tesseract" / "tesseract.exe",
        app_dir / "Tesseract-OCR" / "tesseract.exe",
    )
    for candidate in local_candidates:
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("tesseract")
    if found:
        return found
    system_candidates = (
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        Path(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe")),
    )
    for candidate in system_candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def _find_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        return False


def _rapidocr_class():
    """Новая библиотека rapidocr предпочтительнее устаревшего rapidocr_onnxruntime."""
    try:
        from rapidocr import RapidOCR
        return RapidOCR, "rapidocr"
    except ImportError:
        from rapidocr_onnxruntime import RapidOCR
        return RapidOCR, "rapidocr_onnxruntime"


def _rapidocr_call(engine, image_array):
    """Нормализует результат новой RapidOCR (RapidOCROutput) и старого legacy API."""
    result = engine(image_array)
    if result is None:
        return []
    if isinstance(result, tuple):  # legacy rapidocr_onnxruntime: (items, elapsed)
        items = result[0] or []
        out = []
        for item in items:
            if len(item) >= 2:
                out.append((item[0], str(item[1]).strip()))
        return out
    boxes = getattr(result, "boxes", None)
    texts = getattr(result, "txts", None)
    if boxes is None or texts is None:
        return []
    return [(box, str(text).strip()) for box, text in zip(boxes, texts) if str(text).strip()]


def engine_status(langs: str, deep: bool = False) -> dict[str, str]:
    """Проверяет OCR в текущем интерпретаторе; deep=True делает тестовый запуск движка."""
    out: dict[str, str] = {}
    pyver = f"{sys.version_info.major}.{sys.version_info.minor}"
    easy_hint = "не установлен (установите локально: .venv\\Scripts\\python.exe -m pip install easyocr)"
    if sys.version_info >= (3, 15):
        easy_hint += f"; для Python {pyver} нет полного набора готовых зависимостей EasyOCR, создайте .venv на Python 3.12–3.14"
    if not _find_module("easyocr"):
        out["easyocr"] = easy_hint
    elif deep:
        try:
            import easyocr
            import torch
            # Проверяем не только наличие пакета, но и работоспособность CPU-части PyTorch.
            torch.zeros((1,), device="cpu")
            codes = [_EASY_LANG.get(c, c) for c in _parse_langs(langs)]
            with _LOCK:
                key = tuple(sorted(codes))
                reader = _READERS.get(key)
                if reader is None:
                    # Не скачиваем сотни мегабайт в окне диагностики. Если весов нет,
                    # сам EasyOCR скачает их при первом реальном распознавании.
                    reader = easyocr.Reader(codes, gpu=False, download_enabled=False, verbose=False)
                    _READERS[key] = reader
            probe = Image.new("RGB", (320, 90), "white")
            ImageDraw.Draw(probe).text((12, 24), "OCR TEST", fill="black")
            reader.readtext(np.asarray(probe))
            out["easyocr"] = ""
        except Exception as e:  # noqa: BLE001
            err = str(e)
            # Отсутствие скачанных весов не означает, что Python-пакет неисправен:
            # обычный запуск EasyOCR умеет скачать их автоматически.
            if any(mark in err.lower() for mark in ("download disabled", ".pth", "model file", "model is not found")):
                out["easyocr"] = ""
            else:
                out["easyocr"] = f"пакет найден, но тестовый запуск не удался: {type(e).__name__}: {err[:180]}"
    else:
        try:
            import easyocr  # noqa: F401
            import torch  # noqa: F401
            out["easyocr"] = ""
        except Exception as e:  # noqa: BLE001
            out["easyocr"] = f"пакет найден, но не импортируется: {type(e).__name__}: {str(e)[:180]}"

    if not _find_module("pytesseract"):
        out["tesseract"] = "не установлен Python-пакет pytesseract"
    elif not tesseract_cmd():
        out["tesseract"] = "не найден исполняемый файл Tesseract-OCR"
    else:
        try:
            import pytesseract
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd()
            have = set(pytesseract.get_languages())
            need = {_TESS_LANG.get(x, x) for x in _parse_langs(langs)}
            miss = need - have
            if miss:
                out["tesseract"] = "нет языковых данных: " + ", ".join(sorted(miss))
            elif deep:
                probe = Image.new("RGB", (320, 90), "white")
                ImageDraw.Draw(probe).text((12, 24), "OCR TEST", fill="black")
                pytesseract.image_to_data(probe, lang="+".join(sorted(need)),
                                          output_type=pytesseract.Output.DICT, timeout=15)
                out["tesseract"] = ""
            else:
                out["tesseract"] = ""
        except Exception as e:  # noqa: BLE001
            out["tesseract"] = f"Tesseract не запускается: {type(e).__name__}: {str(e)[:180]}"

    has_rapid = _find_module("rapidocr") or _find_module("rapidocr_onnxruntime")
    if not has_rapid:
        out["rapidocr"] = "не установлен (установите локально: .venv\\Scripts\\python.exe -m pip install rapidocr onnxruntime)"
    elif deep:
        try:
            RapidOCR, api_name = _rapidocr_class()
            if api_name == "rapidocr":
                import onnxruntime  # noqa: F401
            with _LOCK:
                eng = _READERS.get("rapid")
                if eng is None:
                    eng = _READERS["rapid"] = RapidOCR()
            probe = Image.new("RGB", (320, 90), "white")
            ImageDraw.Draw(probe).text((12, 24), "OCR TEST", fill="black")
            _rapidocr_call(eng, np.asarray(probe))
            out["rapidocr"] = ""
        except Exception as e:  # noqa: BLE001
            out["rapidocr"] = f"пакет найден, но тестовый запуск не удался: {type(e).__name__}: {str(e)[:180]}"
    else:
        try:
            _RapidOCR, api_name = _rapidocr_class()
            if api_name == "rapidocr":
                import onnxruntime  # noqa: F401
            out["rapidocr"] = ""
        except Exception as e:  # noqa: BLE001
            out["rapidocr"] = f"пакет найден, но не импортируется: {type(e).__name__}: {str(e)[:180]}"
    return out


def pick_engine(requested: str, langs: str, log=print) -> str:
    """'easyocr' / 'tesseract' / 'rapidocr' / 'vlm' (встроенный поиск блоков + чтение vision-моделью)."""
    req = (requested or "auto").lower()
    if req == "vlm":
        return "vlm"
    st = engine_status(langs)
    if req in st:
        if st[req]:
            log(f"OCR «{req}» недоступен: {st[req]}. Использую встроенный поиск текста + vision-модель.")
            return "vlm"
        return req
    for name in ("easyocr", "tesseract", "rapidocr"):          # auto
        if not st[name]:
            return name
    log("OCR-движки не найдены (" + "; ".join(f"{k}: {v}" for k, v in st.items()) + "). Использую встроенный поиск текста + "
        "vision-модель — это медленнее и хуже на мелком тексте. Как поставить Tesseract на Windows — README, «OCR на Windows».")
    return "vlm"


def _bbox_of(points) -> tuple[int, int, int, int]:
    xs = [int(p[0]) for p in points]
    ys = [int(p[1]) for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def merge_lines(lines: list[TextBlock], page_h: int) -> list[TextBlock]:
    """Строки OCR → абзацы: близкие по вертикали, перекрывающиеся по горизонтали строки одного размера склеиваются."""
    lines = sorted(lines, key=lambda b: (b.box[1], b.box[0]))
    blocks: list[TextBlock] = []
    for ln in lines:
        x0, y0, x1, y1 = ln.box
        lh = max(1, y1 - y0)
        target = None
        for b in reversed(blocks[-12:]):
            bx0, by0, bx1, by1 = b.box
            gap = y0 - by1
            ov = min(x1, bx1) - max(x0, bx0)
            ratio = lh / max(1.0, b.glyph_h * 1.25)
            if -0.3 * lh <= gap <= 0.9 * lh and ov >= 0.3 * min(x1 - x0, bx1 - bx0) and 0.6 <= ratio <= 1.7:
                target = b
                break
        if target is None:
            blocks.append(TextBlock(box=ln.box, text=ln.text, glyph_h=lh * 0.8))
        else:
            bx0, by0, bx1, by1 = target.box
            target.box = (min(bx0, x0), min(by0, y0), max(bx1, x1), max(by1, y1))
            target.text += "\n" + ln.text
    return sort_reading_order(blocks, page_h)


def ocr_blocks(img: Image.Image, engine: str, langs: str) -> list[TextBlock]:
    """Текстовые блоки с распознанным текстом от внешнего OCR-движка."""
    arr = np.asarray(img.convert("RGB"))
    codes = _parse_langs(langs)
    lines: list[TextBlock] = []
    if engine == "easyocr":
        import easyocr
        easy_codes = [_EASY_LANG.get(c, c) for c in codes]
        key = tuple(sorted(easy_codes))
        with _LOCK:
            reader = _READERS.get(key)
            if reader is None:
                reader = _READERS[key] = easyocr.Reader(easy_codes)
        for item in reader.readtext(arr):
            box, text = item[0], str(item[1]).strip()
            if text and (len(item) < 3 or float(item[2]) >= 0.2):
                lines.append(TextBlock(box=_bbox_of(box), text=text))
    elif engine == "tesseract":
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd() or "tesseract"
        d = pytesseract.image_to_data(img.convert("RGB"), lang="+".join(_TESS_LANG.get(c, c) for c in codes),
                                      output_type=pytesseract.Output.DICT)
        rows: dict[tuple, list] = {}
        for i, txt in enumerate(d["text"]):
            if not str(txt).strip() or float(d["conf"][i]) < 30:
                continue
            key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
            rows.setdefault(key, []).append((d["left"][i], d["top"][i], d["left"][i] + d["width"][i],
                                             d["top"][i] + d["height"][i], str(txt).strip()))
        for words in rows.values():
            lines.append(TextBlock(box=(min(x[0] for x in words), min(x[1] for x in words),
                                        max(x[2] for x in words), max(x[3] for x in words)),
                                   text=" ".join(x[4] for x in sorted(words, key=lambda t: t[0]))))
    elif engine == "rapidocr":
        RapidOCR, _api = _rapidocr_class()
        with _LOCK:
            eng = _READERS.get("rapid")
            if eng is None:
                eng = _READERS["rapid"] = RapidOCR()
        for box, text in _rapidocr_call(eng, arr):
            if text:
                lines.append(TextBlock(box=_bbox_of(box), text=text))
    else:
        raise ValueError(f"неизвестный OCR-движок: {engine}")
    for ln in lines:
        ln.glyph_h = max(6.0, (ln.box[3] - ln.box[1]) * 0.8)
    return merge_lines(lines, img.size[1])


# ============================================================================ шрифты
@dataclass
class FontSpec:
    path: str
    index: int = 0


_FONT_DIRS = [r"C:\Windows\Fonts", "/usr/share/fonts", "/usr/local/share/fonts", "/Library/Fonts", "/System/Library/Fonts",
              os.path.expanduser("~/.fonts"), os.path.expanduser("~/Library/Fonts"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
_PREFS = {
    "zh": ["msyh.ttc", "msyh.ttf", "simhei.ttf", "simsun.ttc", "notosanscjk", "notosanssc", "pingfang", "wenquanyi", "arialuni"],
    "zh-tw": ["msjh.ttc", "mingliu.ttc", "notosanscjk", "notosanstc", "pingfang", "arialuni"],
    "ja": ["meiryo.ttc", "yugothm.ttc", "yugothb.ttc", "msgothic.ttc", "notosanscjk", "notosansjp", "hiragino", "arialuni"],
    "ko": ["malgun.ttf", "gulim.ttc", "batang.ttc", "notosanscjk", "notosanskr", "nanumgothic", "applesdgothic", "arialuni"],
    "ar": ["arial.ttf", "tahoma.ttf", "segoeui.ttf", "dejavusans.ttf", "notosansarabic"],
    "he": ["arial.ttf", "tahoma.ttf", "segoeui.ttf", "dejavusans.ttf"],
    "fa": ["arial.ttf", "tahoma.ttf", "segoeui.ttf", "dejavusans.ttf"],
    "th": ["tahoma.ttf", "leelawui.ttf", "notosansthai", "dejavusans.ttf"],
    "hi": ["nirmala.ttf", "mangal.ttf", "notosansdevanagari", "dejavusans.ttf"],
    "default": ["arial.ttf", "segoeui.ttf", "verdana.ttf", "tahoma.ttf", "calibri.ttf", "dejavusans.ttf", "liberationsans-regular",
                "notosans-regular", "inter-regular", "helvetica", "freesans"],
}
_CJK_TTC_INDEX = {"ja": 0, "ko": 1, "zh": 2, "zh-tw": 3}
_FILES_CACHE: list[tuple[str, str]] | None = None


def _all_fonts() -> list[tuple[str, str]]:
    global _FILES_CACHE
    if _FILES_CACHE is None:
        found = []
        for d in _FONT_DIRS:
            if d and os.path.isdir(d):
                for root, _, files in os.walk(d):
                    for f in files:
                        if f.lower().endswith((".ttf", ".ttc", ".otf")):
                            found.append((f.lower(), os.path.join(root, f)))
        _FILES_CACHE = found
    return _FILES_CACHE


def _weight_rank(name: str) -> int:
    for rank, words in enumerate((("regular",), ("medium",), ("demilight", "book"), ("light", "thin", "condensed"),
                                  ("bold",), ("black", "heavy"))):
        if any(w in name for w in words):
            return rank
    return 0


def find_font(code: str, override: str | None = None) -> FontSpec | None:
    """Шрифт под язык перевода: свой (--font) или подходящий системный. None — не нашли."""
    if override:
        return FontSpec(override) if os.path.isfile(override) else None
    files = _all_fonts()
    for pat in _PREFS.get(code, _PREFS["default"]):
        cands = sorted((f for f in files if pat in f[0] and "italic" not in f[0] and "oblique" not in f[0]),
                       key=lambda f: (_weight_rank(f[0]), len(f[0])))
        if cands:
            name, path = cands[0]
            idx = _CJK_TTC_INDEX.get(code, 0) if ("cjk" in name and name.endswith(".ttc")) else 0
            return FontSpec(path, idx)
    return None


@lru_cache(maxsize=512)
def _font(path: str, index: int, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size, index=index)


_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]")


def is_cjk_text(text: str) -> bool:
    letters = [c for c in text if not c.isspace()]
    return bool(letters) and sum(1 for c in letters if _CJK_RE.match(c)) / len(letters) > 0.3


# ============================================================== стирание и вписывание
def _ring_color(arr: np.ndarray, box: tuple[int, int, int, int], m: int = 8) -> np.ndarray:
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = box
    parts = []
    if y0 > 0:
        parts.append(arr[max(0, y0 - m):y0, max(0, x0 - m):min(W, x1 + m)].reshape(-1, 3))
    if y1 < H:
        parts.append(arr[y1:min(H, y1 + m), max(0, x0 - m):min(W, x1 + m)].reshape(-1, 3))
    if x0 > 0:
        parts.append(arr[y0:y1, max(0, x0 - m):x0].reshape(-1, 3))
    if x1 < W:
        parts.append(arr[y0:y1, x1:min(W, x1 + m)].reshape(-1, 3))
    px = np.concatenate([p for p in parts if p.size]) if parts else arr[y0:y1, x0:x1].reshape(-1, 3)
    if px.size == 0:
        return np.array([255, 255, 255], dtype=np.uint8)
    return np.median(px, axis=0).astype(np.uint8)


def erase_blocks(img: Image.Image, blocks: list[TextBlock]) -> Image.Image:
    """Закрашивает буквы внутри блоков цветом окружающего фона и запоминает цвет исходного текста."""
    arr = np.asarray(img.convert("RGB")).copy()
    H, W = arr.shape[:2]
    for b in blocks:
        x0, y0, x1, y1 = max(0, b.box[0]), max(0, b.box[1]), min(W, b.box[2]), min(H, b.box[3])
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        bg = _ring_color(arr, (x0, y0, x1, y1))
        region = arr[y0:y1, x0:x1]
        gray = region.astype(np.int16).mean(axis=2)
        bgl = float(bg.astype(np.int16).mean())
        ink = (gray > bgl + 45) if bgl < 110 else (gray < bgl - 45)       # светлый текст на тёмном фоне / наоборот
        if ink.any():
            sel = region[ink]
            k = max(1, len(sel) // 5)
            order = np.argsort(sel.astype(np.int16).mean(axis=1))
            b.color = tuple(int(v) for v in np.median(sel[order[::-1][:k] if bgl < 110 else order[:k]], axis=0))
            ink = box_dilate(ink, 2, 2)
        else:
            b.color = (255, 255, 255) if bgl < 110 else (0, 0, 0)
        region[ink] = bg
    return Image.fromarray(arr)


def _wrap(font: ImageFont.FreeTypeFont, text: str, width: float, cjk: bool) -> list[str]:
    lines: list[str] = []
    for para in re.split(r"\s*\n\s*", text.strip()):
        if not para:
            continue
        tokens = list(para) if cjk else para.split()
        cur = ""
        for tok in tokens:
            trial = (cur + tok) if cjk else ((cur + " " + tok) if cur else tok)
            if font.getlength(trial) <= width or not cur:
                cur = trial
                while font.getlength(cur) > width and len(cur) > 1:      # слово длиннее строки — режем по знакам
                    cut = len(cur) - 1
                    while cut > 1 and font.getlength(cur[:cut]) > width:
                        cut -= 1
                    lines.append(cur[:cut])
                    cur = cur[cut:]
            else:
                lines.append(cur)
                cur = tok
        if cur:
            lines.append(cur)
    return lines


def typeset_blocks(img: Image.Image, blocks: list[TextBlock], font: FontSpec, min_size: int = 9) -> Image.Image:
    """Вписывает перевод в рамки блоков (центрируя), подбирая наибольший размер шрифта, при котором текст помещается."""
    out = img.convert("RGB")
    d = ImageDraw.Draw(out)
    W, H = out.size
    for b in blocks:
        text = (b.translation or "").strip()
        if not text:
            continue
        x0, y0, x1, y1 = b.box
        bw, bh = x1 - x0, y1 - y0
        # немного свободы: переводы обычно длиннее оригинала (особенно с корейского/китайского)
        margin = max(2, int(0.025 * bw))
        ax0, ax1 = max(0, x0 + margin), min(W, x1 - margin)
        aw, ah = max(10, ax1 - ax0), int(bh * 1.12)
        cjk = is_cjk_text(text)
        size0 = int(max(min_size, min(b.glyph_h * (1.0 if cjk else 1.2), 96)))
        chosen = None
        for size in range(size0, min_size - 1, -1):
            f = _font(font.path, font.index, size)
            lines = _wrap(f, text, aw, cjk)
            lh = int(size * 1.18)
            if len(lines) * lh <= ah:
                chosen = (f, lines, lh)
                break
        if chosen is None:
            f = _font(font.path, font.index, min_size)
            lines = _wrap(f, text, aw, cjk)
            chosen = (f, lines, int(min_size * 1.18))
            b.overflow = True
        f, lines, lh = chosen
        total = len(lines) * lh
        ty = y0 + max(0, (bh - total) // 2) if not b.overflow else y0
        for i, ln in enumerate(lines):
            tw = f.getlength(ln)
            d.text((ax0 + (aw - tw) / 2, ty + i * lh), ln, font=f, fill=b.color)
    return out


# ===================================================== лист из фрагментов (один запрос к модели на несколько блоков)
def make_sheet(crops: list[Image.Image], max_w: int = 900) -> Image.Image:
    """Складывает фрагменты друг под другом с крупными номерами слева — vision-модель читает их за один запрос."""
    label_w, gap = 74, 16
    items = []
    for c in crops:
        k = 1.0
        if c.width > max_w:
            k = max_w / c.width
        if c.height * k < 64:
            k = min(max_w / c.width, max(k, 64 / c.height))
        items.append(c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.LANCZOS) if k != 1.0 else c)
    width = label_w + max(i.width for i in items) + 10
    height = sum(i.height for i in items) + gap * (len(items) + 1)
    sheet = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=44)
    except TypeError:                                   # старый Pillow: размер шрифта по умолчанию не настраивается
        font = ImageFont.load_default()
    y = gap
    for i, im in enumerate(items, 1):
        sheet.paste(im, (label_w, y))
        d.text((10, y + max(0, (im.height - 44) // 2)), str(i), fill=(200, 0, 0), font=font)
        d.rectangle([label_w - 4, y - 2, label_w + im.width + 2, y + im.height + 1], outline=(150, 150, 150), width=1)
        y += im.height + gap
    return sheet
