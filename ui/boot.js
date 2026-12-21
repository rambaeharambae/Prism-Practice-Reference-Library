'use strict';
/* Запуск приложения: события, клавиатура, перетаскивание файлов, опрос задач. */

const selIds = () => [...S.sel];
const appEl = () => document.getElementById('app');
const isReferenceBoardDrag = e => Array.from(e.dataTransfer?.types || []).includes(RB_DRAG_TYPE);

async function refreshLm() {
  try { S.lm = await api('lm'); } catch (e) { S.lm = {ok: false, error: e.message, models: []}; }
  updateLm();
}
function setInsp(open) {
  appEl().classList.toggle('no-insp', !open);
  try { localStorage.setItem('dt_insp', open ? '1' : '0'); } catch (e) { /* ничего */ }
  const b = $('#inspbtn'); if (b) b.classList.toggle('on', open);
  if (open) renderInsp();
}
async function afterReload() {
  renderSide(); renderChips(); renderTabs();
  if (S.tab === 'library') renderLibraryKeepSel(); else await renderMain();
  renderInsp(); renderStatus();
}

const BULK_LIMIT = 5000;      // должен совпадать с BULK_LIMIT в server.py: больше картинок за один запрос не обрабатывается
async function deleteImages(ids) {
  const clean = [...new Set((ids || []).map(Number).filter(x => Number.isInteger(x) && x > 0))];
  if (!clean.length) return;
  const title = clean.length === 1 ? t('delete_image') : t('delete_images');
  let question = clean.length === 1 ? t('delete_image_q') : t('delete_images_q', clean.length);
  if (clean.length > BULK_LIMIT) question += (/[\u3000-\u303f\uff00-\uffef]$/.test(question) ? '' : ' ') + t('bulk_limit_delete_note', BULK_LIMIT);   // в китайском после «。» пробел не нужен
  if (!await confirmDialog(title, question, t('delete'), true)) return;
  const d = await api('images/bulk', 'DELETE', {ids: clean});
  const processed = d.truncated ? clean.slice(0, d.limit || BULK_LIMIT) : clean;       // сервер берёт первые BULK_LIMIT номеров
  if (S.vid != null && processed.includes(Number(S.vid))) closeViewer();
  processed.forEach(id => S.sel.delete(id));
  await loadLibrary();
  await afterReload();
  toast(t('images_deleted', d.deleted || 0));
  if (d.truncated) toast(t('bulk_limit_warn', d.deleted || 0, d.requested, d.limit), 'warn');
}

