# -*- coding: utf-8 -*-
"""Словарь тегов Prism Practice: многогранная разметка картинок из книг по рисованию и живописи.

Вместо одного списка «частей тела» у каждой картинки несколько независимых признаков:

  subject   — ГЛАВНЫЙ предмет (голова, пейзаж, здание, куб, цветовой круг…); у каждого предмета есть
              «область» (domain): человек, животные, природа, архитектура, предметы, сцены, теория;
  also_shows— до двух дополнительных предметов (пейзаж с человеком: subject=landscape, also_shows=[full_body]);
  topics    — чему учит картинка (пропорции, композиция, перспектива, цвет, свет…), до 3 штук;
  kind      — тип изображения (схема, этюд, законченная работа, фото-референс…);
  medium    — чем выполнено (карандаш, акварель, цифра…);
  keywords  — свободные слова для поиска (закат, силуэт, тёплая палитра…).

Ключи (английские) хранятся в базе и в схеме ответа модели, русские подписи — для интерфейса и отчёта.
Чтобы добавить новую категорию, достаточно дописать строку в нужный список ниже.
"""
from __future__ import annotations

import re

TAXONOMY_VERSION = 2   # увеличивайте при несовместимых изменениях: старая разметка будет предложена к обновлению

# ------------------------------------------------------------------ области
DOMAINS = {
    "figure": "Человек",
    "animal": "Животные",
    "nature": "Природа и пейзаж",
    "architecture": "Архитектура и город",
    "object": "Предметы и техника",
    "scene": "Сцены и сюжеты",
    "theory": "Теория и схемы",
    "other": "Другое",
}

# ----------------------------------------------------------------- предметы
# (ключ, область, подпись). Порядок = порядок в отчёте и в подсказке модели.
_SUBJECTS = [
    ("head", "figure", "Голова"),
    ("face", "figure", "Лицо"),
    ("face_expression", "figure", "Выражения лица (эмоции)"),
    ("eyes", "figure", "Глаза"),
    ("nose", "figure", "Нос"),
    ("mouth", "figure", "Губы и рот"),
    ("ears", "figure", "Уши"),
    ("hair", "figure", "Волосы"),
    ("neck", "figure", "Шея"),
    ("shoulders", "figure", "Плечи"),
    ("torso", "figure", "Торс"),
    ("arms", "figure", "Руки (плечо, предплечье)"),
    ("hands", "figure", "Кисти и пальцы"),
    ("hips", "figure", "Таз"),
    ("legs", "figure", "Ноги"),
    ("feet", "figure", "Стопы"),
    ("full_body", "figure", "Фигура целиком"),
    ("figure_group", "figure", "Несколько фигур, толпа"),
    ("clothing", "figure", "Одежда и складки"),
    ("animal", "animal", "Животное"),
    ("bird", "animal", "Птица"),
    ("creature", "animal", "Существо (фэнтези, динозавр)"),
    ("landscape", "nature", "Пейзаж"),
    ("mountains_rocks", "nature", "Горы и камни"),
    ("trees_plants", "nature", "Деревья и растения"),
    ("water", "nature", "Вода"),
    ("sky_clouds", "nature", "Небо и облака"),
    ("building", "architecture", "Здание"),
    ("interior", "architecture", "Интерьер"),
    ("cityscape", "architecture", "Город и улица"),
    ("still_life", "object", "Натюрморт"),
    ("object", "object", "Предмет"),
    ("vehicle", "object", "Транспорт"),
    ("scene", "scene", "Сцена: персонажи в окружении"),
    ("basic_forms", "theory", "Базовые формы (куб, шар, квадрат…)"),
    ("color_chart", "theory", "Цветовой круг, палитра, образцы"),
    ("value_scale", "theory", "Тональная шкала"),
    ("perspective_grid", "theory", "Схема перспективы"),
    ("composition_diagram", "theory", "Схема композиции"),
    ("texture_pattern", "theory", "Текстура, узор, штриховка"),
    ("tools_materials", "theory", "Инструменты и материалы"),
    ("other", "other", "Другое"),
]
SUBJECTS = {k: label for k, _, label in _SUBJECTS}
SUBJECT_DOMAIN = {k: d for k, d, _ in _SUBJECTS}
BODY_PARTS = {k: v for k, v in SUBJECTS.items() if SUBJECT_DOMAIN[k] == "figure"}   # для совместимости

# ------------------------------------------------------------------- темы
# (ключ, группа, подпись) — «чему учит картинка».
_TOPICS = [
    ("gesture", "Рисунок и форма", "Жест и динамика"),
    ("proportions", "Рисунок и форма", "Пропорции"),
    ("construction", "Рисунок и форма", "Конструкция"),
    ("surface_form", "Рисунок и форма", "Форма и объём"),
    ("contour_line", "Рисунок и форма", "Линия и контур"),
    ("silhouette", "Рисунок и форма", "Силуэт и пятно"),
    ("foreshortening", "Рисунок и форма", "Ракурс"),
    ("drapery", "Рисунок и форма", "Складки ткани"),
    ("bones", "Анатомия", "Кости"),
    ("muscles", "Анатомия", "Мышцы"),
    ("perspective", "Пространство", "Перспектива"),
    ("depth_space", "Пространство", "Глубина и планы"),
    ("composition", "Пространство", "Композиция"),
    ("light_shadow", "Свет и цвет", "Свет и тень"),
    ("values", "Свет и цвет", "Тональные отношения"),
    ("color_theory", "Свет и цвет", "Цвет: теория и гармония"),
    ("color_mixing", "Свет и цвет", "Цвет: смешение и палитра"),
    ("expression", "Выразительность", "Мимика и эмоции"),
    ("character_design", "Выразительность", "Дизайн персонажа"),
    ("storytelling", "Выразительность", "Сюжет и настроение"),
    ("texture", "Техника", "Фактура и материалы"),
    ("technique", "Техника", "Приёмы и техника"),
    ("other", "Другое", "Другое"),
]
TOPICS = {k: label for k, _, label in _TOPICS}
TOPIC_GROUP = {k: g for k, g, _ in _TOPICS}

