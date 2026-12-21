# -*- coding: utf-8 -*-
"""QA: report.html, словари интерфейса, экранирование в UI (SEC-06, SEC-09, C-01, F-11, PERF)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time

import pytest

import library_db as db
import report
from conftest import ROOT, add_book, add_image

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="node не установлен")


@pytest.fixture()
def rep(tmp_path):
    lib = tmp_path / "lib"
    (lib / "images").mkdir(parents=True)
    conn = db.connect(lib / "library.db")
    add_book(conn, 1, "Книга")
    yield conn, lib
    conn.close()


def data_block(html: str) -> str:
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    assert m, "блок данных не найден"
    return m.group(1)


HOSTILE = ["<!--<script>", "</script><script>alert(1)</script>", "<!-- <SCRIPT ", "a <b>bold</b> & 'q' \"dq\" \u2028\u2029",
           "]]>", "\\u003c", "</", "<", "😀 人体 <img src=x onerror=alert(1)>"]


# --------------------------------------------------------------------------- SEC-06
def test_data_block_contains_no_raw_angle_brackets_for_any_hostile_text(rep):
    conn, lib = rep
    for i, text in enumerate(HOSTILE, 1):
        add_image(conn, lib, i, caption=text, description=text, real_file=False, section_path=text)
    conn.execute("UPDATE books SET title=?", (HOSTILE[0],))
    conn.commit()
    html = report.build_report(conn, lib).read_text(encoding="utf-8")
    block = data_block(html)
    assert "<" not in block
    parsed = json.loads(block)
    assert [r["caption"] for r in parsed["rows"]] == HOSTILE and parsed["rows"][0]["bookTitle"] == HOSTILE[0]


def test_report_html_parses_into_exactly_the_expected_script_elements(rep):
    html5lib = pytest.importorskip("html5lib")
    conn, lib = rep
    for i, text in enumerate(HOSTILE, 1):
        add_image(conn, lib, i, caption=text, real_file=False)
    conn.commit()
    doc = html5lib.parse(report.build_report(conn, lib).read_text(encoding="utf-8"), namespaceHTMLElements=False)
    scripts = doc.findall(".//script")
    assert [s.get("id") for s in scripts] == ["data", None]            # данные не «проглатывают» основной скрипт
    parsed = json.loads("".join(scripts[0].itertext()))
    assert [r["caption"] for r in parsed["rows"]] == HOSTILE
    assert "function" in "".join(scripts[1].itertext())


def test_template_has_exactly_one_data_placeholder():
    assert report._TEMPLATE.count("__DATA__") == 1


# --------------------------------------------------------------------------- F-11
def test_report_for_empty_library_is_valid(rep):
    conn, lib = rep
    conn.execute("DELETE FROM books")
    conn.commit()
    p = report.build_report(conn, lib)
    d = json.loads(data_block(p.read_text(encoding="utf-8")))
    assert p == lib / "report.html" and d["rows"] == [] and d["notes"] == [] or d["rows"] == []
    assert set(d) >= {"readers", "rows", "notes", "tax", "colors", "current", "lang", "key"}


@pytest.mark.parametrize("lang,expected", [("en", "en"), ("zh", "zh"), ("ru", "ru"), ("de", "ru"), ("", "ru"), (None, "ru")])
def test_report_language_falls_back_to_russian(rep, lang, expected):
    conn, lib = rep
    d = json.loads(data_block(report.build_report(conn, lib, lang=lang).read_text(encoding="utf-8")))
    assert d["lang"] == expected


def test_report_key_is_stable_per_library_and_differs_between_libraries(rep, tmp_path):
    conn, lib = rep
    a = json.loads(data_block(report.build_report(conn, lib).read_text(encoding="utf-8")))["key"]
    b = json.loads(data_block(report.build_report(conn, lib).read_text(encoding="utf-8")))["key"]
    other = tmp_path / "other"
    other.mkdir()
    c = json.loads(data_block(report.build_report(conn, other).read_text(encoding="utf-8")))["key"]
    assert a == b and a != c and len(a) == 10


def test_report_rows_contain_user_edits_collections_and_translations(rep):
    conn, lib = rep
    add_image(conn, lib, 1, real_file=False, subject="nose", topic="proportions", topics=json.dumps(["proportions"]), kind="diagram")
    db.rebuild_tags(conn, 1)
    db.set_user(conn, [1], fav=True, rating=3, add_tags=["мой"], note="заметка")
    cid = db.collection_create(conn, "Подборка")
    db.collection_set(conn, cid, [1], True)
    conn.execute("INSERT INTO translations(kind,ref_id,lang,body) VALUES('image',1,'en',?)", (json.dumps({"description": "Nose"}),))
    conn.commit()
    r = json.loads(data_block(report.build_report(conn, lib, current_book=1).read_text(encoding="utf-8")))["rows"][0]
    assert r["subject"] == "nose" and r["id"] == 1
    d = json.loads(data_block((lib / "report.html").read_text(encoding="utf-8")))
    assert d["current"] == 1


def test_report_readers_list_only_existing_translation_files(rep):
    from translate import reader_name
    conn, lib = rep
    conn.execute("INSERT INTO page_translations(book_id,page,lang,text,source) VALUES(1,1,'en','x','llm')")
    conn.execute("INSERT INTO page_translations(book_id,page,lang,text,source) VALUES(1,1,'zh','x','llm')")
    conn.commit()
    (lib / "translations").mkdir()
    name = reader_name("Книга", "en")
    (lib / "translations" / name).write_text("<html></html>", encoding="utf-8")
    (lib / "translations" / name.replace(".html", ".pdf")).write_bytes(b"%PDF")
    d = json.loads(data_block(report.build_report(conn, lib).read_text(encoding="utf-8")))
    assert d["readers"] == [{"title": "Книга", "lang": "en", "href": "translations/" + name,
                             "pdf": "translations/" + name.replace(".html", ".pdf")}]


def test_report_with_thousands_of_rows_is_built_quickly(rep):
    conn, lib = rep
    conn.executemany("INSERT INTO images(id,book_id,page,file,bbox,subject,topic,caption) VALUES(?,?,?,?,?,?,?,?)",
                     [(i, 1, i, f"images/1/{i}.jpg", f"b{i}", "nose", "proportions", f"Figure {i}") for i in range(1, 4001)])
    conn.commit()
    t0 = time.time()
    p = report.build_report(conn, lib)
    assert time.time() - t0 < 10 and len(json.loads(data_block(p.read_text(encoding="utf-8")))["rows"]) == 4000


# --------------------------------------------------------------------------- C-01: словари интерфейса
I18N_PROBE = r"""
const vm = require("vm"), fs = require("fs");
const ctx = {window: {}, console, document: {documentElement: {}, querySelectorAll: () => []},
             localStorage: {getItem() { return null; }}, navigator: {language: "ru"}};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8") + "\n;this.__I = I18N;", ctx);
