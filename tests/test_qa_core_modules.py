# -*- coding: utf-8 -*-
"""QA: чистые модули — taxonomy, langs, imagestats (F-09, B-04, N-04, C-01-данные)."""
from __future__ import annotations

import json

import pytest
from PIL import Image, ImageDraw

import imagestats
import langs
import taxonomy as tx


# --------------------------------------------------------------------------- целостность справочников
def test_taxonomy_tables_are_consistent():
    assert set(tx.SUBJECT_DOMAIN) == set(tx.SUBJECTS)
    assert "other" in tx.SUBJECTS and "other" in tx.TOPICS and "other" in tx.KINDS
    assert set(tx.OLD_KIND_MAP.values()) <= set(tx.KINDS)
    assert {k for k, _ in tx._SUBJECT_RE} <= set(tx.SUBJECTS)
    assert {k for k, _ in tx._TOPIC_RE} <= set(tx.TOPICS)
    assert {k for k, _ in tx._EXPR_RE} <= set(tx.EXPRESSIONS)
    assert all(isinstance(v, str) and v for v in {**tx.SUBJECTS, **tx.TOPICS, **tx.KINDS, **tx.MEDIUMS}.values())
    assert set(tx.SUBJECT_DOMAIN.values()) <= set(tx.DOMAINS) | {"other"}


def test_taxonomy_for_js_is_json_serializable_and_has_every_key():
    data = tx.taxonomy_for_js()
    json.dumps(data, ensure_ascii=False)
    text = json.dumps(data, ensure_ascii=False)
    for key in list(tx.SUBJECTS) + list(tx.TOPICS) + list(tx.KINDS):
        assert key in text, key


@pytest.mark.parametrize("level", [1, 2, 3])
def test_reference_schema_is_valid_json_schema_for_every_level(level):
    schema = tx.reference_schema(level)
    json.dumps(schema)
    assert schema["type"] == "object" and set(schema["required"]) <= set(schema["properties"])
    assert schema["properties"]["subject"]["enum"] == list(tx.SUBJECTS) or set(schema["properties"]["subject"]["enum"]) == set(tx.SUBJECTS)


def test_reference_schema_grows_with_level():
    sizes = [len(tx.reference_schema(n)["properties"]) for n in (1, 2, 3)]
    assert sizes == sorted(sizes) and sizes[0] < sizes[-1]


def test_help_strings_mention_every_key():
    for fn, table in ((tx.subjects_help, tx.SUBJECTS), (tx.topics_help, tx.TOPICS), (tx.kinds_help, tx.KINDS), (tx.mediums_help, tx.MEDIUMS)):
        text = fn()
        assert all(k in text for k in table), fn.__name__


# --------------------------------------------------------------------------- normalize
def test_normalize_empty_dict_yields_safe_defaults():
    n = tx.normalize({})
    assert (n["subject"], n["topic"], n["kind"], n["medium"]) == ("other", "other", "other", "unknown")
    assert n["difficulty"] is None and n["usable"] == 1 and n["confidence"] == 0.5 and n["book_note"] is None


def test_normalize_accepts_synonyms_case_separators_and_old_body_part_key():
    n = tx.normalize({"body_part": "NOSE", "topics": "Proportions; gesture|other", "kind": "Diagram", "medium": " Ink "})
    assert (n["subject"], n["topics"], n["kind"], n["medium"]) == ("nose", ["proportions", "gesture"], "diagram", "ink")
    assert n["domain"] == tx.SUBJECT_DOMAIN["nose"]


def test_normalize_also_shows_is_deduplicated_limited_and_never_contains_main_subject():
    n = tx.normalize({"subject": "nose", "also_shows": ["eyes", "nose", "eyes", "mouth", "hands"]})
    assert n["also_shows"] == ["eyes", "mouth"]


def test_normalize_promotes_first_also_shows_when_subject_is_other():
    n = tx.normalize({"subject": "other", "also_shows": ["hands", "eyes"]})
    assert n["subject"] == "hands" and n["also_shows"] == ["eyes"]


def test_normalize_face_expression_always_gets_expression_topic():
    n = tx.normalize({"subject": "face_expression", "topics": ["proportions"]})
    assert n["topics"][0] == "expression" and len(n["topics"]) <= 3


