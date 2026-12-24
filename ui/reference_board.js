'use strict';
/* Reference Board: canvas items are links to existing library image records/files. */
const RB = {
  boards: [], board: null, items: [], selected: new Set(),
  scale: 1, ox: 80, oy: 70, pan: null, drag: null, resize: null,
  minimal: false, theme: 'dark', loading: false, spaceDown: false,
  noteTimers: new Map(), noteSaving: new Map(), notePromises: new Map(), contextPoint: null, undoStack: [], undoBusy: false
};

async function rbLoadBoards() {
  const d = await api('boards');
  RB.boards = d.boards || [];
  if (!RB.boards.length) {
    const n = await api('boards', 'POST', {name: t('rb_default_board')});
    RB.board = n.board.id;
    RB.boards = [n.board];
  } else if (!RB.board || !RB.boards.some(b => b.id === RB.board)) {
    RB.board = RB.boards[0].id;
  }
  await rbLoadBoard();
}

async function rbLoadBoard() {
  const d = await api('boards/' + RB.board);
  // Фоновое обновление библиотеки не должно перерисовывать холст, пока пользователь печатает в заметке.
  const editing = document.activeElement?.closest?.('[data-rb-note]');
  if (editing && (d.items || []).some(it => it.id === Number(editing.dataset.rbNote))) return;
  RB.items = d.items || [];
  // The board inherits the application's global theme; it must never reopen in a stale per-board theme.
  RB.theme = S.cfg.theme === 'light' ? 'light' : 'dark';
  RB.selected = new Set(RB.items.filter(it => RB.selected.has(it.id)).map(it => it.id));   // выделение переживает перечитывание
  rbRender();
}

function rbEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function rbFileUrl(file) {
  return '/files/' + String(file || '').split('/').filter(Boolean).map(encodeURIComponent).join('/');
}

function rbShowUndoToast() {
  // Use the application's standard transient toast; undo remains available via Ctrl+Z.
  toast(t('rb_removed'));
}

async function rbDeleteItem(id) {
  const item = RB.items.find(row => row.id === Number(id));
  if (!item) return;
  if (item.item_type === 'note') {
    const timer = RB.noteTimers.get(item.id);
    if (timer) clearTimeout(timer);
    RB.noteTimers.delete(item.id);
    await rbPersistNote(item.id);
  }
  const snapshot = {...item};
  await api('boards/' + RB.board + '/items/' + item.id, 'DELETE');
  RB.undoStack.push({boardId: RB.board, item: snapshot});
  await rbLoadBoard();
  rbShowUndoToast();
}

async function rbUndoDelete() {
  const entry = RB.undoStack[RB.undoStack.length - 1];
  if (!entry || RB.undoBusy) return;
  if (entry.boardId !== RB.board) { toast(t('rb_undo_board_mismatch'), 'err'); return; }
  RB.undoBusy = true;
  try {
    await api('boards/' + RB.board + '/restore', 'POST', {item: entry.item});
    RB.undoStack.pop();
    await rbLoadBoard();
    toast(t('rb_restored'));
  } finally { RB.undoBusy = false; }
}

function rbRender() {
  if (S.tab !== 'board') return;
  const root = $('#view');
  RB.theme = S.cfg.theme === 'light' ? 'light' : 'dark';
  root.innerHTML = '<section id="rb-root" data-board-theme="' + RB.theme + '" class="' + (RB.minimal ? 'rb-minimal' : '') + '">' +
    '<div class="rb-toolbar">' +
      '<select id="rb-board-select" class="select" aria-label="' + rbEsc(t('rb_choose_board')) + '">' +
        RB.boards.map(b => '<option value="' + b.id + '" ' + (b.id === RB.board ? 'selected' : '') + '>' + rbEsc(b.name) + '</option>').join('') +
      '</select>' +
      '<button class="btn sm" data-rb="new-board">＋ ' + rbEsc(t('rb_board')) + '</button>' +
      '<button class="btn sm rb-delete-board" data-rb="delete-board" title="' + rbEsc(t('rb_delete_board')) + '" aria-label="' + rbEsc(t('rb_delete_board')) + '">' + ic('trash', 14) + '</button>' +
      '<span class="rb-spacer"></span>' +
      '<button class="btn sm" data-rb="add-selected" title="' + rbEsc(t('rb_add_selected_title')) + '">＋ ' + rbEsc(t('rb_add_library')) + '</button>' +
      '<button class="btn sm" data-rb="note">＋ ' + rbEsc(t('rb_note')) + '</button>' +
      '<button class="btn sm" data-rb="arrange">' + rbEsc(t('rb_arrange')) + '</button>' +
      '<button class="btn sm" data-rb="fit" title="' + rbEsc(t('rb_fit_title')) + '">' + rbEsc(t('rb_fit')) + '</button>' +
      '<button class="btn sm" data-rb="minimal">' + rbEsc(RB.minimal ? t('rb_full_mode') : t('rb_minimal_mode')) + '</button>' +
    '</div>' +
    '<div class="rb-minibar"><button class="btn sm" data-rb="minimal">☰ ' + rbEsc(t('rb_show_toolbar')) + '</button></div>' +
    '<div class="rb-stage" id="rb-stage" tabindex="0" aria-label="' + rbEsc(t('rb_canvas_label')) + '"><div class="rb-world" id="rb-world" style="transform:translate(' + RB.ox + 'px,' + RB.oy + 'px) scale(' + RB.scale + ')">' +
      RB.items.map(rbItemHtml).join('') +
    '</div><div class="rb-hint" id="rb-hint">' + rbEsc(RB.items.length ? t('rb_hint_canvas') : t('rb_hint_empty')) + '</div>' +
    '<div class="rb-zoom"><button data-rb="zoom-out" aria-label="' + rbEsc(t('rb_zoom_out')) + '" title="−">−</button><span>' + Math.round(RB.scale * 100) + '%</span><button data-rb="zoom-in" aria-label="' + rbEsc(t('rb_zoom_in')) + '" title="＋">＋</button></div>' +
    '<div id="rb-context-menu" class="rb-context-menu" role="menu" hidden></div></div><div class="rb-status"><span>' + rbEsc(t('rb_status_items', RB.items.length)) + '</span><span class="rb-shortcuts">' + rbEsc(t('rb_shortcuts')) + '</span></div></section>';
  rbApplyTransform();
}

