'use strict';
/* Окна и формы: импорт, разметка, перевод, конспекты, настройки, подборки, панель задач. */

// Startup checks may finish before the main UI is rendered. Keep the result until
// the interface is ready so an update dialog cannot interrupt the boot sequence.
let _appBootReady = false;
let _pendingUpdateNotice = null;

const NATIVE_LANGS = [['ru', 'Русский'], ['en', 'English'], ['zh', '中文（简体）'], ['zh-tw', '中文（繁體）'], ['ja', '日本語'], ['ko', '한국어'],
  ['de', 'Deutsch'], ['fr', 'Français'], ['es', 'Español'], ['it', 'Italiano'], ['pt', 'Português'], ['tr', 'Türkçe'], ['uk', 'Українська'],
  ['pl', 'Polski'], ['ar', 'العربية'], ['vi', 'Tiếng Việt'], ['th', 'ไทย']];
function langOptions(sel) {
  const known = NATIVE_LANGS.some(l => l[0] === sel);
  return NATIVE_LANGS.map(([k, n]) => '<option value="' + k + '"' + (k === sel ? ' selected' : '') + '>' + esc(n) + ' (' + k + ')</option>').join('') +
    '<option value="__custom"' + (!known && sel ? ' selected' : '') + '>' + esc(t('other_lang')) + '</option>';
}
function langPicker(id, sel) {
  const known = NATIVE_LANGS.some(l => l[0] === sel);
  return '<div style="display:flex;gap:8px"><select class="select" id="' + id + '" style="flex:1;max-width:none">' + langOptions(sel) + '</select>' +
    '<input class="field" id="' + id + '_c" type="text" placeholder="' + esc(t('other_lang_ph')) + '" value="' + (known ? '' : esc(sel || '')) + '" style="flex:1;' + (known || !sel ? 'display:none' : '') + '"></div>';
}
function bindLangPicker(m, id) {
  const sel = $('#' + id, m.el), c = $('#' + id + '_c', m.el);
  sel.addEventListener('change', () => { c.style.display = sel.value === '__custom' ? '' : 'none'; if (sel.value === '__custom') c.focus(); });
}
function readLangPicker(m, id) {
  const sel = $('#' + id, m.el), c = $('#' + id + '_c', m.el);
  return sel.value === '__custom' ? c.value.trim() : sel.value;
}

/* ------------------------------------------------------------------ окно */
function openModal(o) {
  const root = $('#modal-root');
  const back = document.createElement('div');
  back.className = 'mback';
  const btns = o.buttons || [{label: t('close'), kind: '', onClick: () => true}];
  back.innerHTML = '<div class="modal ' + (o.cls || '') + '" role="dialog"><div class="mh"><h2>' + esc(o.title) + '</h2><button class="ibtn" data-m="x">' + ic('x', 18) + '</button></div>' +
    (o.tabs ? '<div class="tabs-s">' + o.tabs.map((x, i) => '<button data-tab="' + i + '" class="' + (i === 0 ? 'on' : '') + '">' + esc(x) + '</button>').join('') + '</div>' : '') +
    '<div class="mb">' + o.body + '</div><div class="mf">' + (o.footLeft ? '<span class="left">' + o.footLeft + '</span>' : '') +
    btns.map((b, i) => '<button class="btn ' + (b.kind || '') + '" data-b="' + i + '">' + b.label + '</button>').join('') + '</div></div>';
  root.appendChild(back);
  const m = {el: back, close() { back.remove(); if (o.onClose) o.onClose(); }, btn(i) { return $('[data-b="' + i + '"]', back); }};
  back.addEventListener('mousedown', e => { if (e.target === back && o.dismiss !== false) m.close(); });
  back.addEventListener('click', async e => {
    if (e.target.closest('[data-m="x"]')) return m.close();
    const tb = e.target.closest('[data-tab]');
    if (tb && o.onTab) { $$('.tabs-s button', back).forEach(b => b.classList.toggle('on', b === tb)); o.onTab(+tb.dataset.tab, m); return; }
    const b = e.target.closest('[data-b]');
    if (!b) return;
    const def = btns[+b.dataset.b];
    if (!def || b.disabled) return;
    try { const keep = def.onClick ? await def.onClick(m) : true; if (keep !== false) m.close(); } catch (err) { toast(err.message || String(err), 'err'); }
  });
  if (o.onMount) o.onMount(m);
  const first = $('input[type=text],input[type=number],select', back); if (first && o.focus !== false) first.focus();
  return m;
}
function confirmDialog(title, text, okLabel, danger) {
  return new Promise(res => {
    let done = false;
    openModal({title, cls: 'narrow', body: '<p style="margin:6px 0;line-height:1.55">' + esc(text) + '</p>',
      buttons: [{label: esc(t('cancel')), onClick: () => { done = true; res(false); }}, {label: esc(okLabel || 'OK'), kind: danger ? 'danger' : 'primary', onClick: () => { done = true; res(true); }}],
      onClose: () => { if (!done) res(false); }});
  });
}
function promptDialog(title, label, value, okLabel) {
  return new Promise(res => {
    let done = false;
    const m = openModal({title, cls: 'narrow', body: '<div class="fr"><label>' + esc(label) + '</label><input class="field" id="pv" type="text" maxlength="200" value="' + esc(value || '') + '"></div>',
      buttons: [{label: esc(t('cancel')), onClick: () => { done = true; res(null); }},
        {label: esc(okLabel || t('save')), kind: 'primary', onClick: m2 => { const v = $('#pv', m2.el).value.trim(); if (!v) return false; done = true; res(v); }}],
      onClose: () => { if (!done) res(null); }});
    $('#pv', m.el).addEventListener('keydown', e => { if (e.key === 'Enter') $('[data-b="1"]', m.el).click(); });
    $('#pv', m.el).select();
  });
}
const modalOpen = () => !!$('#modal-root .mback');

/* ------------------------------------------------------------------ загрузка PDF */
function uploadPdf(file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/upload?name=' + encodeURIComponent(file.name));
    xhr.upload.onprogress = e => { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
    xhr.onload = () => { let d = {}; try { d = JSON.parse(xhr.responseText); } catch (e) { /* ничего */ } xhr.status < 300 ? resolve(d.path) : reject(new Error(serverText(d.error) || xhr.statusText)); };
    xhr.onerror = () => reject(new Error(t('upload_failed')));
    xhr.send(file);
  });
}
const baseName = p => String(p || '').split(/[\\/]/).pop();
const stemName = p => baseName(p).replace(/\.pdf$/i, '');
function levelHint(l) { return t('level_hint_' + l); }
function lmWarn(level) {
  if (level === 'none' || (S.lm && S.lm.ok)) return '';
  return '<div class="alert">' + ic('alert', 16) + '<div>' + esc(t('lm_warn')) + ' <a href="#" data-act="settings" style="color:var(--acc2)">' + esc(t('open_settings')) + '</a></div></div>';
}