@pytest.mark.parametrize("value,expected", [(0, 1), (1, 1), (2, 2), (3, 3), (9, 3), (-1, 1), ("2", 2), ("hard", None), ([], None), (None, None), ("", None)])
def test_normalize_difficulty_is_bounded_1_3_or_none(value, expected):
    assert tx.normalize({"difficulty": value})["difficulty"] == expected


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), 10 ** 400, float("nan")])
def test_normalize_survives_non_finite_difficulty(value):
    # ответ модели может содержать 1e999 → inf; разметка не должна падать на одной такой картинке
    assert tx.normalize({"difficulty": value})["difficulty"] in (None, 1, 3)


@pytest.mark.parametrize("value,expected", [(0.9, 0.9), ("0.4", 0.4), (5, 1.0), (-2, 0.0), ("abc", 0.5), (None, 0.5), (float("nan"), 0.0), (float("inf"), 1.0)])
def test_normalize_confidence_is_clamped(value, expected):
    got = tx.normalize({"confidence": value})["confidence"]
    assert 0.0 <= got <= 1.0 and got == pytest.approx(expected)


@pytest.mark.parametrize("value,expected", [("false", 0), ("нет", 0), ("0", 0), ("да", 1), ("yes", 1), ("maybe", 1), (None, 1), (0, 0), ([], 0), (True, 1)])
def test_normalize_usable_parsing(value, expected):
    assert tx.normalize({"usable": value})["usable"] == expected


def test_normalize_decorative_and_page_text_are_never_usable():
    assert tx.normalize({"kind": "decorative", "usable": True})["usable"] == 0
    assert tx.normalize({"kind": "page_text", "usable": "yes"})["usable"] == 0


def test_normalize_keywords_are_cleaned_deduplicated_and_capped():
    n = tx.normalize({"keywords": ["Нос!", "нос", "a", "x" * 40, "кисть-руки", "w1", "w2", "w3", "w4", "w5", "w6", 5, None, {"a": 1}]})
    assert n["keywords"][:2] == ["нос", "кисть-руки"] and len(n["keywords"]) <= 6 and all(1 < len(w) <= 32 for w in n["keywords"])


def test_normalize_text_fields_are_stripped_and_truncated():
    n = tx.normalize({"description": " " + "д" * 1000, "instruction": "i" * 1000, "book_note": "n" * 1000})
    assert len(n["description"]) == 300 and len(n["instruction"]) == 300 and len(n["book_note"]) == 400


def test_normalize_expressions_drop_neutral_when_other_present_and_cap_at_three():
    n = tx.normalize({"expressions": ["neutral", "fear", "anger", "joy", "contempt"]})
    assert "neutral" not in n["expressions"] and len(n["expressions"]) == 3
    assert tx.normalize({"expressions": ["neutral"]})["expressions"] == ["neutral"]


@pytest.mark.parametrize("weird", [{"subject": ["nose"]}, {"subject": {"a": 1}}, {"topics": {"a": 1}}, {"keywords": 5}, {"expressions": 3.5}, {"also_shows": None}])
def test_normalize_tolerates_wrong_json_types(weird):
    n = tx.normalize(weird)
    assert n["subject"] in tx.SUBJECTS and n["kind"] in tx.KINDS


# --------------------------------------------------------------------------- эвристики
@pytest.mark.parametrize("caption,subject", [
    ("Рисуем нос: пропорции носа", "nose"), ("Anatomy of the hand and fingers", "hands"), ("Lips and mouth", "mouth"),
])
def test_guess_tags_recognises_obvious_subjects(caption, subject):
    g = tx.guess_tags(caption, "", "")
    assert g["subject"] == subject and g["domain"] == tx.SUBJECT_DOMAIN[subject] and g["confidence"] == 0.3


@pytest.mark.parametrize("args", [("", "", ""), (None, None, None), ("ABC xyz 123", "", ""), ("😀" * 50, "", "")])
def test_guess_tags_gives_low_confidence_other_for_unknown_text(args):
    g = tx.guess_tags(*args)
    assert g["subject"] == "other" and g["confidence"] == 0.1 and g["expressions"] == []


def test_guess_tags_handles_very_long_context_quickly():
    import time
    t0 = time.time()
    tx.guess_tags("caption", "section", "слово " * 200_000)
    assert time.time() - t0 < 2.0


