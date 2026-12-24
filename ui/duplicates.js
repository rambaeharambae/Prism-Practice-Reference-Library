/* Duplicate search + smart merge UI. Loaded after app.js and views.js. */
'use strict';
const DUP = {groups:[], checked:0, threshold:1, book:'', preview:null, keeper:null, duplicates:[], task:null, offset:0, pageSize:20, polling:null};
function dupEsc(v){return esc(String(v==null?'':v));}
function updateDuplicateLanguageLabels(){
  const setText=(selector,key)=>{const el=$(selector);if(el)el.textContent=t(key);};
  setText('[data-dup-label="kicker"]','dup_kicker');
  setText('[data-dup-label="title"]','dup_title');
  setText('[data-dup-label="intro"]','dup_intro');
  setText('[data-dup-label="book"]','book');
  setText('[data-dup-label="threshold"]','dup_threshold');
  setText('[data-dup-label="find"]','dup_find');
  const all=$('#dup-book option[value=""]');if(all)all.textContent=t('all_books');
  const help=$('.dup-help');if(help){help.setAttribute('aria-label',t('dup_threshold_help'));help.setAttribute('data-tooltip',t('dup_threshold_help'));}
  updateDuplicateThresholdHint();
}
async function renderDuplicates(reuseState = false){
  const view=$('#view');
  // Language changes keep the existing tab DOM and controls mounted. Only the
  // translated labels and stateful result subregions are refreshed; no API reload.
  if(reuseState && view.querySelector('.duplicates-page')){
    updateDuplicateLanguageLabels();
    if(DUP.task)renderDuplicateTaskStatus();
    if(DUP.task?.status==='done')renderDuplicateGroups();
    else if(!DUP.task){const empty=$('#dup-results .dup-empty');if(empty)empty.textContent=t('dup_press_find');}
    if(DUP.preview&&$('#dup-preview').innerHTML)renderDuplicatePreview();
    return;
  }
  view.innerHTML='<div class="page duplicates-page">'+
    '<div class="ph duplicates-header"><div><div class="practice-kicker" data-dup-label="kicker">'+dupEsc(t('dup_kicker'))+'</div><h2 data-dup-label="title">'+dupEsc(t('dup_title'))+'</h2></div></div>'+
    '<p class="muted duplicates-intro" data-dup-label="intro">'+dupEsc(t('dup_intro'))+'</p>'+
    '<section class="card duplicates-controls"><div class="duplicates-control-grid">'+
      '<label class="dup-field"><span data-dup-label="book">'+dupEsc(t('book'))+'</span><select class="select" id="dup-book"><option value="">'+dupEsc(t('all_books'))+'</option>'+S.books.map(b=>'<option value="'+b.id+'" '+(DUP.book===String(b.id)?'selected':'')+'>'+dupEsc(b.title)+'</option>').join('')+'</select></label>'+
      '<label class="dup-field dup-threshold-field"><span data-dup-label="threshold">'+dupEsc(t('dup_threshold'))+'</span><span class="dup-threshold-row"><input class="field" id="dup-threshold" type="number" min="0.1" max="2" step="0.1" value="'+DUP.threshold+'" inputmode="decimal"><button class="dup-help" type="button" aria-label="'+dupEsc(t('dup_threshold_help'))+'" data-tooltip="'+dupEsc(t('dup_threshold_help'))+'">?</button></span><small id="dup-threshold-warning" class="muted"></small></label>'+
      '<div class="dup-control-action"><button class="btn primary" data-act="dup-scan" data-dup-label="find">'+dupEsc(t('dup_find'))+'</button></div></div></section>'+
    '<div id="dup-task-status" aria-live="polite"></div><div id="dup-results"><div class="card dup-empty">'+dupEsc(t('dup_press_find'))+'</div></div><div id="dup-preview"></div></div>';
  updateDuplicateThresholdHint();
  try{
    const data=await api('duplicates/tasks');
    const tasks=data.tasks||[];
    const active=tasks.find(x=>x.status==='queued'||x.status==='running');
    const latest=tasks[0];
    if(active||(!DUP.task)||(latest&&DUP.task&&Number(latest.id)>Number(DUP.task.id)))DUP.task=active||latest;
    if(DUP.task){
      renderDuplicateTaskStatus();
      if(DUP.task.status==='done')await loadDuplicateResults(DUP.offset||0);
      else if(DUP.task.status==='queued'||DUP.task.status==='running')pollDuplicateTask(DUP.task.id);
    }
  }catch(e){const status=$('#dup-task-status');if(status)status.innerHTML='<p class="muted">'+dupEsc(e.message)+'</p>';}
}
function duplicateStageLabel(stage){
 const labels={'В очереди':'dup_stage_queue','Подготовка индекса':'dup_stage_prepare','Построение индекса':'dup_stage_index','Чтение индекса':'dup_stage_read','Сопоставление хэшей':'dup_stage_match','Оценка найденных групп':'dup_stage_quality','Готово':'dup_stage_done','Отменено':'dup_stage_cancelled','Ошибка':'dup_stage_error','Повторная постановка в очередь':'dup_stage_resume'};
 return labels[stage]?t(labels[stage]):(stage||'');
}
function updateDuplicateThresholdHint(){
 const value=Number(String($('#dup-threshold')?.value??DUP.threshold).replace(',','.'));
 const warning=$('#dup-threshold-warning');
 if(warning)warning.textContent=value>1?t('dup_wide_radius_warning'):'';
}