function rbItemHtml(it) {
  const selected = RB.selected.has(it.id);
  if (it.item_type === 'note') {
    const text = String(it.note_text || '');
    return '<article class="rb-item rb-note ' + (selected ? 'selected' : '') + '" data-rbi="' + it.id + '" style="left:' + it.x + 'px;top:' + it.y + 'px;width:' + Math.max(180, it.w || 280) + 'px;z-index:' + (it.z || 1) + '">' +
      '<div class="rb-note-head"><span class="rb-note-title"><span class="rb-note-icon">T</span>' + rbEsc(t('rb_note_label')) + '</span>' +
      '<span class="rb-note-save" data-rb-note-save="' + it.id + '" aria-live="polite">' + rbEsc(t('rb_saved')) + '</span>' +
      '<button class="rb-note-delete" data-rb-item="delete" data-id="' + it.id + '" title="' + rbEsc(t('rb_delete_note')) + '" aria-label="' + rbEsc(t('rb_delete_note')) + '">×</button></div>' +
      '<div class="rb-note-editor" data-rb-note="' + it.id + '" contenteditable="true" role="textbox" aria-multiline="true" spellcheck="true" data-placeholder="' + rbEsc(t('rb_note_placeholder')) + '">' + rbEsc(text) + '</div>' +
      '</article>';
  }
  const title = it.description || it.caption || it.subject || t('rb_image_fallback', it.image_id);
  const meta = [it.book_title, it.page ? t('rb_page', it.page) : ''].filter(Boolean).join(' · ');
  const displayWidth = Number(it.original_size) ? Math.max(1, Number(it.image_w) || Number(it.w) || 260) + 14 : Math.max(120, Number(it.w) || 260);
  const imageStyle = 'transform:scaleX(' + (it.mirror ? -1 : 1) + ');filter:grayscale(' + (it.grayscale ? '1' : '0') + ')';
  return '<article class="rb-item rb-image-item ' + (selected ? 'selected' : '') + '" data-rbi="' + it.id + '" style="left:' + it.x + 'px;top:' + it.y + 'px;width:' + displayWidth + 'px;z-index:' + (it.z || 1) + '">' +
    '<div class="rb-image-wrap"><img draggable="false" loading="lazy" decoding="async" width="' + Math.max(1, Number(it.image_w) || 1) + '" height="' + Math.max(1, Number(it.image_h) || 1) + '" style="' + imageStyle + '" src="' + rbEsc(rbFileUrl(it.file)) + '" alt="' + rbEsc(title) + '" data-rb-image="' + it.id + '"><button type="button" class="rb-remove" data-rb-item="delete" data-id="' + it.id + '" title="' + rbEsc(t('rb_remove_board')) + '" aria-label="' + rbEsc(t('rb_remove_board')) + '">' + ic('trash', 14) + '</button><button type="button" class="rb-resize-handle" data-rb-resize="' + it.id + '" title="' + rbEsc(t('rb_resize')) + '" aria-label="' + rbEsc(t('rb_resize')) + '"></button></div>' +
    '<div class="rb-item-caption" title="' + rbEsc(title) + '">' + rbEsc(title) + '</div>' +
    (meta ? '<div class="rb-item-meta">' + rbEsc(meta) + '</div>' : '') + '</article>';
}

function rbApplyTransform() {
  const world = $('#rb-world');
  if (world) world.style.transform = 'translate(' + RB.ox + 'px,' + RB.oy + 'px) scale(' + RB.scale + ')';
}

function rbStagePoint(clientX, clientY) {
  const stage = $('#rb-stage');
  if (!stage) return {x: 0, y: 0};
  const r = stage.getBoundingClientRect();
  return {x: clientX - r.left, y: clientY - r.top};
}

