'use strict';
/* Prism Practice — ядро интерфейса: состояние, фильтры, боковая панель, сетка, свойства, просмотр. */

const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

const FILTER_KEYS = ['book', 'col', 'fav', 'review', 'domain', 'subject', 'topic', 'emotion', 'kind', 'medium', 'diff', 'color', 'hue', 'temp', 'tag', 'q'];
const emptyFilters = () => ({book: '', col: '', fav: false, review: false, domain: '', subject: '', topic: '', emotion: '', kind: '', medium: '',
  diff: '', color: '', hue: '', temp: '', tag: '', q: ''});
const HUE_HEX = {red: '#e5484d', orange: '#f76b15', yellow: '#ffc53d', green: '#46a758', cyan: '#12a594', blue: '#3e63dd',
  purple: '#8e4ec6', magenta: '#d6409f', neutral: '#8b8d98'};
const COL_HEX = ['#e5484d', '#f76b15', '#ffc53d', '#46a758', '#12a594', '#3e63dd', '#8e4ec6', '#d6409f'];

const S = {
  cfg: {}, tax: null, colors: null, version: '', lib: '',
  rows: [], by: {}, books: [], notes: [], cols: [], readers: [], I: null,
  f: emptyFilters(), sort: 'page', sel: new Set(), anchor: null, vis: [], tab: 'library',
  jobs: [], lm: null, shown: 0, vid: null, closed: new Set(), openDom: new Set(), loaded: false, hover: null,
  expanded: new Set(), logs: {}, logN: {}, doneSeen: new Set(), jobsInit: false, drawerOpen: false, menuItems: null, vmode: null, noClose: false,
};
try { S.closed = new Set(JSON.parse(localStorage.getItem('dt_closed') || '["kind","medium","diff","tags"]')); } catch (e) { S.closed = new Set(['kind', 'medium', 'diff', 'tags']); }

/* ------------------------------------------------------------------ сеть */
async function api(path, method, body) {
  const opt = {method: method || 'GET', headers: {}};
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch('/api/' + path, opt);
  let d = {};
  try { d = await r.json(); } catch (e) { /* пустой ответ */ }
  if (!r.ok) throw new Error(serverText(d.error) || (r.status + ' ' + r.statusText));
  return d;
}
const post = (p, b) => api(p, 'POST', b || {});

/* ------------------------------------------------------------------ язык и подписи */
const UL = () => S.cfg.ui_lang || 'en';
function t(key, ...a) {
  const d = I18N[UL()] || I18N.ru;
  let s = d[key] != null ? d[key] : (I18N.en[key] != null ? I18N.en[key] : key);
  a.forEach((v, i) => { s = s.split('{' + i + '}').join(v); });
  return s;
}
/* Сервер присылает тексты ошибок по-русски: для en/zh находим ключ srv_* с тем же русским текстом. Незнакомый текст не меняется. */
const SERVER_TEXT_RULES = Object.keys(I18N.ru).filter(k => k.startsWith('srv_')).map(k => [k,
  new RegExp('^' + I18N.ru[k].replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\\\{\d\\\}/g, '([\\s\\S]*?)') + '$')]);
function serverText(message) {
  const raw = String(message == null ? '' : message);
  if (UL() === 'ru') return raw;
  const parts = raw.match(/^([A-Za-z_]\w*(?:Error|Exception|Busy|NotReady|Cancelled|Unavailable):\s*)?([\s\S]*)$/);
  const body = parts[2].replace(/^'([\s\S]*)'$/, '$1');        // str(KeyError) добавляет кавычки
  for (const [key, re] of SERVER_TEXT_RULES) {
    const found = body.match(re);
    if (found) return (parts[1] || '') + t(key, ...found.slice(1));
  }
  return raw;
}
const langIndex = () => UL() === 'ru' ? 0 : (UL() === 'zh' ? 2 : 1);
const isRu = () => UL() === 'ru';
const lab = {
  domain: k => S.tax.domains[k] ? S.tax.domains[k][langIndex()] : k,
  subject: k => S.tax.subjects[k] ? S.tax.subjects[k][langIndex() + 1] : k,
  topic: k => S.tax.topics[k] ? S.tax.topics[k][langIndex() + 1] : k,
  group: g => isRu() ? g : ((S.tax.groups[g] || [g, g])[UL() === 'zh' ? 1 : 0]),
  kind: k => S.tax.kinds[k] ? S.tax.kinds[k][langIndex()] : k,
  medium: k => S.tax.mediums[k] ? S.tax.mediums[k][langIndex()] : k,
  expr: k => S.tax.expressions[k] ? S.tax.expressions[k][langIndex()] : k,
  hue: k => S.colors.hue[k] ? S.colors.hue[k][langIndex()] : k,
  temp: k => S.colors.temp[k] ? S.colors.temp[k][langIndex()] : k,
};
const subjDom = k => (S.tax.subjects[k] || ['other'])[0];
const domainsOf = r => { const s = new Set([subjDom(r.subject)]); r.also.forEach(a => s.add(subjDom(a))); return s; };

/* переводы текстов карточек: показываем, только если они написаны знаками нужного языка (модель могла «съехать») */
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
const FMAP = {caption: 'caption', section: 'section', description: 'desc', instruction: 'instr', keywords: 'kw', book_note: 'bn'};
function T(r, f) {
  const x = r.tr && r.tr[UL()];
  if (x && x[f] && x[f].length) {
    const v = x[f];
    if (Array.isArray(v) ? v.every(k => scriptOk(k, UL())) : scriptOk(v, UL())) return v;
  }
  return r[FMAP[f]];
}
const needsReview = r => !r.reviewed && r.src !== 'manual' && (r.error || r.src === 'heuristic' || r.conf < 0.5);
function titleOf(r) {
  return T(r, 'description') || T(r, 'caption') || (r.unit === 'page' ? t('page_n', r.page) : lab.subject(r.subject));
}
const subOf = r => r.bookTitle + ' · ' + t('page_n', r.page);

/* ------------------------------------------------------------------ данные */
function buildIndex() {
  const I = {book: {}, domain: {}, subject: {}, topic: {}, emotion: {}, kind: {}, medium: {}, diff: {}, hue: {}, temp: {}, tag: {}, fav: 0, review: 0, color: 0, bw: 0};
  const inc = (o, k) => { o[k] = (o[k] || 0) + 1; };
  for (const r of S.rows) {
    inc(I.book, r.book);
    domainsOf(r).forEach(d => inc(I.domain, d));
    new Set([r.subject, ...r.also]).forEach(k => inc(I.subject, k));
    r.topics.forEach(k => { if (k !== 'other') inc(I.topic, k); });
    r.ex.forEach(k => inc(I.emotion, k));
    inc(I.kind, r.kind); if (r.medium !== 'unknown') inc(I.medium, r.medium);
    if (r.diff) inc(I.diff, r.diff);
    if (r.hue && r.hue !== 'neutral') inc(I.hue, r.hue);
    if (r.temp && r.temp !== 'neutral') inc(I.temp, r.temp);
    if (r.color === 1) I.color++; else if (r.color === 0) I.bw++;
    if (r.fav) I.fav++;
    if (needsReview(r)) I.review++;
    const seen = new Set();
    [...r.ut, ...r.kw].forEach(k => { const key = String(k).toLowerCase(); if (!seen.has(key)) { seen.add(key); inc(I.tag, key); } });
  }
  S.I = I;
}
function setData(d) {
  S.rows = d.rows; S.books = d.books; S.notes = d.notes; S.cols = d.collections; S.readers = d.readers;
  S.by = {}; S.rows.forEach(r => { S.by[r.id] = r; });
  S.sel = new Set([...S.sel].filter(id => S.by[id]));
  buildIndex();
}
async function loadLibrary() {
  setData(await api('library'));
  S.loaded = true;
}
function applyRows(rows, collections) {
  for (const nr of rows) {
    const i = S.rows.findIndex(r => r.id === nr.id);
    if (i >= 0) S.rows[i] = nr; else S.rows.push(nr);
    S.by[nr.id] = nr;
  }
  if (collections) S.cols = collections;
  buildIndex();
}

