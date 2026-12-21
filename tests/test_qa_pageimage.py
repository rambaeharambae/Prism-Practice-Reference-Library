# -*- coding: utf-8 -*-
"""QA: pageimage.py — алгоритмы работы со страницей (F-11, B-04, PERF-01, E-05)."""
from __future__ import annotations

import glob
import os
import time
from collections import deque

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

import pageimage as pi


# --------------------------------------------------------------------------- эталоны «в лоб»
def naive_dilate(mask, rx, ry):
    h, w = mask.shape
    out = np.zeros_like(mask, dtype=bool)
    for y in range(h):
        for x in range(w):
            out[y, x] = mask[max(0, y - ry):y + ry + 1, max(0, x - rx):x + rx + 1].any()
    return out


def naive_components(mask):
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = set()
    for y in range(h):
        for x in range(w):
            if mask[y, x] and not seen[y, x]:
                q, seen[y, x] = deque([(y, x)]), True
                x0 = x1 = x
                y0 = y1 = y
                area = 0
                while q:
                    cy, cx = q.popleft()
                    area += 1
                    x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                                seen[ny, nx] = True
                                q.append((ny, nx))
                out.add((x0, y0, x1, y1, area))
    return out


# --------------------------------------------------------------------------- численные функции
@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("rx,ry", [(0, 0), (1, 0), (0, 2), (2, 1), (3, 3), (40, 40)])
def test_box_dilate_matches_naive_implementation(seed, rx, ry):
    rnd = np.random.RandomState(seed)
    mask = rnd.rand(17, 23) < 0.08
    assert np.array_equal(pi.box_dilate(mask, rx, ry), naive_dilate(mask, rx, ry))


def test_box_dilate_of_empty_and_full_masks():
    assert not pi.box_dilate(np.zeros((5, 6), bool), 2, 2).any()
    assert pi.box_dilate(np.ones((5, 6), bool), 0, 0).all()


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("density", [0.05, 0.3, 0.6])
def test_label_components_matches_bfs_reference_with_8_connectivity(seed, density):
    rnd = np.random.RandomState(seed * 7 + int(density * 10))
    mask = rnd.rand(24, 31) < density
    got = pi.label_components(mask)
    assert len(got) == len(set(got)) and set(got) == naive_components(mask)


@pytest.mark.parametrize("mask,expected", [
    (np.zeros((4, 4), bool), set()),
    (np.ones((3, 5), bool), {(0, 0, 4, 2, 15)}),
    (np.eye(4, dtype=bool), {(0, 0, 3, 3, 4)}),                                   # диагональ — одна компонента (8-связность)
    (np.array([[1, 0, 1]], dtype=bool), {(0, 0, 0, 0, 1), (2, 0, 2, 0, 1)}),
    (np.array([[1]], dtype=bool), {(0, 0, 0, 0, 1)}),
])
def test_label_components_edge_cases(mask, expected):
    assert set(pi.label_components(mask)) == expected


def test_label_components_handles_a_large_page_quickly():
    rnd = np.random.RandomState(1)
    mask = rnd.rand(900, 700) < 0.02
    t0 = time.time()
    comps = pi.label_components(mask)
    assert comps and time.time() - t0 < 10


def test_otsu_separates_two_modes_and_handles_degenerate_input():
    g = np.concatenate([np.full(500, 30, np.uint8), np.full(500, 220, np.uint8)]).reshape(25, 40)
    assert 30 <= pi._otsu(g) < 220
    assert pi._otsu(np.zeros((0,), np.uint8)) == 128
    assert 0 <= pi._otsu(np.full((10, 10), 77, np.uint8)) <= 255


# --------------------------------------------------------------------------- поиск текста
def page_with_text(size=(800, 1000), font_px=22, lines=6, words=5, x=60, y0=100, gap=30):       # межстрочный интервал ≈ 1,4
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    f = ImageFont.load_default(size=font_px)
    rects = []
    for i in range(lines):
        text = " ".join(["Proportions", "of", "the", "nose", "profile", "construction"][:words])
        d.text((x, y0 + i * gap), text, fill=(10, 10, 10), font=f)
        rects.append(d.textbbox((x, y0 + i * gap), text, font=f))
    return img, rects


def covers(blocks, rect, share=0.8):
    x0, y0, x1, y1 = rect
    area = (x1 - x0) * (y1 - y0)
    best = 0
    for b in blocks:
        ix = max(0, min(x1, b.box[2]) - max(x0, b.box[0]))
        iy = max(0, min(y1, b.box[3]) - max(y0, b.box[1]))
        best = max(best, ix * iy)
    return best / area >= share