function rbScreenToWorld(x, y) {
  const p = rbStagePoint(x, y);
  return {x: (p.x - RB.ox) / RB.scale, y: (p.y - RB.oy) / RB.scale};
}

function rbZoomAt(clientX, clientY, next) {
  const p = rbStagePoint(clientX, clientY);
  const old = RB.scale;
  next = Math.max(.12, Math.min(8, next));
  RB.ox = p.x - (p.x - RB.ox) * (next / old);
  RB.oy = p.y - (p.y - RB.oy) * (next / old);
  RB.scale = next;
  rbApplyTransform();
  const label = $('.rb-zoom span');
  if (label) label.textContent = Math.round(next * 100) + '%';
}

function rbFitContent() {
  const stage = $('#rb-stage');
  if (!stage) return;
  const pad = 56;
  const vw = Math.max(1, stage.clientWidth - pad * 2);
  const vh = Math.max(1, stage.clientHeight - pad * 2);
  if (!RB.items.length) {
    RB.scale = 1;
    RB.ox = stage.clientWidth / 2;
    RB.oy = stage.clientHeight / 2;
    rbApplyTransform();
    return;
  }
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const it of RB.items) {
    const el = $('[data-rbi="' + it.id + '"]');
    const w = el ? el.offsetWidth : (it.w || 260);
    const h = el ? el.offsetHeight : (it.item_type === 'note' ? 140 : Math.max(120, (it.w || 260) * ((it.image_h || 1) / Math.max(1, it.image_w || 1))) + 42);
    minX = Math.min(minX, it.x); minY = Math.min(minY, it.y);
    maxX = Math.max(maxX, it.x + w); maxY = Math.max(maxY, it.y + h);
  }
  const cw = Math.max(1, maxX - minX), ch = Math.max(1, maxY - minY);
  RB.scale = Math.max(.12, Math.min(3, vw / cw, vh / ch, 1.4));
  RB.ox = (stage.clientWidth - cw * RB.scale) / 2 - minX * RB.scale;
  RB.oy = (stage.clientHeight - ch * RB.scale) / 2 - minY * RB.scale;
  rbApplyTransform();
  const label = $('.rb-zoom span');
  if (label) label.textContent = Math.round(RB.scale * 100) + '%';
}

async function rbAddImages(ids, point) {
  ids = [...new Set((ids || []).map(Number).filter(x => Number.isInteger(x) && x > 0))];
  if (!ids.length) return;
  try {
    let d = await api('boards/' + RB.board + '/items', 'POST', {image_ids: ids});
    const added = d.added || [];
    const cut = d.truncated ? d : null;          // ниже d перезаписывается ответами на перестановку
    if (point && added.length) {
      const fresh = (d.items || []).filter(it => added.includes(it.image_id));
      for (let i = 0; i < fresh.length; i++) {
        const it = fresh[i];
        d = await api('boards/' + RB.board + '/items/' + it.id, 'POST', {
          x: point.x + (i % 3) * 34, y: point.y + Math.floor(i / 3) * 34
        });
      }
    }
    RB.items = d.items || [];
    RB.selected.clear();
    if (added.length) {
      const newest = RB.items.filter(it => added.includes(it.image_id));
      newest.forEach(it => RB.selected.add(it.id));
    }
    rbRender();
    toast(t('rb_add_toast', added.length));
    if (cut) toast(t('bulk_limit_warn', added.length, cut.requested, cut.limit), 'warn');
  } catch (e) { toast(e.message, 'err'); }
}

async function rbUpdateItem(id, patch, render = true) {
  try {
    const d = await api('boards/' + RB.board + '/items/' + id, 'POST', patch);
    if (render) { RB.items = d.items || []; rbRender(); }
    return d;
  } catch (e) { toast(e.message, 'err'); throw e; }
}

function rbNoteValue(editor) {
  return String(editor.innerText || editor.textContent || '').replace(/\r/g, '').replace(/\u00a0/g, ' ');
}

function rbNoteInput(editor) {
  const id = Number(editor.dataset.rbNote);
  const item = RB.items.find(it => it.id === id);
  if (!item) return;
  item.note_text = rbNoteValue(editor);
  if (item.note_text.length > 5000) {
    item.note_text = item.note_text.slice(0, 5000);
    editor.textContent = item.note_text;
    const selection = window.getSelection();
    if (selection) { const range = document.createRange(); range.selectNodeContents(editor); range.collapse(false); selection.removeAllRanges(); selection.addRange(range); }
  }
  const status = $('[data-rb-note-save="' + id + '"]');
  if (status) { status.textContent = t('rb_saving'); status.dataset.state = 'saving'; }
  const old = RB.noteTimers.get(id);
  if (old) clearTimeout(old);
  RB.noteTimers.set(id, setTimeout(() => rbPersistNote(id), 550));
}