function openImport(pre) {
  pre = pre || {};
  const st = {path: pre.path || '', level: S.cfg.level || 'medium', translateCards: true};
  const body = () => '<div class="drop" id="dz"><div id="dzc"></div></div>' +
    '<input type="file" id="pdfinput" accept="application/pdf,.pdf" style="display:none">' +
    '<div class="fr"><label>' + esc(t('book_title')) + '</label><input class="field" id="i_title" type="text" maxlength="200"></div>' +
    '<div class="fr"><label>' + esc(t('analysis_level')) + '</label><div class="seg" id="i_level">' +
    ['none', 'fast', 'medium', 'full'].map(l => '<button data-v="' + l + '">' + esc(t('level_' + l)) + '</button>').join('') + '</div><div class="hint" id="i_lh"></div></div>' +
    '<div id="i_warn"></div>' +
    '<div class="fr2"><div class="fr"><label>' + esc(t('pages_range')) + '</label><input class="field" id="i_pages" type="text" placeholder="' + esc(t('pages_range_ph')) + '"><div class="hint">' + esc(t('pages_range_hint')) + '</div></div>' +
    '<div class="fr"><label>' + esc(t('import_mode')) + '</label><select class="select" id="i_mode" style="max-width:none;width:100%"><option value="auto">' + esc(t('mode_auto')) + '</option><option value="figures">' + esc(t('mode_figures')) + '</option><option value="pages">' + esc(t('mode_pages')) + '</option></select></div></div>' +
    '<div class="fr"><label>' + esc(t('book_hint')) + '</label><input class="field" id="i_hint" type="text" maxlength="400" placeholder="' + esc(t('book_hint_ph')) + '"><div class="hint">' + esc(t('book_hint_hint')) + '</div></div>' +
    '<label class="tgl on" id="i_tc"><span class="sl"></span><span>' + esc(t('translate_cards_after_import')) + '</span></label><div class="hint">' + esc(t('translate_cards_after_import_hint')) + '</div>' +
    '<label class="tgl" id="i_nv"><span class="sl"></span><span>' + esc(t('no_vector')) + '</span></label>';
  const m = openModal({
    title: t('import_pdf'), cls: 'wide', body: body(), focus: false,
    buttons: [{label: esc(t('cancel')), onClick: () => true}, {label: ic('play', 14) + ' ' + esc(t('start')), kind: 'primary', onClick: async m2 => {
      if (!st.path) { toast(t('choose_pdf_first'), 'err'); return false; }
      const params = {pdf: st.path, title: $('#i_title', m2.el).value.trim(), level: st.level, pages: $('#i_pages', m2.el).value.trim(),
        mode: $('#i_mode', m2.el).value, hint: $('#i_hint', m2.el).value.trim(), no_vector: $('#i_nv', m2.el).classList.contains('on'),
        translate_cards_to: $('#i_tc', m2.el).classList.contains('on') ? UL() : ''};
      await startJob('import', params);
    }}],
    onMount: m2 => {
      const dz = $('#dz', m2.el), dzc = $('#dzc', m2.el), inp = $('#pdfinput', m2.el);
      const draw = (extra) => {
        dzc.innerHTML = st.path ? '<div class="file">' + ic('fileText', 22) + '<span>' + esc(baseName(st.path)) + '</span></div><div style="margin-top:12px"><button class="btn sm" data-x="browse">' + esc(t('change_file')) + '</button></div>' :
          '<div style="margin-bottom:12px">' + ic('upload', 30) + '</div><div><b>' + esc(t('drop_pdf')) + '</b></div><div style="margin:8px 0 14px">' + esc(t('or')) + '</div><button class="btn primary" data-x="browse">' + esc(t('browse')) + '</button>' + (extra || '');
      };
      const setPath = p => { st.path = p; const ti = $('#i_title', m2.el); if (!ti.value) ti.value = stemName(p); draw(); };
      const doUpload = async file => {
        if (!/\.pdf$/i.test(file.name)) { toast(t('only_pdf'), 'err'); return; }
        dzc.innerHTML = '<div class="file">' + ic('upload', 20) + '<span>' + esc(file.name) + '</span></div><div class="bar" style="margin:14px 0 4px"><i id="upb" style="width:0"></i></div><div class="faint" id="upt">' + esc(t('uploading')) + '</div>';
        try { const p = await uploadPdf(file, f => { const b = $('#upb', m2.el); if (b) b.style.width = Math.round(f * 100) + '%'; }); setPath(p); } catch (e) { toast(e.message, 'err'); draw(); }
      };
      m2.upload = doUpload;
      draw();
      dz.addEventListener('click', async e => {
        if (!e.target.closest('[data-x="browse"]')) return;
        const btn = e.target.closest('button'); btn.disabled = true;
        try {
          const d = await post('pick-file', {kind: 'pdf'});
          if (d.path) setPath(d.path); else if (d.error) { inp.click(); } else { draw(); }
        } catch (err) { inp.click(); } finally { btn.disabled = false; }
      });
      inp.addEventListener('change', () => { if (inp.files[0]) doUpload(inp.files[0]); });
      ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add('over'); }));
      ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove('over'); }));
      dz.addEventListener('drop', e => { e.stopPropagation(); const f = e.dataTransfer.files[0]; if (f) doUpload(f); });
      const lvl = () => { $$('#i_level button', m2.el).forEach(b => b.classList.toggle('on', b.dataset.v === st.level)); $('#i_lh', m2.el).textContent = levelHint(st.level); $('#i_warn', m2.el).innerHTML = lmWarn(st.level); };
      $('#i_level', m2.el).addEventListener('click', e => { const b = e.target.closest('button'); if (b) { st.level = b.dataset.v; lvl(); } });
      $('#i_nv', m2.el).addEventListener('click', e => e.currentTarget.classList.toggle('on'));
      $('#i_tc', m2.el).addEventListener('click', e => e.currentTarget.classList.toggle('on'));
      lvl();
      if (pre.file) doUpload(pre.file); else if (st.path) setPath(st.path);
    },
  });
  return m;
}

async function startJob(kind, params, title) {
  const d = await post('jobs', {kind, params, title});
  toast(t('job_started') + ': ' + d.job.title);
  await refreshJobs(true);
  openDrawer(d.job.id);
  return d.job;
}