/* ------------------------------------------------------------------ фильтрация и порядок */
function hay(r) {
  if (r._hl !== UL()) {
    const x = r.tr && r.tr[UL()];
    r._h = [r.caption, r.desc, r.instr, r.bn, r.section, r.bookTitle, r.kw.join(' '), r.ut.join(' '), r.un, lab.subject(r.subject),
      r.topics.map(lab.topic).join(' '), r.ex.map(lab.expr).join(' '), lab.kind(r.kind), x ? JSON.stringify(x) : ''].join(' ').toLowerCase();
    r._hl = UL();
  }
  return r._h;
}
function hasTag(r, tag) {
  const k = tag.toLowerCase();
  return r.ut.some(x => x.toLowerCase() === k) || r.kw.some(x => String(x).toLowerCase() === k);
}
function pass(r) {
  const f = S.f;
  if (f.book && String(r.book) !== f.book) return false;
  if (f.col && r.cols.indexOf(+f.col) < 0) return false;
  if (f.fav && !r.fav) return false;
  if (f.review && !needsReview(r)) return false;
  if (f.domain && !domainsOf(r).has(f.domain)) return false;
  if (f.subject && r.subject !== f.subject && r.also.indexOf(f.subject) < 0) return false;
  if (f.topic && r.topics.indexOf(f.topic) < 0) return false;
  if (f.emotion && r.ex.indexOf(f.emotion) < 0) return false;
  if (f.kind && r.kind !== f.kind) return false;
  if (f.medium && r.medium !== f.medium) return false;
  if (f.diff && String(r.diff) !== f.diff) return false;
  if (f.color === 'c' && r.color !== 1) return false;
  if (f.color === 'bw' && r.color !== 0) return false;
  if (f.hue && r.hue !== f.hue) return false;
  if (f.temp && r.temp !== f.temp) return false;
  if (f.tag && !hasTag(r, f.tag)) return false;
  if (f.q) { const h = hay(r); if (!f.q.toLowerCase().split(/\s+/).every(w => h.indexOf(w) >= 0)) return false; }
  return true;
}
function sorter() {
  const byPage = (a, b) => a.bookTitle.localeCompare(b.bookTitle) || a.page - b.page || a.id - b.id;
  switch (S.sort) {
    case 'new': return (a, b) => b.id - a.id;
    case 'rate': return (a, b) => (b.rate - a.rate) || byPage(a, b);
    case 'fav': return (a, b) => (b.fav - a.fav) || byPage(a, b);
    case 'conf': return (a, b) => (a.conf - b.conf) || byPage(a, b);
    case 'name': return (a, b) => titleOf(a).localeCompare(titleOf(b)) || byPage(a, b);
    default: return byPage;
  }
}
function computeVisible() {
  S.vis = S.rows.filter(pass).sort(sorter()).map(r => r.id);
}
const anyFilter = () => FILTER_KEYS.some(k => S.f[k]);

function setFilter(key, val) {
  if (key === 'fav' || key === 'review') S.f[key] = !S.f[key];
  else {
    const v = String(val);
    S.f[key] = S.f[key] === v ? '' : v;
    if (key === 'domain' && S.f.domain) S.f.subject = '';
    if (key === 'subject' && S.f.subject) S.f.domain = '';
  }
  afterFilter();
}
function clearFilters() { S.f = emptyFilters(); const q = $('#q'); if (q) q.value = ''; afterFilter(); }
function afterFilter() {
  S.sel.clear(); S.anchor = null;
  if (!['library', 'notes', 'practice'].includes(S.tab)) S.tab = 'library';
  renderSide(); renderChips(); renderTabs(); renderMain(); renderInsp(); renderStatus(); updateSearchBox();
}

/* ------------------------------------------------------------------ верхняя панель */
function renderTop() {
  const cfg = S.cfg;
  $('#top').innerHTML =
    '<button class="ibtn only-narrow" data-act="side-toggle">' + ic('menu', 18) + '</button>' +
    '<div class="brand"><div class="logo">' + ic('layers', 17) + '</div><span class="n">Prism Practice</span></div>' +
    '<div class="search' + (S.f.q ? ' has' : '') + '">' + ic('search', 16) + '<input id="q" type="text" autocomplete="off" spellcheck="false" placeholder="' + esc(t('search_ph')) + '" value="' + esc(S.f.q) + '"><button class="clear" data-act="q-clear">' + ic('x', 14) + '</button></div>' +
    '<div class="tools">' +
    '<select id="sort" class="select" title="' + esc(t('sort')) + '">' + ['page', 'new', 'rate', 'fav', 'conf', 'name'].map(k => '<option value="' + k + '"' + (S.sort === k ? ' selected' : '') + '>' + esc(t('sort_' + k)) + '</option>').join('') + '</select>' +
    '<button class="ibtn" data-act="layout" title="' + esc(t('layout')) + '">' + ic(cfg.layout === 'grid' ? 'grid' : 'masonry', 18) + '</button>' +
    '<input id="thumb" class="range" type="range" min="120" max="520" step="10" value="' + (cfg.thumb || 230) + '" title="' + esc(t('thumb_size')) + '">' +
    '<span class="sep"></span>' +
    '<select id="lang" class="select" style="width:74px"><option value="ru"' + (UL() === 'ru' ? ' selected' : '') + '>RU</option><option value="en"' + (UL() === 'en' ? ' selected' : '') + '>EN</option><option value="zh"' + (UL() === 'zh' ? ' selected' : '') + '>中文</option></select>' +
    '<button class="ibtn" data-act="theme" title="' + esc(t('theme')) + '">' + ic(cfg.theme === 'light' ? 'sun' : 'moon', 18) + '</button>' +
    '<button class="lm" data-act="settings" id="lmchip"></button>' +
    '<button class="ibtn" data-act="tasks" id="tasksbtn" title="' + esc(t('tasks')) + '">' + ic('list', 18) + '<span class="badge" style="display:none"></span></button>' +
    '<button class="ibtn' + (document.getElementById('app').classList.contains('no-insp') ? '' : ' on') + '" data-act="insp" id="inspbtn" title="' + esc(t('inspector')) + '">' + ic('panel', 18) + '</button>' +
    '<button class="btn primary" data-act="import">' + ic('plus', 16) + '<span>' + esc(t('import')) + '</span></button>' +
    '<button class="ibtn" data-act="settings" title="' + esc(t('settings')) + '">' + ic('sliders', 18) + '</button>' +
    '</div>';
  updateLm(); updateTasksBadge();
}
function updateSearchBox() {
  const q = $('#q'); if (!q) return;
  if (q.value !== S.f.q) q.value = S.f.q;
  q.parentElement.classList.toggle('has', !!S.f.q);
}
function updateLm() {
  const el = $('#lmchip'); if (!el) return;
  const lm = S.lm;
  let txt = t('lm_checking'), cls = '';
  if (lm) {
    if (lm.ok) {
      const loaded = (lm.models || []).filter(m => m.loaded && m.type !== 'embeddings');
      txt = (S.cfg.model || (loaded[0] && loaded[0].id) || 'LM Studio'); cls = 'ok';
    } else { txt = t('lm_off'); cls = 'bad'; }
  }
  el.innerHTML = '<span class="dot ' + cls + '"></span><span class="t ell">' + esc(txt) + '</span>';
  el.title = lm && !lm.ok ? (lm.error || '') : '';
}
function updateTasksBadge() {
  const b = $('#tasksbtn .badge'); if (!b) return;
  const n = S.jobs.filter(j => j.status === 'running' || j.status === 'queued').length;
  b.style.display = n ? '' : 'none'; b.textContent = n;
  $('#tasksbtn').classList.toggle('on', n > 0 || S.drawerOpen);
}