async function rbPersistNote(id) {
  const timer = RB.noteTimers.get(id);
  if (timer) clearTimeout(timer);
  RB.noteTimers.delete(id);
  const item = RB.items.find(it => it.id === id);
  if (!item) return;
  const value = String(item.note_text || '');
  const current = RB.noteSaving.get(id);
  const pending = RB.notePromises.get(id);
  if (current === value && pending) return pending;
  RB.noteSaving.set(id, value);
  const status = $('[data-rb-note-save="' + id + '"]');
  const request = (async () => {
    try {
      await api('boards/' + RB.board + '/items/' + id, 'POST', {note_text: value});
      if (RB.noteSaving.get(id) === value) {
        if (status) { status.textContent = t('rb_saved'); status.dataset.state = 'saved'; }
      }
    } catch (e) {
      if (status) { status.textContent = t('rb_save_error'); status.dataset.state = 'error'; }
      toast(e.message, 'err');
    } finally {
      if (RB.noteSaving.get(id) === value) RB.noteSaving.delete(id);
      if (RB.notePromises.get(id) === request) RB.notePromises.delete(id);
      const latest = RB.items.find(it => it.id === id);
      if (latest && latest.note_text !== value && !RB.noteTimers.has(id)) {
        RB.noteTimers.set(id, setTimeout(() => rbPersistNote(id), 100));
      }
    }
  })();
  RB.notePromises.set(id, request);
  return request;
}

async function rbAction(action) {
  if (action === 'new-board') {
    const name = await promptDialog(t('rb_new_board'), t('rb_new_board_prompt'), '', t('create'));
    if (name && name.trim()) {
      const d = await api('boards', 'POST', {name});
      RB.board = d.board.id;
      RB.scale = 1; RB.ox = 80; RB.oy = 70;
      await rbLoadBoards();
    }
    return true;
  }
  if (action === 'delete-board') {
    const board = RB.boards.find(b => b.id === RB.board);
    if (!board || !await confirmDialog(t('rb_delete_board'), t('rb_delete_board_confirm', board.name), t('delete'), true)) return true;
    for (const item of RB.items.filter(row => row.item_type === 'note')) await rbPersistNote(item.id);
    await api('boards/' + RB.board, 'DELETE');
    RB.board = null;
    RB.items = [];
    RB.undoStack = [];
    RB.scale = 1; RB.ox = 80; RB.oy = 70;
    await rbLoadBoards();
    return true;
  }
  if (action === 'add-selected') {
    if (S.sel.size) await rbAddImages([...S.sel]);
    else toast(t('rb_select_first'), 'err');
    return true;
  }
  if (action === 'note') {
    const stage = $('#rb-stage');
    const r = stage.getBoundingClientRect();
    const p = RB.contextPoint || rbScreenToWorld(r.left + r.width / 2, r.top + r.height / 2);
    RB.contextPoint = null;
    const d = await api('boards/' + RB.board + '/items', 'POST', {note: true, x: p.x, y: p.y, note_text: ''});
    RB.items = d.items || [];
    const created = RB.items.find(it => it.id === d.item_id);
    if (created) RB.selected = new Set([created.id]);
    rbRender();
    const editor = created && $('[data-rb-note="' + created.id + '"]');
    if (editor) editor.focus();
    return true;
  }
  if (action === 'minimal') { RB.minimal = !RB.minimal; rbRender(); return true; }
  if (action === 'zoom-in' || action === 'zoom-out') {
    const stage = $('#rb-stage'), r = stage.getBoundingClientRect();
    rbZoomAt(r.left + r.width / 2, r.top + r.height / 2, RB.scale * (action === 'zoom-in' ? 1.2 : 1 / 1.2));
    return true;
  }
  if (action === 'fit') { rbFitContent(); return true; }
  if (action === 'arrange') {
    const stage = $('#rb-stage');
    const available = Math.max(360, stage.clientWidth / Math.max(.35, RB.scale) - 100);
    const ordered = RB.items.slice().sort((a, b) => (a.item_type === b.item_type ? a.z - b.z : (a.item_type === 'image' ? -1 : 1)));
    let x = 40, y = 40, rowH = 0;
    for (const it of ordered) {
      const w = it.item_type === 'note' ? Math.max(220, Math.min(320, it.w || 280)) : Math.max(180, Math.min(320, it.w || 260));
      const h = it.item_type === 'note' ? 150 : Math.max(180, w * ((it.image_h || 3) / Math.max(1, it.image_w || 2)) + 42);
      if (x > 40 && x + w > available) { x = 40; y += rowH + 28; rowH = 0; }
      await api('boards/' + RB.board + '/items/' + it.id, 'POST', {x, y, w, original_size: false});
      x += w + 24; rowH = Math.max(rowH, h);
    }
    await rbLoadBoard();
    rbFitContent();
    return true;
  }
  return false;
}