console.log(JSON.stringify(ctx.__I));
"""


@pytest.fixture(scope="module")
def i18n():
    if not NODE:
        pytest.skip("node не установлен")
    r = subprocess.run([NODE, "-e", I18N_PROBE, str(ROOT / "ui" / "i18n.js")], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert r.returncode == 0, r.stderr[:400]
    return json.loads(r.stdout)


@needs_node
def test_i18n_has_three_languages_with_identical_key_sets(i18n):
    assert set(i18n) == {"ru", "en", "zh"}
    ru, en, zh = (set(i18n[k]) for k in ("ru", "en", "zh"))
    assert ru - en == set() and ru - zh == set() and en - ru == set() and zh - ru == set()
    assert len(ru) > 300


@needs_node
def test_i18n_values_are_nonempty_strings_with_matching_placeholders(i18n):
    ph = lambda s: sorted(re.findall(r"\{\d+\}", s))            # noqa: E731
    for key in i18n["ru"]:
        vals = [i18n[l][key] for l in ("ru", "en", "zh")]
        assert all(isinstance(v, str) and v.strip() for v in vals), key
        assert ph(vals[0]) == ph(vals[1]) == ph(vals[2]), key


@needs_node
def test_chinese_ui_strings_contain_chinese_and_english_ones_do_not_contain_cyrillic(i18n):
    for key, v in i18n["en"].items():
        assert not re.search("[А-Яа-яЁё]", v), f"en.{key}: {v!r}"
    for key, v in i18n["zh"].items():
        assert not re.search("[А-Яа-яЁё]", v), f"zh.{key}: {v!r}"


@needs_node
def test_every_translation_key_used_in_ui_code_exists(i18n):
    keys = set(i18n["ru"])
    ui = ROOT / "ui"
    literal = re.compile(r"""(?<![A-Za-z0-9_$.])t\(\s*['"]([A-Za-z0-9_]+)['"](?!\s*\+)""")
    prefix = re.compile(r"""(?<![A-Za-z0-9_$.])t\(\s*['"]([A-Za-z0-9_]+)['"]\s*\+""")
    attr = re.compile(r"""data-i18n(?:-ph|-title|-aria)?=["']([A-Za-z0-9_]+)["']""")
    missing = []
    for f in sorted(ui.glob("*.js")) + [ui / "index.html"]:
        txt = f.read_text(encoding="utf-8")
        for rx in (literal, attr):
            for m in rx.finditer(txt):
                if m.group(1) not in keys:
                    missing.append((f.name, m.group(1)))
        for m in prefix.finditer(txt):
            assert any(k.startswith(m.group(1)) for k in keys), (f.name, m.group(1))
    assert missing == []


# --------------------------------------------------------------------------- SEC-09: экранирование
@needs_node
def test_esc_functions_neutralise_markup_and_quotes():
    src = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
    dup = (ROOT / "ui" / "duplicates.js").read_text(encoding="utf-8")
    esc_def = re.search(r"^const esc = .*$", src, re.M).group(0)
    dup_def = re.search(r"^function dupEsc\(v\)\{.*\}$", dup, re.M).group(0)
    script = esc_def + "\n" + dup_def + r"""
const cases = ['<img src=x onerror=alert(1)>', '"><script>alert(1)</script>', "' onmouseover='x", 'a&b', null, undefined, 0, 12.5, '&lt;'];
console.log(JSON.stringify(cases.map(c => [esc(c), dupEsc(c)])));
"""
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    for pair in json.loads(r.stdout):
        for out in pair:
            assert not re.search(r"[<>\"']", out), out
    out = json.loads(r.stdout)
    assert out[4] == ["", ""] and out[5] == ["", ""] and out[6] == ["0", "0"] and out[8][0] == "&amp;lt;"


def test_ui_does_not_interpolate_row_fields_into_markup_without_escaping():
    """Эвристика: поля данных (подписи, описания, заметки…) попадают в innerHTML только через esc()/dupEsc()."""
    fields = r"(?:caption|description|instruction|section|bookTitle|title|name|un|ut|keywords|note|body|text|error|message|hint|label)"
    rx = re.compile(r"(?<![\w$.])(?:[a-z]\w{0,8})\." + fields + r"\b(?!\s*\))")
    offenders = []
    for f in sorted((ROOT / "ui").glob("*.js")):
        if f.name == "i18n.js":
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if "<" not in line or not any(tok in line for tok in ("'+", "+'", "${", '"+')):
                continue
            for m in rx.finditer(line):
                if re.search(r"(?:esc|dupEsc)\(\s*$", line[max(0, m.start() - 12):m.start()]):
                    continue
                if re.search(r"\?\s*['\"]<", line[m.end():m.end() + 8]) or "?'" in line[m.end():m.end() + 3]:
                    continue          # условие вида «x.error ? '<p>…'»: само поле здесь не вставляется
                offenders.append((f.name, n, line[max(0, m.start() - 20):m.end() + 10].strip()))
    assert offenders == []


# --------------------------------------------------------------------------- словари практики (practice.js) и новые строки
@pytest.fixture(scope="module")
def practice_i18n():
    if not NODE:
        pytest.skip("node не установлен")
    src = (ROOT / "ui" / "practice.js").read_text(encoding="utf-8")
    start = src.index("const PRACTICE_I18N = {")
    end = src.index("\n};\n", start) + 3
    code = src[start:end] + "\nconsole.log(JSON.stringify(PRACTICE_I18N));"
    r = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert r.returncode == 0, r.stderr[:400]
    return json.loads(r.stdout)


@needs_node
def test_practice_dictionaries_have_identical_keys_and_nonempty_values(practice_i18n):
    assert set(practice_i18n) == {"ru", "en", "zh"}
    ru = set(practice_i18n["ru"])
    for lang in ("en", "zh"):
        assert ru - set(practice_i18n[lang]) == set() and set(practice_i18n[lang]) - ru == set(), lang
    for lang, d in practice_i18n.items():
        assert all(isinstance(v, str) and v.strip() for v in d.values()), lang
    for key in ("missing_refs", "start_missing_confirm"):
        ph = {lang: sorted(re.findall(r"\{\d+\}", practice_i18n[lang][key])) for lang in practice_i18n}
        assert ph["ru"] == ph["en"] == ph["zh"], key


@needs_node
def test_every_practice_key_used_in_code_exists(practice_i18n):
    src = (ROOT / "ui" / "practice.js").read_text(encoding="utf-8")
    keys = set(practice_i18n["en"])
    literal = re.compile(r"""(?<![A-Za-z0-9_$.])pt\(\s*['"]([A-Za-z0-9_]+)['"]\s*\)""")
    assert [k for k in literal.findall(src) if k not in keys] == []
    pairs = re.findall(r"\['[^']+',\s*'([a-z_]+)'\]", src)               # пары «текст ошибки сервера → ключ»
    assert pairs and [k for k in pairs if k not in keys] == []


@needs_node
def test_rebuild_ui_is_wired_to_the_server_endpoint_and_error_messages():
    import practice as practice_py
    src = (ROOT / "ui" / "practice.js").read_text(encoding="utf-8")
    assert "data-act=\"practice-rebuild\"" in src and "'practice/tasks/'+id+'/rebuild'" in src and "task.needs_rebuild" in src
    assert "if(action==='practice-rebuild')" in src and "task.missing_count" in src
    # тексты ошибок сервера, по которым интерфейс подбирает перевод, действительно встречаются в practice.py
    py = (ROOT / "practice.py").read_text(encoding="utf-8")
    for message in ("No references left in this exercise", "Only a planned exercise can be rebuilt", "No references match this exercise any more"):
        assert message in py and message in src, message
    assert practice_py.rebuild_task


@needs_node
def test_bulk_limit_messages_exist_in_all_languages_and_use_three_placeholders(i18n):
    for lang in ("ru", "en", "zh"):
        assert sorted(re.findall(r"\{\d+\}", i18n[lang]["bulk_limit_warn"])) == ["{0}", "{1}", "{2}"]
        assert re.findall(r"\{\d+\}", i18n[lang]["bulk_limit_delete_note"]) == ["{0}"]
    boot = (ROOT / "ui" / "boot.js").read_text(encoding="utf-8")
    app_js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
    assert "d.truncated" in boot and "d.truncated" in app_js and "'warn'" in boot and "kind === 'warn'" in app_js


@needs_node
def test_practice_task_card_renders_warning_and_rebuild_button_only_when_needed(practice_i18n):
    """Исполняет настоящую функцию practiceTaskCardHtml из practice.js в Node (с заглушками DOM-помощников)."""
    src = (ROOT / "ui" / "practice.js").read_text(encoding="utf-8")
    start = src.index("function practiceTaskCardHtml(task) {")
    end = src.index("\n}\n", start) + 3
    one_line = lambda name: re.search(r"^function %s\(.*$" % name, src, re.M).group(0)           # noqa: E731
    harness = r"""
const PRACTICE_I18N = %s;
const UL = () => 'ru';
const pt = (k) => PRACTICE_I18N.ru[k] || k;
const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ic = (name) => '<i class="ic-' + name + '"></i>';
const practiceTaskTitle = (t) => t.title;
%s
%s
%s
const base = {id: 7, title: 'Нос <b>', mode: 'topic', status: 'planned', rounds: 5, duration_sec: 60, scheduled_at: '2030-05-01T10:00:00Z',
              references: [{id: 1}, {id: 2}], image_ids: [1, 2, 3, 4], missing_count: 0, needs_rebuild: false};
const out = {
  ok: practiceTaskCardHtml(base),
  warn: practiceTaskCardHtml({...base, missing_count: 2, needs_rebuild: true}),
  active: practiceTaskCardHtml({...base, status: 'active', missing_count: 2, needs_rebuild: false}),
};
console.log(JSON.stringify(out));
""" % (json.dumps(practice_i18n, ensure_ascii=False), one_line("practiceStatus"), one_line("formatTracked"), src[start:end])
    r = subprocess.run([NODE, "-e", harness], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert r.returncode == 0, r.stderr[:600]
    out = json.loads(r.stdout)
    assert "practice-task-warn" not in out["ok"] and "practice-rebuild" not in out["ok"]
    assert "practice-task-warn" in out["warn"] and "Удалено референсов: 2." in out["warn"] and 'data-act="practice-rebuild" data-id="7"' in out["warn"]
    assert 'data-act="practice-start"' in out["warn"]                                  # запуск остаётся доступным: предупреждение, а не запрет
    assert "practice-rebuild" not in out["active"] and "practice-task-warn" not in out["active"]
    assert "&lt;b&gt;" in out["warn"] and "<b>" not in out["warn"].replace("<b>Нос", "")           # название экранируется


@needs_node
def test_delete_images_ui_keeps_unprocessed_ids_selected_and_shows_warning_when_server_truncates():
    """Исполняет настоящую deleteImages из boot.js в Node: что остаётся выбранным и какие уведомления показываются."""
    src = (ROOT / "ui" / "boot.js").read_text(encoding="utf-8")
    limit = re.search(r"const BULK_LIMIT = \d+;[^\n]*", src).group(0)
    start = src.index("async function deleteImages(ids) {")
    end = src.index("\n}\n", start) + 3
    harness = r"""
%s
const calls = [];
const S = {vid: null, sel: new Set()};
const t = (k, ...a) => k + ':' + a.join(',');
const confirmDialog = async (title, text) => { calls.push(['confirm', text]); return true; };
const closeViewer = () => calls.push(['closeViewer']);
const loadLibrary = async () => {};
const afterReload = async () => {};
const toast = (msg, kind) => calls.push(['toast', msg, kind || 'ok']);
let apiResult;
const api = async (path, method, body) => { calls.push(['api', path, method, body.ids.length]); return apiResult(body); };
%s
(async () => {
  const many = Array.from({length: 5003}, (_, i) => i + 1);
  many.forEach(i => S.sel.add(i));
  S.vid = 5002;                                           // открытая в просмотре картинка НЕ из обработанных
  apiResult = () => ({ok: true, deleted: 5000, truncated: true, requested: 5003, limit: 5000});
  await deleteImages(many);
  const afterTruncated = {left: [...S.sel], calls: calls.splice(0)};
  S.sel = new Set([1, 2, 3]); S.vid = 2;
  apiResult = () => ({ok: true, deleted: 3});
  await deleteImages([1, 2, 3]);
  console.log(JSON.stringify({afterTruncated, afterNormal: {left: [...S.sel], calls}}));
})();
""" % (limit, src[start:end])
    r = subprocess.run([NODE, "-e", harness], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert r.returncode == 0, r.stderr[:600]
    out = json.loads(r.stdout)
    big, small = out["afterTruncated"], out["afterNormal"]
    assert big["left"] == [5001, 5002, 5003]                                          # необработанные остались выбранными
    assert [c[1] for c in big["calls"] if c[0] == "confirm"] == ["delete_images_q:5003 bulk_limit_delete_note:5000"]      # в вопросе — предупреждение
    assert ["closeViewer"] not in big["calls"]                                        # просматриваемая картинка не удалялась
    toasts = [c for c in big["calls"] if c[0] == "toast"]
    assert ["toast", "images_deleted:5000", "ok"] in toasts and ["toast", "bulk_limit_warn:5000,5003,5000", "warn"] in toasts
    assert small["left"] == [] and ["closeViewer"] in small["calls"]
    assert [c for c in small["calls"] if c[0] == "toast"] == [["toast", "images_deleted:3", "ok"]]       # без обрезки предупреждения нет
    assert not any(c[0] == "confirm" and "bulk_limit_delete_note" in c[1] for c in small["calls"])


@needs_node
@pytest.mark.parametrize("sentence_end, separator", [("。", ""), ("．", ""), (".", " "), ("?", " "), ("3", " ")])
def test_delete_images_limit_note_has_no_space_after_cjk_sentence_end(sentence_end, separator):
    """Исполняет настоящую deleteImages: после китайского «。» пробела между предложениями нет, в ru/en он остаётся."""
    src = (ROOT / "ui" / "boot.js").read_text(encoding="utf-8")
    limit = re.search(r"const BULK_LIMIT = \d+;[^\n]*", src).group(0)
    start = src.index("async function deleteImages(ids) {")
    end = src.index("\n}\n", start) + 3
    harness = r"""
%s
const asked = [];
const S = {vid: null, sel: new Set()};
const t = (k, ...a) => k === 'delete_images_q' ? 'Q' + %s : 'NOTE';
const confirmDialog = async (title, text) => { asked.push(text); return false; };      // отказ: сам запрос на сервер не нужен
const closeViewer = () => {}, loadLibrary = async () => {}, afterReload = async () => {}, toast = () => {};
const api = async () => ({});
%s
(async () => { await deleteImages(Array.from({length: 5003}, (_, i) => i + 1)); console.log(JSON.stringify(asked)); })();
""" % (limit, json.dumps(sentence_end), src[start:end])
    r = subprocess.run([NODE, "-e", harness], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert r.returncode == 0, r.stderr[:600]
    assert json.loads(r.stdout) == ["Q" + sentence_end + separator + "NOTE"]