/* ------------------------------------------------------------------ действия по data-act */
async function act(a, el, e) {
  const id = el.dataset.id != null ? +el.dataset.id : null;
  if (a.startsWith('practice-')) { const handled = await practiceAct(a, el, e); if (handled) return; }
  if (a.startsWith('dup-')) { const handled = await duplicateAct(a, el); if (handled) return; }
  switch (a) {
    case 'f': {
      if (S.tab !== 'library' && !(S.tab === 'notes' && el.dataset.k === 'book')) S.tab = 'library';
      setFilter(el.dataset.k, el.dataset.v); appEl().classList.remove('side-open'); return;
    }
    case 'f-all': S.tab = 'library'; clearFilters(); return;
    case 'f-off': S.f[el.dataset.k] = (el.dataset.k === 'fav' || el.dataset.k === 'review') ? false : ''; afterFilter(); return;
    case 'sec': {
      const k = el.dataset.id; if (S.closed.has(k)) S.closed.delete(k); else S.closed.add(k);
      try { localStorage.setItem('dt_closed', JSON.stringify([...S.closed])); } catch (x) { /* ничего */ }
      renderSide(); return;
    }
    case 'dom-toggle': { e.stopPropagation(); const k = el.dataset.v; if (S.openDom.has(k)) S.openDom.delete(k); else S.openDom.add(k); renderSide(); return; }
    case 'import': e.preventDefault(); openImport(); return;
    case 'col-new': e.stopPropagation(); openCollectionDialog(); return;
    case 'book-menu': { e.stopPropagation(); const r = el.getBoundingClientRect(); bookMenu(id, r.right - 4, r.bottom + 4); return; }
    case 'col-menu': { e.stopPropagation(); const r = el.getBoundingClientRect(); collectionMenu(id, r.right - 4, r.bottom + 4); return; }
    case 'tab': S.tab = el.dataset.v; if (S.tab === 'practice') await loadPractice(); if (S.tab === 'board') { appEl().classList.add('rb-active'); RB.loading=true; try { await rbLoadBoards(); } finally { RB.loading=false; } } else appEl().classList.remove('rb-active'); renderTabs(); if (S.tab !== 'board') renderMain(); renderChips(); return;
    case 'fav': e.stopPropagation(); toggleFav(id); return;
    case 'rate': {
      const ids = selIds(), v = +el.dataset.v;
      if (ids.length === 1) { const cur = S.by[ids[0]].rate; editRows(ids, {rate: cur === v ? 0 : v}); } else editRows(ids, {rate: v});
      return;
    }
    case 'usable': { const r = selRows()[0]; if (r) editRows([r.id], {usable: !r.usable}); return; }
    case 'emo': {
      const r = selRows()[0]; if (!r) return;
      const k = el.dataset.v, cur = new Set(r.ex);
      if (cur.has(k)) cur.delete(k); else cur.add(k);
      editRows([r.id], {expressions: [...cur].slice(0, 3)}); return;
    }
    case 'tag-del': { const r = selRows()[0]; if (r) editRows([r.id], {remove_tags: [el.dataset.v]}); return; }
    case 'col-toggle': {
      const r = selRows()[0]; if (!r) return;
      const cur = new Set(r.cols), c = +el.dataset.v;
      if (cur.has(c)) cur.delete(c); else cur.add(c);
      editRows([r.id], {collections: [...cur]}); return;
    }
    case 'col-bulk': {
      const rows = selRows(), c = +el.dataset.v;
      const all = rows.length && rows.every(r => r.cols.indexOf(c) >= 0);
      editRows(selIds(), {}, {collection: {id: c, add: !all}}); return;
    }
    case 'col-new-for': newCollectionFor(selIds()); return;
    case 'fav-bulk': { const rows = selRows(); editRows(selIds(), {fav: !rows.every(r => r.fav)}); return; }
    case 'usable-bulk': editRows(selIds(), {usable: el.dataset.v === '1'}); return;
    case 'sel-clear': S.sel.clear(); syncSelection(); return;
    case 'copy-hex': copyText(el.dataset.v); return;
    case 'open': openViewer(id); return;
    case 'reveal-file': post('reveal', {what: 'file', path: el.dataset.v}).catch(x => toast(x.message, 'err')); return;
    case 'reveal-tr': post('reveal', {what: 'translations'}).catch(x => toast(x.message, 'err')); return;
    case 'side-toggle': appEl().classList.toggle('side-open'); return;
    case 'q-clear': S.f.q = ''; afterFilter(); $('#q').focus(); return;
    case 'layout': { const l = S.cfg.layout === 'grid' ? 'masonry' : 'grid'; await saveCfg({layout: l}); renderTop(); if (S.tab === 'library') renderLibraryKeepSel(); return; }
    case 'theme': { await saveCfg({theme: S.cfg.theme === 'light' ? 'dark' : 'light'}); applyTheme(); renderTop(); if (S.tab === 'board') rbRender(); return; }
    case 'settings': e.preventDefault(); openSettings(); return;
    case 'tasks': if (S.drawerOpen) closeDrawer(); else { await refreshJobs(true); openDrawer(); } return;
    case 'tasks-close': closeDrawer(); return;
    case 'insp': setInsp(appEl().classList.contains('no-insp')); return;
    case 'jobs-clear': await post('jobs/clear'); await refreshJobs(true); return;
    case 'job-log': {
      if (S.expanded.has(id)) S.expanded.delete(id); else S.expanded.add(id);
      await refreshJobs(true); renderDrawer(); return;
    }
    case 'job-cancel': await post('jobs/' + id + '/cancel'); await refreshJobs(true); return;
    case 'v-close': closeViewer(); return;
    case 'v-prev': e.stopPropagation(); viewerStep(-1); return;
    case 'v-next': e.stopPropagation(); viewerStep(1); return;
    case 'v-fav': if (S.vid != null) { await toggleFav(S.vid); renderViewer(); } return;
    case 'v-delete': if (S.vid != null) { await deleteImages([S.vid]); } return;
    case 'v-zoom': zoomView(el.dataset.v); return;
    case 'pv-prev': pageStep(-1); return;
    case 'pv-next': pageStep(1); return;
    case 'page-open': openPageViewer(+el.dataset.i); return;
    case 'translate-open': openTranslate(el.dataset.id); return;
    case 'notes-new': openNotes(); return;
    case 'note-img': case 'note-show': case 'note-copy': case 'note-translate': case 'note-delete': if (await noteAction(a, el)) return; return;
  }
  return false;
}