async function rbContextAction(action) {
  const menu = $('#rb-context-menu');
  if (menu) menu.hidden = true;
  if (action === 'note') return rbAction('note');
  RB.contextPoint = null;
  if (action === 'fit') { rbFitContent(); return true; }
  const ids = [...RB.selected];
  if (!ids.length) return true;
  if (action === 'delete') {
    for (const id of ids) await rbDeleteItem(id);
    return true;
  }
  if (action === 'front' || action === 'back') {
    const values = RB.items.map(row => Number(row.z) || 0);
    let next = action === 'front' ? Math.max(0, ...values) + 1 : Math.min(0, ...values) - ids.length;
    for (const id of ids) await api('boards/' + RB.board + '/items/' + id, 'POST', {z: next++});
    await rbLoadBoard(); return true;
  }
  if (['mirror', 'grayscale', 'original-size'].includes(action)) {
    const images = RB.items.filter(row => ids.includes(row.id) && row.item_type !== 'note');
    const field = action === 'mirror' ? 'mirror' : (action === 'grayscale' ? 'grayscale' : 'original_size');
    const turnOn = field ? !images.every(row => !!row[field]) : false;
    for (const item of images) {
      let patch;
      if (action === 'mirror') patch = {mirror: turnOn};
      else if (action === 'grayscale') patch = {grayscale: turnOn};
      else patch = {original_size: turnOn};
      await api('boards/' + RB.board + '/items/' + item.id, 'POST', patch);
      Object.assign(item, patch);
    }
    rbRender(); return true;
  }
  if (action === 'larger' || action === 'smaller') {
    const factor = action === 'larger' ? 1.1 : 1 / 1.1;
    for (const id of ids) {
      const item = RB.items.find(row => row.id === id); if (!item) continue;
      item.w = Math.max(120, Math.min(20000, Math.round((item.w || 260) * factor)));
      item.original_size = 0;
      await api('boards/' + RB.board + '/items/' + id, 'POST', {w: item.w, original_size: false});
    }
    await rbLoadBoard(); return true;
  }
  return false;
}

document.addEventListener('contextmenu', e => {
  if (S.tab !== 'board' || !e.target.closest('#rb-stage') || e.target.closest('[data-rb-note]')) return;
  e.preventDefault();
  const target = e.target.closest('[data-rbi]');
  if (target && !RB.selected.has(Number(target.dataset.rbi))) {
    RB.selected = new Set([Number(target.dataset.rbi)]);
    $('#rb-world').querySelectorAll('[data-rbi]').forEach(node => node.classList.toggle('selected', RB.selected.has(Number(node.dataset.rbi))));
  }
  RB.contextPoint = rbScreenToWorld(e.clientX, e.clientY);
  const menu = $('#rb-context-menu');
  if (!menu) return;
  const entries = [['note', t('rb_context_note')], ['fit', t('rb_context_fit')]];
  if (RB.selected.size) {
    const images = RB.items.filter(row => RB.selected.has(row.id) && row.item_type !== 'note');
    if (images.length) {
      const allMirror = images.every(row => !!row.mirror);
      const allGray = images.every(row => !!row.grayscale);
      const allOriginal = images.every(row => !!row.original_size);
      entries.push(['sep']);
      entries.push(['mirror', (allMirror ? '✓ ' : '') + t('rb_context_mirror')]);
      entries.push(['grayscale', (allGray ? '✓ ' : '') + t('rb_context_grayscale')]);
      entries.push(['original-size', t(allOriginal ? 'rb_context_fit_image' : 'rb_context_original_size')]);
    }
    entries.push(['sep'], ['front', t('rb_context_front')], ['back', t('rb_context_back')],
      ['larger', t('rb_context_larger')], ['smaller', t('rb_context_smaller')], ['delete', t('rb_context_delete')]);
  }
  menu.innerHTML = entries.map(([action, label]) => action === 'sep' ? '<span class="rb-menu-sep"></span>' : '<button type="button" role="menuitem" data-rb-context="' + action + '">' + rbEsc(label) + '</button>').join('');
  menu.hidden = false;
  const rect = $('#rb-stage').getBoundingClientRect();
  menu.style.left = Math.max(8, Math.min(rect.width - 210, e.clientX - rect.left)) + 'px';
  menu.style.top = Math.max(8, Math.min(rect.height - menu.offsetHeight - 8, e.clientY - rect.top)) + 'px';
});

document.addEventListener('click', async e => {
  const context = e.target.closest('[data-rb-context]');
  if (context && S.tab === 'board') {
    try { await rbContextAction(context.dataset.rbContext); } catch (err) { toast(err.message, 'err'); }
    return;
  }
  const menu = $('#rb-context-menu');
  if (menu && !e.target.closest('#rb-context-menu')) { menu.hidden = true; RB.contextPoint = null; }
  const button = e.target.closest('[data-rb]');
  if (button && S.tab === 'board') {
    try { await rbAction(button.dataset.rb); } catch (err) { toast(err.message, 'err'); }
    return;
  }
  const itemButton = e.target.closest('[data-rb-item]');
  if (itemButton && S.tab === 'board') {
    e.stopPropagation();
    if (itemButton.dataset.rbItem === 'delete') {
      await rbDeleteItem(Number(itemButton.dataset.id));
    }
    return;
  }
  const item = e.target.closest('[data-rbi]');
  if (item && S.tab === 'board') {
    if (e.target.closest('[data-rb-note]') || e.shiftKey || e.ctrlKey || e.metaKey) return;
    const id = Number(item.dataset.rbi);
    RB.selected = new Set([id]);
    $('#rb-world').querySelectorAll('[data-rbi]').forEach(node => node.classList.toggle('selected', Number(node.dataset.rbi) === id));
  }
});