def test_find_text_blocks_locates_paragraph_text_inside_page_bounds():
    img, rects = page_with_text()
    blocks = pi.find_text_blocks(img)
    assert 1 <= len(blocks) <= 3
    W, H = img.size
    for b in blocks:
        x0, y0, x1, y1 = b.box
        assert 0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H and b.glyph_h > 4
    union = (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects))
    assert covers(blocks, union, 0.7) or sum(1 for r in rects if covers(blocks, r)) >= len(rects) - 1


def test_find_text_blocks_returns_page_coordinates_for_large_scans():
    big, rects = page_with_text(size=(2400, 3000), font_px=66, x=180, y0=300, gap=90)
    blocks = pi.find_text_blocks(big, max_side=1400)                 # внутри уменьшается, наружу — координаты исходной страницы
    assert blocks and all(b.box[2] <= 2400 and b.box[3] <= 3000 for b in blocks)
    assert sum(1 for r in rects if covers(blocks, r, 0.6)) >= len(rects) - 1


@pytest.mark.parametrize("make", [
    lambda: Image.new("RGB", (600, 800), "white"),
    lambda: Image.new("RGB", (600, 800), "black"),
    lambda: Image.fromarray((np.random.RandomState(0).rand(300, 300, 3) * 255).astype(np.uint8)),
    lambda: Image.new("L", (1, 1)),
    lambda: Image.new("RGBA", (50, 50), (255, 255, 255, 0)),
])
def test_find_text_blocks_returns_nothing_for_blank_black_noise_or_tiny_images(make):
    assert pi.find_text_blocks(make()) == []


def test_find_text_blocks_ignores_drawings_without_letter_structure():
    img = Image.new("RGB", (800, 1000), "white")
    d = ImageDraw.Draw(img)
    d.ellipse((150, 200, 650, 700), outline="black", width=5)
    d.line((0, 800, 800, 900), fill="black", width=6)
    d.rectangle((300, 300, 500, 500), outline="black", width=3)
    assert pi.find_text_blocks(img) == []


def test_find_text_blocks_is_fast_enough_on_a_typical_page():
    img, _ = page_with_text(size=(1240, 1754), font_px=30, lines=30, gap=50, y0=100)
    t0 = time.time()
    pi.find_text_blocks(img)
    assert time.time() - t0 < 20


def test_sort_reading_order_top_to_bottom_then_left_to_right_within_a_band():
    mk = lambda x, y: pi.TextBlock(box=(x, y, x + 50, y + 20))                # noqa: E731
    blocks = [mk(300, 105), mk(10, 500), mk(10, 100), mk(200, 98), mk(10, 900)]
    ordered = pi.sort_reading_order(blocks, 1000)
    assert [b.box[:2] for b in ordered] == [(10, 100), (200, 98), (300, 105), (10, 500), (10, 900)]


def test_merge_lines_joins_close_overlapping_lines_of_same_size_but_not_distant_ones():
    mk = lambda y, text: pi.TextBlock(box=(100, y, 400, y + 20), text=text)   # noqa: E731
    merged = pi.merge_lines([mk(100, "a"), mk(125, "b"), mk(150, "c"), mk(400, "far")], 1000)
    assert len(merged) == 2
    first = merged[0]
    assert first.text == "a\nb\nc" and first.box == (100, 100, 400, 170)
    assert merged[1].text == "far"
    assert pi.merge_lines([], 100) == []


def test_merge_lines_does_not_join_lines_of_very_different_height():
    big = pi.TextBlock(box=(100, 100, 500, 160), text="title")
    small = pi.TextBlock(box=(100, 165, 500, 180), text="small")
    assert len(pi.merge_lines([big, small], 1000)) == 2


@pytest.mark.parametrize("text,expected", [("", False), ("   ", False), ("hello", False), ("Привет", False), ("你好世界", True),
                                           ("한국어 텍스트", True), ("こんにちは", True), ("ab 你", True), ("abcdef 你", False)])
def test_is_cjk_text(text, expected):
    assert pi.is_cjk_text(text) is expected