/* ------------------------------------------------------------------ книга: разметка, перевод, конспекты */
function bookSelect(id, sel, allowAll) {
  return '<select class="select" id="' + id + '" style="max-width:none;width:100%">' + (allowAll ? '<option value="">' + esc(t('all_books')) + '</option>' : '') +
    S.books.map(b => '<option value="' + b.id + '"' + (String(b.id) === String(sel) ? ' selected' : '') + '>' + esc(b.title) + '</option>').join('') + '</select>';
}
function openAnalyze(bookId) {
  if (!S.books.length) return toast(t('no_books'), 'err');
  const st = {level: S.cfg.level === 'fast' ? 'medium' : (S.cfg.level || 'medium')};
  openModal({
    title: t('analyze_title'), cls: 'wide', focus: false,
    body: '<div class="fr"><label>' + esc(t('book')) + '</label>' + bookSelect('a_book', bookId || S.f.book || S.books[0].id) + '</div>' +
      '<div class="fr"><label>' + esc(t('analysis_level')) + '</label><div class="seg" id="a_level">' + ['fast', 'medium', 'full'].map(l => '<button data-v="' + l + '">' + esc(t('level_' + l)) + '</button>').join('') + '</div><div class="hint" id="a_lh"></div></div>' +
      '<div id="a_warn"></div>' +
      '<div class="fr"><label>' + esc(t('what_to_do')) + '</label><div class="checks">' +
      '<span class="check on" data-c="new">' + esc(t('an_new')) + '</span><span class="check" data-c="reanalyze">' + esc(t('an_reanalyze')) + '</span><span class="check" data-c="usable">' + esc(t('an_only_usable')) + '</span></div><div class="hint">' + esc(t('an_hint')) + '</div></div>' +
      '<div class="fr2"><div class="fr"><label>' + esc(t('an_below')) + '</label><input class="field" id="a_below" type="number" min="0" max="1" step="0.05" placeholder="0.5"><div class="hint">' + esc(t('an_below_hint')) + '</div></div>' +
      '<div class="fr"><label>' + esc(t('pages_range')) + '</label><input class="field" id="a_pages" type="text" placeholder="' + esc(t('pages_range_ph')) + '"></div></div>' +
      '<div class="fr"><label>' + esc(t('an_domain')) + '</label><select class="select" id="a_dom" style="max-width:none;width:100%"><option value="">' + esc(t('an_all_domains')) + '</option>' + Object.keys(S.tax.domains).map(k => '<option value="' + k + '">' + esc(lab.domain(k)) + '</option>').join('') + '</select></div>',
    buttons: [{label: esc(t('cancel')), onClick: () => true}, {label: ic('play', 14) + ' ' + esc(t('start')), kind: 'primary', onClick: async m => {
      const on = c => $('[data-c="' + c + '"]', m.el).classList.contains('on');
      const dom = $('#a_dom', m.el).value;
      await startJob('analyze', {book: $('#a_book', m.el).value, level: st.level, reanalyze: on('reanalyze'), only_usable: on('usable'),
        below: $('#a_below', m.el).value, pages: $('#a_pages', m.el).value.trim(), domains: dom ? [dom] : []});
    }}],
    onMount: m => {
      const lvl = () => { $$('#a_level button', m.el).forEach(b => b.classList.toggle('on', b.dataset.v === st.level)); $('#a_lh', m.el).textContent = levelHint(st.level); $('#a_warn', m.el).innerHTML = lmWarn(st.level); };
      $('#a_level', m.el).addEventListener('click', e => { const b = e.target.closest('button'); if (b) { st.level = b.dataset.v; lvl(); } });
      $$('.check', m.el).forEach(c => c.addEventListener('click', () => { if (c.dataset.c !== 'new') c.classList.toggle('on'); }));
      lvl();
    },
  });
}

async function openTranslate(bookId) {
  const st = {what: new Set(['pages', 'cards', 'notes'])};
  let sys = null;
  try { sys = await api('system'); } catch (e) { /* не критично */ }
  const lang0 = S.cfg.ui_lang === 'zh' ? 'zh' : (S.cfg.ui_lang === 'en' ? 'ru' : 'en');
  const m = openModal({
    title: t('translate_title'), cls: 'wide', focus: false,
    body: '<div class="fr"><label>' + esc(t('target_lang')) + '</label>' + langPicker('t_lang', lang0) + '<div class="hint">' + esc(t('target_lang_hint')) + '</div></div>' +
      '<div class="fr"><label>' + esc(t('translate_what')) + '</label><div class="checks" id="t_what">' +
      ['pages', 'cards', 'notes'].map(k => '<span class="check on" data-c="' + k + '">' + esc(t('tw_' + k)) + '</span>').join('') + '</div><div class="hint">' + esc(t('tw_hint')) + '</div></div>' +
      '<div class="fr2"><div class="fr"><label>' + esc(t('book')) + '</label>' + bookSelect('t_book', bookId || S.f.book || (S.books[0] && S.books[0].id), true) + '</div>' +
      '<div class="fr"><label>' + esc(t('pages_range')) + '</label><input class="field" id="t_pages" type="text" placeholder="' + esc(t('pages_range_ph')) + '"><div class="hint">' + esc(t('tp_hint')) + '</div></div></div>' +
      '<div id="t_ocr"></div>' +
      '<details style="margin-top:6px"><summary class="muted" style="cursor:pointer;padding:6px 0">' + esc(t('advanced')) + '</summary>' +
      '<div class="fr2"><div class="fr"><label>' + esc(t('tr_mode')) + '</label><select class="select" id="t_mode" style="max-width:none;width:100%">' + ['auto', 'text', 'render', 'read'].map(k => '<option value="' + k + '">' + esc(t('trm_' + k)) + '</option>').join('') + '</select></div>' +
      '<div class="fr"><label>' + esc(t('ocr_engine')) + '</label><select class="select" id="t_ocr_e" style="max-width:none;width:100%">' + ['auto', 'tesseract', 'easyocr', 'rapidocr', 'vlm'].map(k => '<option value="' + k + '"' + (S.cfg.ocr === k ? ' selected' : '') + '>' + esc(t('ocr_' + k)) + '</option>').join('') + '</select></div></div>' +
      '<div class="fr2"><div class="fr"><label>' + esc(t('ocr_lang')) + '</label><input class="field" id="t_ocr_l" type="text" value="' + esc(S.cfg.ocr_lang || 'en') + '"><div class="hint">' + esc(t('ocr_lang_hint')) + '</div></div>' +
      '<div class="fr"><label>' + esc(t('font_file')) + '</label><input class="field" id="t_font" type="text" value="' + esc(S.cfg.font || '') + '" placeholder="C:\\Windows\\Fonts\\arial.ttf"></div></div>' +
      '<div class="checks"><span class="check" data-c="refresh">' + esc(t('tr_refresh')) + '</span></div></details>',
    buttons: [{label: esc(t('cancel')), onClick: () => true}, {label: ic('play', 14) + ' ' + esc(t('start')), kind: 'primary', onClick: async m2 => {
      const lang = readLangPicker(m2, 't_lang');
      if (!lang) { toast(t('choose_lang'), 'err'); return false; }
      const what = [...st.what];
      if (!what.length) { toast(t('choose_what'), 'err'); return false; }
      const book = $('#t_book', m2.el).value;
      if (what.includes('pages') && !book) { toast(t('pages_need_book'), 'err'); return false; }
      await startJob('translate', {lang, what, book, pages: $('#t_pages', m2.el).value.trim(), mode: $('#t_mode', m2.el).value, ocr: $('#t_ocr_e', m2.el).value,
        ocr_lang: $('#t_ocr_l', m2.el).value.trim() || 'en', font: $('#t_font', m2.el).value.trim(), refresh: $('[data-c="refresh"]', m2.el).classList.contains('on')});
    }}],
    onMount: m2 => {
      bindLangPicker(m2, 't_lang');
      $$('#t_what .check', m2.el).forEach(c => c.addEventListener('click', () => { c.classList.toggle('on'); if (c.classList.contains('on')) st.what.add(c.dataset.c); else st.what.delete(c.dataset.c); }));
      $('[data-c="refresh"]', m2.el).addEventListener('click', e => e.currentTarget.classList.toggle('on'));
      if (sys && $('#t_ocr', m2.el)) {
        const ok = Object.values(sys.ocr).some(v => !v);
        const fontOk = sys.fonts && Object.values(sys.fonts).some(Boolean);
        let h = '';
        if (!ok) h += '<div class="alert">' + ic('alert', 16) + '<div>' + esc(t('ocr_none_warn')) + '</div></div>';
        if (!fontOk) h += '<div class="alert bad">' + ic('alert', 16) + '<div>' + esc(t('font_none_warn')) + '</div></div>';
        $('#t_ocr', m2.el).innerHTML = h;
      }
    },
  });
  return m;
}

