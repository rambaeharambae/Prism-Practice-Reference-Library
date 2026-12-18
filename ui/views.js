'use strict';
/* Вкладки «Конспекты» и «Переводы страниц». */

/* ------------------------------------------------------------------ конспекты */
function noteBodyFor(group) {
  // лучшая версия конспекта на языке интерфейса: свой язык → перевод (если написан знаками нужного языка) → оригинал
  const UL_ = UL();
  const own = group.find(n => n.lang === UL_);
  if (own) return Object.assign({}, own, {shownLang: own.lang});
  const okTr = n => {
    const b = n.tr && n.tr[UL_]; if (!b) return false;
    const all = (b.points || []).map(p => p.text).concat(b.mistakes || [], b.checklist || []);
    return all.every(x => scriptOk(x, UL_));
  };
  const tr = group.find(okTr);
  if (tr) { const b = tr.tr[UL_]; return Object.assign({}, tr, {points: b.points || [], mistakes: b.mistakes || [], checklist: b.checklist || [], shownLang: UL_}); }
  return Object.assign({}, group[0], {shownLang: group[0].lang});
}
function groupedNotes() {
  const g = {};
  for (const n of S.notes) {
    if (S.f.book && String(n.book) !== S.f.book) continue;
    (g[n.kind + '|' + n.key + '|' + n.book] = g[n.kind + '|' + n.key + '|' + n.book] || []).push(n);
  }
  return Object.values(g).map(noteBodyFor).sort((a, b) => a.bookTitle.localeCompare(b.bookTitle) || a.title.localeCompare(b.title));
}
function noteLabel(n) {
  return n.kind === 'subject' ? lab.subject(n.key) : (n.kind === 'topic' ? lab.topic(n.key) : n.title);
}


function cleanNoteText(text) {
  return String(text || '')
    .replace(/\[p\.\s*\d+(?:\s*[,–-]\s*\d+)*\]/gi, '')
    .replace(/\s+([,.;:!?])/g, '$1')
    .replace(/[ \t]{2,}/g, ' ')
    .trim();
}