KINDS = {
    "diagram": "Схема / диаграмма",
    "step_by_step": "Поэтапное построение",
    "study_sketch": "Набросок / этюд",
    "finished_artwork": "Законченная работа",
    "photo_reference": "Фото-референс",
    "exercise": "Упражнение / задание",
    "page_text": "Страница с текстом",
    "decorative": "Декор / не референс",
    "other": "Другое",
}

MEDIUMS = {
    "pencil": "Графит, карандаш",
    "ink": "Тушь, перо, линер",
    "charcoal": "Уголь, сангина",
    "marker": "Маркер",
    "watercolor": "Акварель, гуашь",
    "oil_acrylic": "Масло, акрил",
    "pastel": "Пастель, мелки",
    "digital": "Цифровая графика",
    "photo": "Фотография",
    "mixed": "Смешанная техника",
    "unknown": "Не определить",
}

# Выражения лица / эмоции (можно указать до трёх на картинку; по ним работает отдельный поиск в отчёте)
EXPRESSIONS = {
    "neutral": "Нейтральное",
    "joy": "Радость, улыбка",
    "laughter": "Смех",
    "sadness": "Грусть, печаль",
    "crying": "Плач",
    "anger": "Гнев, злость",
    "fear": "Страх, испуг",
    "surprise": "Удивление",
    "disgust": "Отвращение",
    "contempt": "Презрение",
    "pain": "Боль, страдание",
    "embarrassment": "Смущение, стыд",
    "determination": "Решимость",
    "doubt": "Сомнение, подозрение",
    "tenderness": "Нежность",
    "tiredness": "Усталость, скука",
    "smirk": "Усмешка, хитрость",
}

# Части «головы» — для них отдельно проверяется, есть ли на картинке эмоции
HEAD_REGION = ("head", "face", "face_expression", "eyes", "nose", "mouth", "ears", "hair", "neck")

# Английские подписи. В английском и китайском отчёте теги всегда показываются по-английски.
_EN_DOMAINS = {
    "figure": "Human figure", "animal": "Animals", "nature": "Nature & landscape",
    "architecture": "Architecture & city", "object": "Objects & vehicles", "scene": "Scenes & stories",
    "theory": "Theory & diagrams", "other": "Other",
}
_EN_SUBJECTS = {
    "head": "Head", "face": "Face", "face_expression": "Facial expressions", "eyes": "Eyes", "nose": "Nose",
    "mouth": "Lips & mouth", "ears": "Ears", "hair": "Hair", "neck": "Neck", "shoulders": "Shoulders",
    "torso": "Torso", "arms": "Arms", "hands": "Hands & fingers", "hips": "Hips & pelvis", "legs": "Legs",
    "feet": "Feet", "full_body": "Full figure", "figure_group": "Groups & crowds", "clothing": "Clothing & folds",
    "animal": "Animal", "bird": "Bird", "creature": "Creature (fantasy, dinosaur)",
    "landscape": "Landscape", "mountains_rocks": "Mountains & rocks", "trees_plants": "Trees & plants",
    "water": "Water", "sky_clouds": "Sky & clouds", "building": "Building", "interior": "Interior",
    "cityscape": "City & street", "still_life": "Still life", "object": "Object", "vehicle": "Vehicle",
    "scene": "Scene: characters in an environment", "basic_forms": "Basic forms (cube, sphere, square…)",
    "color_chart": "Color wheel, palette, swatches", "value_scale": "Value scale",
    "perspective_grid": "Perspective diagram", "composition_diagram": "Composition diagram",
    "texture_pattern": "Texture, pattern, hatching", "tools_materials": "Tools & materials", "other": "Other",
}
_EN_TOPICS = {
    "gesture": "Gesture & movement", "proportions": "Proportions", "construction": "Construction",
    "surface_form": "Form & volume", "contour_line": "Line & contour", "silhouette": "Silhouette & shape",
    "foreshortening": "Foreshortening", "drapery": "Drapery & folds", "bones": "Bones", "muscles": "Muscles",
    "perspective": "Perspective", "depth_space": "Depth & planes", "composition": "Composition",
    "light_shadow": "Light & shadow", "values": "Values (tonal)", "color_theory": "Color theory & harmony",
    "color_mixing": "Color mixing & palette", "expression": "Facial expression", "character_design": "Character design",
    "storytelling": "Story & mood", "texture": "Texture & materials", "technique": "Technique", "other": "Other",
}
_EN_TOPIC_GROUPS = {
    "Рисунок и форма": "Drawing & form", "Анатомия": "Anatomy", "Пространство": "Space",
    "Свет и цвет": "Light & color", "Выразительность": "Expression", "Техника": "Technique", "Другое": "Other",
}
_EN_KINDS = {
    "diagram": "Diagram", "step_by_step": "Step-by-step", "study_sketch": "Study / sketch",
    "finished_artwork": "Finished artwork", "photo_reference": "Photo reference", "exercise": "Exercise",
    "page_text": "Text page", "decorative": "Decorative / not a reference", "other": "Other",
}
_EN_MEDIUMS = {
    "pencil": "Graphite, pencil", "ink": "Ink, pen, liner", "charcoal": "Charcoal, sanguine", "marker": "Marker",
    "watercolor": "Watercolor, gouache", "oil_acrylic": "Oil, acrylic", "pastel": "Pastel, crayon",
    "digital": "Digital", "photo": "Photograph", "mixed": "Mixed media", "unknown": "Unknown",
}
_EN_EXPRESSIONS = {
    "neutral": "Neutral", "joy": "Joy, smile", "laughter": "Laughter", "sadness": "Sadness", "crying": "Crying",
    "anger": "Anger", "fear": "Fear", "surprise": "Surprise", "disgust": "Disgust", "contempt": "Contempt",
    "pain": "Pain, suffering", "embarrassment": "Embarrassment", "determination": "Determination",
    "doubt": "Doubt, suspicion", "tenderness": "Tenderness", "tiredness": "Tiredness, boredom",
    "smirk": "Smirk, mischief",
}