function openNotes(bookId) {
  if (!S.books.length) return toast(t('no_books'), 'err');
  const I = S.I;
  const subj = Object.keys(S.tax.subjects).filter(k => I.subject[k] && k !== 'other'), tops = Object.keys(S.tax.topics).filter(k => I.topic[k]);
  const picked = new Set();
  const pill = (k, kind) => '<span class="pill" data-k="' + k + '" data-kind="' + kind + '" data-name="' + esc((kind === 'subject' ? lab.subject(k) : lab.topic(k)).toLowerCase()) + '">' + esc(kind === 'subject' ? lab.subject(k) : lab.topic(k)) + ' <span class="faint">' + (kind === 'subject' ? I.subject[k] : I.topic[k]) + '</span></span>';
  openModal({
    title: t('notes_title'), cls: 'wide', focus: false,
    body: '<div class="alert" style="background:var(--accsoft);border-color:transparent">' + ic('info', 16) + '<div>' + esc(t('notes_intro')) + '</div></div>' +
      '<div class="fr"><label>' + esc(t('book')) + '</label>' + bookSelect('n_book', bookId || S.f.book, true) + '</div>' +
      '<div class="fr"><label>' + esc(t('notes_pick')) + '</label><input class="field" id="n_find" type="text" placeholder="' + esc(t('notes_find')) + '" style="margin-bottom:8px">' +
      '<div class="pickgrid" id="n_pick"><span class="pill" data-k="all" data-kind="all">' + esc(t('notes_all_subjects')) + '</span>' + subj.map(k => pill(k, 'subject')).join('') + tops.map(k => pill(k, 'topic')).join('') + '</div></div>' +
      '<div class="fr"><label>' + esc(t('notes_chapter')) + '</label><input class="field" id="n_chap" type="text" placeholder="' + esc(t('notes_chapter_ph')) + '"><div class="hint">' + esc(t('notes_chapter_hint')) + '</div></div>' +
      '<div class="fr2"><div class="fr"><label>' + esc(t('notes_lang')) + '</label>' + langPicker('n_lang', S.cfg.text_lang || 'ru') + '</div>' +
      '<div class="fr"><label>' + esc(t('notes_chars')) + '</label><input class="field" id="n_chars" type="number" min="3000" step="1000" placeholder="' + esc(t('notes_chars_ph')) + '"><div class="hint">' + esc(t('notes_chars_hint')) + '</div></div></div>' +
      '<div class="checks"><span class="check" data-c="refresh">' + esc(t('notes_refresh')) + '</span></div>',
    buttons: [{label: esc(t('cancel')), onClick: () => true}, {label: ic('play', 14) + ' ' + esc(t('start')), kind: 'primary', onClick: async m => {
      const chapters = $('#n_chap', m.el).value.split(/[;,\n]/).map(x => x.trim()).filter(Boolean);
      const keys = [...picked];
      if (!keys.length && !chapters.length) { toast(t('notes_choose'), 'err'); return false; }
      await startJob('notes', {keys: keys.includes('all') ? ['all'] : keys, chapters, book: $('#n_book', m.el).value, text_lang: readLangPicker(m, 'n_lang'),
        chars: $('#n_chars', m.el).value, refresh: $('[data-c="refresh"]', m.el).classList.contains('on')});
    }}],
    onMount: m => {
      bindLangPicker(m, 'n_lang');
      $('[data-c="refresh"]', m.el).addEventListener('click', e => e.currentTarget.classList.toggle('on'));
      $('#n_pick', m.el).addEventListener('click', e => {
        const p = e.target.closest('.pill'); if (!p) return;
        const k = p.dataset.k;
        if (picked.has(k)) { picked.delete(k); p.classList.remove('on'); } else { picked.add(k); p.classList.add('on'); }
      });
      $('#n_find', m.el).addEventListener('input', e => {
        const q = e.target.value.trim().toLowerCase();
        $$('#n_pick .pill', m.el).forEach(p => { p.style.display = !q || p.dataset.kind === 'all' || (p.dataset.name || '').includes(q) || p.dataset.k.includes(q) ? '' : 'none'; });
      });
      if (S.f.subject && I.subject[S.f.subject]) { picked.add(S.f.subject); $('.pill[data-k="' + S.f.subject + '"]', m.el).classList.add('on'); }
      else if (S.f.topic) { picked.add(S.f.topic); const p = $('.pill[data-k="' + S.f.topic + '"]', m.el); if (p) p.classList.add('on'); }
    },
  });
}