function noteCardHtml(n, idx) {
  const seen = new Set(), seenPh = new Set();
  const key = n.kind === 'chapter' ? '' : n.key;
  const thumbs = (pgs, max) => {
    if (!pgs || !pgs.length) return {html: '', had: false, ids: []};
    const set = new Set(pgs.map(Number));
    let rows = S.rows.filter(r => r.book === n.book && set.has(r.page));
    if (key) { const pri = rows.filter(r => r.subject === key || r.also.indexOf(key) >= 0 || r.topics.indexOf(key) >= 0); if (pri.length) rows = pri; }
    rows.sort((a, b) => (b.usable - a.usable) || (a.page - b.page));
    const fresh = rows.filter(r => !seen.has(r.id) && !(r.ph && seenPh.has(r.ph))).slice(0, max);
    fresh.forEach(r => { seen.add(r.id); if (r.ph) seenPh.add(r.ph); });
    return {had: rows.length > 0, ids: fresh.map(r => r.id), html: fresh.map(r => '<img loading="lazy" src="/thumb/' + r.id + '?s=240" data-act="note-img" data-id="' + r.id + '" data-n="' + idx + '" title="' + esc(t('page_n', r.page)) + '" alt="">').join('')};
  };
 const pages = p => p && p.length
  ? '<span class="note-pages">' + ic('book-open', 12) + ' ' +
    esc(t('page_n_list', [...new Set(p.map(Number))].sort((a,b) => a-b).join(', '))) +
    '</span>'
  : '';
  let h = '<div class="card" data-note="' + idx + '"><h3>' + esc(noteLabel(n)) + '</h3><div class="meta"><span>' + ic('book', 13) + ' ' + esc(n.bookTitle) + '</span><span class="pill" style="cursor:default;height:20px">' + esc(n.shownLang) + '</span></div>';

if (n.points.length) {
  h += '<section class="note-section note-points">' +
    '<h4>' + esc(t('notes_points')) + '</h4>' +
    '<div class="note-point-list">' +
    n.points.map(p => {
      const th = thumbs(p.pages, 4);
      return '<article class="note-point">' +
        '<div class="note-point-text">' +
          '<span class="note-point-marker"></span>' +
          '<div>' +
            '<div class="note-point-content">' + esc(cleanNoteText(p.text)) + '</div>' +
            pages(p.pages) +
          '</div>' +
        '</div>' +
        (th.html ? '<div class="thumbs">' + th.html + '</div>' : '') +
        '</article>';
    }).join('') +
    '</div></section>';
}

if (n.mistakes.length) {
  h += '<section class="note-section note-mistakes">' +
    '<h4>' + esc(t('notes_mistakes')) + '</h4>' +
    '<ul class="note-simple-list">' +
    n.mistakes.map(x => '<li>' + esc(cleanNoteText(x)) + '</li>').join('') +
    '</ul></section>';
}

if (n.checklist.length) {
  h += '<section class="note-section note-checklist">' +
    '<h4>' + esc(t('notes_check')) + '</h4>' +
    '<ul class="note-check-list">' +
    n.checklist.map(x => '<li><span class="note-check-icon">○</span>' +
      esc(cleanNoteText(x)) + '</li>').join('') +
    '</ul></section>';
}
  const gal = thumbs(n.pages, 16);
  if (gal.html) h += '<h4>' + esc(t('notes_imgs')) + '</h4><div class="thumbs">' + gal.html + '</div>';
  h += '<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:14px">';
  if (n.kind !== 'chapter') h += '<button class="btn sm" data-act="note-show" data-n="' + idx + '">' + ic('image', 13) + ' ' + esc(t('show_images')) + '</button>';
  h += '<button class="btn sm" data-act="note-copy" data-n="' + idx + '">' + ic('copy', 13) + ' ' + esc(t('copy_text')) + '</button>';
  if (n.shownLang !== UL() && n.kind !== 'chapter') h += '<button class="btn sm" data-act="note-translate" data-n="' + idx + '">' + ic('languages', 13) + ' ' + esc(t('translate_note')) + '</button>';
  h += '<button class="btn sm danger" data-act="note-delete" data-n="' + idx + '">' + ic('trash', 13) + ' ' + esc(t('delete')) + '</button>';
  return h + '</div></div>';
}
function renderNotesView() {
  S.noteList = groupedNotes();
  const list = S.noteList;
  $('#view').innerHTML = '<div class="page"><div class="ph"><h2>' + esc(t('tab_notes')) + '</h2><button class="btn" data-act="notes-new">' + ic('plus', 15) + ' ' + esc(t('create_notes')) + '</button></div>' +
    (list.length ? list.map(noteCardHtml).join('') :
      '<div class="empty"><div class="art">' + ic('fileText', 36) + '</div><h2>' + esc(t('notes_empty_t')) + '</h2><p>' + esc(t('notes_empty_d')) + '</p><button class="btn primary" data-act="notes-new">' + ic('sparkles', 15) + ' ' + esc(t('create_notes')) + '</button></div>') + '</div>';
}

function noteAsText(n) {
  const lines = ['# ' + noteLabel(n) + ' — ' + n.bookTitle, ''];

  if (n.points.length) {
    lines.push(t('notes_points'));
    n.points.forEach(p => {
      const text = cleanNoteText(p.text);
      const pages = p.pages && p.pages.length
        ? ' — ' + t('page_n_list',
            [...new Set(p.pages.map(Number))].sort((a,b) => a-b).join(', '))
        : '';
      lines.push('- ' + text + pages);
    });
    lines.push('');
  }

  if (n.mistakes.length) {
    lines.push(t('notes_mistakes'));
    lines.push(...n.mistakes.map(x => '- ' + cleanNoteText(x)), '');
  }

  if (n.checklist.length) {
    lines.push(t('notes_check'));
    lines.push(...n.checklist.map(x => '- [ ] ' + cleanNoteText(x)), '');
  }

  return lines.join('\n');
}