# Китайские подписи для интерфейса при выборе 中文 (упрощённый китайский).
_ZH_DOMAINS = {
    "figure": "人物", "animal": "动物", "nature": "自然与风景", "architecture": "建筑与城市",
    "object": "物品与交通工具", "scene": "场景与故事", "theory": "绘画理论与示意图", "other": "其他",
}
_ZH_SUBJECTS = {
    "head": "头部", "face": "面部", "face_expression": "面部表情", "eyes": "眼睛", "nose": "鼻子",
    "mouth": "嘴唇与嘴部", "ears": "耳朵", "hair": "头发", "neck": "颈部", "shoulders": "肩部",
    "torso": "躯干", "arms": "手臂", "hands": "手与手指", "hips": "髋部与骨盆", "legs": "腿部",
    "feet": "脚部", "full_body": "全身", "figure_group": "群像与人群", "clothing": "服装与褶皱",
    "animal": "动物", "bird": "鸟类", "creature": "奇幻生物与恐龙", "landscape": "风景",
    "mountains_rocks": "山脉与岩石", "trees_plants": "树木与植物", "water": "水体", "sky_clouds": "天空与云彩",
    "building": "建筑", "interior": "室内空间", "cityscape": "城市与街道", "still_life": "静物",
    "object": "物品", "vehicle": "交通工具", "scene": "环境中的人物场景", "basic_forms": "基础几何形体",
    "color_chart": "色环、调色板与色样", "value_scale": "明度阶调", "perspective_grid": "透视示意图",
    "composition_diagram": "构图示意图", "texture_pattern": "纹理、图案与排线", "tools_materials": "工具与材料",
    "other": "其他",
}
_ZH_TOPICS = {
    "gesture": "动态与动作", "proportions": "比例", "construction": "结构与构造", "surface_form": "形体与体积",
    "contour_line": "线条与轮廓", "silhouette": "剪影与形状", "foreshortening": "缩短法与透视变形",
    "drapery": "衣褶", "bones": "骨骼", "muscles": "肌肉", "perspective": "透视", "depth_space": "空间深度与层次",
    "composition": "构图", "light_shadow": "光与影", "values": "明暗关系", "color_theory": "色彩理论与和谐",
    "color_mixing": "色彩混合与调色", "expression": "表情与情绪", "character_design": "角色设计",
    "storytelling": "故事与氛围", "texture": "质感与材料", "technique": "绘画技法", "other": "其他",
}
_ZH_TOPIC_GROUPS = {
    "Рисунок и форма": "绘画与形体", "Анатомия": "解剖学", "Пространство": "空间",
    "Свет и цвет": "光与色彩", "Выразительность": "表现力", "Техника": "技法", "Другое": "其他",
}
_ZH_KINDS = {
    "diagram": "示意图", "step_by_step": "分步骤绘制", "study_sketch": "习作与速写",
    "finished_artwork": "完成作品", "photo_reference": "照片参考", "exercise": "练习与作业",
    "page_text": "文字页面", "decorative": "装饰图（非参考素材）", "other": "其他",
}
_ZH_MEDIUMS = {
    "pencil": "石墨与铅笔", "ink": "墨水、钢笔与针管笔", "charcoal": "木炭与红粉笔", "marker": "马克笔",
    "watercolor": "水彩与水粉", "oil_acrylic": "油画与丙烯", "pastel": "粉彩与彩粉笔",
    "digital": "数字绘画", "photo": "摄影", "mixed": "综合材料", "unknown": "无法判断",
}
_ZH_EXPRESSIONS = {
    "neutral": "中性", "joy": "喜悦与微笑", "laughter": "大笑", "sadness": "悲伤", "crying": "哭泣",
    "anger": "愤怒", "fear": "恐惧", "surprise": "惊讶", "disgust": "厌恶", "contempt": "轻蔑",
    "pain": "痛苦", "embarrassment": "尴尬", "determination": "坚定", "doubt": "怀疑",
    "tenderness": "温柔", "tiredness": "疲倦与厌倦", "smirk": "得意的坏笑",
}

_EXPR_SYN = {
    "happiness": "joy", "happy": "joy", "smile": "joy", "smiling": "joy", "laugh": "laughter", "sad": "sadness",
    "cry": "crying", "tears": "crying", "angry": "anger", "rage": "anger", "afraid": "fear", "scared": "fear",
    "terror": "fear", "shock": "surprise", "surprised": "surprise", "disdain": "contempt", "scorn": "contempt",
    "shame": "embarrassment", "shy": "embarrassment", "resolve": "determination", "suspicion": "doubt",
    "suspicious": "doubt", "love": "tenderness", "affection": "tenderness", "tired": "tiredness",
    "bored": "tiredness", "boredom": "tiredness", "calm": "neutral", "serious": "neutral", "smug": "smirk",
    "mischief": "smirk", "disgusted": "disgust", "pained": "pain", "suffering": "pain",
}

# Уровни анализа: какие поля просим у модели. Чем меньше полей, тем меньше токенов в ответе и тем быстрее.
# 1 — быстро (только категории), 2 — средне (+ техника, сложность, короткое описание, слова),
# 3 — полный (+ подробное описание и «на что смотреть»).
LEVEL_FIELDS = {
    1: ["subject", "also_shows", "topics", "expressions", "kind", "usable", "confidence"],
    2: ["description", "subject", "also_shows", "topics", "expressions", "kind", "medium", "difficulty",
        "usable", "keywords", "book_note", "confidence"],
    3: ["description", "subject", "also_shows", "topics", "expressions", "kind", "medium", "difficulty",
        "usable", "keywords", "book_note", "instruction", "confidence"],
}
LEVEL_NAMES = {"fast": 1, "medium": 2, "full": 3}
LEVEL_LABELS = {1: "быстрый", 2: "средний", 3: "полный"}