document.addEventListener('change', async e => {
  if (e.target.id === 'rb-board-select') {
    for (const item of RB.items.filter(row => row.item_type === 'note')) await rbPersistNote(item.id);
    RB.board = Number(e.target.value);
    await rbLoadBoard();
  }
});

document.addEventListener('input', e => {
  const editor = e.target.closest('[data-rb-note]');
  if (editor && S.tab === 'board') rbNoteInput(editor);
});

document.addEventListener('focusout', e => {
  const editor = e.target.closest('[data-rb-note]');
  if (editor && S.tab === 'board') rbPersistNote(Number(editor.dataset.rbNote));
});

document.addEventListener('paste', e => {
  const editor = e.target.closest('[data-rb-note]');
  if (!editor || S.tab !== 'board') return;
  e.preventDefault();
  const plain = (e.clipboardData || window.clipboardData).getData('text/plain');
  document.execCommand('insertText', false, plain);
});

document.addEventListener('pointerdown', e => {
  if (S.tab !== 'board') return;
  const stage = e.target.closest('#rb-stage');
  if (!stage) return;
  if (!e.target.closest('[data-rb-note]')) stage.focus({preventScroll: true});
  const resizeHandle = e.target.closest('[data-rb-resize]');
  if (resizeHandle && e.button === 0) {
    const id = Number(resizeHandle.dataset.rbResize);
    const itemData = RB.items.find(row => row.id === id && row.item_type !== 'note');
    if (!itemData) return;
    RB.selected = new Set([id]);
    $('#rb-world').querySelectorAll('[data-rbi]').forEach(node => node.classList.toggle('selected', Number(node.dataset.rbi) === id));
    const startWidth = itemData.original_size ? Math.max(1, Number(itemData.image_w) || itemData.w || 260) + 14 : (Number(itemData.w) || 260);
    RB.resize = {id, startX: e.clientX, startWidth, width: startWidth};
    e.preventDefault(); e.stopPropagation(); return;
  }
  const item = e.target.closest('[data-rbi]');
  // Space + drag and middle mouse always pan, even when starting over an item.
  if (e.button === 1 || (e.button === 0 && RB.spaceDown)) {
    RB.pan = {x: e.clientX, y: e.clientY, ox: RB.ox, oy: RB.oy};
    e.preventDefault(); return;
  }
  if (item && e.button === 0 && !e.target.closest('button,[data-rb-note]')) {
    const id = Number(item.dataset.rbi);
    if (e.shiftKey || e.ctrlKey || e.metaKey) {
      if (RB.selected.has(id)) RB.selected.delete(id); else RB.selected.add(id);
      $('#rb-world').querySelectorAll('[data-rbi]').forEach(node => node.classList.toggle('selected', RB.selected.has(Number(node.dataset.rbi))));
      e.preventDefault(); return;
    }
    if (!RB.selected.has(id)) RB.selected = new Set([id]);
    $('#rb-world').querySelectorAll('[data-rbi]').forEach(node => node.classList.toggle('selected', RB.selected.has(Number(node.dataset.rbi))));
    const start = rbScreenToWorld(e.clientX, e.clientY);
    const positions = [...RB.selected].map(key => {
      const it = RB.items.find(row => row.id === key);
      return it ? {id: it.id, x: it.x, y: it.y} : null;
    }).filter(Boolean);
    RB.drag = {start, positions, moved: false};
    e.preventDefault(); return;
  }
  if (e.button === 0 && e.target === stage) {
    RB.pan = {x: e.clientX, y: e.clientY, ox: RB.ox, oy: RB.oy};
    e.preventDefault();
  }
});

document.addEventListener('pointermove', e => {
  if (S.tab !== 'board') return;
  if (RB.resize) {
    const itemData = RB.items.find(row => row.id === RB.resize.id);
    if (!itemData) return;
    const nextWidth = Math.max(120, Math.min(20000, RB.resize.startWidth + (e.clientX - RB.resize.startX) / RB.scale));
    RB.resize.width = nextWidth;
    itemData.original_size = 0;
    const el = $('[data-rbi="' + itemData.id + '"]');
    if (el) el.style.width = nextWidth + 'px';
    e.preventDefault();
  } else if (RB.drag) {
    const p = rbScreenToWorld(e.clientX, e.clientY);
    const dx = p.x - RB.drag.start.x, dy = p.y - RB.drag.start.y;
    if (Math.abs(dx) + Math.abs(dy) > .5) RB.drag.moved = true;
    for (const pos of RB.drag.positions) {
      const item = RB.items.find(row => row.id === pos.id);
      if (!item) continue;
      item.x = pos.x + dx; item.y = pos.y + dy;
      const el = $('[data-rbi="' + item.id + '"]');
      if (el) { el.style.left = item.x + 'px'; el.style.top = item.y + 'px'; }
    }
  } else if (RB.pan) {
    RB.ox = RB.pan.ox + e.clientX - RB.pan.x;
    RB.oy = RB.pan.oy + e.clientY - RB.pan.y;
    rbApplyTransform();
  }
});