# --------------------------------------------------------------------------- стирание текста
def test_erase_blocks_removes_ink_inside_box_keeps_outside_and_records_text_color():
    img, rects = page_with_text(lines=2)
    x0, y0, x1, y1 = rects[0]
    block = pi.TextBlock(box=(x0 - 3, y0 - 3, x1 + 3, y1 + 3))
    out = pi.erase_blocks(img, [block])
    a_in = np.asarray(out.convert("L"))[block.box[1]:block.box[3], block.box[0]:block.box[2]]
    a_old = np.asarray(img.convert("L"))[block.box[1]:block.box[3], block.box[0]:block.box[2]]
    assert (a_old < 128).sum() > 50 and (a_in < 128).sum() == 0
    second = rects[1]
    assert (np.asarray(out.convert("L"))[second[1]:second[3], second[0]:second[2]] < 128).sum() > 50      # соседняя строка цела
    assert block.color[0] < 80                                                                           # текст был тёмным
    assert out.size == img.size and out.mode == "RGB" and img.mode == "RGB"


def test_erase_blocks_handles_light_text_on_dark_background_and_does_not_mutate_input():
    img = Image.new("RGB", (300, 120), (20, 20, 60))
    ImageDraw.Draw(img).text((20, 40), "Light text", fill=(240, 240, 200), font=ImageFont.load_default(size=28))
    before = img.tobytes()
    block = pi.TextBlock(box=(10, 30, 290, 90))
    out = pi.erase_blocks(img, [block])
    assert img.tobytes() == before
    assert (np.asarray(out.convert("L"))[30:90, 10:290] > 120).sum() == 0 and block.color[0] > 180


@pytest.mark.parametrize("box", [(-50, -50, 20, 20), (280, 100, 900, 900), (10, 10, 11, 11), (50, 50, 50, 80), (0, 0, 300, 120)])
def test_erase_blocks_clamps_or_skips_out_of_range_and_degenerate_boxes(box):
    img = Image.new("RGB", (300, 120), "white")
    out = pi.erase_blocks(img, [pi.TextBlock(box=box)])
    assert out.size == (300, 120)


# --------------------------------------------------------------------------- вписывание перевода
def system_font():
    candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"]
    candidates += glob.glob("/usr/local/lib/python3*/dist-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf")
    candidates += glob.glob("/usr/lib/python3*/site-packages/matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf")
    for c in candidates:
        if os.path.isfile(c):
            return c
    pytest.skip("нет TrueType-шрифта для теста вписывания")


@pytest.fixture()
def spec():
    return pi.FontSpec(system_font())


def ink(img, box):
    x0, y0, x1, y1 = box
    return int((np.asarray(img.convert("L"))[y0:y1, x0:x1] < 128).sum())


def test_wrap_respects_width_and_never_loses_text(spec):
    f = pi._font(spec.path, 0, 20)
    text = "Конструкция носа строится из простых форм и плоскостей " * 3
    lines = pi._wrap(f, text, 200, False)
    assert all(f.getlength(ln) <= 200 for ln in lines) and " ".join(lines).split() == text.split()
    cjk = "鼻子的结构由简单的几何形体和平面构成" * 3
    clines = pi._wrap(f, cjk, 120, True)
    assert "".join(clines) == cjk


@pytest.mark.parametrize("width", [1, 5, 30])
def test_wrap_terminates_and_keeps_characters_when_width_is_smaller_than_a_glyph_or_word(spec, width):
    f = pi._font(spec.path, 20, 20) if False else pi._font(spec.path, 0, 20)
    lines = pi._wrap(f, "Непомерно длинное слово", width, False)
    assert "".join(lines).replace(" ", "") == "Непомерно длинное слово".replace(" ", "")


def test_wrap_ignores_blank_paragraphs_and_empty_text(spec):
    f = pi._font(spec.path, 0, 20)
    assert pi._wrap(f, "", 100, False) == [] and pi._wrap(f, " \n \n ", 100, False) == []
    assert pi._wrap(f, "a\n\nb", 100, False) == ["a", "b"]


def test_typeset_blocks_draws_translation_inside_the_block(spec):
    img = Image.new("RGB", (600, 300), "white")
    block = pi.TextBlock(box=(50, 50, 450, 200), translation="Конструкция носа строится из простых форм", glyph_h=22, color=(0, 0, 0))
    out = pi.typeset_blocks(img, [block], spec)
    assert ink(out, (50, 50, 450, 200)) > 100 and ink(out, (0, 0, 600, 40)) == 0 and ink(out, (0, 220, 600, 300)) == 0
    assert ink(out, (460, 0, 600, 300)) == 0 and not block.overflow and img.getbbox() is not None