/* ------------------------------------------------------------------ боковая панель */
function secHtml(id, title, body, opts) {
  opts = opts || {};
  const closed = S.closed.has(id);
  return '<div class="sec' + (closed ? ' closed' : '') + '" data-sec="' + id + '"><div class="sec-h" data-act="sec" data-id="' + id + '">' + ic('chevD', 12, 'chev') + '<span class="grow">' + esc(title) + '</span>' +
    (opts.add ? '<span class="add" data-act="' + opts.add + '" title="' + esc(opts.addTitle || '') + '">' + ic('plus', 14) + '</span>' : '') + '</div><div class="sec-b">' + body + '</div></div>';
}
function it(o) {
  return '<div class="it' + (o.on ? ' on' : '') + (o.cls ? ' ' + o.cls : '') + '" ' + (o.attrs || '') + '>' + (o.twist || '') + (o.icon || '') +
    '<span class="lbl" title="' + esc(o.label) + '">' + esc(o.label) + '</span>' + (o.more || '') + (o.count != null ? '<span class="cnt">' + o.count + '</span>' : '') + '</div>';
}
function renderSide() {
  const I = S.I || {book: {}, domain: {}, subject: {}, topic: {}, emotion: {}, kind: {}, medium: {}, diff: {}, hue: {}, temp: {}, tag: {}};
  const f = S.f, tax = S.tax;
  const fl = (k, v) => 'data-act="f" data-k="' + k + '" data-v="' + esc(v) + '"';
  let h = '';
  h += secHtml('lib', t('sec_library'),
    it({icon: ic('image', 16), label: t('all_items'), count: S.rows.length, on: !anyFilter(), attrs: 'data-act="f-all"'}) +
    it({icon: ic('heart', 16), label: t('favorites'), count: I.fav || 0, on: f.fav, attrs: 'data-act="f" data-k="fav" data-v="1"'}) +
    it({icon: ic('alert', 16), label: t('needs_review'), count: I.review || 0, on: f.review, attrs: 'data-act="f" data-k="review" data-v="1"'}));
  h += secHtml('books', t('sec_books'), S.books.length ? S.books.map(b => it({
    icon: ic('book', 16), label: b.title, count: I.book[b.id] || 0, on: f.book === String(b.id), attrs: fl('book', b.id),
    more: '<span class="more" data-act="book-menu" data-id="' + b.id + '">' + ic('more', 15) + '</span>'})).join('') :
    '<div class="faint" style="padding:4px 10px 8px;font-size:12px">' + esc(t('no_books')) + '</div>', {add: 'import', addTitle: t('import')});
  h += secHtml('cols', t('sec_collections'), S.cols.length ? S.cols.map(c => it({
    icon: '<span class="dotc" style="background:' + (c.color || 'var(--acc)') + '"></span>', label: c.name, count: c.count, on: f.col === String(c.id), attrs: fl('col', c.id),
    more: '<span class="more" data-act="col-menu" data-id="' + c.id + '">' + ic('more', 15) + '</span>'})).join('') :
    '<div class="faint" style="padding:4px 10px 8px;font-size:12px">' + esc(t('no_collections')) + '</div>', {add: 'col-new', addTitle: t('new_collection')});
  // умные папки: области → предметы
  let dh = '';
  for (const dk of Object.keys(tax.domains)) {
    if (!I.domain[dk]) continue;
    const open = S.openDom.has(dk) || f.domain === dk || (f.subject && subjDom(f.subject) === dk);
    dh += it({twist: '<span class="twist" data-act="dom-toggle" data-v="' + dk + '">' + ic(open ? 'chevD' : 'chevR', 12) + '</span>', icon: ic('folder', 16), label: lab.domain(dk), count: I.domain[dk],
      on: f.domain === dk, attrs: fl('domain', dk)});
    if (open) {
      for (const sk of Object.keys(tax.subjects)) {
        if (tax.subjects[sk][0] === dk && I.subject[sk]) dh += it({cls: 'sub', label: lab.subject(sk), count: I.subject[sk], on: f.subject === sk, attrs: fl('subject', sk)});
      }
    }
  }
  h += secHtml('domains', t('sec_smart'), dh || '<div class="faint" style="padding:4px 10px 8px;font-size:12px">—</div>');
  // темы по группам
  let th = '';
  const groups = {};
  for (const k of Object.keys(tax.topics)) { if (I.topic[k]) (groups[tax.topics[k][0]] = groups[tax.topics[k][0]] || []).push(k); }
  for (const g of Object.keys(groups)) {
    th += '<div class="faint" style="padding:6px 10px 2px;font-size:10.5px">' + esc(lab.group(g)) + '</div>';
    th += groups[g].map(k => it({cls: 'sub', icon: '', label: lab.topic(k), count: I.topic[k], on: f.topic === k, attrs: fl('topic', k)})).join('');
  }
  h += secHtml('topics', t('sec_topics'), th || '<div class="faint" style="padding:4px 10px 8px;font-size:12px">—</div>');
  const exK = Object.keys(tax.expressions).filter(k => I.emotion[k]);
  h += secHtml('emotions', t('sec_emotions'), exK.length ? '<div class="chip-row">' + exK.map(k => '<span class="pill' + (f.emotion === k ? ' on' : '') + '" ' + fl('emotion', k) + '>' + esc(lab.expr(k)) + ' <span class="faint">' + I.emotion[k] + '</span></span>').join('') + '</div>' :
    '<div class="faint" style="padding:4px 10px 8px;font-size:12px">' + esc(t('no_emotions')) + '</div>');
  h += secHtml('kind', t('sec_kind'), Object.keys(tax.kinds).filter(k => I.kind[k]).map(k => it({label: lab.kind(k), count: I.kind[k], on: f.kind === k, attrs: fl('kind', k), cls: 'sub'})).join(''));
  h += secHtml('medium', t('sec_medium'), Object.keys(tax.mediums).filter(k => I.medium[k]).map(k => it({label: lab.medium(k), count: I.medium[k], on: f.medium === k, attrs: fl('medium', k), cls: 'sub'})).join('') || '<div class="faint" style="padding:4px 10px 8px;font-size:12px">—</div>');
  h += secHtml('diff', t('sec_diff'), [1, 2, 3].filter(k => I.diff[k]).map(k => it({label: t('diff_n', k), count: I.diff[k], on: f.diff === String(k), attrs: fl('diff', k), cls: 'sub'})).join('') || '<div class="faint" style="padding:4px 10px 8px;font-size:12px">—</div>');
  // цвет
  const hk = Object.keys(HUE_HEX).filter(k => k === 'neutral' || I.hue[k]);
  let ch = '<div class="sw-row">' + hk.filter(k => k !== 'neutral').map(k => '<span class="sw' + (f.hue === k ? ' on' : '') + '" style="background:' + HUE_HEX[k] + '" title="' + esc(lab.hue(k) + ' · ' + (I.hue[k] || 0)) + '" ' + fl('hue', k) + '></span>').join('') + '</div>';
  ch += '<div class="chip-row">' +
    '<span class="pill' + (f.color === 'c' ? ' on' : '') + '" ' + fl('color', 'c') + '>' + esc(t('color_only')) + ' <span class="faint">' + (I.color || 0) + '</span></span>' +
    '<span class="pill' + (f.color === 'bw' ? ' on' : '') + '" ' + fl('color', 'bw') + '>' + esc(t('bw_only')) + ' <span class="faint">' + (I.bw || 0) + '</span></span>' +
    ['warm', 'cool'].filter(k => I.temp[k]).map(k => '<span class="pill' + (f.temp === k ? ' on' : '') + '" ' + fl('temp', k) + '>' + esc(lab.temp(k)) + ' <span class="faint">' + I.temp[k] + '</span></span>').join('') + '</div>';
  h += secHtml('color', t('sec_color'), ch);
  const tags = Object.entries(I.tag || {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 40);
  h += secHtml('tags', t('sec_tags'), tags.length ? '<div class="chip-row">' + tags.map(([k, n]) => '<span class="pill' + (f.tag === k ? ' on' : '') + '" ' + fl('tag', k) + '>#' + esc(k) + ' <span class="faint">' + n + '</span></span>').join('') + '</div>' :
    '<div class="faint" style="padding:4px 10px 8px;font-size:12px">—</div>');
  const side = $('#side'); const st = side.scrollTop;
  side.innerHTML = h; side.scrollTop = st;
}

/* ------------------------------------------------------------------ вкладки и чипы фильтров */
function renderTabs() {
  const tabs = [['library', 'image', t('tab_library')], ['notes', 'fileText', t('tab_notes')], ['pages', 'languages', t('tab_pages')], ['practice', 'timer', pt('tab')], ['duplicates', 'copy', t('tab_duplicates')], ['board', 'images', t('tab_board')]];
  $('#tabs').innerHTML = tabs.map(([k, i, l]) => '<div class="tab' + (S.tab === k ? ' on' : '') + '" data-act="tab" data-v="' + k + '">' + ic(i, 15) + '<span>' + esc(l) + '</span></div>').join('') +
    '<span class="grow"></span>' + (S.tab === 'library' ? '<span class="muted" style="padding-bottom:8px">' + esc(t('items_n', S.vis.length)) + '</span>' : '');
}
function filterLabel(k, v) {
  switch (k) {
    case 'book': { const b = S.books.find(x => String(x.id) === String(v)); return t('f_book') + ': ' + (b ? b.title : v); }
    case 'col': { const c = S.cols.find(x => String(x.id) === String(v)); return t('f_col') + ': ' + (c ? c.name : v); }
    case 'fav': return t('favorites');
    case 'review': return t('needs_review');
    case 'domain': return lab.domain(v);
    case 'subject': return lab.subject(v);
    case 'topic': return lab.topic(v);
    case 'emotion': return lab.expr(v);
    case 'kind': return lab.kind(v);
    case 'medium': return lab.medium(v);
    case 'diff': return t('diff_n', v);
    case 'color': return v === 'c' ? t('color_only') : t('bw_only');
    case 'hue': return lab.hue(v);
    case 'temp': return lab.temp(v);
    case 'tag': return '#' + v;
    case 'q': return '“' + v + '”';
  }
  return v;
}
function renderChips() {
  const el = $('#chips');
  const act = FILTER_KEYS.filter(k => S.f[k]);
  if (!act.length) { el.innerHTML = ''; return; }
  el.innerHTML = act.map(k => '<span class="pill on" data-act="f-off" data-k="' + k + '">' + esc(filterLabel(k, S.f[k])) + ' <span class="x">' + ic('x', 12) + '</span></span>').join('') +
    '<span class="pill" data-act="f-all">' + esc(t('clear_filters')) + '</span>';
}

/* ------------------------------------------------------------------ главная область */
function renderMain(reuseDuplicateState = false) {
  if (S.tab === 'notes') return renderNotesView();
  if (S.tab === 'pages') return renderPagesView();
  if (S.tab === 'practice') return renderPracticeView();
  if (S.tab === 'duplicates') return renderDuplicates(reuseDuplicateState);
  if (S.tab === 'board') { appEl().classList.add('rb-active'); if (!RB.loading) { RB.loading=true; rbLoadBoards().catch(e=>toast(e.message,'err')).finally(()=>RB.loading=false); } else rbRender(); return; }
  appEl().classList.remove('rb-active');
  renderLibrary();
}
function maybeMore() {
  const s = $('#sentinel'), sc = $('#scroll');
  if (!s || !sc || S.tab !== 'library') return;
  let guard = 0;
  while (S.shown < S.vis.length && s.getBoundingClientRect().top < sc.getBoundingClientRect().bottom + 900 && guard++ < 30) appendChunk(120);
}
let _more = 0;
function schedMore() { if (_more) return; _more = requestAnimationFrame(() => { _more = 0; maybeMore(); }); }
function renderLibrary() {
  computeVisible();
  const view = $('#view');
  const scroller = $('#scroll');
  if (!S.rows.length) { view.innerHTML = welcomeHtml(); scroller.scrollTop = 0; return; }
  if (!S.vis.length) {
    view.innerHTML = '<div class="empty"><div class="art">' + ic('search', 34) + '</div><h2>' + esc(t('nothing_found')) + '</h2><p>' + esc(t('nothing_found_hint')) + '</p><button class="btn" data-act="f-all">' + esc(t('clear_filters')) + '</button></div>';
    return;
  }
  const st = scroller.scrollTop;
  view.innerHTML = '<div id="grid" class="' + (S.cfg.layout === 'grid' ? 'grid-uniform' : 'grid-masonry') + '" style="--thumb:' + (S.cfg.thumb || 230) + 'px"></div><div class="sentinel" id="sentinel"></div>';
  S.shown = 0; M.reset();
  appendChunk(Math.max(160, Math.ceil((st + scroller.clientHeight * 2) / 120) * 8));
  scroller.scrollTop = st;
  maybeMore();
}
function welcomeHtml() {
  return '<div class="empty"><div class="art">' + ic('layers', 38) + '</div><h2>' + esc(t('welcome_title')) + '</h2><p>' + esc(t('welcome_text')) + '</p>' +
    '<button class="btn primary" data-act="import" style="height:40px;padding:0 22px">' + ic('upload', 17) + ' ' + esc(t('import_pdf')) + '</button>' +
    '<div class="steps"><div class="step"><span class="n">1</span><div><b>' + esc(t('step1_t')) + '</b><br><span class="muted">' + esc(t('step1_d')) + '</span></div></div>' +
    '<div class="step"><span class="n">2</span><div><b>' + esc(t('step2_t')) + '</b><br><span class="muted">' + esc(t('step2_d')) + '</span></div></div>' +
    '<div class="step"><span class="n">3</span><div><b>' + esc(t('step3_t')) + '</b><br><span class="muted">' + esc(t('step3_d')) + '</span></div></div></div></div>';
}

/* masonry: колонки, в каждую следующая плитка кладётся в самую короткую */
const M = {cols: [], h: [], cw: 0, n: 0, reset() { this.cols = []; this.h = []; this.cw = 0; this.n = 0; }};
function tileRatio(r) { return clamp(r.w > 0 && r.h > 0 ? r.h / r.w : 1, 0.45, 2.6); }
function tileHtml(r) {
  const sel = S.sel.has(r.id), titles = S.cfg.titles !== false;
  const size = r.unit === 'page' ? 1600 : ((S.cfg.thumb || 230) > 300 ? 480 : 240);
  const bd = [];
  if (!r.usable) bd.push('<span class="bdg bad" title="' + esc(t('unusable')) + '">' + ic('x', 11) + '</span>');
  if (needsReview(r)) bd.push('<span class="bdg warn" title="' + esc(t('needs_review')) + '">' + ic('alert', 11) + '</span>');
  if (r.rate) bd.push('<span class="bdg">★ ' + r.rate + '</span>');
  if (r.ex.length) bd.push('<span class="bdg emo">' + esc(lab.expr(r.ex[0])) + '</span>');
  return '<div class="tile' + (sel ? ' sel' : '') + '" data-id="' + r.id + '"><div class="th" style="aspect-ratio:1/' + tileRatio(r).toFixed(3) + '">' +
    '<img src="/thumb/' + r.id + '?s=' + size + '" loading="lazy" decoding="async" alt="" draggable="false">' +
    '<div class="chk">' + ic('check', 13) + '</div><button class="fav' + (r.fav ? ' on' : '') + '" data-act="fav" data-id="' + r.id + '">' + ic(r.fav ? 'heartFill' : 'heart', 15) + '</button>' +
    (bd.length ? '<div class="bd">' + bd.join('') + '</div>' : '') + '</div>' +
    (titles ? '<div class="cap"><div class="t">' + esc(titleOf(r)) + '</div><div class="s ell">' + esc(subOf(r)) + '</div></div>' : '') + '</div>';
}
function appendChunk(n) {
  const grid = $('#grid'); if (!grid) return;
  const ids = S.vis.slice(S.shown, S.shown + n);
  if (!ids.length) return;
  if (S.cfg.layout === 'grid') {
    grid.insertAdjacentHTML('beforeend', ids.map(id => tileHtml(S.by[id])).join(''));
  } else {
    const gap = 14, W = grid.clientWidth || 800;
    if (!M.cols.length) {
      const n = Math.max(1, Math.floor((W + gap) / ((S.cfg.thumb || 230) + gap)));
      M.cw = (W - gap * (n - 1)) / n;
      grid.innerHTML = Array.from({length: n}, () => '<div class="mcol"></div>').join('');
      M.cols = $$('.mcol', grid); M.h = new Array(n).fill(0);
    }
    const bufs = M.cols.map(() => []);
    for (const id of ids) {
      const r = S.by[id];
      let c = 0; for (let i = 1; i < M.h.length; i++) if (M.h[i] < M.h[c] - 0.5) c = i;
      bufs[c].push(tileHtml(r));
      M.h[c] += M.cw * tileRatio(r) + (S.cfg.titles !== false ? 56 : 0) + gap;
    }
    bufs.forEach((b, i) => { if (b.length) M.cols[i].insertAdjacentHTML('beforeend', b.join('')); });
  }
  S.shown += ids.length;
  $$('.tile img:not(.ld)', grid).forEach(im => { if (im.complete && im.naturalWidth) im.classList.add('ld'); else im.addEventListener('load', () => im.classList.add('ld'), {once: true}); im.addEventListener('error', () => im.classList.add('ld'), {once: true}); });
}
function tileEl(id) { return $('.tile[data-id="' + id + '"]'); }
function updateTile(id) {
  const el = tileEl(id), r = S.by[id];
  if (!el || !r) return;
  const tmp = document.createElement('div'); tmp.innerHTML = tileHtml(r);
  const n = tmp.firstElementChild;
  const img = $('img', el);
  if (img) { const ni = $('img', n); if (ni && img.getAttribute('src') === ni.getAttribute('src')) { ni.replaceWith(img); } }
  el.replaceWith(n);
}

/* ------------------------------------------------------------------ выбор */
function clickTile(id, ev) {
  if (ev.shiftKey && S.anchor != null && S.vis.includes(S.anchor)) {
    const a = S.vis.indexOf(S.anchor), b = S.vis.indexOf(id);
    const range = S.vis.slice(Math.min(a, b), Math.max(a, b) + 1);
    S.sel = (ev.ctrlKey || ev.metaKey) ? new Set([...S.sel, ...range]) : new Set(range);
  } else if (ev.ctrlKey || ev.metaKey) {
    if (S.sel.has(id)) S.sel.delete(id); else S.sel.add(id);
    S.anchor = id;
  } else { S.sel = new Set([id]); S.anchor = id; }
  syncSelection();
}
function selectIds(ids) { S.sel = new Set(ids); S.anchor = ids.length ? ids[ids.length - 1] : null; syncSelection(); }
function syncSelection() {
  $$('.tile').forEach(el => el.classList.toggle('sel', S.sel.has(+el.dataset.id)));
  renderInsp(); renderStatus();
}
const selRows = () => [...S.sel].map(id => S.by[id]).filter(Boolean);

/* ------------------------------------------------------------------ статусная строка */
function renderStatus() {
  const run = S.jobs.find(j => j.status === 'running');
  $('#status').innerHTML = '<span>' + esc(t('items_n', S.vis.length)) + (S.sel.size ? ' · ' + esc(t('selected_n', S.sel.size)) : '') + '</span><span class="grow"></span>' +
    (run ? '<span style="color:var(--acc2);cursor:pointer" data-act="tasks">' + ic('refresh', 12) + ' ' + esc(run.title) + (run.progress != null ? ' · ' + Math.round(run.progress * 100) + '%' : '') + '</span>' : '') +
    '<span class="faint">Prism Practice ' + esc(S.version) + '</span>';
}

/* ------------------------------------------------------------------ панель свойств */
function renderInsp() {
  const el = $('#insp');
  if (document.getElementById('app').classList.contains('no-insp')) return;
  const rows = selRows();
  const st = el.scrollTop;
  if (!rows.length) el.innerHTML = inspSummary();
  else if (rows.length === 1) el.innerHTML = inspOne(rows[0]);
  else el.innerHTML = inspMany(rows);
  el.scrollTop = st;
}
function inspSummary() {
  const I = S.I || {};
  const usable = S.rows.filter(r => r.usable).length;
  return '<div class="ins"><div class="stat"><div><b>' + S.rows.length + '</b><span>' + esc(t('stat_images')) + '</span></div><div><b>' + S.books.length + '</b><span>' + esc(t('stat_books')) + '</span></div>' +
    '<div><b>' + usable + '</b><span>' + esc(t('stat_usable')) + '</span></div><div><b>' + (I.fav || 0) + '</b><span>' + esc(t('favorites')) + '</span></div></div>' +
    '<div class="insp-empty">' + esc(t('insp_hint')) + '</div></div>';
}
const starsHtml = (v, act) => '<div class="stars">' + [1, 2, 3, 4, 5].map(n => '<button class="' + (v >= n ? 'on' : '') + '" data-act="' + act + '" data-v="' + n + '">' + ic(v >= n ? 'starFill' : 'star', 17) + '</button>').join('') + '</div>';
function optList(items, sel) { return items.map(([k, l]) => '<option value="' + esc(k) + '"' + (String(k) === String(sel) ? ' selected' : '') + '>' + esc(l) + '</option>').join(''); }
function subjectOptions(sel) {
  return Object.keys(S.tax.domains).map(dk => {
    const items = Object.keys(S.tax.subjects).filter(k => S.tax.subjects[k][0] === dk).map(k => [k, lab.subject(k)]);
    return items.length ? '<optgroup label="' + esc(lab.domain(dk)) + '">' + optList(items, sel) + '</optgroup>' : '';
  }).join('');
}
function inspOne(r) {
  const title = titleOf(r);
  const bn = T(r, 'book_note'), desc = T(r, 'description'), ins = T(r, 'instruction'), cap = T(r, 'caption');
  const ut = r.ut || [], kws = (T(r, 'keywords') || []);
  const pal = (r.palette || []).map(p => '<i style="flex:' + Math.max(p[1], 0.04) + ';background:' + esc(p[0]) + '" title="' + esc(p[0]) + ' · ' + Math.round(p[1] * 100) + '%" data-act="copy-hex" data-v="' + esc(p[0]) + '"></i>').join('');
  const srcLbl = {llm: t('src_llm'), heuristic: t('src_heuristic'), manual: t('src_manual'), dup: t('src_dup'), rule: t('src_rule')}[r.src] || r.src;
  return '<div class="ins" data-id="' + r.id + '">' +
    '<div class="pv" data-act="open" data-id="' + r.id + '"><img src="/thumb/' + r.id + '?s=' + (r.unit === 'page' ? 1600 : 480) + '" alt=""></div>' +
    '<h3>' + esc(title) + '</h3><div class="sub">' + esc(r.bookTitle) + ' · ' + esc(t('page_n', r.page)) + (r.section ? ' · ' + esc(T(r, 'section')) : '') + '</div>' +
    '<div class="row">' + starsHtml(r.rate, 'rate') + '<span style="flex:1"></span><button class="btn sm fav-btn' + (r.fav ? ' on' : '') + '" data-act="fav" data-id="' + r.id + '">' + ic(r.fav ? 'heartFill' : 'heart', 14) + ' ' + esc(r.fav ? t('in_favorites') : t('favorite')) + '</button></div>' +
    (bn ? '<div class="grp"><div class="gh">' + esc(t('from_book')) + '</div><div class="quote">' + esc(bn) + '</div></div>' : '') +
    (desc && desc !== title ? '<div class="grp"><div class="gh">' + esc(t('description')) + '</div><div class="txt">' + esc(desc) + '</div></div>' : '') +
    (cap && cap !== title ? '<div class="grp"><div class="gh">' + esc(t('caption')) + '</div><div class="txt muted">' + esc(cap) + '</div></div>' : '') +
    (ins ? '<div class="grp"><div class="gh">' + esc(t('instruction')) + '</div><div class="txt">' + esc(ins) + '</div></div>' : '') +
    '<div class="grp"><div class="gh">' + ic('filter', 12) + esc(t('classification')) + '</div><div class="kv">' +
    '<label>' + esc(t('subject')) + '</label><select class="select" data-edit="subject">' + subjectOptions(r.subject) + '</select>' +
    '<label>' + esc(t('topic')) + '</label><select class="select" data-edit="topic">' + Object.keys(S.tax.topics).map(k => '<option value="' + k + '"' + (k === r.topics[0] ? ' selected' : '') + '>' + esc(lab.group(S.tax.topics[k][0]) + ': ' + lab.topic(k)) + '</option>').join('') + '</select>' +
    '<label>' + esc(t('kind')) + '</label><select class="select" data-edit="kind">' + optList(Object.keys(S.tax.kinds).map(k => [k, lab.kind(k)]), r.kind) + '</select>' +
    '<label>' + esc(t('medium')) + '</label><select class="select" data-edit="medium">' + optList(Object.keys(S.tax.mediums).map(k => [k, lab.medium(k)]), r.medium) + '</select>' +
    '<label>' + esc(t('difficulty')) + '</label><select class="select" data-edit="difficulty">' + optList([['', '—'], [1, '1'], [2, '2'], [3, '3']], r.diff == null ? '' : r.diff) + '</select>' +
    '</div>' +
    '<div class="row" style="margin-top:10px"><div class="tgl' + (r.usable ? ' on' : '') + '" data-act="usable"><span class="sl"></span><span>' + esc(t('usable')) + '</span></div></div>' +
    (r.also.length ? '<div class="tags" style="margin-top:10px">' + r.also.map(k => '<span class="tg" data-act="f" data-k="subject" data-v="' + k + '">+ ' + esc(lab.subject(k)) + '</span>').join('') + '</div>' : '') +
    '<div class="gh" style="margin-top:12px">' + ic('smile', 12) + esc(t('emotions')) + '</div><div class="tags">' + Object.keys(S.tax.expressions).map(k => '<span class="tg' + (r.ex.indexOf(k) >= 0 ? ' emo' : '') + '" style="' + (r.ex.indexOf(k) >= 0 ? '' : 'opacity:.55') + '" data-act="emo" data-v="' + k + '">' + esc(lab.expr(k)) + '</span>').join('') + '</div>' +
    '<div class="conf" title="' + esc(t('confidence')) + '"><i style="width:' + Math.round(clamp(r.conf, 0, 1) * 100) + '%;background:' + (r.conf < 0.5 ? 'var(--warn)' : 'var(--ok)') + '"></i></div>' +
    '<div class="faint" style="font-size:11.5px;margin-top:5px">' + esc(srcLbl) + (r.lvl && r.src !== 'manual' ? ' · ' + esc(t('lvl' + r.lvl)) : '') + ' · ' + esc(t('confidence')) + ' ' + r.conf.toFixed(2) + (r.error ? ' · ' + esc(serverText(r.error)) : '') + '</div></div>' +
    '<div class="grp"><div class="gh">' + ic('tag', 12) + esc(t('tags')) + '</div><div class="tags" style="margin-bottom:8px">' +
    ut.map(k => '<span class="tg user">#' + esc(k) + '<span class="x" data-act="tag-del" data-v="' + esc(k) + '">' + ic('x', 11) + '</span></span>').join('') + '</div>' +
    '<input class="field" id="addtag" type="text" placeholder="' + esc(t('add_tag')) + '" maxlength="40">' +
    (kws.length ? '<div class="tags" style="margin-top:9px">' + kws.map(k => '<span class="tg" data-act="f" data-k="tag" data-v="' + esc(String(k).toLowerCase()) + '">#' + esc(k) + '</span>').join('') + '</div>' : '') + '</div>' +
    '<div class="grp"><div class="gh">' + ic('folder', 12) + esc(t('sec_collections')) + '</div><div class="cols">' +
    (S.cols.length ? S.cols.map(c => '<div class="colrow' + (r.cols.indexOf(c.id) >= 0 ? ' on' : '') + '" data-act="col-toggle" data-v="' + c.id + '"><span class="cb">' + (r.cols.indexOf(c.id) >= 0 ? ic('check', 11) : '') + '</span><span class="dotc" style="background:' + (c.color || 'var(--acc)') + '"></span><span class="ell">' + esc(c.name) + '</span></div>').join('') : '<div class="faint">' + esc(t('no_collections')) + '</div>') +
    '<div class="colrow" data-act="col-new-for"><span class="cb" style="border-style:dashed">' + ic('plus', 11) + '</span><span class="muted">' + esc(t('new_collection')) + '</span></div></div></div>' +
    (pal ? '<div class="grp"><div class="gh">' + ic('palette', 12) + esc(t('palette')) + '</div><div class="pal">' + pal + '</div>' +
      '<div class="faint" style="font-size:11.5px;margin-top:6px">' + esc([r.hue && r.hue !== 'neutral' ? lab.hue(r.hue) : '', r.temp && r.temp !== 'neutral' ? lab.temp(r.temp) : ''].filter(Boolean).join(' · ')) + '</div></div>' : '') +
    '<div class="grp"><div class="gh">' + ic('edit', 12) + esc(t('my_note')) + '</div><textarea class="field" id="unote" placeholder="' + esc(t('my_note_ph')) + '">' + esc(r.un) + '</textarea></div>' +
    '<div class="grp"><div class="gh">' + ic('info', 12) + esc(t('details')) + '</div><div class="kv"><label>' + esc(t('book')) + '</label><div class="ell">' + esc(r.bookTitle) + '</div>' +
    '<label>' + esc(t('page')) + '</label><div>' + r.page + '</div><label>' + esc(t('size')) + '</label><div>' + r.w + ' × ' + r.h + '</div><label>ID</label><div>#' + r.id + '</div></div>' +
    '<div class="row" style="margin-top:10px"><button class="btn sm" data-act="reveal-file" data-v="' + esc(r.file) + '">' + ic('external', 13) + ' ' + esc(t('reveal')) + '</button></div></div></div>';
}
function inspMany(rows) {
  const allFav = rows.every(r => r.fav);
  return '<div class="ins"><h3>' + esc(t('selected_n', rows.length)) + '</h3><div class="sub">' + esc(t('bulk_hint')) + '</div>' +
    '<div class="row">' + starsHtml(0, 'rate') + '</div><div class="row"><button class="btn sm' + (allFav ? ' fav-btn on' : '') + '" data-act="fav-bulk">' + ic(allFav ? 'heartFill' : 'heart', 14) + ' ' + esc(allFav ? t('unfavorite') : t('favorite')) + '</button>' +
    '<button class="btn sm" data-act="usable-bulk" data-v="1">' + esc(t('mark_usable')) + '</button><button class="btn sm" data-act="usable-bulk" data-v="0">' + esc(t('mark_unusable')) + '</button></div>' +
    '<div class="grp"><div class="gh">' + ic('filter', 12) + esc(t('classification')) + '</div><div class="kv"><label>' + esc(t('subject')) + '</label><select class="select" data-bulk="subject"><option value="">—</option>' + subjectOptions('') + '</select>' +
    '<label>' + esc(t('kind')) + '</label><select class="select" data-bulk="kind"><option value="">—</option>' + optList(Object.keys(S.tax.kinds).map(k => [k, lab.kind(k)]), '') + '</select>' +
    '<label>' + esc(t('topic')) + '</label><select class="select" data-bulk="topic"><option value="">—</option>' + Object.keys(S.tax.topics).map(k => '<option value="' + k + '">' + esc(lab.group(S.tax.topics[k][0]) + ': ' + lab.topic(k)) + '</option>').join('') + '</select></div></div>' +
    '<div class="grp"><div class="gh">' + ic('tag', 12) + esc(t('tags')) + '</div><input class="field" id="addtag-bulk" type="text" placeholder="' + esc(t('add_tag_bulk')) + '" maxlength="40"></div>' +
    '<div class="grp"><div class="gh">' + ic('folder', 12) + esc(t('sec_collections')) + '</div><div class="cols">' +
    S.cols.map(c => { const n = rows.filter(r => r.cols.indexOf(c.id) >= 0).length; return '<div class="colrow' + (n === rows.length ? ' on' : '') + '" data-act="col-bulk" data-v="' + c.id + '"><span class="cb">' + (n === rows.length ? ic('check', 11) : (n ? '–' : '')) + '</span><span class="dotc" style="background:' + (c.color || 'var(--acc)') + '"></span><span class="ell">' + esc(c.name) + '</span></div>'; }).join('') +
    '<div class="colrow" data-act="col-new-for"><span class="cb" style="border-style:dashed">' + ic('plus', 11) + '</span><span class="muted">' + esc(t('new_collection')) + '</span></div></div></div>' +
    '<div class="row" style="margin-top:18px"><button class="btn sm" data-act="sel-clear">' + esc(t('deselect')) + '</button></div></div>';
}

/* ------------------------------------------------------------------ правки */
async function editRows(ids, patch, extra) {
  try {
    const d = ids.length === 1 && !extra ? await post('image/' + ids[0], patch) : await post('images/bulk', Object.assign({ids}, patch, extra || {}));
    applyRows(d.rows, d.collections);
    if (d.truncated) toast(t('bulk_limit_warn', (d.rows || []).length, d.requested, d.limit), 'warn');
    const reFilter = anyFilter() || S.sort !== 'page';
    if (reFilter && Object.keys(patch).some(k => k !== 'note')) { renderLibraryKeepSel(); } else ids.forEach(updateTile);
    renderSide(); renderInsp(); renderStatus();
  } catch (e) { toast(e.message, 'err'); }
}
function renderLibraryKeepSel() {
  if (S.tab !== 'library') return;
  const keep = new Set(S.sel);
  renderLibrary();
  S.sel = new Set([...keep].filter(id => S.vis.includes(id)));
  $$('.tile').forEach(el => el.classList.toggle('sel', S.sel.has(+el.dataset.id)));
  renderTabs();
}
const toggleFav = id => { const r = S.by[id]; return editRows([id], {fav: !r.fav}); };

/* ------------------------------------------------------------------ просмотр */
const V = {z: 1, x: 0, y: 0, fit: 1, nw: 0, nh: 0, drag: null};
function openViewer(id, list) {
  S.vmode = 'image'; S.vid = id; S.vlist = list || S.vis;
  $('#viewer').classList.add('open'); renderViewer();
}
function closeViewer() { $('#viewer').classList.remove('open'); $('#viewer').innerHTML = ''; S.vid = null; S.vmode = null; }
function viewerStep(d) {
  const L = S.vlist || S.vis; const i = L.indexOf(S.vid);
  if (i < 0) return;
  const n = L[clamp(i + d, 0, L.length - 1)];
  if (n !== S.vid) { S.vid = n; renderViewer(); if (S.sel.size <= 1 && S.by[n]) { selectIds([n]); } }
}
function renderViewer() {
  const r = S.by[S.vid]; if (!r) return closeViewer();
  const L = S.vlist || S.vis, i = L.indexOf(S.vid);
  $('#viewer').innerHTML = '<div class="vbar"><div class="t ell">' + esc(titleOf(r)) + ' <span class="faint" style="font-weight:400">· ' + esc(subOf(r)) + '</span></div>' +
    '<span class="faint" style="font-size:12px">' + (i + 1) + ' / ' + L.length + '</span>' +
    '<button class="ibtn" data-act="v-fav" title="F">' + ic(r.fav ? 'heartFill' : 'heart', 19) + '</button>' +
    '<button class="ibtn danger" data-act="v-delete" title="' + esc(t('delete_image')) + '">' + ic('trash', 18) + '</button>' +
    '<button class="ibtn" data-act="v-zoom" data-v="out">' + ic('zoomOut', 19) + '</button><button class="ibtn" data-act="v-zoom" data-v="in">' + ic('zoomIn', 19) + '</button>' +
    '<button class="ibtn" data-act="v-zoom" data-v="fit">' + ic('maximize', 19) + '</button><button class="ibtn" data-act="v-close">' + ic('x', 20) + '</button></div>' +
    '<div class="vstage" id="vstage"><button class="vnav l" data-act="v-prev">' + ic('arrowL', 22) + '</button><img id="vimg" src="/files/' + esc(r.file) + '" alt=""><button class="vnav r" data-act="v-next">' + ic('arrowR', 22) + '</button></div>' +
    '<div class="vfoot">' + esc([T(r, 'description'), T(r, 'book_note')].filter(Boolean).join(' — ')) + '</div>';
  const img = $('#vimg');
  const fit = () => {
    const st = $('#vstage'); if (!st) return;
    V.nw = img.naturalWidth || 1; V.nh = img.naturalHeight || 1;
    V.fit = Math.min((st.clientWidth - 40) / V.nw, (st.clientHeight - 20) / V.nh, 2.5);
    V.z = 1; V.x = 0; V.y = 0; applyView();
  };
  img.addEventListener('load', fit); if (img.complete) fit();
}
function applyView() {
  const img = $('#vimg'); if (!img) return;
  const s = V.fit * V.z;
  img.style.width = V.nw + 'px'; img.style.height = V.nh + 'px';
  img.style.transform = 'translate(calc(-50% + ' + V.x + 'px), calc(-50% + ' + V.y + 'px)) scale(' + s + ')';
}
function zoomView(mode) {
  if (mode === 'in') V.z = clamp(V.z * 1.25, 0.2, 12); else if (mode === 'out') V.z = clamp(V.z / 1.25, 0.2, 12);
  else { V.z = 1; V.x = 0; V.y = 0; }
  applyView();
}

/* ------------------------------------------------------------------ меню */
function showMenu(x, y, items) {
  const el = $('#ctx');
  el.innerHTML = '<div class="menu" id="menu">' + items.map((m, i) => m.sep ? '<div class="msep"></div>' : (m.hd ? '<div class="mi hd">' + esc(m.label) + '</div>' :
    '<div class="mi' + (m.danger ? ' danger' : '') + '" data-mi="' + i + '">' + (m.icon ? ic(m.icon, 15) : '<span style="width:15px"></span>') + '<span>' + esc(m.label) + '</span></div>')).join('') + '</div>';
  const menu = $('#menu');
  const w = menu.offsetWidth, h = menu.offsetHeight;
  menu.style.left = clamp(x, 6, window.innerWidth - w - 6) + 'px';
  menu.style.top = clamp(y, 6, window.innerHeight - h - 6) + 'px';
  S.menuItems = items;
}
function hideMenu() { $('#ctx').innerHTML = ''; S.menuItems = null; }

/* ------------------------------------------------------------------ уведомления */
function toast(msg, kind, action) {
  const el = document.createElement('div');
  el.className = 'toast ' + (kind || 'ok');
  el.innerHTML = ic(kind === 'err' || kind === 'warn' ? 'alert' : 'check', 16) + '<span>' + esc(msg) + '</span>' + (action ? '<span class="lnk" data-toast-act="1">' + esc(action.label) + '</span>' : '');
  if (action) el.querySelector('[data-toast-act]').addEventListener('click', () => { action.fn(); el.remove(); });
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), kind === 'err' || kind === 'warn' ? 7000 : 4200);
}

/* ------------------------------------------------------------------ общий рендер */
function applyTheme() {
  document.documentElement.dataset.theme = S.cfg.theme === 'light' ? 'light' : 'dark';
  document.documentElement.lang = UL() === 'zh' ? 'zh-CN' : UL();
  document.title = 'Prism Practice';
}
function renderAll(preserveViewScroll = false) {
  applyTheme(); renderTop(); renderSide(); renderTabs(); renderChips();
  // The Similar Images tab handles language changes incrementally and keeps its
  // existing DOM mounted, matching the stable stateful rendering of other views.
  renderMain(preserveViewScroll && S.tab === 'duplicates');
  renderInsp(); renderStatus();
}
async function saveCfg(patch) {
  Object.assign(S.cfg, patch);
  try { const d = await post('settings', patch); Object.assign(S.cfg, d.settings); } catch (e) { toast(e.message, 'err'); }
}