document.addEventListener('click', async e => {
  const tg = e.target;
  if (S.menuItems) {
    const mi = tg.closest('[data-mi]');
    if (mi) {
      const item = S.menuItems[+mi.dataset.mi]; hideMenu();
      if (item && item.fn) { try { await item.fn(); } catch (err) { toast(err.message || String(err), 'err'); } }
      return;
    }
    if (!tg.closest('.menu')) hideMenu();
  }
  const el = tg.closest('[data-act]');
  if (el) {
    try { const r = await act(el.dataset.act, el, e); if (r !== false) return; } catch (err) { toast(err.message || String(err), 'err'); return; }
  }
  if (tg.closest('#viewer')) {
    if (!S.noClose && tg.id === 'vstage') closeViewer();
    return;
  }
  const tile = tg.closest('.tile');
  if (tile && !tg.closest('button')) { clickTile(+tile.dataset.id, e); return; }
  if (S.tab === 'library' && tg.closest('#scroll') && !tg.closest('.tile,.card,.pcard,button,a,select,input,.empty') && S.sel.size) { S.sel.clear(); syncSelection(); }
  if (S.drawerOpen && !tg.closest('#drawer,#modal-root,.menu,#tasksbtn,[data-act="tasks"]')) closeDrawer();
});
document.addEventListener('dblclick', e => {
  const tile = e.target.closest('.tile');
  if (tile && !e.target.closest('button')) openViewer(+tile.dataset.id);
});
document.addEventListener('contextmenu', e => {
  const tile = e.target.closest('.tile');
  if (!tile) return;
  e.preventDefault();
  const id = +tile.dataset.id;
  if (!S.sel.has(id)) { S.sel = new Set([id]); S.anchor = id; syncSelection(); }
  const rows = selRows(), allFav = rows.every(r => r.fav), n = rows.length;
  const items = [{label: t('open_preview'), icon: 'eye', fn: () => openViewer(id)},
    {label: allFav ? t('unfavorite') : t('favorite'), icon: 'heart', fn: () => editRows(selIds(), {fav: !allFav})}];
  if (S.cols.length) {
    items.push({sep: true}, {hd: true, label: t('sec_collections')});
    S.cols.forEach(c => {
      const all = rows.every(r => r.cols.indexOf(c.id) >= 0);
      items.push({label: (all ? '✓ ' : '') + c.name, icon: 'folder', fn: () => editRows(selIds(), {}, {collection: {id: c.id, add: !all}})});
    });
  }
  items.push({label: t('new_collection') + '…', icon: 'plus', fn: () => newCollectionFor(selIds())},
    {sep: true},
    {label: rows.every(r => r.usable) ? t('mark_unusable') : t('mark_usable'), icon: 'check', fn: () => editRows(selIds(), {usable: !rows.every(r => r.usable)})});
  if (n === 1) items.push({label: t('reveal'), icon: 'external', fn: () => post('reveal', {what: 'file', path: rows[0].file})});
  items.push({sep: true}, {label: t('rb_add_to_board_context'), icon: 'images', fn: async () => { if (!RB.boards.length) await rbLoadBoards(); S.tab='board'; appEl().classList.add('rb-active'); renderTabs(); renderChips(); await rbLoadBoards(); await rbAddImages(selIds()); }});
  items.push({sep: true}, {label: n === 1 ? t('delete_image') : t('delete_images'), icon: 'trash', danger: true, fn: () => deleteImages(selIds())});
  showMenu(e.clientX, e.clientY, items);
});