# Миграция старой разметки (до версии 2)
OLD_KIND_MAP = {"anatomy_diagram": "diagram", "drawing_example": "study_sketch"}

_SUBJECT_SYN = {
    "expression": "face_expression", "expressions": "face_expression", "emotion": "face_expression",
    "emotions": "face_expression", "facial_expression": "face_expression",
    "hand": "hands", "foot": "feet", "leg": "legs", "arm": "arms", "eye": "eyes", "ear": "ears",
    "tree": "trees_plants", "trees": "trees_plants", "plant": "trees_plants", "plants": "trees_plants",
    "flower": "trees_plants", "flowers": "trees_plants", "nature": "landscape", "mountain": "mountains_rocks",
    "mountains": "mountains_rocks", "rocks": "mountains_rocks", "rock": "mountains_rocks",
    "cloud": "sky_clouds", "clouds": "sky_clouds", "sky": "sky_clouds", "sea": "water", "river": "water",
    "architecture": "building", "buildings": "building", "city": "cityscape", "street": "cityscape",
    "portrait": "head", "people": "figure_group", "crowd": "figure_group", "figure": "full_body",
    "body": "full_body", "human": "full_body", "person": "full_body", "animals": "animal",
    "horse": "animal", "dog": "animal", "cat": "animal", "birds": "bird", "dragon": "creature",
    "monster": "creature", "car": "vehicle", "ship": "vehicle", "color_wheel": "color_chart",
    "palette": "color_chart", "colors": "color_chart", "cube": "basic_forms", "sphere": "basic_forms",
    "forms": "basic_forms", "shapes": "basic_forms", "perspective": "perspective_grid",
    "composition": "composition_diagram", "texture": "texture_pattern", "pattern": "texture_pattern",
    "tools": "tools_materials", "materials": "tools_materials",
}
_TOPIC_SYN = {
    "anatomy": "bones", "anatomy_bones": "bones", "anatomy_muscles": "muscles", "pose": "gesture",
    "color": "color_theory", "colour": "color_theory", "colors": "color_theory", "lighting": "light_shadow",
    "light": "light_shadow", "shadow": "light_shadow", "tone": "values", "value": "values",
    "form": "surface_form", "volume": "surface_form", "line": "contour_line", "depth": "depth_space",
}
_KIND_SYN = {"anatomy_diagram": "diagram", "drawing_example": "study_sketch", "sketch": "study_sketch",
             "study": "study_sketch", "artwork": "finished_artwork", "painting": "finished_artwork",
             "photo": "photo_reference", "steps": "step_by_step", "step": "step_by_step", "text": "page_text"}
_MEDIUM_SYN = {"graphite": "pencil", "pen": "ink", "watercolour": "watercolor", "gouache": "watercolor",
               "oil": "oil_acrylic", "acrylic": "oil_acrylic", "digital_art": "digital", "photograph": "photo"}

# ------------------------------------------------- подсказки для промпта модели
def subjects_help() -> str:
    lines = []
    for dkey, dlabel in DOMAINS.items():
        items = "; ".join(f"{k} = {SUBJECTS[k]}" for k, d, _ in _SUBJECTS if d == dkey)
        lines.append(f"  {dlabel}: {items}")
    return "\n".join(lines)


def topics_help() -> str:
    groups: dict[str, list[str]] = {}
    for k, g, label in _TOPICS:
        groups.setdefault(g, []).append(f"{k} = {label}")
    return "\n".join(f"  {g}: " + "; ".join(v) for g, v in groups.items())


def kinds_help() -> str:
    return "; ".join(f"{k} = {v}" for k, v in KINDS.items())


def mediums_help() -> str:
    return "; ".join(f"{k} = {v}" for k, v in MEDIUMS.items())


def taxonomy_for_js() -> dict:
    """Словари подписей для интерфейса и HTML-отчёта: русский, английский и китайский."""
    return {
        "domains": {k: [v, _EN_DOMAINS[k], _ZH_DOMAINS[k]] for k, v in DOMAINS.items()},
        "subjects": {k: [d, label, _EN_SUBJECTS[k], _ZH_SUBJECTS[k]] for k, d, label in _SUBJECTS},
        "topics": {k: [g, label, _EN_TOPICS[k], _ZH_TOPICS[k]] for k, g, label in _TOPICS},
        "groups": {g: [_EN_TOPIC_GROUPS[g], _ZH_TOPIC_GROUPS[g]] for g in _EN_TOPIC_GROUPS},
        "kinds": {k: [v, _EN_KINDS[k], _ZH_KINDS[k]] for k, v in KINDS.items()},
        "mediums": {k: [v, _EN_MEDIUMS[k], _ZH_MEDIUMS[k]] for k, v in MEDIUMS.items()},
        "expressions": {k: [v, _EN_EXPRESSIONS[k], _ZH_EXPRESSIONS[k]] for k, v in EXPRESSIONS.items()},
    }