document.addEventListener('keyup', e => { if (e.code === 'Space') RB.spaceDown = false; });
window.addEventListener('blur', () => { RB.spaceDown = false; });

document.addEventListener('pointerup', async () => {
  if (RB.resize) {
    const resize = RB.resize; RB.resize = null;
    const itemData = RB.items.find(row => row.id === resize.id);
    if (itemData && Math.abs(resize.width - resize.startWidth) > 0.5) {
      itemData.w = Math.round(resize.width * 10) / 10;
      itemData.original_size = 0;
      try { await api('boards/' + RB.board + '/items/' + itemData.id, 'POST', {w: itemData.w, original_size: false}); }
      catch (err) { toast(err.message, 'err'); await rbLoadBoard(); }
    }
  }
  if (RB.drag) {
    if (RB.drag.moved) {
      for (const pos of RB.drag.positions) {
        const item = RB.items.find(row => row.id === pos.id);
        if (item) {
          try { await api('boards/' + RB.board + '/items/' + item.id, 'POST', {x: item.x, y: item.y}); }
          catch (err) { toast(err.message, 'err'); }
        }
      }
      rbRender();
    }
    RB.drag = null;
  }
  RB.pan = null;
});

document.addEventListener('wheel', e => {
  if (S.tab !== 'board' || !e.target.closest('#rb-stage')) return;
  e.preventDefault();
  rbZoomAt(e.clientX, e.clientY, RB.scale * (e.deltaY < 0 ? 1.12 : 1 / 1.12));
}, {passive: false});

document.addEventListener('keydown', async e => {
  if (S.tab !== 'board' || !(e.ctrlKey || e.metaKey) || !(e.code === 'KeyZ' || String(e.key).toLowerCase() === 'z') || e.shiftKey || e.altKey) return;
  const target = e.target;
  // Preserve native text undo while editing a note or another text field.
  if (target?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target?.tagName || '')) return;
  if (modalOpen() || !RB.undoStack.length || RB.undoBusy) return;
  e.preventDefault();
  e.stopPropagation();
  e.stopImmediatePropagation();
  try { await rbUndoDelete(); } catch (err) { toast(err.message, 'err'); }
}, true);

/* Library drag-and-drop creates board references, never file copies.
   Перетаскивание сделано на событиях указателя, а не на системном drag-and-drop: тот мог начаться и не
   закончиться (не приходили ни drop, ни dragend), и зона оставалась на экране до перезапуска. Здесь у жеста
   только два исхода — добавить или отменить, и любой сбой (потерянная кнопка, смена окна) его отменяет. */
const RB_DRAG_SLOP = 6;            // сдвиг меньше — это щелчок, а не перетаскивание
const RB_DROP_WIDTH = 270;         // полоса у правого края, где отпускание добавляет на доску
let rbTileDrag = null;

function rbShowDropzone() {
  let zone = $('#rb-dropzone');
  if (!zone) {
    zone = document.createElement('div'); zone.id = 'rb-dropzone';
    document.body.appendChild(zone);
  }
  // Refresh localized copy on every drag: the drop zone can outlive a language change.
  zone.innerHTML = '<div><b>＋</b><strong>' + rbEsc(t('rb_drop_title')) + '</strong><span>' + rbEsc(t('rb_drop_hint')) + '</span></div>';
  zone.classList.add('show');
}

function rbHideDragVisuals() {
  $('#rb-dropzone')?.classList.remove('show', 'hot');
  $('#rb-ghost')?.remove();
  document.body.classList.remove('rb-dragging');
}

function rbEndTileDrag() {
  rbTileDrag = null;
  rbHideDragVisuals();
}

function rbBeginTileDrag(drag) {
  if (!S.sel.has(drag.id)) selectIds([drag.id]);
  drag.ids = [...S.sel];
  rbShowDropzone();
  const ghost = document.createElement('div');
  ghost.id = 'rb-ghost';
  ghost.innerHTML = '<img draggable="false" alt="" src="' + rbEsc(drag.thumb) + '">' + (drag.ids.length > 1 ? '<b>' + drag.ids.length + '</b>' : '');
  document.body.appendChild(ghost);
  document.body.classList.add('rb-dragging');
  window.getSelection()?.removeAllRanges();
}

// После перетаскивания браузер всё равно присылает click; без этого он снял бы выделение.
function rbSwallowNextClick() {
  const stop = e => { e.preventDefault(); e.stopPropagation(); };
  window.addEventListener('click', stop, {capture: true, once: true});
  setTimeout(() => window.removeEventListener('click', stop, true), 0);
}