/* ------------------------------------------------------------------ подборки и книги */
function openCollectionDialog(c, then) {
  c = c || {};
  let color = c.color || COL_HEX[5];
  const m = openModal({
    title: c.id ? t('rename_collection') : t('new_collection'), cls: 'narrow',
    body: '<div class="fr"><label>' + esc(t('name')) + '</label><input class="field" id="c_name" type="text" maxlength="60" value="' + esc(c.name || '') + '"></div>' +
      '<div class="fr"><label>' + esc(t('color')) + '</label><div class="sw-row" style="padding:0" id="c_cols">' + COL_HEX.map(h => '<span class="sw' + (h === color ? ' on' : '') + '" data-c="' + h + '" style="background:' + h + '"></span>').join('') + '</div></div>',
    buttons: [{label: esc(t('cancel')), onClick: () => true}, {label: esc(c.id ? t('save') : t('create')), kind: 'primary', onClick: async m2 => {
      const name = $('#c_name', m2.el).value.trim();
      if (!name) return false;
      const d = c.id ? await post('collections/' + c.id, {name, color}) : await post('collections', {name, color});
      S.cols = d.collections;
      renderSide(); renderInsp();
      if (then) then(d.id || c.id);
    }}],
    onMount: m2 => {
      $('#c_cols', m2.el).addEventListener('click', e => { const s = e.target.closest('.sw'); if (!s) return; color = s.dataset.c; $$('#c_cols .sw', m2.el).forEach(x => x.classList.toggle('on', x === s)); });
      $('#c_name', m2.el).addEventListener('keydown', e => { if (e.key === 'Enter') $('[data-b="1"]', m2.el).click(); });
    },
  });
  return m;
}
async function newCollectionFor(ids) {
  openCollectionDialog(null, async cid => {
    if (ids && ids.length && cid) await editRows(ids, {}, {collection: {id: cid, add: true}});
  });
}
function collectionMenu(id, x, y) {
  const c = S.cols.find(k => k.id === id); if (!c) return;
  showMenu(x, y, [{label: t('rename'), icon: 'edit', fn: () => openCollectionDialog(c)},
    {label: t('delete'), icon: 'trash', danger: true, fn: async () => {
      if (!await confirmDialog(t('delete_collection'), t('delete_collection_q', c.name), t('delete'), true)) return;
      const d = await api('collections/' + id, 'DELETE'); S.cols = d.collections;
      if (S.f.col === String(id)) S.f.col = '';
      await loadLibrary(); renderAll();
    }}]);
}
function bookMenu(id, x, y) {
  const b = S.books.find(k => k.id === id); if (!b) return;
  showMenu(x, y, [
    {label: t('resume_book'), icon: 'play', fn: () => startJob('resume', {book: id, level: S.cfg.level || 'medium', translate_cards_to: UL()})},
    {label: t('analyze_book'), icon: 'sparkles', fn: () => openAnalyze(id)},
    {label: t('translate_book'), icon: 'languages', fn: () => openTranslate(id)},
    {label: t('notes_book'), icon: 'fileText', fn: () => openNotes(id)},
    {sep: true},
    {label: t('rename'), icon: 'edit', fn: async () => {
      const v = await promptDialog(t('rename_book'), t('book_title'), b.title);
      if (v) { try { await post('book/' + id, {title: v}); await loadLibrary(); renderAll(); } catch (e) { toast(e.message, 'err'); } }
    }},
    {label: t('reveal_pdf'), icon: 'external', fn: async () => { try { await post('reveal', {what: 'book', id}); } catch (e) { toast(e.message, 'err'); } }},
    {sep: true},
    {label: t('delete_book'), icon: 'trash', danger: true, fn: async () => {
      if (!await confirmDialog(t('delete_book'), t('delete_book_q', b.title, b.count), t('delete'), true)) return;
      try {
        const d = await api('book/' + id, 'DELETE');
        if (S.f.book === String(id)) S.f.book = '';
        await loadLibrary(); renderAll(); toast(t('book_deleted', d.images || 0));
      } catch (e) { toast(e.message, 'err'); }
    }},
  ]);
}