/* ------------------------------------------------------------------ поля ввода */
let _qt = 0;
document.addEventListener('input', e => {
  const tg = e.target;
  if (tg.id === 'q') {
    clearTimeout(_qt);
    _qt = setTimeout(() => { S.f.q = tg.value.trim(); if (!['library', 'notes', 'practice'].includes(S.tab)) S.tab = 'library'; afterFilter(); }, 160);
    tg.parentElement.classList.toggle('has', !!tg.value);
  } else if (tg.id === 'thumb') {
    S.cfg.thumb = +tg.value;
    if (!S._thr) { S._thr = requestAnimationFrame(() => { S._thr = 0; if (S.tab === 'library') renderLibraryKeepSel(); }); }
    clearTimeout(S._thsave); S._thsave = setTimeout(() => saveCfg({thumb: S.cfg.thumb}), 500);
  }
});
document.addEventListener('change', async e => {
  const tg = e.target;
  if (tg.id === 'sort') { S.sort = tg.value; try { localStorage.setItem('dt_sort', S.sort); } catch (x) { /* ничего */ } if (S.tab === 'library') renderLibraryKeepSel(); return; }
  if (tg.id === 'lang') { await saveCfg({ui_lang: tg.value}); renderAll(S.tab === 'duplicates'); return; }
  if (tg.id === 'pv_book') { S.pv.book = tg.value; S.pv.lang = ''; renderPagesView(); return; }
  if (tg.id === 'pv_lang') { S.pv.lang = tg.value; renderPagesView(); return; }
  if (tg.dataset && tg.dataset.edit) {
    const r = selRows()[0]; if (!r) return;
    let v = tg.value;
    if (tg.dataset.edit === 'difficulty') v = v === '' ? null : +v;
    editRows([r.id], {[tg.dataset.edit]: v}); return;
  }
  if (tg.dataset && tg.dataset.bulk) {
    if (!tg.value) return;
    const ids = selIds(); const patch = {[tg.dataset.bulk]: tg.value}; tg.value = '';
    editRows(ids, patch); return;
  }
  if (tg.id === 'unote') { const r = selRows()[0]; if (r && tg.value !== r.un) editRows([r.id], {note: tg.value}); }
});
document.addEventListener('keydown', e => {
  const tg = e.target;
  if (tg.id === 'addtag' || tg.id === 'addtag-bulk') {
    if (e.key === 'Enter' && tg.value.trim()) {
      const v = tg.value.trim(); tg.value = '';
      editRows(tg.id === 'addtag' ? [selRows()[0].id] : selIds(), {add_tags: v.split(/[,;]/).map(x => x.trim()).filter(Boolean)});
    }
    return;
  }
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(tg.tagName);
  if (e.key === 'Escape') {
    if (S.menuItems) return hideMenu();
    const mods = $$('#modal-root .mback'); if (mods.length) { mods[mods.length - 1].querySelector('[data-m="x"]').click(); return; }
    if ($('#viewer').classList.contains('open')) return closeViewer();
    if (typing) { tg.blur(); return; }
    if (S.drawerOpen) return closeDrawer();
    if (S.sel.size) { S.sel.clear(); syncSelection(); }
    return;
  }
  if (modalOpen()) return;
  if ($('#viewer').classList.contains('open')) {
    if (S.vmode === 'page') { if (e.key === 'ArrowRight') pageStep(1); else if (e.key === 'ArrowLeft') pageStep(-1); return; }
    if (e.key === 'ArrowRight') viewerStep(1); else if (e.key === 'ArrowLeft') viewerStep(-1);
    else if (e.key === '+' || e.key === '=') zoomView('in'); else if (e.key === '-') zoomView('out'); else if (e.key === '0') zoomView('fit');
    else if (e.key === ' ') { e.preventDefault(); closeViewer(); }
    else if (e.key.toLowerCase() === 'f' && S.vid != null) toggleFav(S.vid).then(renderViewer);
    return;
  }
  if (typing) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a' && S.tab === 'library') { e.preventDefault(); selectIds(S.vis.slice()); return; }
  if (e.key === '/' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f')) { e.preventDefault(); const q = $('#q'); if (q) { q.focus(); q.select(); } return; }
  if (S.tab !== 'library') return;
  if (e.key === ' ' && S.sel.size) { e.preventDefault(); openViewer(selIds()[selIds().length - 1]); return; }
  if (['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'].includes(e.key) && S.vis.length) {
    e.preventDefault();
    const cur = S.anchor != null ? S.vis.indexOf(S.anchor) : -1;
    const step = (e.key === 'ArrowRight' || e.key === 'ArrowDown') ? 1 : -1;
    const n = S.vis[clamp((cur < 0 ? (step > 0 ? 0 : S.vis.length - 1) : cur + step), 0, S.vis.length - 1)];
    if (e.shiftKey && S.anchor != null) { const a = S.vis.indexOf(S.anchor), b = S.vis.indexOf(n); S.sel = new Set(S.vis.slice(Math.min(a, b), Math.max(a, b) + 1)); S.anchor = S.anchor; syncSelection(); }
    else { S.sel = new Set([n]); S.anchor = n; syncSelection(); }
    const idx = S.vis.indexOf(n); if (idx >= S.shown) { appendChunk(idx - S.shown + 60); }
    const el = tileEl(n); if (el) el.scrollIntoView({block: 'nearest'});
    return;
  }
  if (S.sel.size) {
    if (e.key.toLowerCase() === 'f') { const rows = selRows(); editRows(selIds(), {fav: !rows.every(r => r.fav)}); return; }
    if (/^[0-5]$/.test(e.key)) { editRows(selIds(), {rate: +e.key}); return; }
  }
});

/* просмотр: колесо — масштаб, перетаскивание — сдвиг */
document.addEventListener('wheel', e => {
  if (!e.target.closest || !e.target.closest('#vstage') || S.vmode !== 'image' || !$('#vimg')) return;
  e.preventDefault(); zoomView(e.deltaY < 0 ? 'in' : 'out');
}, {passive: false});
document.addEventListener('mousedown', e => {
  if (e.button !== 0 || S.vmode !== 'image' || !e.target.closest || !e.target.closest('#vstage') || e.target.closest('.vnav')) return;
  V.drag = {x: e.clientX, y: e.clientY, ox: V.x, oy: V.y, moved: false}; e.preventDefault();
});
document.addEventListener('mousemove', e => {
  if (!V.drag) return;
  const dx = e.clientX - V.drag.x, dy = e.clientY - V.drag.y;
  if (Math.abs(dx) + Math.abs(dy) > 3) V.drag.moved = true;
  V.x = V.drag.ox + dx; V.y = V.drag.oy + dy; applyView();
});
document.addEventListener('mouseup', () => { if (V.drag) { S.noClose = V.drag.moved; V.drag = null; setTimeout(() => { S.noClose = false; }, 0); } });
document.addEventListener('dblclick', e => { if (S.vmode === 'image' && e.target.id === 'vimg') zoomView(V.z > 1.01 ? 'fit' : 'in'); });

/* ------------------------------------------------------------------ перетаскивание PDF в окно */
let _dragDepth = 0;
// Internal library-reference drags may also expose a Files payload in some Chromium builds.
// They must never activate the PDF-import veil or reach the PDF importer.
const hasFiles = e => !!e.dataTransfer && !isReferenceBoardDrag(e) && Array.from(e.dataTransfer.types || []).includes('Files');
window.addEventListener('dragenter', e => { if (!hasFiles(e)) return; e.preventDefault(); _dragDepth++; $('#dropveil-t').textContent = t('drop_to_import'); $('#dropveil-s').textContent = t('drop_to_import_s'); $('#dropveil').classList.add('on'); });
window.addEventListener('dragover', e => { if (hasFiles(e)) e.preventDefault(); });
window.addEventListener('dragleave', e => { if (!hasFiles(e)) return; _dragDepth = Math.max(0, _dragDepth - 1); if (!_dragDepth) $('#dropveil').classList.remove('on'); });
window.addEventListener('drop', e => {
  if (isReferenceBoardDrag(e)) return; // consumed by Reference Board's document-level drop handler
  if (!hasFiles(e)) return;
  e.preventDefault(); _dragDepth = 0; $('#dropveil').classList.remove('on');
  const f = Array.from(e.dataTransfer.files).find(x => /\.pdf$/i.test(x.name));
  if (!f) { toast(t('only_pdf'), 'err'); return; }
  if ($('#modal-root .mback')) return;                 // в открытом окне импорта файл принимает сама зона
  openImport({file: f});
});
window.addEventListener('resize', () => {
  clearTimeout(S._rs);
  S._rs = setTimeout(() => { if (S.tab === 'library' && S.rows.length && S.cfg.layout !== 'grid') renderLibraryKeepSel(); }, 220);
});
document.addEventListener('scroll', e => { if (e.target && e.target.id === 'scroll') schedMore(); hideMenu(); }, true);

/* ------------------------------------------------------------------ опрос задач */
let _tick = 0, _busyRefresh = 0;
async function tick() {
  _tick++;
  const busy = S.jobs.some(j => j.status === 'running' || j.status === 'queued');
  if (busy || S.drawerOpen || _tick % 5 === 0) {
    const fin = await refreshJobs();                         // завершение задач (обновление библиотеки, уведомления) — внутри refreshJobs
    if (fin && fin.length) _busyRefresh = 0;
    else if (busy && ['import', 'analyze', 'fix'].includes((S.jobs.find(j => j.status === 'running') || {}).kind) && ++_busyRefresh >= 9) {
      _busyRefresh = 0;                                      // пока идёт импорт — новые картинки появляются в окне постепенно
      try { await loadLibrary(); await afterReload(); } catch (e) { /* ничего */ }
    }
  }
  if (_tick % 4 === 0) api('ping').catch(() => {});
  if (_tick % 20 === 0) refreshLm();
}

/* ------------------------------------------------------------------ старт */
(async function boot() {
  try {
    const b = await api('bootstrap');
    S.cfg = b.settings; S.tax = b.taxonomy; S.colors = b.colors; S.version = b.version; S.lib = b.library; S.langs = b.languages;
    // Start the network check immediately after bootstrap. It runs independently
    // of library/practice loading; its notification is deferred until renderAll().
    checkForUpdates(false);
    S.logs = {}; S.logN = {};
    try { S.sort = localStorage.getItem('dt_sort') || 'page'; } catch (e) { /* ничего */ }
    let insp = true;
    try { const v = localStorage.getItem('dt_insp'); insp = v === null ? window.innerWidth >= 1100 : v === '1'; } catch (e) { /* ничего */ }
    appEl().classList.toggle('no-insp', !insp);
    await loadLibrary();
    await loadPractice();
    renderAll();
    _appBootReady = true;
    flushPendingUpdateNotice();
    refreshLm(); refreshJobs(true);
    setInterval(tick, 1000);
  } catch (e) {
    document.body.innerHTML = '<div style="display:grid;place-items:center;height:100vh;font:15px system-ui;color:#999;text-align:center;padding:20px"><div><h2 style="color:#ddd">Prism Practice</h2><p>' + esc(e.message || e) + '</p><p>Закройте окно и запустите программу заново (PrismPractice.bat).</p></div></div>';
  }
})();