# ------------------------------------------------ грубая разметка по словам
# Порядок важен: при равном счёте побеждает тот, кто выше в списке.
_SUBJECT_PATTERNS = [
    # --- теория и схемы
    ("basic_forms", r"\bкуб(?:ы|ов|а|ом|у|е|ики)?\b|\bшар(?:ы|ов|а|ом|у|е)?\b|цилиндр\w*|конус\w*|квадрат\w*|"
                    r"\bкруг(?:и|ов|а|ом|у|е)?\b|геометрическ\w*|базов\w+ форм\w*|примитив\w*|"
                    r"\bcubes?\b|\bspheres?\b|\bcylinders?\b|\bcones?\b|\bsquares?\b|\bbasic (?:forms|shapes)\b|\bprimitives?\b"),
    ("color_chart", r"цветов\w+ круг\w*|палитр\w*|колорит\w*|оттенк\w*|образц\w+ цвет\w*|"
                    r"\bswatch\w*|\bcolou?r wheel\b|\bpalette\w*|\bhues?\b"),
    ("value_scale", r"тональн\w+ шкал\w*|\bшкал\w*|градаци\w*|\bvalue scale\b|\bgrays?cale\b|\bgreyscale\b|\bgradients?\b"),
    ("perspective_grid", r"перспектив\w*|горизонт\w*|точк\w+ схода|\bvanishing\b|\bhorizon\b|\bperspective\b"),
    ("composition_diagram", r"композици\w*|кадрирован\w*|правил\w+ трет\w*|золот\w+ сечени\w*|"
                            r"\bcomposition\w*|\bthumbnails?\b"),
    ("texture_pattern", r"текстур\w*|\bузор\w*|орнамент\w*|штриховк\w*|\btexture\w*|\bpatterns?\b|\bhatching\b"),
    ("tools_materials", r"инструмент\w*|\bкарандаш\w*|\bбумаг\w*|мольберт\w*|\bpencils?\b|\bbrush(?:es)?\b|"
                        r"\bpaper\b|\bmaterials?\b|\btools?\b"),
    # --- природа
    ("landscape", r"пейзаж\w*|ландшафт\w*|\blandscapes?\b|\bscenery\b"),
    ("mountains_rocks", r"\bгор(?:а|ы|у|е|ой|ами|ах)\b|горн\w*|\bскал\w*|\bкамн\w*|\bкамень\b|ут[её]с\w*|"
                        r"\bmountains?\b|\brocks?\b|\bcliffs?\b"),
    ("trees_plants", r"дерев\w*|\bдуб\w*|листв\w*|\bкуст\w*|растени\w*|цветок|цветк\w*|цветы|"
                     r"\btrees?\b|\bfoliage\b|\bplants?\b|\bflowers?\b|\bleaves\b"),
    ("water", r"\bвод[аыуеой]\b|\bмор[еяюй]\b|\bрек[аиуе]\b|\bозер\w*|\bволн\w*|отражени\w*|"
              r"\bwater\b|\bsea\b|\briver\b|\bwaves?\b|\breflections?\b|\blake\b"),
    ("sky_clouds", r"\bнеб[оаеу]\b|облак\w*|\bтуч\w*|закат\w*|рассвет\w*|\bsky\b|\bclouds?\b|\bsunset\b|\bsunrise\b"),
    # --- архитектура
    ("building", r"\bздани\w*|\bдом(?:а|у|е|ом|ов)?\b|архитектур\w*|\bхрам\w*|\bзамо[кч]\w*|замк\w*|башн\w*|"
                 r"\bbuildings?\b|\barchitectur\w*|\bcastle\b|\btower\b"),
    ("interior", r"интерьер\w*|\bкомнат\w*|\binterior\b|\broom\b"),
    ("cityscape", r"\bгород(?:а|у|е|ом|ской|ская|ское|ские)?\b|\bулиц\w*|\bcity\b|\bstreet\b|\burban\b|\bcityscape\b"),
    # --- животные
    ("bird", r"птиц\w*|\bbirds?\b"),
    ("creature", r"дракон\w*|монстр\w*|\bсущест\w*|динозавр\w*|\bdragons?\b|\bmonsters?\b|\bcreatures?\b|\bdinosaurs?\b"),
    ("animal", r"животн\w*|\bлошад\w*|\bконь\b|\bкон[яюем]\b|собак\w*|кошк\w*|\bкот(?:а|у|е|ом)?\b|"
               r"\banimals?\b|\bhorses?\b|\bdogs?\b|\bcats?\b|\blions?\b"),
    # --- предметы
    ("still_life", r"натюрморт\w*|\bstill life\b"),
    ("vehicle", r"автомобил\w*|\bмашин[аыуе]\b|корабл\w*|самол[её]т\w*|\bлодк\w*|\bvehicles?\b|\bcars?\b|\bships?\b|\bboats?\b"),
    ("object", r"предмет\w*|\bобъект\w*|бутылк\w*|\bчашк\w*|\bваз[аыуе]\b|\bobjects?\b"),
    # --- сцены
    ("scene", r"\bсцен[аыуе]\b|\bсюжет\w*|\bscene\b"),
    # --- человек (порядок как раньше)
    ("face_expression", r"мимик\w*|эмоци\w*|выражени\w+ лица|\bexpressions?\b|\bemotions?\b"),
    ("hands", r"кист\w*|пальц\w*|ладон\w*|запяст\w*|\bhands?\b|\bfingers?\b|\bpalms?\b|\bwrists?\b"),
    ("feet", r"стоп\w*|ступн\w*|лодыжк\w*|\bfoot\b|\bfeet\b|\btoes?\b|\bankles?\b"),
    ("eyes", r"глаз\w*|\bвек\w*|ресниц\w*|\beyes?\b|\beyelids?\b"),
    ("nose", r"\bнос(?:а|у|ом|е|ы|ов)?\b|ноздр\w*|\bnose\b|\bnostrils?\b"),
    ("mouth", r"\bгуб[аыуе]?\b|\bрот(?:а|у|ом|е)?\b|\bmouth\b|\blips?\b"),
    ("ears", r"\bуш(?:и|ей|ко|ной)\b|\bухо\b|\bears?\b"),
    ("hair", r"волос\w*|причёск\w*|прическ\w*|\bhair\b"),
    ("neck", r"\bше(?:я|и|е|ю|ей)\b|\bneck\b"),
    ("shoulders", r"плеч\w*|\bshoulders?\b"),
    ("arms", r"\bрук(?:а|и|у|е|ой|ами)\b|предплеч\w*|локт\w*|\barms?\b|\belbows?\b|\bforearms?\b"),
    ("hips", r"\bтаз\w*|бедр\w*|ягодиц\w*|\bpelvis\b|\bhips?\b"),
    ("legs", r"\bног(?:а|и|у|е|ой|ами)?\b|голен\w*|колен\w*|\blegs?\b|\bknees?\b|\bthighs?\b"),
    ("torso", r"торс\w*|туловищ\w*|грудн\w*|\bгруд[ьи]\b|\bспин[аыуе]\b|живот\w*|позвоночн\w*|ребр\w*|"
              r"\btorso\b|\bchest\b|\bspine\b|\bribs?\b"),
    ("face", r"\bлиц(?:о|а|у|е|ом)\b|лицев\w*|\bface\b|\bfacial\b"),
    ("head", r"голов\w*|череп\w*|\bhead\b|\bskull\b"),
    ("clothing", r"одежд\w*|складк\w*|драпиров\w*|\bclothing\b|\bdrapery\b|\bfolds?\b"),
    ("figure_group", r"\bтолп\w*|групп\w* люд\w*|нескольк\w* фигур\w*|\bcrowds?\b"),
    ("full_body", r"фигур\w*|\bтел(?:о|а|у|ом)\b|человек\w*|\bлюд(?:и|ей|ям|ьми)\b|персонаж\w*|девушк\w*|мужчин\w*|"
                  r"женщин\w*|ребёнок|ребенок|детей|\bfull body\b|\bfigure\b|\bbody\b|\bpeople\b|\bperson\b|"
                  r"\bwoman\b|\bman\b"),
]