/* ------------------------------------------------------------------ настройки */
async function openSettings(tab0) {
  const cfg = Object.assign({}, S.cfg);
  let lmInfo = S.lm, sys = null;
  const pane = {
    0: () => '<div class="fr2"><div class="fr"><label>' + esc(t('ui_language')) + '</label><select class="select" id="s_ui" style="max-width:none;width:100%"><option value="ru">Русский</option><option value="en">English</option><option value="zh">中文</option></select></div>' +
      '<div class="fr"><label>' + esc(t('theme')) + '</label><div class="seg" id="s_theme"><button data-v="dark">' + esc(t('theme_dark')) + '</button><button data-v="light">' + esc(t('theme_light')) + '</button></div></div></div>' +
      '<div class="fr"><label>' + esc(t('default_level')) + '</label><div class="seg" id="s_level">' + ['fast', 'medium', 'full'].map(l => '<button data-v="' + l + '">' + esc(t('level_' + l)) + '</button>').join('') + '</div><div class="hint">' + esc(t('default_level_hint')) + '</div></div>' +
      '<div class="fr2"><div class="fr"><label>' + esc(t('text_lang')) + '</label>' + langPicker('s_tl', cfg.text_lang || 'ru') + '<div class="hint">' + esc(t('text_lang_hint')) + '</div></div>' +
      '<div class="fr"><label>' + esc(t('workers')) + '</label><input class="field" id="s_workers" type="number" min="1" max="12" value="' + (cfg.workers || 2) + '"><div class="hint">' + esc(t('workers_hint')) + '</div></div></div>' +
      '<label class="tgl' + (cfg.titles !== false ? ' on' : '') + '" id="s_titles"><span class="sl"></span><span>' + esc(t('show_titles')) + '</span></label>',
    1: () => '<div class="fr"><label>' + esc(t('lm_url')) + '</label><div style="display:flex;gap:8px"><input class="field" id="s_url" type="text" value="' + esc(cfg.lm_url) + '"><button class="btn" id="s_test">' + ic('refresh', 14) + ' ' + esc(t('test_conn')) + '</button></div></div>' +
      '<div id="s_lm"></div>' +
      '<div class="fr2"><div class="fr"><label>' + esc(t('model')) + '</label><select class="select" id="s_model" style="max-width:none;width:100%"></select><div class="hint">' + esc(t('model_hint')) + '</div></div>' +
      '<div class="fr"><label>' + esc(t('embed_model')) + '</label><select class="select" id="s_embed" style="max-width:none;width:100%"></select><div class="hint">' + esc(t('embed_hint')) + '</div></div></div>' +
      '<div class="alert" style="background:var(--accsoft);border-color:transparent">' + ic('info', 16) + '<div>' + esc(t('lm_tips')) + '</div></div>',
    2: () => '<div class="fr2"><div class="fr"><label>' + esc(t('ocr_engine')) + '</label><select class="select" id="s_ocr" style="max-width:none;width:100%">' + ['auto', 'tesseract', 'easyocr', 'rapidocr', 'vlm'].map(k => '<option value="' + k + '"' + (cfg.ocr === k ? ' selected' : '') + '>' + esc(t('ocr_' + k)) + '</option>').join('') + '</select></div>' +
      '<div class="fr"><label>' + esc(t('ocr_lang')) + '</label><input class="field" id="s_ocrl" type="text" value="' + esc(cfg.ocr_lang || 'en') + '"><div class="hint">' + esc(t('ocr_lang_hint')) + '</div></div></div>' +
      '<div class="fr"><label>' + esc(t('font_file')) + '</label><div style="display:flex;gap:8px"><input class="field" id="s_font" type="text" value="' + esc(cfg.font || '') + '" placeholder="' + esc(t('font_auto')) + '"><button class="btn" id="s_fontb">' + esc(t('browse')) + '</button></div></div>' +
      '<div style="display:flex;justify-content:flex-end;margin:10px 0"><button class="btn sm" id="s_ocrcheck">' + ic('refresh', 14) + ' ' + esc(t('ocr_recheck')) + '</button></div><div id="s_ocrstat"></div>' +
      '<div class="fr"><label>' + esc(t('ocr_install_title')) + '</label><div class="hint">' + esc(t('ocr_install_intro')) + '</div>' +
      '<code class="ocr-cmd">.\\.venv\\Scripts\\python.exe -m pip install easyocr rapidocr onnxruntime pytesseract</code>' +
      '<div class="hint">' + esc(t('ocr_install_note')) + '</div><div class="hint">' + esc(t('ocr_python_hint')) + '</div>' +
      '<div class="hint">' + esc(t('ocr_tesseract_binary')) + '</div></div>',
    3: () => '<div id="s_sys"><div class="muted">…</div></div>',
  };
  const m = openModal({
    title: t('settings'), cls: 'wide', tabs: [t('st_general'), 'LM Studio', t('st_ocr'), t('st_system')], focus: false,
    body: '<div id="pane"></div>',
    onTab: i => show(i),
    buttons: [{label: esc(t('cancel')), onClick: () => true}, {label: esc(t('save')), kind: 'primary', onClick: async m2 => {
      read(m2);
      const patch = {};
      for (const k of ['ui_lang', 'theme', 'level', 'text_lang', 'workers', 'titles', 'lm_url', 'model', 'embed_model', 'ocr', 'ocr_lang', 'font']) patch[k] = cfg[k];
      const langChanged = patch.ui_lang !== S.cfg.ui_lang || patch.theme !== S.cfg.theme;
      await saveCfg(patch);
      if (langChanged || true) renderAll();
      refreshLm();
      toast(t('saved'));
    }}],
  });
  function read(m2) {
    const g = id => $('#' + id, m2.el);
    if (g('s_ui')) { cfg.ui_lang = g('s_ui').value; cfg.text_lang = readLangPicker(m2, 's_tl') || 'ru'; cfg.workers = clamp(parseInt(g('s_workers').value, 10) || 2, 1, 12); cfg.titles = g('s_titles').classList.contains('on'); }
    if (g('s_url')) { cfg.lm_url = g('s_url').value.trim() || cfg.lm_url; cfg.model = g('s_model').value; cfg.embed_model = g('s_embed').value; }
    if (g('s_ocr')) { cfg.ocr = g('s_ocr').value; cfg.ocr_lang = g('s_ocrl').value.trim() || 'en'; cfg.font = g('s_font').value.trim(); }
  }
  function fillModels() {
    const sm = $('#s_model', m.el), se = $('#s_embed', m.el); if (!sm) return;
    const models = (lmInfo && lmInfo.models) || [];
    const chat = models.filter(x => x.type !== 'embeddings'), emb = models.filter(x => x.type === 'embeddings' || /embed/i.test(x.id));
    sm.innerHTML = '<option value="">' + esc(t('model_auto')) + '</option>' + chat.map(x => '<option value="' + esc(x.id) + '"' + (cfg.model === x.id ? ' selected' : '') + '>' + esc(x.id + (x.type ? ' · ' + x.type : '') + (x.loaded ? ' ●' : '')) + '</option>').join('') +
      (cfg.model && !chat.some(x => x.id === cfg.model) ? '<option value="' + esc(cfg.model) + '" selected>' + esc(cfg.model) + '</option>' : '');
    se.innerHTML = '<option value="">' + esc(t('embed_none')) + '</option>' + emb.map(x => '<option value="' + esc(x.id) + '"' + (cfg.embed_model === x.id ? ' selected' : '') + '>' + esc(x.id) + '</option>').join('') +
      (cfg.embed_model && !emb.some(x => x.id === cfg.embed_model) ? '<option value="' + esc(cfg.embed_model) + '" selected>' + esc(cfg.embed_model) + '</option>' : '');
    const box = $('#s_lm', m.el);
    if (box) box.innerHTML = lmInfo ? (lmInfo.ok ? '<div class="alert" style="background:rgba(62,207,142,.1);border-color:rgba(62,207,142,.35)">' + ic('check', 16) + '<div>' + esc(t('lm_connected', models.length)) + '</div></div>' :
      '<div class="alert bad">' + ic('alert', 16) + '<div>' + esc(t('lm_off')) + ': ' + esc(lmErrorText(lmInfo)) + '</div></div>') : '';
  }
  async function show(i) {
    const p = $('#pane', m.el);
    if (i !== undefined && m._cur !== undefined) read(m);
    m._cur = i;
    p.innerHTML = pane[i]();
    if (i === 0) {
      $('#s_ui', m.el).value = cfg.ui_lang; bindLangPicker(m, 's_tl');
      const seg = (id, key) => { const el = $('#' + id, m.el); const draw = () => $$('button', el).forEach(b => b.classList.toggle('on', b.dataset.v === cfg[key])); draw(); el.addEventListener('click', e => { const b = e.target.closest('button'); if (b) { cfg[key] = b.dataset.v; draw(); } }); };
      seg('s_theme', 'theme'); seg('s_level', 'level');
      $('#s_titles', m.el).addEventListener('click', e => e.currentTarget.classList.toggle('on'));
    } else if (i === 1) {
      fillModels();
      $('#s_test', m.el).addEventListener('click', async () => {
        const url = $('#s_url', m.el).value.trim();
        $('#s_lm', m.el).innerHTML = '<div class="muted">…</div>';
        try { lmInfo = await api('lm?url=' + encodeURIComponent(url)); } catch (e) { lmInfo = {ok: false, error: e.message, models: []}; }
        cfg.lm_url = url; if (m._cur === 1) fillModels();
      });
      if (!lmInfo) { try { lmInfo = await api('lm'); if (m._cur === i && $('#s_model', m.el)) fillModels(); } catch (e) { /* ничего */ } }
    } else if (i === 2) {
      $('#s_fontb', m.el).addEventListener('click', async () => { const d = await post('pick-file', {kind: 'font'}); if (d.path) $('#s_font', m.el).value = d.path; else if (d.error) toast(serverText(d.error), 'err'); });
      try { sys = sys || await api('system'); } catch (e) { /* ничего */ }
      if (sys && m._cur === i && $('#s_ocrstat', m.el)) $('#s_ocrstat', m.el).innerHTML = ocrStatusHtml(sys);
      $('#s_ocrcheck', m.el).addEventListener('click', async e => {
        const btn = e.currentTarget, old = btn.innerHTML;
        btn.disabled = true; btn.textContent = t('ocr_checking');
        try {
          const code = $('#s_ocrl', m.el).value.trim() || 'en';
          sys = await api('system?refresh=1&ocr_lang=' + encodeURIComponent(code));
          if (m._cur === 2 && $('#s_ocrstat', m.el)) $('#s_ocrstat', m.el).innerHTML = ocrStatusHtml(sys);
        } catch (err) { toast(err.message, 'err'); }
        finally { btn.disabled = false; btn.innerHTML = old; }
      });
    } else if (i === 3) {
      try { sys = sys || await api('system'); } catch (e) { /* ничего */ }
      if (!sys || m._cur !== i || !$('#s_sys', m.el)) return;
      $('#s_sys', m.el).innerHTML = systemHtml(sys) +
        '<div class="fr" style="margin-top:18px;padding-top:14px;border-top:1px solid var(--line2)">' +
          '<label>' + esc(t('updates_title')) + '</label>' +
          '<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">' +
            '<button class="btn" id="s_update_check">' + ic('refresh', 14) + ' ' + esc(t('update_check_now')) + '</button>' +
          '</div>' +
          '<div style="display:flex;align-items:center;justify-content:flex-start;gap:10px;min-width:0;margin-top:14px;flex-wrap:wrap">' +
            '<div class="tgl' + (S.cfg.skip_update_check ? ' on' : '') + '" id="s_skip_updates" role="switch" tabindex="0" aria-label="' + esc(t('update_skip_startup')) + '" aria-checked="' + (S.cfg.skip_update_check ? 'true' : 'false') + '" style="flex:0 0 auto;margin-top:2px"><span class="sl" aria-hidden="true"></span></div>' +
            '<div id="s_skip_updates_label" style="flex:1 1 220px;min-width:0;cursor:pointer;font-size:13px;font-weight:400;line-height:1.4;overflow-wrap:anywhere">' + esc(t('update_skip_startup')) + '</div>' +
          '</div>' +
        '</div>';
      const skipToggle = $('#s_skip_updates', m.el);
      const changeSkipUpdates = async () => {
        const previous = skipToggle.classList.contains('on');
        const next = !previous;
        skipToggle.classList.toggle('on', next);
        skipToggle.setAttribute('aria-checked', next ? 'true' : 'false');
        skipToggle.setAttribute('aria-busy', 'true');
        try {
          const result = await post('settings', {skip_update_check: next});
          Object.assign(S.cfg, result.settings || {skip_update_check: next});
        } catch (err) {
          skipToggle.classList.toggle('on', previous);
          skipToggle.setAttribute('aria-checked', previous ? 'true' : 'false');
          toast(err.message, 'err');
        } finally {
          skipToggle.removeAttribute('aria-busy');
        }
      };
      skipToggle.addEventListener('click', changeSkipUpdates);
      $('#s_skip_updates_label', m.el).addEventListener('click', changeSkipUpdates);
      skipToggle.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); changeSkipUpdates(); }
      });
      $('#s_update_check', m.el).addEventListener('click', async e => {
        const btn = e.currentTarget, old = btn.innerHTML;
        btn.disabled = true; btn.textContent = t('update_checking');
        try { await checkForUpdates(true); }
        finally { btn.disabled = false; btn.innerHTML = old; }
      });
      $('#s_sys', m.el).addEventListener('click', async e => {
        const b = e.target.closest('[data-x]'); if (!b) return;
        if (b.dataset.x === 'quit') { if (await confirmDialog(t('quit'), t('quit_q'), t('quit'), true)) { try { await post('quit'); } catch (err) { /* сервер закрылся */ } document.body.innerHTML = '<div style="display:grid;place-items:center;height:100vh;color:#888;font:16px sans-serif">' + esc(t('bye')) + '</div>'; } }
        else if (b.dataset.x === 'report') { m.close(); startJob('report', {}); }
        else if (b.dataset.x === 'about') { openAbout(); }
        else await post('reveal', {what: b.dataset.x}).catch(err => toast(err.message, 'err'));
      });
    }
  }
  show(tab0 || 0);
  return m;
}
function lmErrorText(info) {
  const code = info.error_code || '';
  if (code === 'unavailable') return t('lm_unavailable', info.url || 'http://localhost:1234/v1');
  if (code === 'service_error') return t('lm_service_error', serverText(info.error_detail));
  return t('lm_unknown_error', serverText(info.error_detail || info.error));
}
function ocrStatusText(engine, value) {
  const msg = String(value || '');
  if (!msg) return t('ready');
  if (engine === 'easyocr') {
    if (msg.includes('не установлен')) return t('ocr_missing_package', 'easyocr');
    if (msg.includes('не импортируется')) return t('ocr_import_failed', msg.split(':').slice(1).join(':').trim());
    if (msg.includes('тестовый запуск не удался') || msg.includes('запуск не удался')) return t('ocr_init_failed', msg.split(':').slice(1).join(':').trim());
  }
  if (engine === 'tesseract') {
    if (msg.includes('Python-пакет pytesseract') || msg.includes('не установлен (pip install pytesseract')) return t('ocr_wrapper_missing');
    if (msg.includes('не найден исполняемый файл') || msg.includes('программа Tesseract не найдена')) return t('ocr_binary_missing');
    if (msg.includes('нет языковых данных:')) return t('ocr_languages_missing', msg.split('нет языковых данных:').pop().trim());
    if (msg.startsWith('Tesseract не запускается:')) return t('ocr_run_failed', msg.split(':').slice(1).join(':').trim());
    if (msg.startsWith('не запускается (')) return t('ocr_run_failed', msg.replace(/^не запускается\s*\(/, '').replace(/\)$/, ''));
  }
  if (engine === 'rapidocr') {
    if (msg.includes('не установлен')) return t('ocr_missing_package', 'rapidocr + onnxruntime');
    if (msg.includes('не импортируется')) return t('ocr_import_failed', msg.split(':').slice(1).join(':').trim());
    if (msg.includes('тестовый запуск не удался') || msg.includes('запуск не удался')) return t('ocr_init_failed', msg.split(':').slice(1).join(':').trim());
  }
  return msg;
}
function ocrStatusHtml(sys) {
  const rows = Object.entries(sys.ocr).map(([k, v]) => '<div class="k">' + esc(t('ocr_' + k)) + '</div><div class="' + (v ? 'badc' : 'okc') + '">' + esc(ocrStatusText(k, v)) + '</div>').join('');
  const fonts = Object.entries(sys.fonts).map(([k, v]) => '<div class="k">' + esc(t('font_for', k)) + '</div><div class="' + (v ? 'okc' : 'badc') + ' ell" title="' + esc(v) + '">' + (v ? esc(v) : esc(t('not_found'))) + '</div>').join('');
  return '<div class="fr"><label>' + esc(t('ocr_status')) + '</label><div class="sys">' + rows + '</div></div><div class="fr"><label>' + esc(t('fonts_status')) + '</label><div class="sys">' + fonts + '</div></div>' +
    '<div class="alert" style="background:var(--accsoft);border-color:transparent">' + ic('info', 16) + '<div>' + esc(t('tess_howto')) + '</div></div>';
}
function systemHtml(sys) {
  const mods = Object.entries(sys.modules).map(([k, v]) => '<div class="k">' + esc(k) + '</div><div class="' + (v ? 'okc' : (k === 'tkinter' ? 'warnc' : 'badc')) + '">' + (v ? esc(t('ready')) : esc(k === 'tkinter' ? t('tk_missing') : t('missing'))) + '</div>').join('');
  return '<div style="padding-top:12px"><div class="sys"><div class="k">Prism Practice</div><div>' + esc(sys.version) + '</div><div class="k">Python</div><div>' + esc(sys.python) + '</div><div class="k">' + esc(t('python_executable')) + '</div><div style="overflow-wrap:anywhere">' + esc(sys.python_executable || '') + '</div><div class="k">' + esc(t('platform')) + '</div><div>' + esc(sys.platform) + '</div>' +
    '<div class="k">' + esc(t('library_folder')) + '</div><div style="overflow-wrap:anywhere">' + esc(sys.library) + '</div>' + mods + '</div>' +
    '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:16px"><button class="btn sm" data-x="library">' + ic('folder', 14) + ' ' + esc(t('open_library')) + '</button><button class="btn sm" data-x="notes">' + esc(t('open_notes')) + '</button>' +
    '<button class="btn sm" data-x="translations">' + esc(t('open_translations')) + '</button><button class="btn sm" data-x="report">' + ic('download', 14) + ' ' + esc(t('export_report')) + '</button>' +
    '<button class="btn sm" data-x="about">' + ic('info', 14) + ' ' + esc(t('about')) + '</button>' +
    '<span style="flex:1"></span><button class="btn sm danger" data-x="quit">' + ic('power', 14) + ' ' + esc(t('quit')) + '</button></div></div>';
}