async function noteAction(act, el) {
  const n = S.noteList && S.noteList[+el.dataset.n];
  if (act === 'note-img') {
    const ids = $$('img[data-n="' + el.dataset.n + '"]', el.closest('.card')).map(x => +x.dataset.id);
    openViewer(+el.dataset.id, ids); return true;
  }
  if (!n) return false;
  if (act === 'note-show') {
    S.f = emptyFilters(); S.f.book = String(n.book);
    if (n.kind === 'subject') S.f.subject = n.key; else if (n.kind === 'topic') S.f.topic = n.key;
    S.tab = 'library'; afterFilter(); return true;
  }
  if (act === 'note-copy') { copyText(noteAsText(n)); return true; }
  if (act === 'note-translate') { openTranslate(n.book); return true; }
  if (act === 'note-delete') {
    if (!await confirmDialog(t('note_delete'), t('note_delete_q', n.title || noteLabel(n), n.bookTitle), t('delete'), true)) return true;
    try {
      await api('note/' + n.id, 'DELETE');
      await loadLibrary();
      await afterReload();
      toast(t('note_deleted'));
    } catch (e) { toast(e.message, 'err'); }
    return true;
  }
  return false;
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); }
  catch (e) { const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); } catch (x) { /* ничего */ } ta.remove(); }
  toast(t('copied'));
}

/* ------------------------------------------------------------------ переводы страниц */
S.pv = {book: '', lang: '', data: null, loading: false};
async function loadPages() {
  const pv = S.pv;
  if (!pv.book) { pv.data = {langs: [], pages: []}; return; }
  pv.loading = true;
  try { pv.data = await api('pages?book=' + encodeURIComponent(pv.book) + '&lang=' + encodeURIComponent(pv.lang || '')); }
  catch (e) { pv.data = {langs: [], pages: []}; toast(e.message, 'err'); }
  pv.loading = false;
}
function readerFor(bookId, lang) {
  const b = S.books.find(x => x.id === +bookId); if (!b) return null;
  return S.readers.find(r => r.title === b.title && r.lang === lang) || null;
}
async function renderPagesView() {
  const pv = S.pv;
  const withTr = S.books.filter(b => b.langs && b.langs.length);
  if (!pv.book || !S.books.some(b => String(b.id) === String(pv.book))) pv.book = String((withTr[0] || S.books[0] || {}).id || '');
  const book = S.books.find(b => String(b.id) === String(pv.book));
  const langs = book ? (book.langs || []) : [];
  if (!langs.includes(pv.lang)) pv.lang = langs[0] || '';
  const view = $('#view');
  if (!book) {
    view.innerHTML = '<div class="page"><div class="empty"><div class="art">' + ic('languages', 36) + '</div><h2>' + esc(t('pages_empty_t')) + '</h2><p>' + esc(t('no_books')) + '</p><button class="btn primary" data-act="import">' + esc(t('import_pdf')) + '</button></div></div>';
    return;
  }
  view.innerHTML = '<div class="page"><div class="ph"><h2>' + esc(t('tab_pages')) + '</h2><button class="btn" data-act="translate-open" data-id="' + book.id + '">' + ic('languages', 15) + ' ' + esc(t('translate_pages_btn')) + '</button></div>' +
    '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px"><select class="select" id="pv_book" style="max-width:360px">' + S.books.map(b => '<option value="' + b.id + '"' + (String(b.id) === String(pv.book) ? ' selected' : '') + '>' + esc(b.title) + (b.langs && b.langs.length ? ' · ' + b.langs.join(', ') : '') + '</option>').join('') + '</select>' +
    (langs.length ? '<select class="select" id="pv_lang">' + langs.map(l => '<option value="' + esc(l) + '"' + (l === pv.lang ? ' selected' : '') + '>' + esc(l) + '</option>').join('') + '</select>' : '') + '</div>' +
    '<div id="pv_body"><div class="muted" style="padding:30px;text-align:center">…</div></div></div>';
  if (!langs.length) {
    $('#pv_body').innerHTML = '<div class="empty" style="margin-top:4vh"><div class="art">' + ic('languages', 36) + '</div><h2>' + esc(t('pages_empty_t')) + '</h2><p>' + esc(t('pages_empty_d')) + '</p><button class="btn primary" data-act="translate-open" data-id="' + book.id + '">' + ic('languages', 15) + ' ' + esc(t('translate_pages_btn')) + '</button></div>';
    return;
  }
  await loadPages();
  if (S.tab !== 'pages' || String(S.pv.book) !== String(book.id)) return;
  const d = S.pv.data, rd = readerFor(book.id, pv.lang);
  const links = '<div class="links">' + (rd ? '<a class="btn sm" target="_blank" href="/files/' + esc(rd.href) + '">' + ic('book', 13) + ' ' + esc(t('open_reader')) + '</a>' + (rd.pdf ? '<a class="btn sm" target="_blank" href="/files/' + esc(rd.pdf) + '">' + ic('fileText', 13) + ' ' + esc(t('open_pdf')) + '</a>' : '') : '') +
    '<button class="btn sm" data-act="reveal-tr">' + ic('folder', 13) + ' ' + esc(t('open_translations')) + '</button></div>';
  $('#pv_body').innerHTML = links + (d.pages.length ? '<div class="pgrid">' + d.pages.map((p, i) => {
    const src = p.t || p.o;
    return '<div class="pcard" data-act="page-open" data-i="' + i + '">' + (src ? '<img loading="lazy" src="/files/' + esc(src) + '" alt="">' : '<div style="aspect-ratio:3/4;padding:12px;overflow:hidden;font-size:11.5px;color:var(--muted);line-height:1.45;background:var(--panel2)">' + esc((p.text || '').slice(0, 420) || '—') + '</div>') +
      '<div class="pc"><b style="color:var(--text)">' + esc(t('page_n', p.page)) + '</b><span class="faint">' + esc({render: t('src_render'), text: t('src_text'), read: t('src_read'), blank: t('src_blank'), skip: t('src_skip')}[p.source] || p.source) + '</span></div></div>';
  }).join('') + '</div>' : '<div class="faint" style="padding:30px;text-align:center">—</div>');
}