_TOPIC_PATTERNS = [
    ("proportions", r"пропорц\w*|\bканон\w*|\bproportion\w*"),
    ("bones", r"кост\w*|скелет\w*|\bbones?\b|\bskelet\w*"),
    ("muscles", r"мышц\w*|\bmuscl\w*"),
    ("gesture", r"\bжест\w*|\bпоз[аыуе]\b|движени\w*|\bgesture\b|\bpose\b"),
    ("foreshortening", r"ракурс\w*|\bforeshorten\w*"),
    ("construction", r"конструкц\w*|построени\w*|\bconstruct\w*"),
    ("perspective", r"перспектив\w*|горизонт\w*|точк\w+ схода|\bvanishing\b|\bperspective\b"),
    ("composition", r"композици\w*|кадрирован\w*|\bcomposition\w*|\bthumbnails?\b"),
    ("depth_space", r"глубин\w*|\bпередн\w+ план\w*|\bдальн\w+ план\w*|атмосферн\w*|\bdepth\b|\batmospheric\b|"
                    r"\bforeground\b|\bbackground\b"),
    ("light_shadow", r"\bсвет\w*|\bтен[ьи]\w*|\blight\w*|\bshadow\w*|\bshading\b"),
    ("values", r"тональн\w*|\bтон(?:а|у|е|ом|ов|ы)?\b|полутон\w*|градаци\w*|\bvalues?\b|\btonal\b"),
    ("color_theory", r"\bцвет(?:а|у|е|ом|ов|ы|ов)?\b|цветов\w*|гармони\w*|палитр\w*|насыщенн\w*|"
                     r"\bcolou?rs?\b|\bhues?\b|\bsaturation\b"),
    ("color_mixing", r"смешени\w*|лессировк\w*|заливк\w*|\bmixing\b|\bglaz\w*|\bwash(?:es)?\b"),
    ("expression", r"мимик\w*|эмоци\w*|выражени\w*|\bexpressions?\b|\bemotions?\b"),
    ("character_design", r"\bперсонаж\w*|\bдизайн\w*|\bcharacter\b|\bdesign\b"),
    ("storytelling", r"\bсюжет\w*|\bистори\w*|настроени\w*|\bnarrative\b|\bstory\b|\bmood\b"),
    ("texture", r"фактур\w*|текстур\w*|материал\w*|\btexture\b|\bmaterials?\b"),
    ("technique", r"штрих\w*|\bтехник\w*|\bприём\w*|\bприем\w*|\btechnique\w*|\bstrokes?\b|\bhatch\w*"),
    ("contour_line", r"контур\w*|\bлини[яиюей]\b|\bline\b|\bcontour\b|\boutline\b"),
    ("silhouette", r"силуэт\w*|\bsilhouette\b|\bпятн\w*"),
    ("drapery", r"складк\w*|драпиров\w*|\bdrapery\b|\bfolds?\b"),
    ("surface_form", r"объ[её]м\w*|\bформ[аыуе]\b|\bvolume\b|\bform\b"),
]

_SUBJECT_RE = [(k, re.compile(p, re.I)) for k, p in _SUBJECT_PATTERNS]
_TOPIC_RE = [(k, re.compile(p, re.I)) for k, p in _TOPIC_PATTERNS]


def _best(patterns, weighted_texts, default):
    scores = {}
    for key, rx in patterns:
        s = 0
        for text, w in weighted_texts:
            if text:
                s += w * len(rx.findall(text))
        if s:
            scores[key] = s
    if not scores:
        return default, 0
    order = [k for k, _ in patterns]
    best = max(scores, key=lambda k: (scores[k], -order.index(k)))
    return best, scores[best]