async function openAbout() {
  try {
    const a = await api('about');
    const fields = [
      [t('about_developer'), a.developer], [t('about_development'), a.development],
      [t('about_contact'), a.contact], [t('about_website'), a.website],
      [t('about_description'), a.description], [t('about_license'), a.license],
    ].filter(x => x[1]);
    const body = '<div class="sys">' + fields.map(([k, v]) => '<div class="k">' + esc(k) + '</div><div style="overflow-wrap:anywhere;white-space:pre-wrap">' + esc(v) + '</div>').join('') +
      '<div class="k">' + esc(t('version')) + '</div><div>' + esc(a.version || S.version) + '</div></div>';
    openModal({title: t('about'), body});
  } catch (e) { toast(e.message, 'err'); }
}

function showUpdateNotice(release) {
  const description = String(release.body || '').trim();
  const body = '<div class="fr"><div class="k">' + esc(t('update_installed')) + '</div><div>' + esc(S.version) + '</div>' +
    '<div class="k">' + esc(t('update_available')) + '</div><div><strong>' + esc(release.version) + '</strong></div></div>' +
    (description ? '<div class="fr"><label>' + esc(t('update_changes')) + '</label><div class="hint" style="white-space:pre-wrap;max-height:240px;overflow:auto">' + esc(description) + '</div></div>' : '');
  openModal({title: t('update_title'), cls: 'wide', body, buttons: [
    {label: esc(t('later')), onClick: () => true},
    {label: esc(t('update_open_release')), kind: 'primary', onClick: () => { window.open(release.url, '_blank', 'noopener'); return true; }}
  ]});
}