/* окно сравнения: оригинал и перевод рядом */
function openPageViewer(i) {
  S.vmode = 'page'; S.pgi = i;
  $('#viewer').classList.add('open'); renderPageViewer();
}
function renderPageViewer() {
  const d = S.pv.data.pages, p = d[S.pgi]; if (!p) return closeViewer();
  const book = S.books.find(b => String(b.id) === String(S.pv.book));
  $('#viewer').innerHTML = '<div class="vbar"><div class="t ell">' + esc((book ? book.title : '') + ' · ' + t('page_n', p.page) + ' · ' + S.pv.lang) + '</div><span class="faint" style="font-size:12px">' + (S.pgi + 1) + ' / ' + d.length + '</span>' +
    '<button class="ibtn" data-act="pv-prev">' + ic('arrowL', 19) + '</button><button class="ibtn" data-act="pv-next">' + ic('arrowR', 19) + '</button><button class="ibtn" data-act="v-close">' + ic('x', 20) + '</button></div>' +
    '<div class="vstage" style="cursor:default;display:block"><div class="vsplit">' +
    (p.o ? '<div><span class="lb">' + esc(t('original')) + '</span><img src="/files/' + esc(p.o) + '" alt=""></div>' : '') +
    (p.t ? '<div><span class="lb">' + esc(t('translation')) + '</span><img src="/files/' + esc(p.t) + '" alt=""></div>' : '') +
    (!p.o && !p.t ? '<div style="grid-column:1/3;padding:24px 34px;color:#d6d8e0;white-space:pre-wrap;line-height:1.6;font-size:15px;overflow:auto">' + esc(p.text || '—') + '</div>' : '') + '</div></div>' +
    '<div class="vfoot" style="max-height:150px;text-align:left;white-space:pre-wrap">' + esc(p.text || '') + '</div>';
}
function pageStep(d) { const n = clamp(S.pgi + d, 0, S.pv.data.pages.length - 1); if (n !== S.pgi) { S.pgi = n; renderPageViewer(); } }