_EXPR_PATTERNS = [
    ("joy", r"радост\w*|улыбк\w*|улыба\w*|весел\w*|счастлив\w*|\bjoy\w*|\bsmil\w*|\bhappy\b|\bhappiness\b"),
    ("laughter", r"\bсмех\w*|хохот\w*|смеёт\w*|смеет\w*|\blaugh\w*"),
    ("sadness", r"\bгруст\w*|печал\w*|\bтоск\w*|\bsad\w*|\bsorrow\w*"),
    ("crying", r"\bплач\w*|слёз\w*|слез\w*|рыдан\w*|\bcry\w*|\btears?\b"),
    ("anger", r"\bгнев\w*|\bзлост\w*|\bзл(?:ой|ая|ое|ые)\b|ярост\w*|\bangr\w*|\brage\b|\bfury\b"),
    ("fear", r"\bстрах\w*|испуг\w*|\bужас\w*|\bfear\w*|\bscared\b|\bterror\b|\bfright\w*"),
    ("surprise", r"удивлени\w*|удивлён\w*|удивлен\w*|изумлени\w*|\bшок\w*|\bsurpris\w*|\bshock\w*"),
    ("disgust", r"отвращени\w*|омерзени\w*|\bdisgust\w*"),
    ("contempt", r"презрен\w*|пренебрежени\w*|высокомер\w*|\bcontempt\w*|\bdisdain\w*|\bscorn\w*"),
    ("pain", r"\bбол[ьи]\b|страдани\w*|мучени\w*|\bpain\w*|\bsuffer\w*"),
    ("embarrassment", r"смущени\w*|\bстыд\w*|застенчив\w*|\bembarrass\w*|\bshy\b|\bshame\w*"),
    ("determination", r"решимост\w*|решительн\w*|упорств\w*|\bdetermin\w*|\bresolve\b"),
    ("doubt", r"сомнени\w*|подозрени\w*|недоверч\w*|\bdoubt\w*|\bsuspici\w*"),
    ("tenderness", r"нежност\w*|влюблённ\w*|влюбленн\w*|\btender\w*"),
    ("tiredness", r"усталост\w*|\bустал\w*|\bскук\w*|\btired\w*|\bbored\w*"),
    ("smirk", r"усмешк\w*|ухмылк\w*|\bхитр\w*|ехидн\w*|\bsmirk\w*|\bmischiev\w*|\bsly\b"),
    ("neutral", r"нейтральн\w*|спокойн\w*|\bneutral\b|\bcalm\b"),
]
_EXPR_RE = [(k, re.compile(p, re.I)) for k, p in _EXPR_PATTERNS]


def guess_expressions(caption: str, context: str = "") -> list[str]:
    """Эмоции, которые прямо названы в подписи или соседнем тексте (до двух, самые частые)."""
    scores = {}
    for key, rx in _EXPR_RE:
        n = 3 * len(rx.findall(caption or "")) + len(rx.findall((context or "")[:600]))
        if n:
            scores[key] = n
    if len(scores) > 1:
        scores.pop("neutral", None)
    order = [k for k, _ in _EXPR_RE]
    return sorted(scores, key=lambda k: (-scores[k], order.index(k)))[:2]


def guess_tags(caption: str, section_path: str, context: str) -> dict:
    """Грубая разметка по словам — запасной вариант, пока нет ответа модели."""
    wt = [(caption or "", 3), (section_path or "", 2), ((context or "")[:600], 1)]
    subject, ss = _best(_SUBJECT_RE, wt, "other")
    topic, ts = _best(_TOPIC_RE, wt, "other")
    return {
        "subject": subject,
        "domain": SUBJECT_DOMAIN[subject],
        "topic": topic,
        "topics": [topic],
        "expressions": guess_expressions(caption, context) if subject in HEAD_REGION else [],
        "confidence": 0.3 if (ss or ts) else 0.1,
    }


def patterns_for(key: str):
    """Регулярное выражение, по которому ключ (предмет или тема) узнаётся в тексте книги."""
    for k, rx in _SUBJECT_RE:
        if k == key:
            return rx
    for k, rx in _TOPIC_RE:
        if k == key:
            return rx
    return None


def key_kind(key: str) -> str | None:
    """'subject' / 'topic' / None — чем является ключ."""
    if key in SUBJECTS and key != "other":
        return "subject"
    if key in TOPICS and key != "other":
        return "topic"
    return None


def label_of(key: str) -> str:
    return SUBJECTS.get(key) or TOPICS.get(key) or key


# ------------------------------------------------ схема ответа модели
def _field_schema() -> dict:
    return {
        "description": {"type": "string"},
        "subject": {"type": "string", "enum": list(SUBJECTS)},
        "also_shows": {"type": "array", "items": {"type": "string", "enum": list(SUBJECTS)}, "maxItems": 2},
        "topics": {"type": "array", "items": {"type": "string", "enum": list(TOPICS)},
                   "minItems": 1, "maxItems": 3},
        "expressions": {"type": "array", "items": {"type": "string", "enum": list(EXPRESSIONS)}, "maxItems": 3},
        "kind": {"type": "string", "enum": list(KINDS)},
        "medium": {"type": "string", "enum": list(MEDIUMS)},
        "difficulty": {"type": "integer", "enum": [1, 2, 3]},
        "usable": {"type": "boolean"},
        "keywords": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "book_note": {"type": "string"},
        "instruction": {"type": "string"},
        "confidence": {"type": "number"},
    }


def reference_schema(level: int = 3) -> dict:
    """JSON-схема ответа модели (для structured output в LM Studio) для уровня анализа 1/2/3.
    Порядок полей важен: модель пишет их по очереди, поэтому описание идёт первым (что нарисовано),
    и только потом категории — так она реже ошибается."""
    fields = LEVEL_FIELDS.get(level, LEVEL_FIELDS[3])
    allp = _field_schema()
    return {
        "type": "object",
        "properties": {f: allp[f] for f in fields},
        "required": list(fields),
        "additionalProperties": False,
    }


# ------------------------------------------------ приведение ответа к словарю
def _pick(v, allowed, syn=None, default="other"):
    v = str(v or "").strip().lower().replace("-", "_").replace(" ", "_")
    if syn:
        v = syn.get(v, v)
    return v if v in allowed else default


def _as_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, str):
        return [p.strip() for p in re.split(r"[,;|/]", v) if p.strip()]
    if isinstance(v, (list, tuple)):
        return [x for x in v if isinstance(x, (str, int, float))]
    return []