function flushPendingUpdateNotice() {
  if (!_appBootReady || !_pendingUpdateNotice) return;
  const release = _pendingUpdateNotice;
  _pendingUpdateNotice = null;
  showUpdateNotice(release);
}

async function checkForUpdates(force) {
  try {
    const result = await post('updates', {force: !!force});
    if (!result || !result.checked) {
      if (force) toast(t('update_check_failed'), 'err');
      return false;
    }
    if (result.repository_ahead) {
      if (force) toast(t('update_repository_ahead'), 'ok');
      return true;
    }
    if (!result.available || !result.release) {
      if (force) toast(t('update_no_update'), 'ok');
      return true;
    }
    if (!force && !_appBootReady) {
      _pendingUpdateNotice = result.release;
      return true;
    }
    showUpdateNotice(result.release);
    return true;
  } catch (e) {
    // Startup checks stay silent; manual checks must report that no result was obtained.
    if (force) toast(t('update_check_failed'), 'err');
    return false;
  }
}

/* ------------------------------------------------------------------ панель задач */
function openDrawer(expandId) {
  S.drawerOpen = true;
  if (expandId) S.expanded.add(expandId);
  renderDrawer(); $('#drawer').classList.add('open'); updateTasksBadge();
}
function closeDrawer() { S.drawerOpen = false; $('#drawer').classList.remove('open'); updateTasksBadge(); }
function jobStatusLabel(s) { return t('st_' + s); }
function renderDrawer() {
  const el = $('#drawer');
  const jobs = S.jobs;
  const prevLog = {}; $$('.log', el).forEach(l => { prevLog[l.dataset.id] = l.scrollHeight - l.scrollTop - l.clientHeight < 40; });
  el.innerHTML = '<div class="dh"><h2>' + esc(t('tasks')) + '</h2><button class="btn sm" data-act="jobs-clear">' + esc(t('clear_finished')) + '</button><button class="ibtn" data-act="tasks-close">' + ic('x', 18) + '</button></div>' +
    '<div class="dl">' + (jobs.length ? jobs.map(j => {
      const open = S.expanded.has(j.id), run = j.status === 'running', q = j.status === 'queued';
      const pct = j.progress != null ? Math.round(j.progress * 100) : null;
      return '<div class="job" data-id="' + j.id + '"><div class="jt"><b>' + esc(j.title) + '</b><span class="st ' + j.status + '">' + esc(jobStatusLabel(j.status)) + (run && pct != null ? ' ' + pct + '%' : '') + '</span></div>' +
        (run || q ? '<div class="bar' + (pct == null ? ' ind' : '') + '"><i style="' + (pct != null ? 'width:' + pct + '%' : '') + '"></i></div>' : '') +
        '<div class="stage">' + esc(j.status === 'error' && j.error ? j.error : j.stage) + '</div>' +
        '<div class="acts"><button class="btn sm" data-act="job-log" data-id="' + j.id + '">' + ic(open ? 'chevD' : 'chevR', 13) + ' ' + esc(t('log')) + '</button>' +
        (run || q ? '<button class="btn sm danger" data-act="job-cancel" data-id="' + j.id + '">' + ic('stop', 13) + ' ' + esc(t('stop')) + '</button>' : '') + '</div>' +
        (open ? '<div class="log" data-id="' + j.id + '">' + esc((S.logs[j.id] || []).join('\n')) + '</div>' : '') + '</div>';
    }).join('') : '<div class="faint" style="padding:30px 10px;text-align:center">' + esc(t('no_tasks')) + '</div>') + '</div>';
  $$('.log', el).forEach(l => { if (prevLog[l.dataset.id] !== false) l.scrollTop = l.scrollHeight; });
}
async function refreshJobs(force) {
  let d;
  try { d = await api('jobs'); } catch (e) { return; }
  S.jobs = d.jobs;
  // «завершилась» — любая задача, чей конечный статус мы видим впервые (даже если она успела закончиться между опросами)
  const finished = [];
  for (const j of S.jobs) {
    if (['done', 'error', 'cancelled'].includes(j.status) && !S.doneSeen.has(j.id)) { S.doneSeen.add(j.id); if (S.jobsInit) finished.push(j); }
  }
  S.jobsInit = true;
  // новые строки журнала для раскрытых задач
  for (const j of S.jobs) {
    if (!S.expanded.has(j.id) && !(S.drawerOpen && j.status === 'running')) continue;
    S.logN = S.logN || {}; S.logs = S.logs || {};
    if (j.n === S.logN[j.id] && !force) continue;
    try {
      const x = await api('jobs/' + j.id + '?since=' + (S.logN[j.id] || 0));
      S.logs[j.id] = (S.logs[j.id] || []).concat(x.lines || []).slice(-4000);
      S.logN[j.id] = x.n;
    } catch (e) { /* ничего */ }
  }
  updateTasksBadge(); renderStatus();
  if (S.drawerOpen) renderDrawer();
  if (finished.length) await onJobsFinished(finished);      // обновляем библиотеку, где бы ни заметили завершение
  return finished;
}
async function onJobsFinished(fin) {
  try { await loadLibrary(); await afterReload(); } catch (e) { /* ничего */ }
  for (const j of fin) {
    if (j.status === 'done') toast(t('job_done') + ': ' + j.title, 'ok', {label: t('open_tasks'), fn: () => openDrawer(j.id)});
    else if (j.status === 'error') toast(t('job_failed') + ': ' + j.title + (j.error ? ' — ' + j.error : ''), 'err');
    else toast(t('job_cancelled') + ': ' + j.title, 'ok');
  }
}
