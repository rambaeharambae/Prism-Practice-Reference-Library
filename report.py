# -*- coding: utf-8 -*-
"""HTML-отчёт по библиотеке: один файл, открывается двойным щелчком, ничего не нужно устанавливать.

Что умеет:
  * язык интерфейса: русский / English / 中文 (переключатель в шапке; запоминается). Теги категорий в английском
    и китайском отчёте показываются по-английски;
  * фильтры: книга, область, предмет, тема, тип, техника, сложность, цвет, гамма, эмоции лица, поиск по тексту,
    «только на проверку»; группировка по области / предмету / теме / книге;
  * конспекты по тексту книги (python import_book.py --notes nose): панель появляется, когда выбран предмет или тема;
  * палитра каждой картинки, увеличение по клику;
  * исправление разметки прямо в отчёте → «Скачать corrections.json» →
    python import_book.py --apply-corrections corrections.json
    (исправленное помечается как проверенное человеком и больше не перезаписывается моделью).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import taxonomy as tx
from imagestats import HUE_NAMES, LIGHT_NAMES, TEMP_NAMES
from library_db import jl
from notes import load_notes


def _rows(conn, only_book: int | None = None, only_id: int | None = None, only_ids=None) -> list[dict]:
    """Строки карточек. only_ids — набор номеров за один проход (без повторного чтения таблиц на каждый id)."""
    if only_ids is not None or only_id is not None:
        ids = sorted({int(i) for i in (only_ids if only_ids is not None else [only_id])})
        out: list[dict] = []
        for k in range(0, len(ids), 400):
            out += _rows_query(conn, only_book, ids[k:k + 400])
        if len(ids) > 400:
            out.sort(key=lambda r: (r["bookTitle"], r["page"], r["id"]))
        return out
    return _rows_query(conn, only_book, None)


def _rows_query(conn, only_book: int | None, ids: list[int] | None) -> list[dict]:
    where, params = [], []
    if only_book:
        where.append("i.book_id=?")
        params.append(only_book)
    if ids is not None:
        where.append(f"i.id IN ({','.join('?' * len(ids))})")
        params += ids
    sql = ("SELECT i.*, b.title AS book_title FROM images i JOIN books b ON b.id=i.book_id "
           + ("WHERE " + " AND ".join(where) + " " if where else "") + "ORDER BY b.title, i.page, i.id")
    cur = conn.execute(sql, params)
    trmap: dict[int, dict] = {}
    tr_sql = "SELECT ref_id, lang, body FROM translations WHERE kind='image'"
    tr_params: list[int] = []
    if ids is not None:
        tr_sql += f" AND ref_id IN ({','.join('?' * len(ids))})"
        tr_params = ids
    for t in conn.execute(tr_sql, tr_params):
        try:
            trmap.setdefault(t["ref_id"], {})[t["lang"]] = json.loads(t["body"])
        except (TypeError, ValueError):
            continue
    out = []
    for r in cur.fetchall():
        subject = r["subject"] if r["subject"] in tx.SUBJECTS else "other"
        topics = [t for t in (jl(r["topics"]) or [r["topic"] or "other"]) if t in tx.TOPICS] or ["other"]
        out.append({
            "id": r["id"], "book": r["book_id"], "bookTitle": r["book_title"], "page": r["page"],
            "file": r["file"], "caption": (r["caption"] or "")[:300], "section": r["section_path"] or "",
            "subject": subject, "also": [s for s in jl(r["also_shows"]) if s in tx.SUBJECTS],
            "topics": topics, "ex": [e for e in jl(r["expressions"]) if e in tx.EXPRESSIONS],
            "kind": r["kind"] if r["kind"] in tx.KINDS else "other",
            "medium": r["medium"] if r["medium"] in tx.MEDIUMS else "unknown",
            "diff": r["difficulty"], "usable": 1 if r["usable"] else 0,
            "desc": r["description"] or "", "instr": r["instruction"] or "", "kw": jl(r["keywords"]),
            "bn": r["book_note"] or "", "ph": r["phash"] or "",
            "conf": round(r["confidence"] or 0, 2), "src": r["tags_source"] or "heuristic",
            "lvl": r["analysis_level"] or 0,
            "reviewed": r["reviewed"] or 0, "error": r["error"] or "",
            "palette": jl(r["palette"]), "color": r["is_color"] if r["is_color"] is not None else -1,
            "hue": r["hue"] or "", "temp": r["temperature"] or "", "light": r["lightness"] or "",
            "tr": trmap.get(r["id"], {}), "w": r["w"] or 0, "h": r["h"] or 0, "unit": r["unit"] or "figure",
        })
    return out


def _readers(conn, out_dir: Path) -> list[dict]:
    """Читалки с переводом страниц (translate.py), которые лежат рядом с отчётом."""
    from translate import reader_name
    out = []
    for r in conn.execute("SELECT DISTINCT p.book_id, p.lang, b.title FROM page_translations p "
                          "JOIN books b ON b.id=p.book_id ORDER BY b.title, p.lang"):
        name = reader_name(r["title"], r["lang"])
        if (Path(out_dir) / "translations" / name).is_file():
            pdf = name.replace(".html", ".pdf")
            out.append({"title": r["title"], "lang": r["lang"], "href": "translations/" + name,
                        "pdf": ("translations/" + pdf) if (Path(out_dir) / "translations" / pdf).is_file() else ""})
    return out


def build_report(conn, out_dir: Path, current_book: int | None = None, lang: str = "ru") -> Path:
    data = {
        "readers": _readers(conn, out_dir),
        "rows": _rows(conn),
        "notes": load_notes(conn),
        "tax": tx.taxonomy_for_js(),
        "colors": {"hue": HUE_NAMES, "temp": TEMP_NAMES, "light": LIGHT_NAMES},
        "current": current_book,
        "lang": lang if lang in ("ru", "en", "zh") else "ru",
        "key": hashlib.md5(str(Path(out_dir).resolve()).encode("utf-8")).hexdigest()[:10],
    }
    # «<» — только внутри JSON-строк, поэтому \u003c безопасно; одного «</» мало: «<!--<script>» в подписи книги
    # переводит HTML-парсер в «двойное экранирование», и весь основной скрипт страницы уходит внутрь блока данных
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    path = Path(out_dir) / "report.html"
    path.write_text(_TEMPLATE.replace("__DATA__", payload), encoding="utf-8")
    return path


_TEMPLATE = r"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Prism Practice</title>
<style>
:root{--line:#8885;--soft:#8882;--warn:#e0a80044;--bad:#d3303044;--ok:#2a9d5c44;--acc:#3b7ddd;color-scheme:light dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{font-family:system-ui,-apple-system,"Segoe UI","Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif;margin:0;font-size:14px;line-height:1.35}
header{position:sticky;top:0;z-index:5;background:Canvas;color:CanvasText;border-bottom:1px solid var(--line);padding:8px 16px;max-height:62vh;overflow:auto}
@media (max-height:640px){header{position:static;max-height:none}}
.top{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.top .grow{flex:1}
h1{font-size:18px;margin:0}
.muted{opacity:.65}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
.chip{border:1px solid var(--line);border-radius:14px;padding:3px 10px;cursor:pointer;background:transparent;color:inherit;font:inherit;max-width:100%;overflow-wrap:anywhere;text-align:left}
.chip.on{background:var(--acc);border-color:var(--acc);color:#fff}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.bar input[type=search],.bar select{padding:4px 6px;font:inherit;max-width:100%}
.bar select{width:auto;max-width:210px}
.bar input[type=search]{min-width:180px;flex:1 1 180px;max-width:320px}
button{font:inherit;padding:4px 10px;cursor:pointer}
details.emo{margin:2px 0}
details.emo>summary{cursor:pointer;font-weight:600}
#corr{margin-top:6px;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--ok);overflow-wrap:anywhere}
#notes-panel{margin:10px 16px 0;border:1px solid var(--line);border-radius:8px;padding:6px 12px 10px;background:var(--soft);max-width:1100px}
#notes-panel h3{margin:6px 0 2px;font-size:15px}
#notes-panel .note{margin:6px 0;border-top:1px dashed var(--line);padding-top:6px}
#notes-panel h4{margin:6px 0 2px;font-size:13px;opacity:.8}
#notes-panel ul{margin:2px 0 2px 18px;padding:0}
#notes-panel li{margin:2px 0;overflow-wrap:anywhere}
code{background:var(--soft);padding:1px 6px;border-radius:4px;user-select:all;overflow-wrap:anywhere;font-variant-ligatures:none;font-family:ui-monospace,Consolas,"Cascadia Mono","Courier New",monospace}
button.copy{margin-left:6px;padding:1px 8px;font-size:12px}
#tr-banner{margin:10px 16px 0;border:1px solid var(--line);border-radius:8px;padding:6px 12px;background:var(--warn);max-width:1100px;overflow-wrap:anywhere}
#tr-banner .x{float:right;border:0;background:transparent;font-size:16px;line-height:1;padding:0 4px}
.readers a{margin-right:10px;overflow-wrap:anywhere}
.bnote{border-left:3px solid var(--acc);padding-left:6px;font-size:12.5px}
.bnote b{opacity:.75}
img.th{height:72px;width:auto;max-width:130px;object-fit:contain;background:#fff;border:1px solid var(--line);border-radius:4px;margin:2px 4px 2px 0;cursor:zoom-in;vertical-align:top}
.thumbs{display:flex;flex-wrap:wrap;margin:2px 0 4px}
#notes-panel .gal{margin-top:6px}
main{padding:8px 16px 40px;max-width:1600px}
h2{margin:26px 0 8px;border-bottom:1px solid var(--line);padding-bottom:4px;font-size:17px;overflow-wrap:anywhere}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(260px,100%),1fr));gap:12px;align-items:start}
.card{border:1px solid var(--line);border-radius:8px;padding:8px;font-size:13px;display:flex;flex-direction:column;gap:5px;min-width:0;overflow:hidden}
.card *{min-width:0;overflow-wrap:anywhere}
.card.warn{background:var(--warn)} .card.bad{background:var(--bad)} .card.edited{outline:2px solid var(--acc)}
.card img{width:100%;height:180px;object-fit:contain;background:#fff;border-radius:4px;cursor:zoom-in}
.tags{display:flex;flex-wrap:wrap;gap:3px}
.tag{display:inline-block;max-width:100%;background:var(--soft);border-radius:4px;padding:1px 6px;font-size:12px}
.tag.dom{background:var(--acc);color:#fff}.tag.subj{font-weight:600}.tag.also{border:1px dashed var(--line);background:none}
.tag.emo{background:#c0508033;border:1px solid #c0508066}
.pal{display:flex;height:8px;border-radius:3px;overflow:hidden;border:1px solid var(--line)}
.pal i{display:block;min-width:2px}
.meta{font-size:12px;opacity:.7}
.kw{opacity:.8;font-size:12px}
details.ed{border-top:1px solid var(--line);padding-top:4px}
details.ed>summary{cursor:pointer}
.edit label{display:grid;gap:2px;margin:4px 0}
.edit select{width:100%}
.edit .emos-edit{display:flex;flex-wrap:wrap;gap:2px 10px}
.edit .emos-edit label{display:flex;gap:4px;align-items:center;margin:0}
.edit label.inline{display:flex;gap:6px;align-items:center}
#lb{position:fixed;inset:0;background:#000d;display:flex;align-items:center;justify-content:center;z-index:20;cursor:zoom-out}
#lb[hidden],#emo[hidden],#notes-panel[hidden],#corr[hidden],#btn-notes[hidden],#tr-banner[hidden]{display:none}
#lb img{max-width:96vw;max-height:96vh;background:#fff}
.more{display:block;margin:20px auto}
</style></head><body>
<header>
  <div class="top">
    <h1>Prism Practice</h1><span id="count" class="muted"></span><span class="grow"></span>
    <button id="btn-notes" hidden data-i18n="notes_btn"></button>
    <label><span class="muted" data-i18n="lang_label"></span>
      <select id="lang"><option value="ru">Русский</option><option value="en">English</option><option value="zh">中文</option></select></label>
  </div>
  <div id="readers" class="readers muted" hidden></div>
  <div id="domains" class="chips"></div>
  <details id="emo" class="emo" hidden><summary id="emo-sum"></summary><div id="emos" class="chips"></div></details>
  <div class="bar">
    <input id="q" type="search" data-i18n-ph="search_ph">
    <select id="f-book"></select><select id="f-subject"></select><select id="f-topic"></select>
    <select id="f-kind"></select><select id="f-medium"></select><select id="f-diff"></select>
    <select id="f-color"></select><select id="f-temp"></select>
    <label><input type="checkbox" id="f-review"> <span data-i18n="review_only"></span></label>
    <label><input type="checkbox" id="f-hide"> <span data-i18n="hide_unusable"></span></label>
    <select id="group"></select><button id="reset" data-i18n="reset"></button>
  </div>
  <div id="corr" hidden><span data-i18n="edits"></span> <b id="corr-n">0</b>
    <button id="dl">corrections.json ⬇</button> <button id="clr" data-i18n="clr"></button>
    <span class="muted"><span data-i18n="run_after"></span> <code>python import_book.py --apply-corrections corrections.json</code></span></div>
</header>
<section id="tr-banner" hidden></section>
<section id="notes-panel" hidden></section>
<main id="main"></main>
<div id="lb" hidden><img alt=""></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const TX = D.tax, ROWS = D.rows, NOTES = D.notes || [], BY = {};
ROWS.forEach(r => BY[r.id] = r);
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/* ---------- языки: русский, английский и китайский ---------- */
const I18N = {
  ru: {title:'Prism Practice — библиотека референсов', lang_label:'Язык', shown:'показано {0} из {1}',
    search_ph:'Поиск: подпись, описание, слова…', all_books:'Все книги', any_subject:'Любой предмет', any_topic:'Любая тема',
    any_kind:'Любой тип', any_medium:'Любая техника', any_diff:'Любая сложность', diff_n:'Сложность {0}',
    any_color:'Цветные и ч/б', color_only:'Только цветные', bw_only:'Только ч/б', any_palette:'Любая гамма',
    review_only:'только на проверку', hide_unusable:'скрыть непригодные', reset:'Сбросить',
    group_none:'Без группировки', group_domain:'По области', group_subject:'По предмету', group_topic:'По теме', group_book:'По книге',
    edits:'Правок:', clr:'Отменить все', run_after:'затем:', all:'Все', emotions:'Эмоции лица',
    edit:'Исправить', f_subject:'Предмет', f_topic:'Главная тема', f_kind:'Тип', f_medium:'Техника', f_diff:'Сложность',
    f_emotions:'Эмоции', f_usable:'годится как референс', page:'стр. {0}', diff_tag:'сложность {0}', palette_word:'гамма',
    src_llm:'модель', src_heuristic:'по словам', src_manual:'вручную', src_dup:'дубль', src_rule:'правило',
    lvl1:'быстро', lvl2:'средне', lvl3:'полно', error:'ошибка', none:'Ничего не найдено. Попробуйте сбросить фильтры.',
    more:'Показать ещё ({0})', confirm_clear:'Отменить все правки в отчёте?',
    notes_btn:'Конспекты', notes_all:'Все конспекты', notes_points:'Что запомнить', notes_mistakes:'Частые ошибки',
    notes_check:'Проверьте в своём рисунке', notes_missing:'Конспект по теме «{0}» ещё не создан. Запустите:',
    tr_banner:'Тексты карточек (описания, подсказки, слова) ещё не переведены на этот язык. Переведите их локальной моделью:',
    copy:'Копировать', copied:'Скопировано', notes_lang:'Конспект на языке «{0}». Перевести:', reader:'Читалка с переводом',
    from_book:'В книге', notes_imgs:'Иллюстрации, на которые опирается конспект', see_above:'иллюстрации — выше'},
  en: {title:'Prism Practice — reference library', lang_label:'Language', shown:'showing {0} of {1}',
    search_ph:'Search: caption, description, keywords…', all_books:'All books', any_subject:'Any subject', any_topic:'Any topic',
    any_kind:'Any type', any_medium:'Any medium', any_diff:'Any difficulty', diff_n:'Difficulty {0}',
    any_color:'Color & B/W', color_only:'Color only', bw_only:'B/W only', any_palette:'Any palette',
    review_only:'needs review only', hide_unusable:'hide unusable', reset:'Reset',
    group_none:'No grouping', group_domain:'By domain', group_subject:'By subject', group_topic:'By topic', group_book:'By book',
    edits:'Edits:', clr:'Discard all', run_after:'then:', all:'All', emotions:'Facial expressions',
    edit:'Edit', f_subject:'Subject', f_topic:'Main topic', f_kind:'Type', f_medium:'Medium', f_diff:'Difficulty',
    f_emotions:'Expressions', f_usable:'usable as a reference', page:'p. {0}', diff_tag:'difficulty {0}', palette_word:'色调',
    src_llm:'model', src_heuristic:'keyword guess', src_manual:'manual', src_dup:'duplicate', src_rule:'rule',
    lvl1:'fast', lvl2:'medium', lvl3:'full', error:'error', none:'Nothing found. Try resetting the filters.',
    more:'Show more ({0})', confirm_clear:'Discard all edits in the report?',
    notes_btn:'Notes', notes_all:'All notes', notes_points:'Key points', notes_mistakes:'Common mistakes',
    notes_check:'Check in your drawing', notes_missing:'No notes for “{0}” yet. Run:',
    tr_banner:'Card texts (descriptions, hints, keywords) are not translated into this language yet. Translate them with your local model:',
    copy:'Copy', copied:'Copied', notes_lang:'The note is in “{0}”. To translate:', reader:'Translated book',
    from_book:'From the book', notes_imgs:'Illustrations the notes are based on', see_above:'illustrations — above'},
  zh: {title:'Prism Practice — 参考图库', lang_label:'语言', shown:'显示 {0} / {1}',
    search_ph:'搜索：图注、描述、关键词…', all_books:'全部书籍', any_subject:'任意主体', any_topic:'任意主题',
    any_kind:'任意类型', any_medium:'任意媒介', any_diff:'任意难度', diff_n:'难度 {0}',
    any_color:'彩色与黑白', color_only:'仅彩色', bw_only:'仅黑白', any_palette:'任意色调',
    review_only:'仅显示待检查', hide_unusable:'隐藏不可用', reset:'重置',
    group_none:'不分组', group_domain:'按领域', group_subject:'按主体', group_topic:'按主题', group_book:'按书籍',
    edits:'待导出的修改：', clr:'全部撤销', run_after:'然后运行：', all:'全部', emotions:'面部表情',
    edit:'修改', f_subject:'主体', f_topic:'主要主题', f_kind:'类型', f_medium:'媒介', f_diff:'难度',
    f_emotions:'表情', f_usable:'可作参考图', page:'第 {0} 页', diff_tag:'难度 {0}', palette_word:'色调',
    src_llm:'模型', src_heuristic:'关键词推测', src_manual:'手动', src_dup:'重复图', src_rule:'规则',
    lvl1:'快速', lvl2:'中等', lvl3:'完整', error:'错误', none:'没有找到结果，请尝试重置筛选条件。',
    more:'显示更多（{0}）', confirm_clear:'撤销报告中的所有修改？',
    notes_btn:'笔记', notes_all:'全部笔记', notes_points:'要点', notes_mistakes:'常见错误',
    notes_check:'自检清单', notes_missing:'尚未生成“{0}”的笔记。请运行：',
    tr_banner:'卡片文字（描述、提示、关键词）尚未翻译成该语言。请用本地模型翻译：',
    copy:'复制', copied:'已复制', notes_lang:'该笔记的语言为“{0}”。翻译命令：', reader:'译文阅读',
    from_book:'书中说明', notes_imgs:'笔记所依据的插图', see_above:'插图见上'}
};
let LANG = '';
try { LANG = localStorage.getItem('dt_lang') || ''; } catch (e) {}
if (!I18N[LANG]) LANG = I18N[D.lang] ? D.lang : 'ru';   // сохранённый выбор, иначе язык, заданный при создании отчёта
const t = (k, ...a) => { let s = (I18N[LANG] && I18N[LANG][k] != null) ? I18N[LANG][k] : (I18N.en[k] != null ? I18N.en[k] : k); a.forEach((v, i) => { s = s.replace('{' + i + '}', v); }); return s; };
const isRu = () => LANG === 'ru';
const langIndex = () => LANG === 'ru' ? 0 : (LANG === 'zh' ? 2 : 1);
const pick2 = (pair, k) => pair ? pair[langIndex()] : k;
const subjDom = k => (TX.subjects[k] || ['other'])[0];
const subjLabel = k => TX.subjects[k] ? TX.subjects[k][langIndex() + 1] : k;
const topicLabel = k => TX.topics[k] ? TX.topics[k][langIndex() + 1] : k;
const groupLabel = g => isRu() ? g : ((TX.groups[g] || [g, g])[LANG === 'zh' ? 1 : 0]);
const domLabel = k => pick2(TX.domains[k], k);
const kindLabel = k => pick2(TX.kinds[k], k);
const mediumLabel = k => pick2(TX.mediums[k], k);
const exprLabel = k => pick2(TX.expressions[k], k);
const tempLabel = k => pick2(D.colors.temp[k], k);
const FMAP = {caption: 'caption', section: 'section', description: 'desc', instruction: 'instr', keywords: 'kw', book_note: 'bn'};
function scriptOk(text, code) {
  let n = 0, cjk = 0, kana = 0, hang = 0, cyr = 0;
  for (const ch of String(text == null ? '' : text)) {
    if (!/\p{L}/u.test(ch)) continue;
    n++; const o = ch.codePointAt(0);
    if ((o >= 0x4E00 && o <= 0x9FFF) || (o >= 0x3400 && o <= 0x4DBF)) cjk++;
    else if (o >= 0x3040 && o <= 0x30FF) kana++;
    else if (o >= 0xAC00 && o <= 0xD7AF) hang++;
    else if (o >= 0x0400 && o <= 0x04FF) cyr++;
  }
  if (!n) return true;
  const asian = cjk + kana + hang;
  if (code === 'zh') return n < 3 || cjk / n >= 0.3;
  if (code === 'ru') return asian / n < 0.05 && (n < 8 || cyr / n >= 0.5);
  return asian / n < 0.05 && cyr / n < 0.1;
}
// перевод показываем, только если он написан знаками нужного языка (модель могла «съехать» в китайский) — иначе оригинал
const T = (r, f) => {
  const x = r.tr && r.tr[LANG];
  if (x && x[f] && x[f].length) {
    const v = x[f];
    if (Array.isArray(v) ? v.every(k => scriptOk(k, LANG)) : scriptOk(v, LANG)) return v;
  }
  return r[FMAP[f]];
};
const scriptOf = s => /[\u4e00-\u9fff]/.test(s) ? 'zh' : (/[а-яё]/i.test(s) ? 'ru' : (/[a-z]/i.test(s) ? 'en' : ''));
const STEP = 240; let shown = STEP, domain = '', emotion = '', showAllNotes = false;
const KEY = 'prism_practice_corr_' + D.key;
let corr = {};
try { corr = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) {}

function eff(r) {
  const c = corr[r.id]; if (!c) return r;
  const e = Object.assign({}, r, c);
  if (c.subject) e.also = r.also.filter(a => a !== c.subject);
  if (c.topic) e.topics = [c.topic].concat(r.topics.filter(x => x !== c.topic && x !== 'other')).slice(0, 3);
  if (c.expressions) e.ex = c.expressions;
  e.src = 'manual'; e.conf = 1;
  return e;
}
const domainsOf = r => { const s = new Set([subjDom(r.subject)]); r.also.forEach(a => s.add(subjDom(a))); return s; };
const needsReview = r => !r.reviewed && r.src !== 'manual' && (r.error || r.src === 'heuristic' || r.conf < 0.5);

function fill(sel, first, items) {
  const el = $(sel), keep = el.value;
  el.innerHTML = '<option value="">' + esc(first) + '</option>' + items.map(i => '<option value="' + esc(i[0]) + '">' + esc(i[1]) + '</option>').join('');
  if (keep && items.some(i => String(i[0]) === keep)) el.value = keep;
}
function countBy(fn) { const m = {}; ROWS.forEach(r => { const v = fn(r); (Array.isArray(v) ? v : [v]).forEach(x => m[x] = (m[x] || 0) + 1); }); return m; }
function setupControls(first) {
  const cb = countBy(r => r.book), books = {}; ROWS.forEach(r => books[r.book] = r.bookTitle);
  fill('f-book', t('all_books'), Object.keys(books).map(b => [b, books[b] + ' (' + cb[b] + ')']));
  const cs = countBy(r => [r.subject].concat(r.also));
  fill('f-subject', t('any_subject'), Object.keys(TX.subjects).filter(k => cs[k]).map(k => [k, subjLabel(k) + ' (' + cs[k] + ')']));
  const ct = countBy(r => r.topics);
  fill('f-topic', t('any_topic'), Object.keys(TX.topics).filter(k => ct[k]).map(k => [k, topicLabel(k) + ' (' + ct[k] + ')']));
  const ck = countBy(r => r.kind);
  fill('f-kind', t('any_kind'), Object.keys(TX.kinds).filter(k => ck[k]).map(k => [k, kindLabel(k) + ' (' + ck[k] + ')']));
  const cm = countBy(r => r.medium);
  fill('f-medium', t('any_medium'), Object.keys(TX.mediums).filter(k => cm[k]).map(k => [k, mediumLabel(k) + ' (' + cm[k] + ')']));
  fill('f-diff', t('any_diff'), [1, 2, 3].map(n => [String(n), t('diff_n', n)]));
  fill('f-color', t('any_color'), [['c', t('color_only')], ['bw', t('bw_only')]]);
  fill('f-temp', t('any_palette'), Object.keys(D.colors.temp).map(k => [k, tempLabel(k)]));
  const g = $('group'), gk = g.value || (first ? 'domain' : '');
  g.innerHTML = [['', 'group_none'], ['domain', 'group_domain'], ['subject', 'group_subject'], ['topic', 'group_topic'], ['book', 'group_book']]
    .map(x => '<option value="' + x[0] + '">' + esc(t(x[1])) + '</option>').join('');
  g.value = gk;
  if (first && D.current && books[D.current]) $('f-book').value = String(D.current);
}

function pass(r, skip) {
  const f = k => $(k).value;
  if (f('f-book') && String(r.book) !== f('f-book')) return false;
  if (skip !== 'domain' && domain && !domainsOf(r).has(domain)) return false;
  if (skip !== 'emotion' && emotion && r.ex.indexOf(emotion) < 0) return false;
  if (f('f-subject') && r.subject !== f('f-subject') && r.also.indexOf(f('f-subject')) < 0) return false;
  if (f('f-topic') && r.topics.indexOf(f('f-topic')) < 0) return false;
  if (f('f-kind') && r.kind !== f('f-kind')) return false;
  if (f('f-medium') && r.medium !== f('f-medium')) return false;
  if (f('f-diff') && String(r.diff) !== f('f-diff')) return false;
  if (f('f-color') === 'c' && r.color !== 1) return false;
  if (f('f-color') === 'bw' && r.color !== 0) return false;
  if (f('f-temp') && r.temp !== f('f-temp')) return false;
  if ($('f-review').checked && !needsReview(r)) return false;
  if ($('f-hide').checked && !r.usable) return false;
  const q = $('q').value.trim().toLowerCase();
  if (q) {
    const hay = (r.caption + ' ' + r.desc + ' ' + r.instr + ' ' + r.kw.join(' ') + ' ' + r.section + ' ' + r.bookTitle + ' '
      + subjLabel(r.subject) + ' ' + TX.subjects[r.subject][1] + ' ' + r.topics.map(topicLabel).join(' ') + ' ' + r.ex.map(exprLabel).join(' ')
      + ' ' + (r.bn || '') + ' ' + JSON.stringify((r.tr && r.tr[LANG]) || '')).toLowerCase();
    if (!q.split(/\s+/).every(w => hay.indexOf(w) >= 0)) return false;
  }
  return true;
}

function palette(r) {
  if (!r.palette || !r.palette.length) return '';
  return '<div class="pal">' + r.palette.map(p => '<i style="flex:' + Math.max(p[1], 0.02) + ';background:' + esc(p[0]) + '" title="' + esc(p[0]) + ' ' + Math.round(p[1] * 100) + '%"></i>').join('') + '</div>';
}
function card(row) {
  const r = eff(row), c = corr[row.id];
  const cls = (!r.usable ? ' bad' : '') + (needsReview(r) ? ' warn' : '') + (c ? ' edited' : '');
  const src = t('src_' + r.src) + (r.lvl && r.src !== 'manual' ? ' · ' + t('lvl' + r.lvl) : '');
  const tag = (cl, txt) => '<span class="tag' + (cl ? ' ' + cl : '') + '">' + esc(txt) + '</span>';
  const tags = tag('dom', domLabel(subjDom(r.subject))) + tag('subj', subjLabel(r.subject))
    + r.also.map(a => tag('also', '+ ' + subjLabel(a))).join('')
    + r.ex.map(e => tag('emo', exprLabel(e))).join('')
    + r.topics.filter(x => x !== 'other').map(x => tag('', topicLabel(x))).join('')
    + tag('', kindLabel(r.kind))
    + (r.medium !== 'unknown' ? tag('', mediumLabel(r.medium)) : '')
    + (r.diff ? tag('', t('diff_tag', r.diff)) : '')
    + (r.temp && r.temp !== 'neutral' ? tag('', tempLabel(r.temp) + ' ' + t('palette_word')) : '')
    + tag('', src + ', ' + Number(r.conf).toFixed(2));
  const cap = T(row, 'caption'), sec = T(row, 'section'), desc = T(r, 'description'), ins = T(r, 'instruction'), kws = T(r, 'keywords') || [], bn = T(r, 'book_note');
  const meta = row.bookTitle + ' · ' + t('page', row.page) + (sec ? ' · ' + sec : '');
  return '<div class="card' + cls + '" data-id="' + row.id + '">'
    + '<img loading="lazy" src="' + esc(row.file) + '" alt="">'
    + '<div class="tags">' + tags + '</div>' + palette(r)
    + '<div class="meta" title="' + esc(meta) + '">' + esc(meta) + '</div>'
    + (cap ? '<div>' + esc(cap) + '</div>' : '')
    + (desc ? '<div><b>' + esc(desc) + '</b></div>' : '')
    + (bn ? '<div class="bnote"><b>' + esc(t('from_book')) + ':</b> ' + esc(bn) + '</div>' : '')
    + (ins ? '<div class="meta">' + esc(ins) + '</div>' : '')
    + (kws.length ? '<div class="kw">#' + kws.map(esc).join(' #') + '</div>' : '')
    + (row.error ? '<div class="meta">' + esc(t('error')) + ': ' + esc(row.error) + '</div>' : '')
    + '<details class="ed" data-id="' + row.id + '"><summary>' + esc(t('edit')) + '</summary><div class="edit"></div></details></div>';
}

function opts(items, sel) { return items.map(i => '<option value="' + esc(i[0]) + '"' + (String(i[0]) === String(sel) ? ' selected' : '') + '>' + esc(i[1]) + '</option>').join(''); }
function buildEdit(d) {
  if (d.dataset.built) return; d.dataset.built = '1';
  const row = BY[d.dataset.id], r = eff(row);
  let subj = '';
  Object.keys(TX.domains).forEach(dk => {
    const items = Object.keys(TX.subjects).filter(k => TX.subjects[k][0] === dk).map(k => [k, subjLabel(k)]);
    if (items.length) subj += '<optgroup label="' + esc(domLabel(dk)) + '">' + opts(items, r.subject) + '</optgroup>';
  });
  const topics = Object.keys(TX.topics).map(k => [k, groupLabel(TX.topics[k][0]) + ': ' + topicLabel(k)]);
  const emos = Object.keys(TX.expressions).map(k => '<label><input type="checkbox" data-f="expressions" value="' + k + '"' + (r.ex.indexOf(k) >= 0 ? ' checked' : '') + '> ' + esc(exprLabel(k)) + '</label>').join('');
  d.querySelector('.edit').innerHTML =
    '<label>' + esc(t('f_subject')) + '<select data-f="subject">' + subj + '</select></label>'
    + '<label>' + esc(t('f_topic')) + '<select data-f="topic">' + opts(topics, r.topics[0]) + '</select></label>'
    + '<label>' + esc(t('f_kind')) + '<select data-f="kind">' + opts(Object.keys(TX.kinds).map(k => [k, kindLabel(k)]), r.kind) + '</select></label>'
    + '<label>' + esc(t('f_medium')) + '<select data-f="medium">' + opts(Object.keys(TX.mediums).map(k => [k, mediumLabel(k)]), r.medium) + '</select></label>'
    + '<label>' + esc(t('f_diff')) + '<select data-f="diff">' + opts([['', '—'], ['1', '1'], ['2', '2'], ['3', '3']], r.diff == null ? '' : r.diff) + '</select></label>'
    + '<label>' + esc(t('f_emotions')) + '<span class="emos-edit">' + emos + '</span></label>'
    + '<label class="inline"><input type="checkbox" data-f="usable"' + (r.usable ? ' checked' : '') + '> ' + esc(t('f_usable')) + '</label>';
}
function setCorr(id, field, value) {
  const r = BY[id], c = corr[id] || {};
  c[field] = value;
  const orig = {subject: r.subject, topic: r.topics[0] || 'other', kind: r.kind, medium: r.medium,
    diff: r.diff == null ? '' : r.diff, usable: r.usable ? 1 : 0, expressions: r.ex.slice().sort()};
  Object.keys(c).forEach(k => { if (JSON.stringify(c[k]) === JSON.stringify(orig[k]) || String(c[k]) === String(orig[k])) delete c[k]; });
  if (Object.keys(c).length) corr[id] = c; else delete corr[id];
  try { localStorage.setItem(KEY, JSON.stringify(corr)); } catch (e) {}
}
function refreshCard(id) {
  const old = document.querySelector('.card[data-id="' + id + '"]'); if (!old) return;
  const open = old.querySelector('details').open, tmp = document.createElement('div');
  tmp.innerHTML = card(BY[id]); const n = tmp.firstElementChild; old.replaceWith(n);
  if (open) { const d = n.querySelector('details'); buildEdit(d); d.open = true; }
}
function updateBar() { const n = Object.keys(corr).length; $('corr').hidden = !n; $('corr-n').textContent = n; }

/* ---------- конспекты ---------- */
const copyBtn = cmd => '<button class="copy" data-copy="' + esc(cmd) + '">' + esc(t('copy')) + '</button>';
const cmdLang = () => LANG === 'ru' ? '' : ' --text-lang ' + LANG;
function bestNotes(list) {
  const g = {};
  list.forEach(n => { const k = n.kind + '|' + n.key + '|' + n.book; (g[k] = g[k] || []).push(n); });
  return Object.keys(g).map(k => {
    const arr = g[k], own = arr.find(n => n.lang === LANG);
    if (own) return Object.assign({}, own, {shownLang: own.lang});
    const okTr = n => { const b = n.tr && n.tr[LANG]; if (!b) return false; const all = (b.points || []).map(p => p.text).concat(b.mistakes || [], b.checklist || []); return all.every(x => scriptOk(x, LANG)); };
    const tr = arr.find(okTr);
    if (tr) { const b = tr.tr[LANG]; return Object.assign({}, tr, {points: b.points || [], mistakes: b.mistakes || [], checklist: b.checklist || [], shownLang: LANG}); }
    return Object.assign({}, arr[0], {shownLang: arr[0].lang});
  });
}
function noteHtml(n) {
  const shown = new Set(), shownPh = new Set();            // каждая иллюстрация показывается в конспекте один раз
  const pages = p => p && p.length ? ' <span class="muted">(' + esc(t('page', p.join(', '))) + ')</span>' : '';
  const thumbs = (pgs, key, max) => {
    if (!pgs || !pgs.length) return {html: '', had: false};
    const set = new Set(pgs.map(Number));
    let rows = ROWS.filter(r => r.book === n.book && set.has(r.page));
    if (key) { const pri = rows.filter(r => r.subject === key || r.also.indexOf(key) >= 0 || r.topics.indexOf(key) >= 0); if (pri.length) rows = pri; }
    rows.sort((a, b) => (b.usable - a.usable) || (a.page - b.page));
    const fresh = rows.filter(r => !shown.has(r.id) && !(r.ph && shownPh.has(r.ph))).slice(0, max);
    fresh.forEach(r => { shown.add(r.id); if (r.ph) shownPh.add(r.ph); });
    return {had: rows.length > 0, html: fresh.map(r => '<img class="th" loading="lazy" src="' + esc(r.file) + '" title="' + esc(t('page', r.page)) + '" alt="">').join('')};
  };
  let h = '<div class="note"><div><b>' + esc(n.bookTitle) + '</b> <span class="muted">· ' + esc(n.title) + ' · ' + esc(n.shownLang) + '</span></div>';
  const key = n.kind === 'chapter' ? '' : n.key;
  if (n.points.length) h += '<h4>' + esc(t('notes_points')) + '</h4><ul>' + n.points.map(p => { const th = thumbs(p.pages, key, 4); return '<li>' + esc(p.text) + pages(p.pages) + (th.html ? '<div class="thumbs">' + th.html + '</div>' : (th.had ? ' <span class="muted">· ' + esc(t('see_above')) + '</span>' : '')) + '</li>'; }).join('') + '</ul>';
  if (n.mistakes.length) h += '<h4>' + esc(t('notes_mistakes')) + '</h4><ul>' + n.mistakes.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>';
  if (n.checklist.length) h += '<h4>' + esc(t('notes_check')) + '</h4><ul>' + n.checklist.map(x => '<li>☐ ' + esc(x) + '</li>').join('') + '</ul>';
  const gal = thumbs(n.pages, key, 14).html;
  if (gal) h += '<div class="gal"><h4>' + esc(t('notes_imgs')) + '</h4><div class="thumbs">' + gal + '</div></div>';
  if (n.shownLang !== LANG) { const c = 'python import_book.py --translate ' + LANG + ' --translate-what notes'; h += '<div class="muted">' + esc(t('notes_lang', n.shownLang)) + ' <code>' + esc(c) + '</code>' + copyBtn(c) + '</div>'; }
  return h + '</div>';
}
function renderNotes() {
  const el = $('notes-panel'), s = $('f-subject').value, tp = $('f-topic').value, book = $('f-book').value;
  $('btn-notes').hidden = !NOTES.length;
  let list = showAllNotes ? NOTES : NOTES.filter(n => (n.kind === 'subject' && n.key === s) || (n.kind === 'topic' && n.key === tp));
  if (book) list = list.filter(n => String(n.book) === book);
  list = bestNotes(list);
  if (list.length) {
    const title = showAllNotes ? t('notes_all') : (s && list.some(n => n.key === s) ? subjLabel(s) : topicLabel(tp));
    el.innerHTML = '<h3>' + esc(t('notes_btn')) + ': ' + esc(title) + '</h3>' + list.map(noteHtml).join('');
    el.hidden = false;
  } else if (!showAllNotes && (s || tp) && !(s && tp)) {
    const cmd = 'python import_book.py --notes ' + (s || tp) + cmdLang();
    el.innerHTML = '<span class="muted">' + esc(t('notes_missing', s ? subjLabel(s) : topicLabel(tp))) + '</span> <code>' + esc(cmd) + '</code>' + copyBtn(cmd);
    el.hidden = false;
  } else { el.hidden = true; }
}

/* ---------- перевод текстов карточек ---------- */
function needTranslate() {
  let total = 0, miss = 0;
  ROWS.forEach(r => {
    const d = r.desc || r.instr || r.bn; if (!d) return; total++;
    const x = r.tr && r.tr[LANG];
    if (!(x && (x.description || x.instruction || x.book_note)) && !scriptOk(d, LANG)) miss++;
  });
  return total > 0 && miss / total >= 0.3;
}
function renderBanner() {
  const el = $('tr-banner'); let dismissed = false;
  try { dismissed = localStorage.getItem('dt_trdis_' + LANG) === '1'; } catch (e) {}
  if (dismissed || !needTranslate()) { el.hidden = true; return; }
  const cmd = 'python import_book.py --translate ' + LANG + ' --translate-what cards,notes';
  el.innerHTML = '<button class="x" id="tr-x">×</button>' + esc(t('tr_banner')) + ' <code>' + esc(cmd) + '</code>' + copyBtn(cmd);
  el.hidden = false;
}
function renderReaders() {
  const el = $('readers'), rd = D.readers || [];
  el.hidden = !rd.length;
  el.innerHTML = rd.map(x => esc(t('reader')) + ': <a href="' + esc(x.href) + '" target="_blank">' + esc(x.title) + ' (' + esc(x.lang) + ')</a>' + (x.pdf ? ' <a href="' + esc(x.pdf) + '" target="_blank">PDF</a>' : '')).join(' ');
}
function copyText(s, btn) {
  const done = () => { const o = btn.textContent; btn.textContent = t('copied'); setTimeout(() => { btn.textContent = o; }, 1200); };
  const fb = () => { const ta = document.createElement('textarea'); ta.value = s; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); } catch (e) {} ta.remove(); done(); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(s).then(done, fb); else fb();
}

/* ---------- отрисовка ---------- */
const chip = (v, txt, on) => '<button class="chip' + (on ? ' on' : '') + '" data-v="' + esc(v) + '">' + esc(txt) + '</button>';
function groupKey(r) {
  const g = $('group').value;
  if (g === 'domain') return domLabel(subjDom(r.subject));
  if (g === 'subject') return subjLabel(r.subject);
  if (g === 'topic') return topicLabel(r.topics[0]);
  if (g === 'book') return r.bookTitle;
  return '';
}
function groupOrder() {
  const g = $('group').value;
  if (g === 'domain') return Object.keys(TX.domains).map(domLabel);
  if (g === 'subject') return Object.keys(TX.subjects).map(subjLabel);
  if (g === 'topic') return Object.keys(TX.topics).map(topicLabel);
  return null;
}
function renderChips() {
  const m = {}; let total = 0;
  ROWS.forEach(row => { const r = eff(row); if (pass(r, 'domain')) { total++; domainsOf(r).forEach(d => m[d] = (m[d] || 0) + 1); } });
  let h = chip('', t('all') + ' (' + total + ')', !domain);
  Object.keys(TX.domains).forEach(k => { if (m[k]) h += chip(k, domLabel(k) + ' (' + m[k] + ')', domain === k); });
  $('domains').innerHTML = h;
}
function renderEmo() {
  const any = ROWS.some(r => r.ex.length);
  $('emo').hidden = !any; if (!any) return;
  const m = {}; ROWS.forEach(row => { const r = eff(row); if (pass(r, 'emotion')) r.ex.forEach(e => m[e] = (m[e] || 0) + 1); });
  const keys = Object.keys(TX.expressions).filter(k => m[k]);
  $('emo-sum').textContent = t('emotions') + (emotion ? ': ' + exprLabel(emotion) : ' (' + keys.length + ')');
  let h = chip('', t('all'), !emotion); keys.forEach(k => h += chip(k, exprLabel(k) + ' (' + m[k] + ')', emotion === k));
  $('emos').innerHTML = h;
  if (emotion) $('emo').open = true;
}
function render() {
  const list = ROWS.filter(row => pass(eff(row), ''));
  renderChips(); renderEmo(); renderNotes(); renderBanner(); renderReaders();
  $('count').textContent = t('shown', list.length, ROWS.length);
  const slice = list.slice(0, shown), groups = {}, order = groupOrder();
  slice.forEach(r => { const k = groupKey(eff(r)); (groups[k] = groups[k] || []).push(r); });
  let keys = Object.keys(groups);
  if (order) keys.sort((a, b) => order.indexOf(a) - order.indexOf(b));
  let html = keys.map(k => (k ? '<h2>' + esc(k) + ' <span class="muted">(' + groups[k].length + ')</span></h2>' : '') + '<div class="grid">' + groups[k].map(card).join('') + '</div>').join('');
  if (!list.length) html = '<p class="muted">' + esc(t('none')) + '</p>';
  if (list.length > shown) html += '<button class="more" id="more">' + esc(t('more', list.length - shown)) + '</button>';
  $('main').innerHTML = html;
  updateBar();
}
function applyLang() {
  document.documentElement.lang = LANG === 'zh' ? 'zh-CN' : LANG;
  document.title = t('title');
  document.querySelectorAll('[data-i18n]').forEach(e => { e.textContent = t(e.dataset.i18n); });
  document.querySelectorAll('[data-i18n-ph]').forEach(e => { e.placeholder = t(e.dataset.i18nPh); });
  $('lang').value = LANG;
  setupControls(false); render();
}

function rerender() { shown = STEP; render(); }
document.querySelectorAll('header select, header input').forEach(el => { if (el.id !== 'lang') el.addEventListener(el.type === 'search' ? 'input' : 'change', rerender); });
$('lang').addEventListener('change', e => { LANG = e.target.value; try { localStorage.setItem('dt_lang', LANG); } catch (x) {} applyLang(); });
$('btn-notes').onclick = () => { showAllNotes = !showAllNotes; render(); };
$('reset').onclick = () => { document.querySelectorAll('header select').forEach(s => { if (s.id !== 'group' && s.id !== 'lang') s.value = ''; }); $('q').value = ''; $('f-review').checked = false; $('f-hide').checked = false; domain = ''; emotion = ''; showAllNotes = false; rerender(); };
$('domains').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; domain = b.dataset.v; rerender(); });
$('emos').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; emotion = b.dataset.v; rerender(); });
$('main').addEventListener('click', e => {
  if (e.target.id === 'more') { shown += STEP; render(); return; }
  if (e.target.tagName === 'IMG') { $('lb').querySelector('img').src = e.target.src; $('lb').hidden = false; }
});
$('main').addEventListener('toggle', e => { if (e.target.tagName === 'DETAILS') buildEdit(e.target); }, true);
$('main').addEventListener('change', e => {
  const f = e.target.dataset.f; if (!f) return;
  const id = e.target.closest('.card').dataset.id;
  let v;
  if (f === 'expressions') v = Array.from(e.target.closest('.edit').querySelectorAll('input[data-f="expressions"]:checked')).map(x => x.value).sort();
  else if (f === 'usable') v = e.target.checked ? 1 : 0;
  else if (f === 'diff') v = e.target.value === '' ? '' : Number(e.target.value);
  else v = e.target.value;
  setCorr(id, f, v); refreshCard(id); updateBar();
});
document.addEventListener('click', e => {
  const b = e.target.closest('button.copy'); if (b) copyText(b.dataset.copy, b);
  if (e.target.id === 'tr-x') { try { localStorage.setItem('dt_trdis_' + LANG, '1'); } catch (x) {} $('tr-banner').hidden = true; }
});
$('notes-panel').addEventListener('click', e => { if (e.target.tagName === 'IMG') { $('lb').querySelector('img').src = e.target.src; $('lb').hidden = false; } });
$('lb').onclick = () => { $('lb').hidden = true; };
document.addEventListener('keydown', e => { if (e.key === 'Escape') $('lb').hidden = true; });
$('clr').onclick = () => { if (confirm(t('confirm_clear'))) { corr = {}; try { localStorage.removeItem(KEY); } catch (e) {} render(); } };
$('dl').onclick = () => {
  const out = {version: 3, corrections: {}};
  Object.keys(corr).forEach(id => {
    const c = corr[id], o = {};
    ['subject', 'topic', 'kind', 'medium', 'usable', 'expressions'].forEach(k => { if (c[k] !== undefined) o[k] = c[k]; });
    if (c.diff !== undefined && c.diff !== '') o.difficulty = c.diff;
    out.corrections[id] = o;
  });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: 'application/json'}));
  a.download = 'corrections.json'; document.body.appendChild(a); a.click(); a.remove();
};
setupControls(true); applyLang();
</script></body></html>
"""