def test_guess_expressions_counts_caption_heavier_than_context_and_limits_to_two():
    assert tx.guess_expressions("The face shows fear and surprise") == ["fear", "surprise"]
    assert len(tx.guess_expressions("fear anger joy sadness disgust surprise contempt")) <= 2
    assert tx.guess_expressions("", "") == [] and tx.guess_expressions(None, None) == []
    assert tx.guess_expressions("fear", "joy joy joy joy") == ["joy", "fear"]      # вес подписи 3, контекста 1: 4 > 3
    assert tx.guess_expressions("fear fear", "joy joy joy joy") == ["fear", "joy"]  # 6 > 4


def test_key_kind_and_label_of():
    assert tx.key_kind("nose") == "subject" and tx.key_kind("gesture") == "topic"
    assert tx.key_kind("other") is None and tx.key_kind("zzz") is None and tx.key_kind("") is None
    assert tx.label_of("nose") == "Нос" and tx.label_of("zzz") == "zzz"


def test_description_conflict_detects_cross_domain_and_cross_region_mismatches():
    assert tx.description_conflict("a mountain landscape with trees", "nose") is True
    assert tx.description_conflict("Рисунок руки и пальцев", "nose") is True
    assert tx.description_conflict("Нос в профиль", "nose") is False
    assert tx.description_conflict("", "nose") is False and tx.description_conflict("anything", "other") is False


def test_all_domains_dedupes_and_keeps_main_first():
    assert tx.all_domains("nose", ["hands", "unknown_subject"]) == ["figure"]
    assert tx.all_domains("unknown") == []


# --------------------------------------------------------------------------- langs
@pytest.mark.parametrize("value,expected", [
    ("zh", ("zh", "Simplified Chinese")), ("ZH", ("zh", "Simplified Chinese")), ("Chinese", ("zh", "Simplified Chinese")),
    ("русский", ("ru", "Russian")), ("ru", ("ru", "Russian")), (None, ("ru", "Russian")), ("", ("ru", "Russian")),
    ("PT-BR", ("pt-br", "PT-BR")), ("Klingon!!", ("klingon", "Klingon!!")),
])
def test_langs_resolve(value, expected):
    assert langs.resolve(value) == expected


def test_langs_resolve_whitespace_only_falls_back_to_default_language():
    assert langs.resolve("   ") == ("ru", "Russian")


@pytest.mark.parametrize("value", ["../../etc", "a/b\\c", "x" * 100, "!!!", "ru\x00"])
def test_langs_resolve_code_is_safe_for_use_in_paths(value):
    code, _ = langs.resolve(value)
    assert code and len(code) <= 12 and "/" not in code and "\\" not in code and ".." not in code and "\x00" not in code


@pytest.mark.parametrize("text,code,expected", [
    ("Привет, мир! Это обычный русский текст.", "ru", True), ("Hello world this is English", "ru", False),
    ("你好，世界。这是中文文本。", "ru", False), ("你好，世界。这是中文文本。", "zh", True),
    ("Hello world this is English", "zh", False), ("안녕하세요 세계입니다", "ko", True), ("こんにちは世界です", "ja", True),
    ("Hello world", "en", True), ("Привет мир, как дела", "en", False), ("你好世界", "en", False),
    ("", "ru", True), ("123 !!!", "zh", True), ("ab", "zh", True), (None, "ru", True), ("Hello", None, True),
])
def test_script_ok(text, code, expected):
    assert langs.script_ok(text, code) is expected


def test_script_ok_mixed_text_uses_threshold_not_exact_match():
    assert langs.script_ok("Нос (nose) и глаз (eye) на рисунке: пропорции лица", "ru") is True
    assert langs.script_ok("这是中文 " + "Привет " * 3, "ru") is False


# --------------------------------------------------------------------------- imagestats
def _solid(color, size=(40, 40), mode="RGB"):
    return Image.new(mode, size, color)


def _gradient(size=(64, 64), vertical=False):
    im = Image.new("L", size)
    px = im.load()
    for x in range(size[0]):
        for y in range(size[1]):
            px[x, y] = int(255 * ((y / size[1]) if vertical else (x / size[0])))
    return im


def _scene():
    im = Image.new("RGB", (128, 96), (230, 230, 230))
    d = ImageDraw.Draw(im)
    d.ellipse((20, 15, 80, 75), fill=(20, 20, 20))
    d.rectangle((90, 10, 120, 40), fill=(200, 200, 200))
    d.line((0, 90, 128, 50), fill=(0, 0, 0), width=4)
    return im