function renderDuplicateTaskStatus(){
 const el=$('#dup-task-status');if(!el||!DUP.task)return;
 const tsk=DUP.task, active=tsk.status==='queued'||tsk.status==='running';
 const pct=Math.max(0,Math.min(100,Math.round(Number(tsk.progress||0)*100)));
 const statusLabel=t('dup_status_'+tsk.status)||tsk.status;
 el.innerHTML='<section class="card dup-task-card"><div class="dup-task-head"><b>'+dupEsc(t('dup_search_number',tsk.id))+' · '+dupEsc(statusLabel)+'</b><span class="muted">'+pct+'% · '+Number(tsk.checked||0)+' / '+Number(tsk.total||0)+'</span></div>'+ 
  '<progress max="100" value="'+pct+'" class="dup-progress"></progress><div class="muted dup-task-stage">'+dupEsc(duplicateStageLabel(tsk.stage))+'</div>'+
  (tsk.error?'<p class="muted">'+dupEsc(serverText(tsk.error))+'</p>':'')+
  (active&&tsk.can_cancel?'<button class="btn danger" data-act="dup-task-cancel">'+dupEsc(t('dup_cancel'))+'</button>':(active?'<span class="muted">'+dupEsc(t('dup_owned_elsewhere'))+'</span>':''))+
  (tsk.status==='interrupted'||tsk.status==='cancelled'||tsk.status==='error'?'<button class="btn" data-act="dup-resume">'+dupEsc(t('dup_retry'))+'</button>':'')+
  '</section>';
}

function renderDuplicateGroups(){
 const el=$('#dup-results');if(!el)return;
 if(!DUP.groups.length){el.innerHTML='<div class="card dup-empty">'+dupEsc(t('dup_no_groups'))+'</div>';return;}
 el.innerHTML='<p class="muted dup-results-summary">'+dupEsc(t('dup_results_summary',DUP.checked,(DUP.task?.total_groups||DUP.groups.length),DUP.offset+1,DUP.offset+DUP.groups.length))+' '+dupEsc(t('dup_keeper_auto'))+'</p>'+ 
 DUP.groups.map((g,gi)=>{
   const crossBook=new Set(g.map(x=>String(x.book_id))).size>1, groupIndex=DUP.offset+gi;
   return '<section class="card dup-group"><div class="dup-group-head"><b>'+dupEsc(t('dup_group_title',groupIndex+1,g.length))+'</b><span class="muted">'+dupEsc(crossBook?t('dup_cross_book'):t('dup_can_merge'))+'</span></div>'+ 
   '<div class="dup-image-grid">'+g.map((r,ri)=>
    '<article class="dup-image-card">'+
    '<label class="dup-original"><input type="radio" name="dup-keeper-'+groupIndex+'" data-act="dup-keeper" data-group="'+groupIndex+'" value="'+r.id+'" '+(ri===0?'checked':'')+' '+(crossBook?'disabled':'')+'><span>'+dupEsc(t('dup_original'))+'</span></label>'+ 
    '<img class="dup-image-preview" src="'+dupEsc(r.url)+'" alt="'+dupEsc(t('dup_image_alt',r.id))+'" loading="lazy">'+
    '<div class="dup-image-info"><b class="dup-book-title" title="'+dupEsc(r.book_title||'')+'">'+dupEsc(r.book_title||t('dup_unknown_book'))+'</b><span>'+dupEsc(t('dup_image_details',r.page,(r.w||'?'),(r.h||'?'),r.id))+'</span>'+ 
    '<small>'+dupEsc(t('dup_quality_details',(r.analysis_level||0),Number(r.confidence||0).toFixed(2),(r.quality?r.quality[5]:'?')) )+'</small></div>'+ 
    (crossBook?'':'<label class="dup-merge-member"><input type="checkbox" data-act="dup-member" data-group="'+groupIndex+'" value="'+r.id+'" '+(ri===0?'disabled':'checked')+'><span>'+dupEsc(t('dup_merge_into_keeper'))+'</span></label>')+
    '</article>').join('')+'</div>'+ 
    (crossBook?'<p class="muted dup-note">'+dupEsc(t('dup_cross_book_note'))+'</p>':'<div class="dup-group-actions"><button class="btn" data-act="dup-preview" data-group="'+groupIndex+'">'+dupEsc(t('dup_preview_merge'))+'</button></div>')+
    '</section>';
 }).join('')+
 '<nav class="dup-pagination" aria-label="'+dupEsc(t('dup_pagination'))+'"><button class="btn" data-act="dup-prev" '+(DUP.offset===0?'disabled':'')+'>'+dupEsc(t('dup_previous'))+'</button><span class="muted">'+dupEsc(t('dup_page_range',DUP.offset+1,DUP.offset+DUP.groups.length,(DUP.task?.total_groups||DUP.groups.length)))+'</span><button class="btn" data-act="dup-next" '+(DUP.offset+DUP.groups.length>=(DUP.task?.total_groups||0)?'disabled':'')+'>'+dupEsc(t('dup_next'))+'</button></nav>';
}