def _as_bool(v, default=True) -> bool:
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("false", "0", "no", "нет", "н"):
            return False
        if s in ("true", "1", "yes", "да", "д"):
            return True
        return default
    if v is None:
        return default
    return bool(v)


def normalize(res: dict) -> dict:
    """Приводит ответ модели к допустимым значениям. Поля, которых модель не писала (быстрый уровень),
    остаются пустыми: difficulty=None, medium='unknown', описание пустое."""
    subject = _pick(res.get("subject") or res.get("body_part"), SUBJECTS, _SUBJECT_SYN)
    also: list[str] = []
    for v in _as_list(res.get("also_shows")):
        s_ = _pick(v, SUBJECTS, _SUBJECT_SYN, None)
        if s_ and s_ != "other" and s_ != subject and s_ not in also:
            also.append(s_)
    also = also[:2]
    if subject == "other" and also:
        subject, also = also[0], also[1:]

    topics: list[str] = []
    for v in (_as_list(res.get("topics")) or _as_list(res.get("topic"))):
        t = _pick(v, TOPICS, _TOPIC_SYN, None)
        if t and t not in topics:
            topics.append(t)
    topics = [t for t in topics if t != "other"][:3] or ["other"]
    if subject == "face_expression" and "expression" not in topics:
        topics = (["expression"] + [t for t in topics if t != "other"])[:3]

    exprs: list[str] = []
    for v in _as_list(res.get("expressions")):
        e = _pick(v, EXPRESSIONS, _EXPR_SYN, None)
        if e and e not in exprs:
            exprs.append(e)
    if len(exprs) > 1 and "neutral" in exprs:
        exprs.remove("neutral")
    exprs = exprs[:3]

    kind = _pick(res.get("kind"), KINDS, _KIND_SYN)
    medium = _pick(res.get("medium"), MEDIUMS, _MEDIUM_SYN, "unknown")
    diff = None
    if res.get("difficulty") not in (None, ""):
        try:
            diff = min(3, max(1, int(res.get("difficulty"))))
        except (TypeError, ValueError, OverflowError):      # OverflowError: модель вернула 1e999 / Infinity
            diff = None
    try:
        conf = float(res.get("confidence", 0.5))
    except (TypeError, ValueError):
        conf = 0.5
    conf = min(1.0, max(0.0, conf))
    usable = _as_bool(res.get("usable"), True)
    if kind in ("decorative", "page_text"):
        usable = False

    kws: list[str] = []
    for w in _as_list(res.get("keywords")):
        w = re.sub(r"[^\w\s\-]", "", str(w), flags=re.U).strip().lower()
        if 1 < len(w) <= 32 and w not in kws:
            kws.append(w)
    return {
        "subject": subject,
        "domain": SUBJECT_DOMAIN[subject],
        "also_shows": also,
        "topic": topics[0],
        "topics": topics,
        "expressions": exprs,
        "kind": kind,
        "medium": medium,
        "difficulty": diff,
        "usable": 1 if usable else 0,
        "description": str(res.get("description") or "").strip()[:300],
        "instruction": str(res.get("instruction") or "").strip()[:300],
        # что говорит о картинке текст книги; None — модель об этом не спрашивали (быстрый уровень)
        "book_note": str(res.get("book_note") or "").strip()[:400] if "book_note" in res else None,
        "keywords": kws[:6],
        "confidence": conf,
    }


def all_domains(subject: str, also: list[str] | tuple = ()) -> list[str]:
    """Области главного и дополнительных предметов (главная первой, без повторов)."""
    out: list[str] = []
    for s in [subject, *also]:
        d = SUBJECT_DOMAIN.get(s)
        if d and d not in out:
            out.append(d)
    return out


# ------------------------------------------------ проверка «описание ↔ категория»
# Части тела по «зонам»: описание про кисть при выбранной голове — повод сомневаться,
# а «лицо» при выбранной голове — нормально.
_REGION = {}
for _k in ("head", "face", "face_expression", "eyes", "nose", "mouth", "ears", "hair", "neck"):
    _REGION[_k] = "head"
for _k in ("shoulders", "arms", "hands"):
    _REGION[_k] = "arm"
for _k in ("hips", "legs", "feet"):
    _REGION[_k] = "leg"
_REGION["torso"] = "torso"
_SKIP_REGION_CHECK = {"full_body", "figure_group", "clothing", "other"}


def description_conflict(description: str, subject: str, also: list[str] | tuple = ()) -> bool:
    """True, если описание явно говорит о другом предмете, чем выбранная категория."""
    if not description or subject in ("other", "scene"):
        return False
    allowed_subjects = {subject, *also}

    # 1) внутри «Человека»: описание про другую часть тела
    if SUBJECT_DOMAIN.get(subject) == "figure" and subject not in _SKIP_REGION_CHECK:
        mentioned = {_REGION[k] for k, rx in _SUBJECT_RE if k in _REGION and rx.search(description)}
        allowed = {_REGION[s] for s in allowed_subjects if s in _REGION}
        if mentioned and not (mentioned & allowed):
            return True

    # 2) между областями: описание про пейзаж/здание/животное, а выбран, например, человек
    dom_hits: dict[str, int] = {}
    for k, rx in _SUBJECT_RE:
        if rx.search(description):
            d = SUBJECT_DOMAIN[k]
            dom_hits[d] = dom_hits.get(d, 0) + 1
    own = {SUBJECT_DOMAIN.get(s) for s in allowed_subjects}
    if SUBJECT_DOMAIN.get(subject) in ("figure", "animal", "nature", "architecture", "object"):
        foreign = [d for d in ("figure", "animal", "nature", "architecture", "object") if dom_hits.get(d) and d not in own]
        if foreign and not any(dom_hits.get(d) for d in own if d):
            return True
    return False