def test_dhash_is_deterministic_16_hex_chars_and_resize_robust():
    a, b = imagestats.dhash(_scene()), imagestats.dhash(_scene())
    assert a == b and len(a) == 16 and int(a, 16) >= 0
    small = _scene().resize((64, 48), Image.LANCZOS)
    assert imagestats.hamming(a, imagestats.dhash(small)) <= 6


def test_dhash_differs_for_different_images_and_ignores_mode():
    assert imagestats.hamming(imagestats.dhash(_scene()), imagestats.dhash(_gradient())) > 8
    rgba = _scene().convert("RGBA")
    assert imagestats.dhash(rgba) == imagestats.dhash(_scene())


@pytest.mark.parametrize("size", [(1, 1), (2, 1), (1, 300), (3000, 2)])
def test_dhash_and_stats_work_on_extreme_sizes(size):
    im = _solid((120, 40, 10), size)
    assert len(imagestats.dhash(im)) == 16
    st = imagestats.image_stats(im)
    assert set(st) == {"palette", "is_color", "hue", "temperature", "lightness", "phash"}


@pytest.mark.parametrize("a,b,expected", [
    ("0000000000000000", "ffffffffffffffff", 64), ("0000000000000000", "0000000000000001", 1), ("ff", "ff", 0),
    ("0X10", "0x01", 2), ("", "", 64), (None, "00", 64), ("zz", "00", 64), ("00", 5, 64),
])
def test_hamming(a, b, expected):
    assert imagestats.hamming(a, b) == expected


def test_hamming_is_symmetric_and_obeys_triangle_inequality():
    import random
    rnd = random.Random(7)
    hs = [f"{rnd.getrandbits(64):016x}" for _ in range(30)]
    for a in hs:
        for b in hs:
            assert imagestats.hamming(a, b) == imagestats.hamming(b, a)
    for a, b, c in zip(hs, hs[1:], hs[2:]):
        assert imagestats.hamming(a, c) <= imagestats.hamming(a, b) + imagestats.hamming(b, c)


@pytest.mark.parametrize("deg,family", [(0, "red"), (14.9, "red"), (15, "orange"), (60, "yellow"), (120, "green"), (180, "cyan"),
                                        (220, "blue"), (280, "purple"), (330, "magenta"), (345, "red"), (360, "red"), (-10, "red"), (725, "red")])
def test_hue_family_boundaries_and_wraparound(deg, family):
    assert imagestats.hue_family(deg) == family


@pytest.mark.parametrize("color,hue,temp", [((220, 30, 30), "red", "warm"), ((30, 60, 220), "blue", "cool")])
def test_image_stats_detects_hue_and_temperature_of_saturated_images(color, hue, temp):
    st = imagestats.image_stats(_solid(color))
    assert (st["is_color"], st["hue"], st["temperature"]) == (1, hue, temp)
    assert st["palette"][0][0].startswith("#") and 0 < st["palette"][0][1] <= 1


def test_image_stats_grayscale_is_neutral_and_lightness_levels():
    dark, mid, light = (imagestats.image_stats(_solid((v, v, v)))["lightness"] for v in (20, 128, 235))
    assert (dark, mid, light) == ("dark", "mid", "light")
    st = imagestats.image_stats(_solid((128, 128, 128)))
    assert (st["is_color"], st["hue"], st["temperature"]) == (0, "neutral", "neutral")


def test_image_stats_palette_is_limited_and_shares_sum_to_at_most_one():
    st = imagestats.image_stats(_scene(), n_colors=3)
    assert 1 <= len(st["palette"]) <= 3 and sum(s for _, s in st["palette"]) <= 1.001


@pytest.mark.parametrize("mode", ["L", "LA", "P", "RGBA", "CMYK", "1"])
def test_image_stats_accepts_all_common_pillow_modes(mode):
    im = Image.new("RGB", (32, 32), (200, 60, 60)).convert(mode)
    assert imagestats.image_stats(im)["phash"]


def test_image_stats_does_not_modify_the_input_image():
    im = _scene()
    before = im.tobytes()
    imagestats.image_stats(im)
    assert im.tobytes() == before and im.size == (128, 96)