async function loadDuplicateResults(offset){
 if(!DUP.task||DUP.task.status!=='done')return;
 DUP.offset=Math.max(0,Number(offset)||0);
 const data=await api('duplicates/tasks/'+DUP.task.id+'/results?offset='+DUP.offset+'&limit='+DUP.pageSize);
 DUP.groups=data.groups||[];DUP.checked=data.checked||0;DUP.offset=data.offset||0;
 renderDuplicateGroups();
}
async function pollDuplicateTask(taskId){
 if(DUP.polling===taskId)return;
 DUP.polling=taskId;
 try{
  while(DUP.task&&DUP.task.id===taskId&&['queued','running'].includes(DUP.task.status)){
   await new Promise(resolve=>setTimeout(resolve,700));
   const data=await api('duplicates/tasks/'+taskId);DUP.task=data.task;renderDuplicateTaskStatus();
  }
  if(DUP.task&&DUP.task.id===taskId&&DUP.task.status==='done')await loadDuplicateResults(0);
 }catch(e){const el=$('#dup-task-status');if(el)el.insertAdjacentHTML('beforeend','<p class="muted">'+dupEsc(e.message)+'</p>');}
 finally{if(DUP.polling===taskId)DUP.polling=null;}
}

function duplicateSelection(groupIndex){
 const localIndex=groupIndex-DUP.offset, g=DUP.groups[localIndex]||[];
 const keeperEl=$('input[name="dup-keeper-'+groupIndex+'"]:checked');
 const keeper=keeperEl?Number(keeperEl.value):Number(g[0]?.id);
 const members=$$('#dup-results input[data-act="dup-member"][data-group="'+groupIndex+'"]:checked').map(x=>Number(x.value)).filter(x=>x!==keeper);
 return {keeper,duplicates:members};
}
async function scanDuplicates(){
 // Пользователь задаёт «порог сходства» 0,1–2,0; серверу нужно расстояние Хэмминга (1,0 ↔ 8 бит), см. dup_threshold_help.
 const thresholdInput=$('#dup-threshold');
 const entered=Number(String(thresholdInput?.value??DUP.threshold).replace(',','.'));
 if(thresholdInput&&(!thresholdInput.checkValidity()||!Number.isFinite(entered))){
  thresholdInput.setCustomValidity(t('dup_threshold_invalid'));thresholdInput.reportValidity();
  return;
 }
 DUP.threshold=Math.round(entered*10)/10;
 const hammingThreshold=Math.max(1,Math.min(16,Math.round(DUP.threshold*8)));
 DUP.book=$('#dup-book')?.value||'';
 const target=$('#dup-results');if(target)target.innerHTML='<p class="muted">'+dupEsc(t('dup_queuing'))+'</p>';
 $('#dup-preview').innerHTML='';
 try{
  const data=await api('duplicates/tasks','POST',{threshold:hammingThreshold,book_id:DUP.book||null});
  DUP.task=data.task;DUP.groups=[];DUP.checked=0;DUP.offset=0;DUP.preview=null;
  renderDuplicateTaskStatus();pollDuplicateTask(DUP.task.id);
 }catch(e){if(target)target.innerHTML='<p class="muted">'+dupEsc(e.message)+'</p>';}
}