async function rbAddFromLibrary(ids) {
  if (!RB.boards.length) await rbLoadBoards();
  S.tab = 'board';
  appEl().classList.add('rb-active'); renderTabs(); renderChips();
  await rbLoadBoards();
  await rbAddImages(ids);
}

document.addEventListener('pointerdown', e => {
  rbEndTileDrag();                                         // прошлый жест закончен, чем бы он ни закончился
  if (e.button !== 0 || !e.isPrimary || e.pointerType === 'touch' || S.tab !== 'library' || modalOpen()) return;
  const tile = e.target.closest?.('.tile');
  if (!tile || e.target.closest('button')) return;
  rbTileDrag = {id: Number(tile.dataset.id), x: e.clientX, y: e.clientY, pointer: e.pointerId, ids: null,
    thumb: tile.querySelector('img')?.getAttribute('src') || ''};
});

document.addEventListener('pointermove', e => {
  const drag = rbTileDrag;
  if (!drag || drag.cancelled || e.pointerId !== drag.pointer) return;
  if (!(e.buttons & 1)) { rbEndTileDrag(); return; }       // кнопку отпустили там, откуда событие не пришло
  if (!drag.ids) {
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < RB_DRAG_SLOP) return;
    rbBeginTileDrag(drag);
  }
  $('#rb-dropzone')?.classList.toggle('hot', e.clientX > window.innerWidth - RB_DROP_WIDTH);
  const ghost = $('#rb-ghost');
  if (ghost) { ghost.style.left = (e.clientX + 14) + 'px'; ghost.style.top = (e.clientY + 14) + 'px'; }
});

document.addEventListener('pointerup', async e => {
  const drag = rbTileDrag;
  if (!drag || e.pointerId !== drag.pointer || e.button !== 0) return;
  rbEndTileDrag();
  if (!drag.ids) return;                                   // это был обычный щелчок
  rbSwallowNextClick();
  if (drag.cancelled || e.clientX <= window.innerWidth - RB_DROP_WIDTH) return;
  try { await rbAddFromLibrary(drag.ids); } catch (err) { toast(err.message || String(err), 'err'); }
});

document.addEventListener('pointercancel', rbEndTileDrag);
document.addEventListener('contextmenu', rbEndTileDrag);
window.addEventListener('blur', rbEndTileDrag);
window.addEventListener('keydown', e => {
  if (e.key !== 'Escape' || !rbTileDrag?.ids || rbTileDrag.cancelled) return;
  e.preventDefault(); e.stopImmediatePropagation();
  rbTileDrag.cancelled = true;                             // кнопка ещё нажата: щелчок при отпускании тоже проглотим
  rbHideDragVisuals();
}, true);

// Плитки и картинки не должны начинать системное перетаскивание — ни своё, ни «файла» для импорта PDF.
document.addEventListener('dragstart', e => { if (e.target.nodeName === 'IMG' || e.target.closest?.('.tile')) e.preventDefault(); });

document.addEventListener('keydown', async e => {
  const editing = e.target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
  if (e.code === 'Space' && S.tab === 'board' && !editing && !modalOpen()) { RB.spaceDown = true; e.preventDefault(); }
  if (S.tab !== 'board' || editing || modalOpen()) return;
  if (e.key === 'Escape') {
    const menu = $('#rb-context-menu');
    if (menu && !menu.hidden) { menu.hidden = true; return; }
    RB.selected.clear();
    $('#rb-world')?.querySelectorAll('.selected').forEach(node => node.classList.remove('selected'));
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') {
    e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); RB.selected = new Set(RB.items.map(it => it.id));
    $('#rb-world')?.querySelectorAll('[data-rbi]').forEach(node => node.classList.add('selected'));
    return;
  }
  if ((e.key === 'Delete' || e.key === 'Backspace') && RB.selected.size) {
    e.preventDefault();
    for (const id of [...RB.selected]) {
      try { await rbDeleteItem(id); }
      catch (err) { toast(err.message, 'err'); }
    }
    return;
  }
  if (e.key === '0' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); rbFitContent(); return; }
  if (e.key === '+' || e.key === '=') {
    const r = $('#rb-stage').getBoundingClientRect(); rbZoomAt(r.left + r.width / 2, r.top + r.height / 2, RB.scale * 1.2); return;
  }
  if (e.key === '-') {
    const r = $('#rb-stage').getBoundingClientRect(); rbZoomAt(r.left + r.width / 2, r.top + r.height / 2, RB.scale / 1.2); return;
  }
  if ((e.key === '[' || e.key === ']') && RB.selected.size) {
    e.preventDefault();
    const mult = e.key === ']' ? 1.1 : 1 / 1.1;
    for (const id of RB.selected) {
      const item = RB.items.find(row => row.id === id); if (!item) continue;
      item.w = Math.max(120, Math.min(20000, Math.round((item.w || 260) * mult)));
      item.original_size = 0;
      await api('boards/' + RB.board + '/items/' + id, 'POST', {w: item.w, original_size: false});
    }
    await rbLoadBoard(); return;
  }
}, true);