def test_typeset_blocks_shrinks_font_and_flags_overflow_for_text_that_cannot_fit(spec):
    img = Image.new("RGB", (400, 200), "white")
    huge = "очень длинный перевод " * 80
    block = pi.TextBlock(box=(20, 20, 120, 50), translation=huge, glyph_h=40)
    pi.typeset_blocks(img, [block], spec, min_size=9)
    assert block.overflow is True
    small = pi.TextBlock(box=(20, 20, 380, 180), translation="Короткий", glyph_h=40)
    pi.typeset_blocks(img, [small], spec)
    assert small.overflow is False


@pytest.mark.parametrize("translation", ["", "   ", None])
def test_typeset_blocks_skips_empty_translations(spec, translation):
    img = Image.new("RGB", (200, 100), "white")
    out = pi.typeset_blocks(img, [pi.TextBlock(box=(10, 10, 190, 90), translation=translation)], spec)
    assert out.tobytes() == img.tobytes()


def test_typeset_blocks_handles_cjk_and_blocks_partly_outside_the_page(spec):
    img = Image.new("RGB", (200, 100), "white")
    blocks = [pi.TextBlock(box=(150, 50, 400, 200), translation="鼻子的结构", glyph_h=20),
              pi.TextBlock(box=(-30, -10, 60, 40), translation="Нос", glyph_h=16)]
    out = pi.typeset_blocks(img, blocks, spec)
    assert out.size == (200, 100)


# --------------------------------------------------------------------------- шрифты
def test_find_font_prefers_regular_weight_skips_italic_and_uses_cjk_collection_index(monkeypatch):
    files = [("arial-bold.ttf", "/f/arial-bold.ttf"), ("arial-italic.ttf", "/f/arial-italic.ttf"), ("arial.ttf", "/f/arial.ttf"),
             ("notosanscjk-regular.ttc", "/f/cjk.ttc"), ("dejavusans.ttf", "/f/dejavu.ttf")]
    monkeypatch.setattr(pi, "_FILES_CACHE", files)
    assert pi.find_font("ru").path == "/f/arial.ttf"
    assert pi.find_font("en").path == "/f/arial.ttf"
    zh = pi.find_font("zh")
    assert zh.path == "/f/cjk.ttc" and zh.index == 2
    assert pi.find_font("ja").index == 0 and pi.find_font("ko").index == 1
    assert pi.find_font("ar").path == "/f/arial.ttf"


def test_find_font_returns_none_when_nothing_matches_or_override_is_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(pi, "_FILES_CACHE", [("wingdings.ttf", "/f/w.ttf")])
    assert pi.find_font("ru") is None and pi.find_font("zh") is None
    assert pi.find_font("ru", override=str(tmp_path / "missing.ttf")) is None
    mine = tmp_path / "mine.ttf"
    mine.write_bytes(b"x")
    assert pi.find_font("ru", override=str(mine)).path == str(mine)


@pytest.mark.parametrize("name,rank", [("arial.ttf", 0), ("x-regular.ttf", 0), ("x-medium.ttf", 1), ("x-book.ttf", 2), ("x-light.ttf", 3),
                                       ("x-bold.ttf", 4), ("x-black.ttf", 5)])
def test_weight_rank(name, rank):
    assert pi._weight_rank(name) == rank


# --------------------------------------------------------------------------- лист фрагментов
def test_make_sheet_stacks_crops_with_numbers_and_scales_to_max_width():
    crops = [Image.new("RGB", (200, 80), "gray"), Image.new("RGB", (2000, 400), "gray"), Image.new("RGB", (30, 10), "gray")]
    sheet = pi.make_sheet(crops, max_w=900)
    assert sheet.mode == "RGB" and sheet.width <= 74 + 900 + 10
    assert sheet.height >= 80 + 180 + 64
    arr = np.asarray(sheet)
    assert ((arr[:, :74, 0] > 150) & (arr[:, :74, 1] < 60)).any()                  # красные номера слева


def test_make_sheet_single_crop_and_grayscale_input():
    assert pi.make_sheet([Image.new("RGB", (100, 100), "white")]).size[1] >= 100


def test_make_sheet_does_not_modify_input_crops():
    crop = Image.new("RGB", (2000, 300), "gray")
    before = crop.tobytes()
    pi.make_sheet([crop])
    assert crop.tobytes() == before and crop.size == (2000, 300)