function duplicateFieldName(field){
 const key='dup_field_'+field;
 return I18N.en[key]?t(key):field;
}
function renderDuplicatePreview(){
 const p=DUP.preview, m=p.will_merge;
 $('#dup-preview').innerHTML='<section class="card dup-preview-card"><h3>'+dupEsc(t('dup_preview_title'))+'</h3>'+
  '<p>'+dupEsc(t('dup_keeper_remains'))+' <b>#'+p.keeper.id+'</b> · '+dupEsc(p.keeper.book_title)+' · '+dupEsc(t('page'))+' '+p.keeper.page+'</p>'+
  '<p>'+dupEsc(t('dup_will_merge'))+': '+DUP.duplicates.map(x=>'#'+x).join(', ')+'</p>'+
  '<ul><li>'+dupEsc(t('dup_tags'))+': '+m.image_tags+'</li><li>'+dupEsc(t('dup_collections'))+': '+m.collection_links+'</li><li>'+dupEsc(t('dup_user_notes'))+': '+m.user_notes+'</li><li>'+dupEsc(t('dup_translations'))+': '+m.translations+'</li><li>'+dupEsc(t('dup_metadata_fields'))+': '+m.metadata_fields.length+'</li></ul>'+
  (m.metadata_fields.length?'<p class="muted">'+dupEsc(t('dup_fields_to_fill'))+': '+m.metadata_fields.map(f=>dupEsc(duplicateFieldName(f))).join(', ')+'</p>':'')+
  '<p class="muted">'+dupEsc(t('dup_archive_warning'))+'</p>'+
  '<button class="btn danger" data-act="dup-merge">'+dupEsc(t('dup_confirm_merge'))+'</button> <button class="btn" data-act="dup-preview-cancel">'+dupEsc(t('cancel'))+'</button></section>';
}

async function previewDuplicateMerge(groupIndex){
 const selection=duplicateSelection(groupIndex);
 if(!selection.duplicates.length){toast(t('dup_select_member_error'),'err');return;}
 try{
  DUP.keeper=selection.keeper;DUP.duplicates=selection.duplicates;
  DUP.preview=await api('duplicates/preview','POST',{keeper_id:DUP.keeper,duplicate_ids:DUP.duplicates});
  renderDuplicatePreview();
  $('#dup-preview').scrollIntoView({behavior:'smooth',block:'nearest'});
 }catch(e){toast(e.message,'err');}
}
async function duplicateAct(a,el){
 if(a==='dup-scan'){await scanDuplicates();return true;}
 if(a==='dup-task-cancel'){
  if(DUP.task){await api('duplicates/tasks/'+DUP.task.id+'/cancel','POST',{});const d=await api('duplicates/tasks/'+DUP.task.id);DUP.task=d.task;renderDuplicateTaskStatus();if(['queued','running'].includes(DUP.task.status))pollDuplicateTask(DUP.task.id);}
  return true;
 }
 if(a==='dup-resume'){
  if(DUP.task){const d=await api('duplicates/tasks/'+DUP.task.id+'/resume','POST',{});DUP.task=d.task;DUP.groups=[];DUP.offset=0;renderDuplicateTaskStatus();pollDuplicateTask(DUP.task.id);}
  return true;
 }
 if(a==='dup-prev'){await loadDuplicateResults(Math.max(0,DUP.offset-DUP.pageSize));return true;}
 if(a==='dup-next'){await loadDuplicateResults(DUP.offset+DUP.pageSize);return true;}
 if(a==='dup-preview'){await previewDuplicateMerge(Number(el.dataset.group));return true;}
 if(a==='dup-preview-cancel'){DUP.preview=null;$('#dup-preview').innerHTML='';return true;}
 if(a==='dup-merge'){
  if(!DUP.preview||!DUP.keeper||!DUP.duplicates.length){toast(t('dup_preview_first'),'err');return true;}
  if(!await confirmDialog(t('dup_merge_title'),t('dup_merge_confirm_text'),t('dup_merge_confirm_button'),true))return true;
  try{
   const result=await api('duplicates/merge','POST',{keeper_id:DUP.keeper,duplicate_ids:DUP.duplicates});
   DUP.groups=[];DUP.task=null;DUP.preview=null;DUP.duplicates=[];DUP.keeper=null;DUP.offset=0;
   $('#dup-results').innerHTML='<p class="muted">'+dupEsc(t('dup_merge_done_hint'))+'</p>';
   $('#dup-task-status').innerHTML='';
   await loadLibrary();await afterReload();toast(t('dup_merged_toast',result.merged.length),'ok');
  }catch(e){toast(e.message,'err');}
  return true;
 }
 return false;
}
document.addEventListener('change',e=>{
 if(e.target.id==='dup-threshold'){e.target.setCustomValidity('');const v=Number(String(e.target.value).replace(',','.'));if(Number.isFinite(v)&&e.target.checkValidity())DUP.threshold=Math.round(v*10)/10;updateDuplicateThresholdHint();}
 if(e.target.id==='dup-book')DUP.book=e.target.value;
 if(e.target.matches('[data-act="dup-keeper"]')){
  const gi=e.target.dataset.group, keeper=String(e.target.value);
  $$('#dup-results input[data-act="dup-member"][data-group="'+gi+'"]').forEach(cb=>{
   cb.disabled=cb.value===keeper; cb.checked=cb.value!==keeper;
  });
  $('#dup-preview').innerHTML='';
 }
 if(e.target.matches('[data-act="dup-member"]'))$('#dup-preview').innerHTML='';
});
