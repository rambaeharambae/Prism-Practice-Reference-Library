'use strict';
/* Drawing practice: themed/random reference drills, timer, calendar and Windows app-activity estimate. */

const PRACTICE_I18N = {
  ru: {
    tab:'Практика', title:'Практика рисования', subtitle:'Короткие задания по референсам из вашей библиотеки. Выберите тему или доверьте выбор случайности.',
    setup:'Новое задание', mode:'Подбор референсов', mode_topic:'Конкретная тема', mode_random_topic:'Случайная тема', mode_random:'Случайные референсы',
    topic:'Тема', subject:'Предмет (необязательно)', all_subjects:'Все предметы', duration:'Время на один референс', rounds:'Количество раундов',
    schedule:'Начать по расписанию', app:'Программа для рисования', app_custom:'Или укажите exe-файл', create:'Создать задание', plan_week:'Составить план на 7 дней', week_created:'В календарь добавлено заданий: {0}',
    calendar:'Календарь практики', today:'Сегодня', planned:'Запланировано', active:'В процессе', done:'Выполнено', cancelled:'Прервано',
    start:'Начать', remove:'Удалить', no_tasks:'На эту дату заданий нет.', no_topics:'В библиотеке пока нет тем с размеченными референсами.',
    no_refs:'Не найдено подходящих референсов. Импортируйте и проанализируйте больше изображений.', random_topic:'Случайная тема', random_refs:'Случайные референсы',
    current:'Текущее упражнение', round:'Раунд', of:'из', remaining:'Осталось', next:'Следующий референс', finish:'Завершить сессию',
    monitor:'Контроль рисования', monitor_active:'Программа на переднем плане, есть недавняя активность.', monitor_idle:'Программа открыта, но давно не было ввода.',
    monitor_background:'Программа запущена, но сейчас не активна на переднем плане.', monitor_not_running:'Программа для рисования не запущена.',
    monitor_unsupported:'Контроль программы доступен только в Windows.', monitor_invalid:'Проверьте имя exe-файла программы.', monitor_unknown:'Состояние программы пока не определено.',
    tracked_active:'Активное время', tracked_elapsed:'Время сессии', tracking_note:'Отслеживается только выбранное приложение на переднем плане и недавняя системная активность. Prism Practice не видит холст, мазки или содержимое экрана, поэтому не может доказать, что вы именно рисуете.',
    task_saved:'Задание добавлено в календарь.', task_started:'Сессия началась.', task_done:'Сессия завершена. Отличная работа!', task_deleted:'Задание удалено.', missing_refs:'Удалено референсов: {0}. Они больше не покажутся в сессии.', rebuild:'Пересобрать набор', task_rebuilt:'Набор пересобран.', start_missing_confirm:'Часть референсов удалена из библиотеки (осталось {0} из {1}). Начать с оставшимися? Или отмените и нажмите «Пересобрать набор».', err_no_refs_left:'В этом задании не осталось ни одного референса. Пересоберите набор.', err_rebuild_planned:'Пересобрать можно только запланированное задание.', err_rebuild_none:'Подходящих референсов больше нет. Удалите задание и создайте новое.',
    delete_confirm:'Удалить это задание из календаря?', active_exists:'Сначала завершите текущую сессию.', start_date:'Дата', refs:'Референсы',
    no_library:'Сначала добавьте изображения в библиотеку.', seconds:'с', minute:'мин', hour:'ч', status:'Состояние', selected_day:'Задания на выбранный день',
    calendar_hint:'Нажмите на дату, чтобы посмотреть задания. Точки показывают запланированные и выполненные упражнения.',
    app_krita:'Krita', app_csp:'Clip Studio Paint', app_ps:'Adobe Photoshop', app_sai:'PaintTool SAI', app_blender:'Blender', app_medi:'MediBang Paint', app_fire:'FireAlpaca', app_custom_choice:'Другая программа',
    tag_filter:'Тег (необязательно)', book_filter:'Книга (необязательно)', all_tags:'Все теги', all_books:'Все книги', no_filter_refs:'По выбранной книге и тегу не найдено референсов.',
    theme_light:'Переключить на светлую тему', theme_dark:'Переключить на тёмную тему', mirror:'Отзеркалить по горизонтали', rotate:'Повернуть на 90°', original_size:'Исходный размер', fit_size:'Вписать в окно', skip:'Пропустить', stop:'Остановить сессию', task_cancelled:'Сессия остановлена.',
    active_app_missing:'Не удалось определить активность выбранной программы.', shortened:'Показано меньше раундов: в библиотеке не хватило уникальных референсов по выбранным условиям.', err_topic:'Выберите корректную тему.', err_subject:'Выберите корректный предмет.', err_numbers:'Время и количество раундов должны быть числами.', err_app:'Укажите имя exe-файла, например krita.exe.', err_date:'Не удалось распознать дату и время.', err_topic_refs:'По этой теме нет референсов. Импортируйте и проанализируйте больше изображений.', err_subject_refs:'По этому предмету нет референсов. Попробуйте другой предмет или все предметы.', err_library_refs:'В библиотеке пока нет подходящих изображений. Сначала импортируйте книгу.', err_active:'Сначала завершите текущую сессию.', err_missing:'Задание или активная сессия не найдены.'
  },
  en: {
    tab:'Practice', title:'Drawing practice', subtitle:'Timed drawing prompts using references from your library. Pick a topic or let the app choose one.',
    setup:'New exercise', mode:'Reference selection', mode_topic:'Specific topic', mode_random_topic:'Random topic', mode_random:'Random references',
    topic:'Topic', subject:'Subject (optional)', all_subjects:'All subjects', duration:'Time per reference', rounds:'Number of rounds',
    schedule:'Schedule start', app:'Drawing application', app_custom:'Or enter executable name', create:'Create exercise', plan_week:'Plan the next 7 days', week_created:'Exercises added to the calendar: {0}',
    calendar:'Practice calendar', today:'Today', planned:'Planned', active:'In progress', done:'Completed', cancelled:'Cancelled',
    start:'Start', remove:'Delete', no_tasks:'No exercises for this date.', no_topics:'No tagged topics are available in the library yet.',
    no_refs:'No matching references found. Import and analyze more images.', random_topic:'Random topic', random_refs:'Random references',
    current:'Current exercise', round:'Round', of:'of', remaining:'Remaining', next:'Next reference', finish:'Finish session',
    monitor:'Drawing activity', monitor_active:'The drawing app is foregrounded and recent input was detected.', monitor_idle:'The app is open, but no recent input was detected.',
    monitor_background:'The app is running, but it is not the foreground window.', monitor_not_running:'The drawing app is not running.',
    monitor_unsupported:'Application monitoring is available on Windows only.', monitor_invalid:'Check the drawing app executable name.', monitor_unknown:'Application state is not known yet.',
    tracked_active:'Active time', tracked_elapsed:'Session time', tracking_note:'Monitoring only checks whether the selected app is in the foreground and whether recent system input was detected. Prism Practice does not inspect the canvas, brush strokes, or screen contents, so it cannot prove that you are drawing.',
    task_saved:'Exercise added to the calendar.', task_started:'Session started.', task_done:'Session completed. Nice work!', task_deleted:'Exercise deleted.', missing_refs:'References removed from the library: {0}. They will not appear in the session.', rebuild:'Rebuild set', task_rebuilt:'The set was rebuilt.', start_missing_confirm:'Some references were removed from the library ({0} of {1} left). Start with the remaining ones? Or cancel and press “Rebuild set”.', err_no_refs_left:'This exercise has no references left. Rebuild the set.', err_rebuild_planned:'Only a planned exercise can be rebuilt.', err_rebuild_none:'No matching references are left. Delete the exercise and create a new one.',
    delete_confirm:'Delete this exercise from the calendar?', active_exists:'Finish the current session first.', start_date:'Date', refs:'References',
    no_library:'Add images to your library first.', seconds:'s', minute:'min', hour:'h', status:'Status', selected_day:'Exercises on selected day',
    calendar_hint:'Select a date to view its exercises. Dots mark planned and completed practice.',
    app_krita:'Krita', app_csp:'Clip Studio Paint', app_ps:'Adobe Photoshop', app_sai:'PaintTool SAI', app_blender:'Blender', app_medi:'MediBang Paint', app_fire:'FireAlpaca', app_custom_choice:'Other application',
    tag_filter:'Tag (optional)', book_filter:'Book (optional)', all_tags:'All tags', all_books:'All books', no_filter_refs:'No references match the selected book and tag filters.',
    theme_light:'Switch to light theme', theme_dark:'Switch to dark theme', mirror:'Mirror horizontally', rotate:'Rotate 90°', original_size:'Original size', fit_size:'Fit to window', skip:'Skip', stop:'Stop session', task_cancelled:'Session stopped.',
    active_app_missing:'Could not determine activity for the selected application.', shortened:'Fewer rounds were created because the library did not contain enough unique matching references.', err_topic:'Choose a valid topic.', err_subject:'Choose a valid subject.', err_numbers:'Timer duration and number of rounds must be numbers.', err_app:'Enter an executable name, for example krita.exe.', err_date:'The schedule date and time are invalid.', err_topic_refs:'No references found for this topic. Import and analyze more images.', err_subject_refs:'No references found for this subject. Try another subject or all subjects.', err_library_refs:'The library has no suitable images yet. Import a book first.', err_active:'Finish the current session first.', err_missing:'The task or active session could not be found.'
  },
  zh: {
    tab:'绘画练习', title:'绘画练习', subtitle:'使用资料库中的参考图进行限时练习。选择主题，或让程序随机安排。',
    setup:'新建练习', mode:'参考图选择方式', mode_topic:'指定主题', mode_random_topic:'随机主题', mode_random:'随机参考图',
    topic:'主题', subject:'对象（可选）', all_subjects:'所有对象', duration:'每张参考图的时间', rounds:'练习轮数',
    schedule:'计划开始时间', app:'绘画软件', app_custom:'或输入 exe 文件名', create:'创建练习', plan_week:'安排未来 7 天', week_created:'已添加到日历的练习：{0}',
    calendar:'练习日历', today:'今天', planned:'已计划', active:'进行中', done:'已完成', cancelled:'已取消',
    start:'开始', remove:'删除', no_tasks:'这一天没有练习任务。', no_topics:'资料库中还没有带主题标签的参考图。',
    no_refs:'没有找到符合条件的参考图。请先导入并分析更多图片。', random_topic:'随机主题', random_refs:'随机参考图',
    current:'当前练习', round:'轮次', of:'共', remaining:'剩余', next:'下一张参考图', finish:'结束练习',
    monitor:'绘画软件活动监测', monitor_active:'绘画软件位于前台，并检测到近期输入活动。', monitor_idle:'软件已打开，但近期没有检测到输入。',
    monitor_background:'软件正在运行，但当前不在前台。', monitor_not_running:'绘画软件尚未启动。',
    monitor_unsupported:'仅 Windows 支持软件活动监测。', monitor_invalid:'请检查绘画软件的 exe 文件名。', monitor_unknown:'暂时无法确定软件状态。',
    tracked_active:'有效活动时间', tracked_elapsed:'练习时长', tracking_note:'监测仅检查指定软件是否位于前台，以及系统近期是否有输入活动。Prism Practice 不会读取画布、笔刷轨迹或屏幕内容，因此无法确认你是否真的在绘画。',
    task_saved:'练习已添加到日历。', task_started:'练习已开始。', task_done:'练习已完成，做得好！', task_deleted:'练习已删除。', missing_refs:'已从资料库删除的参考图：{0}。它们不会出现在练习中。', rebuild:'重新生成参考图', task_rebuilt:'参考图已重新生成。', start_missing_confirm:'部分参考图已从资料库删除（剩余 {0} / {1}）。用剩余的参考图开始练习吗？也可以取消后点击“重新生成参考图”。', err_no_refs_left:'此练习已没有任何参考图，请重新生成参考图。', err_rebuild_planned:'只能重新生成未开始的计划练习。', err_rebuild_none:'已没有符合条件的参考图，请删除该练习并新建。',
    delete_confirm:'从日历中删除此练习吗？', active_exists:'请先结束当前练习。', start_date:'日期', refs:'参考图',
    no_library:'请先向资料库添加图片。', seconds:'秒', minute:'分', hour:'时', status:'状态', selected_day:'所选日期的练习',
    calendar_hint:'选择日期以查看练习。圆点表示已计划或已完成的练习。',
    app_krita:'Krita', app_csp:'Clip Studio Paint', app_ps:'Adobe Photoshop', app_sai:'PaintTool SAI', app_blender:'Blender', app_medi:'MediBang Paint', app_fire:'FireAlpaca', app_custom_choice:'其他软件',
    tag_filter:'标签（可选）', book_filter:'书籍（可选）', all_tags:'所有标签', all_books:'所有书籍', no_filter_refs:'所选书籍和标签中没有符合条件的参考图。',
    theme_light:'切换到浅色主题', theme_dark:'切换到深色主题', mirror:'水平镜像', rotate:'旋转 90°', original_size:'原始尺寸', fit_size:'适合窗口', skip:'跳过', stop:'停止练习', task_cancelled:'练习已停止。',
    active_app_missing:'无法确定所选软件的活动状态。', shortened:'符合条件的唯一参考图不足，因此创建的练习轮数较少。', err_topic:'请选择有效主题。', err_subject:'请选择有效对象。', err_numbers:'计时长度和练习轮数必须为数字。', err_app:'请输入可执行文件名，例如 krita.exe。', err_date:'计划日期或时间无效。', err_topic_refs:'该主题没有参考图。请先导入并分析更多图片。', err_subject_refs:'该对象没有参考图。请尝试其他对象或选择所有对象。', err_library_refs:'资料库中还没有可用图片。请先导入书籍。', err_active:'请先结束当前练习。', err_missing:'未找到练习任务或活动中的会话。'
  }
};

function pt(k) { const d = PRACTICE_I18N[UL()] || PRACTICE_I18N.en; return d[k] || PRACTICE_I18N.en[k] || k; }
const practiceState = () => {
  if (!S.practice) {
    const now = new Date();
    S.practice = {tasks:[], topics:[], tags:[], books:[], active:null,
      month:new Date(now.getFullYear(),now.getMonth(),1), selectedDay:dateKey(now),
      scheduleValue:dateInputValue(now), timer:null, heartbeatAt:0, monitor:{}, busy:false,
      createMode:'random_topic', form:{mode:'random_topic',topic:'',subject:'',book_id:'',filter_tag:'',duration_sec:60,rounds:10,app_exe:'krita.exe',app_custom:''}, mirror:false, rotation:0, originalSize:false};
  }
  return S.practice;
};
function dateKey(d) { const x = new Date(d); return [x.getFullYear(), String(x.getMonth()+1).padStart(2,'0'), String(x.getDate()).padStart(2,'0')].join('-'); }
function dateFromKey(key) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(key || ''));
  return m ? new Date(+m[1], +m[2]-1, +m[3], 12, 0, 0, 0) : new Date();
}
function dateInputValue(d) { const x = new Date(d); return [x.getFullYear(), String(x.getMonth()+1).padStart(2,'0'), String(x.getDate()).padStart(2,'0')].join('-') + 'T' + String(x.getHours()).padStart(2,'0') + ':' + String(x.getMinutes()).padStart(2,'0'); }
function parseLocalDateTime(value) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(String(value || ''));
  if (!m) throw new Error(pt('err_date'));
  const d = new Date(+m[1], +m[2]-1, +m[3], +m[4], +m[5], 0, 0);
  if (Number.isNaN(d.getTime())) throw new Error(pt('err_date'));
  return d;
}
function taskCalendarDay(task) {
  // New tasks carry the exact local calendar date selected by the user.
  // Legacy tasks fall back to their UTC timestamp converted to local time.
  const explicit = String(task?.scheduled_day || '');
  if (/^\d{4}-\d{2}-\d{2}$/.test(explicit)) return explicit;
  const d = new Date(task?.scheduled_at || '');
  return Number.isNaN(d.getTime()) ? '' : dateKey(d);
}
function dateTimeForDay(key, currentValue) {
  const time = /T(\d{2}:\d{2})$/.exec(String(currentValue || ''));
  return key + 'T' + (time ? time[1] : '09:00');
}
function formatClock(sec) { sec = Math.max(0, Math.floor(sec || 0)); return String(Math.floor(sec/60)).padStart(2,'0') + ':' + String(sec%60).padStart(2,'0'); }
function formatTracked(sec) { sec = Math.max(0, Math.floor(sec || 0)); const h=Math.floor(sec/3600), m=Math.floor((sec%3600)/60), s=sec%60; return h ? `${h}${pt('hour')} ${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}` : `${m}${pt('minute')} ${String(s).padStart(2,'0')}${pt('seconds')}`; }
function practiceTaskTitle(task) {
  if (task.mode === 'topic' && task.topic) return lab.topic(task.topic);
  if (task.mode === 'random_topic') return pt('random_topic') + (task.topic ? ': ' + lab.topic(task.topic) : '');
  return pt('random_refs');
}
function practiceStatus(status) { return ({planned:pt('planned'),active:pt('active'),done:pt('done'),cancelled:pt('cancelled')})[status] || status; }
function practiceErrorText(message) {
  const m=String(message||'');
  const pairs=[
    ['Choose a valid drawing topic', 'err_topic'], ['Choose a valid subject', 'err_subject'],
    ['Timer duration and rounds must be numbers', 'err_numbers'], ['Drawing application must be an executable name', 'err_app'],
    ['Invalid schedule date/time', 'err_date'], ['No references found for this topic', 'err_topic_refs'],
    ['No references found for this subject', 'err_subject_refs'], ['The library has no usable reference images yet', 'err_library_refs'],
    ['Finish the active practice session first', 'err_active'], ['Active practice session not found', 'err_missing'],
    ['Practice task not found', 'err_missing'], ['No references match the selected book and tag filters', 'no_filter_refs'],
    ['No references left in this exercise', 'err_no_refs_left'], ['Only a planned exercise can be rebuilt', 'err_rebuild_planned'],
    ['No references match this exercise any more', 'err_rebuild_none']
  ];
  const found=pairs.find(x=>m.startsWith(x[0]));
  return found?pt(found[1]):m;
}
function practiceMonitorText(m) {
  if (!m || !m.state) return pt('monitor_unknown');
  return ({active:pt('monitor_active'),idle:pt('monitor_idle'),background:pt('monitor_background'),not_running:pt('monitor_not_running'),unsupported:pt('monitor_unsupported'),invalid_process:pt('monitor_invalid')})[m.state] || pt('monitor_unknown');
}
function practiceFileUrl(file) { return '/files/' + String(file || '').split('/').map(encodeURIComponent).join('/'); }
async function loadPractice() {
  const p = practiceState();
  try {
    const oldSessionId = p.active && p.active.session ? p.active.session.id : null;
    const oldClockStarted = p.clockStarted;
    const d = await api('practice');
    p.tasks = d.tasks || []; p.topics = d.topics || []; p.tags = d.tags || []; p.books = d.books || []; p.active = d.active || null;
    p.monitorSupported = !!d.monitor_supported;
    if (p.active) {
      const elapsed = Number(p.active.session.elapsed_seconds || 0);
      p.clockStarted = oldSessionId === p.active.session.id && oldClockStarted ? oldClockStarted : Date.now() - elapsed*1000;
      p.monitor = p.active.session.monitor || {};
      if (oldSessionId !== p.active.session.id || !p.timer) startPracticeTicker();
    } else stopPracticeTicker();
  } catch (e) { toast(practiceErrorText(e.message), 'err'); }
}

function renderPracticeView() {
  const p = practiceState();
  document.body.classList.toggle('practice-focus-mode', !!p.active);
  if (p.active) {
    $('#view').innerHTML = practiceActiveHtml(p.active);
    bindPracticeFocusImage();
    return;
  }
  const tasks = p.tasks || [];
  $('#view').innerHTML = '<div class="page practice-page">' +
    '<div class="ph"><div><h2>' + esc(pt('title')) + '</h2><div class="muted">' + esc(pt('subtitle')) + '</div></div></div>' +
    practiceCreateHtml() +
    '<div class="practice-calendar-layout"><section class="card practice-calendar-card">' + practiceCalendarHtml() + '</section>' +
    '<section class="card practice-day-card"><h3>' + esc(pt('selected_day')) + ' <small class="practice-selected-date">' + esc(new Intl.DateTimeFormat(UL()==='zh'?'zh-CN':(UL()==='ru'?'ru-RU':'en-US'),{dateStyle:'full'}).format(dateFromKey(p.selectedDay||dateKey(new Date())))) + '</small></h3>' + practiceDayTasksHtml() + '</section></div>' +
    (tasks.some(x => x.status === 'done' || x.status === 'cancelled') ? '<section class="practice-history"><h3>' + esc(pt('done')) + '</h3><div class="practice-history-grid">' + tasks.filter(x => x.status === 'done' || x.status === 'cancelled').slice(0,12).map(practiceTaskCardHtml).join('') + '</div></section>' : '') +
    '</div>';
}

function practiceCreateHtml() {
  const p = practiceState();
  const defaults = {mode:'random_topic',topic:'',subject:'',book_id:'',filter_tag:'',duration_sec:60,rounds:10,app_exe:'krita.exe',app_custom:''};
  p.form = Object.assign(defaults, p.form || {});
  const f = p.form;
  const topic = p.topics.find(x => x.key === f.topic)?.key || (p.topics[0] || {}).key || '';
  const hasImages = S.rows && S.rows.length > 0;
  const when = p.scheduleValue || dateInputValue(new Date());
  p.scheduleValue = when;
  const topicOpts = p.topics.map(x => '<option value="'+esc(x.key)+'" '+(x.key===topic?'selected':'')+'>'+esc(lab.topic(x.key))+' ('+x.count+')</option>').join('');
  const subjectOpts = Object.keys(S.tax.subjects || {}).filter(k => k!=='other').map(k => '<option value="'+esc(k)+'" '+(f.subject===k?'selected':'')+'>'+esc(lab.subject(k))+'</option>').join('');
  const tagOpts = (p.tags||[]).map(x => '<option value="'+esc(x.key)+'" '+(f.filter_tag===x.key?'selected':'')+'>'+esc(x.key)+' ('+x.count+')</option>').join('');
  const bookOpts = (p.books||[]).map(x => '<option value="'+x.id+'" '+(String(f.book_id)===String(x.id)?'selected':'')+'>'+esc(x.title)+' ('+x.count+')</option>').join('');
  const apps = [
    ['krita.exe','app_krita'],['CLIPStudioPaint.exe','app_csp'],['Photoshop.exe','app_ps'],
    ['sai.exe','app_sai'],['blender.exe','app_blender'],['MediBangPaintPro.exe','app_medi'],
    ['FireAlpaca.exe','app_fire'],['custom','app_custom_choice']
  ];
  const appOpts = apps.map(([value,key]) => '<option value="'+value+'" '+(f.app_exe===value?'selected':'')+'>'+esc(pt(key))+'</option>').join('');
  return '<section class="card practice-create"><div class="practice-card-head"><div><h3>'+esc(pt('setup'))+'</h3><div class="muted">'+esc(pt('refs'))+': '+(S.rows ? S.rows.length : 0)+'</div></div><span class="practice-icon">'+ic('timer',22)+'</span></div>'+
    '<div class="practice-form-grid"><label>'+esc(pt('mode'))+'<select class="select" id="pr_mode"><option value="random_topic" '+(f.mode==='random_topic'?'selected':'')+'>'+esc(pt('mode_random_topic'))+'</option><option value="topic" '+(f.mode==='topic'?'selected':'')+'>'+esc(pt('mode_topic'))+'</option><option value="random" '+(f.mode==='random'?'selected':'')+'>'+esc(pt('mode_random'))+'</option></select></label>'+
    '<label id="pr_topic_wrap" style="display:'+(f.mode==='topic'?'flex':'none')+'">'+esc(pt('topic'))+'<select class="select" id="pr_topic" '+(!p.topics.length?'disabled':'')+'>'+topicOpts+'</select></label>'+
    '<label>'+esc(pt('subject'))+'<select class="select" id="pr_subject"><option value="" '+(!f.subject?'selected':'')+'>'+esc(pt('all_subjects'))+'</option>'+subjectOpts+'</select></label>'+
    '<label>'+esc(pt('book_filter'))+'<select class="select" id="pr_book"><option value="" '+(!f.book_id?'selected':'')+'>'+esc(pt('all_books'))+'</option>'+bookOpts+'</select></label>'+
    '<label>'+esc(pt('tag_filter'))+'<select class="select" id="pr_tag"><option value="" '+(!f.filter_tag?'selected':'')+'>'+esc(pt('all_tags'))+'</option>'+tagOpts+'</select></label>'+
    '<label>'+esc(pt('duration'))+'<select class="select" id="pr_duration">'+[[30,'30 '+pt('seconds')],[60,'1 '+pt('minute')],[90,'1.5 '+pt('minute')],[120,'2 '+pt('minute')],[180,'3 '+pt('minute')],[300,'5 '+pt('minute')],[600,'10 '+pt('minute')]].map(x=>'<option value="'+x[0]+'" '+(x[0]===+f.duration_sec?'selected':'')+'>'+x[1]+'</option>').join('')+'</select></label>'+
    '<label>'+esc(pt('rounds'))+'<select class="select" id="pr_rounds">'+[5,8,10,15,20,30,40].map(n=>'<option value="'+n+'" '+(n===+f.rounds?'selected':'')+'>'+n+'</option>').join('')+'</select></label>'+
    '<label>'+esc(pt('schedule'))+'<input class="field" id="pr_schedule" type="datetime-local" value="'+esc(when)+'"></label>'+
    '<label>'+esc(pt('app'))+'<select class="select" id="pr_app">'+appOpts+'</select></label>'+
    '<label>'+esc(pt('app_custom'))+'<input class="field" id="pr_app_custom" placeholder="krita.exe" value="'+esc(f.app_custom||'')+'" '+(f.app_exe!=='custom'?'disabled':'')+' /></label></div>'+
    '<div class="practice-form-foot"><div class="muted">'+esc(pt('tracking_note'))+'</div><div class="practice-create-buttons"><button class="btn" data-act="practice-week" '+(!hasImages?'disabled':'')+'>'+ic('calendar',14)+' '+esc(pt('plan_week'))+'</button><button class="btn primary" data-act="practice-create" '+(!hasImages?'disabled':'')+'>'+ic('plus',15)+' '+esc(pt('create'))+'</button></div></div>'+
    (!hasImages?'<div class="practice-warn">'+esc(pt('no_library'))+'</div>':'')+
    '</section>';
}

function practiceActiveHtml(active) {
  const p=practiceState(), task=active.task, sess=active.session;
  const elapsed = Math.max(0, Math.floor((Date.now()-(p.clockStarted || (Date.now()-sess.elapsed_seconds*1000)))/1000));
  const round = Math.min(task.rounds, Math.floor(elapsed/task.duration_sec)+1);
  const remaining = Math.max(0, task.duration_sec-(elapsed%task.duration_sec));
  const ref = task.references[Math.min(task.references.length-1,round-1)];
  const progress = Math.min(100, elapsed/(task.duration_sec*task.rounds)*100);
  const isLight = S.cfg.theme === 'light';
  const mirrorClass = p.mirror ? ' on' : '';
  return '<div class="practice-focus">'+
    '<div class="practice-focus-top"><div class="practice-focus-tools">'+
    '<button class="practice-focus-tool" data-act="practice-theme" title="'+esc(isLight?pt('theme_dark'):pt('theme_light'))+'">'+ic(isLight?'moon':'sun',18)+'</button>'+
    '<button class="practice-focus-tool'+mirrorClass+'" data-act="practice-mirror" title="'+esc(pt('mirror'))+'">↔</button>'+
    '<button class="practice-focus-tool" data-act="practice-rotate" title="'+esc(pt('rotate'))+'">↻ 90°</button>'+
    '<button class="practice-focus-tool practice-size-tool" data-act="practice-size" title="'+esc(p.originalSize?pt('fit_size'):pt('original_size'))+'">'+(p.originalSize?'Fit':'1:1')+'</button>'+
    '</div><div class="practice-focus-actions"><button class="practice-focus-button" data-act="practice-next">'+esc(pt('skip'))+'</button><button class="practice-focus-button stop" data-act="practice-stop">'+esc(pt('stop'))+'</button></div></div>'+
    '<div class="practice-focus-stage" id="practice-focus-stage">'+(ref?'<img id="practice-reference-image" src="'+esc(practiceFileUrl(ref.file))+'" alt="">':'<div class="practice-no-ref">—</div>')+'</div>'+
    '<div class="practice-focus-bottom"><div class="practice-focus-timer" id="practice-countdown">'+formatClock(remaining)+'</div>'+
    '<div class="practice-focus-progress"><span id="practice-progress" style="width:'+progress+'%"></span></div>'+
    '<div class="practice-focus-round" id="practice-round">'+round+' / '+task.rounds+'</div></div>'+
    '</div>';
}

let practiceResizeBound = false;
function bindPracticeFocusImage() {
  const img = $('#practice-reference-image');
  if (img) {
    img.addEventListener('load', () => applyPracticeFocusImage(), {once:true});
    if (img.complete) applyPracticeFocusImage();
  }
  if (!practiceResizeBound) {
    window.addEventListener('resize', () => {
      if (practiceState().active && !practiceState().originalSize) applyPracticeFocusImage();
    }, {passive:true});
    practiceResizeBound = true;
  }
  applyPracticeFocusImage();
}
function applyPracticeFocusImage() {
  const p=practiceState(), img=$('#practice-reference-image'), stage=$('#practice-focus-stage');
  if (!img || !stage) return;
  const rotated = (p.rotation||0)%180!==0;
  stage.classList.toggle('original-size', !!p.originalSize);
  stage.classList.toggle('rotated', rotated);
  img.style.transform = 'rotate('+(p.rotation||0)+'deg) scaleX('+(p.mirror?-1:1)+')';

  // Fit both smaller and larger images to the available window area. When
  // rotated by 90/270 degrees the fit dimensions are swapped before scaling.
  const nw = img.naturalWidth || 0, nh = img.naturalHeight || 0;
  if (nw && nh) {
    if (p.originalSize) {
      img.style.width = nw + 'px';
      img.style.height = nh + 'px';
    } else {
      const css = window.getComputedStyle(stage);
      const padX = parseFloat(css.paddingLeft||0) + parseFloat(css.paddingRight||0);
      const padY = parseFloat(css.paddingTop||0) + parseFloat(css.paddingBottom||0);
      const innerW = Math.max(1, stage.clientWidth - padX);
      const innerH = Math.max(1, stage.clientHeight - padY);
      const fitW = rotated ? innerH : innerW;
      const fitH = rotated ? innerW : innerH;
      const scale = Math.max(0.01, Math.min(fitW/nw, fitH/nh));
      img.style.width = Math.max(1, Math.floor(nw*scale)) + 'px';
      img.style.height = Math.max(1, Math.floor(nh*scale)) + 'px';
    }
  }
  const size=$('[data-act="practice-size"]');
  if(size){
    size.textContent=p.originalSize?'Fit':'1:1';
    size.title=(p.originalSize?pt('fit_size'):pt('original_size'))+(nw&&nh?' · '+nw+' × '+nh+' px':'');
    size.setAttribute('aria-label', size.title);
  }
  const mirror=$('[data-act="practice-mirror"]');
  if(mirror){mirror.classList.toggle('on',!!p.mirror);mirror.setAttribute('aria-pressed',p.mirror?'true':'false');}
}

function practiceCalendarHtml() {
  const p=practiceState(), month=new Date(p.month || new Date()), y=month.getFullYear(), m=month.getMonth();
  const first=new Date(y,m,1), start=new Date(y,m,1-first.getDay()), days=[];
  const labels = UL()==='ru'?['Вс','Пн','Вт','Ср','Чт','Пт','Сб']:(UL()==='zh'?['日','一','二','三','四','五','六']:['Su','Mo','Tu','We','Th','Fr','Sa']);
  for(let i=0;i<42;i++){const d=new Date(start);d.setDate(start.getDate()+i);days.push(d);}
  const names = new Intl.DateTimeFormat(UL()==='zh'?'zh-CN':(UL()==='ru'?'ru-RU':'en-US'),{month:'long',year:'numeric'}).format(month);
  const byDay={}; (p.tasks||[]).forEach(task=>{ const k=taskCalendarDay(task); if(k)(byDay[k]=byDay[k]||[]).push(task); });
  return '<div class="practice-calendar-head"><button class="ibtn" data-act="practice-month-prev">'+ic('chevronLeft',17)+'</button><b>'+esc(names)+'</b><button class="ibtn" data-act="practice-month-next">'+ic('chevronRight',17)+'</button><button class="btn sm" data-act="practice-today">'+esc(pt('today'))+'</button></div>'+
    '<div class="practice-calendar-grid">'+labels.map(x=>'<div class="practice-weekday">'+x+'</div>').join('')+days.map(d=>{const key=dateKey(d),list=byDay[key]||[],isCurrent=d.getMonth()===m,isSelected=key===p.selectedDay,isToday=key===dateKey(new Date());return '<button class="practice-day'+(!isCurrent?' other':'')+(isSelected?' selected':'')+(isToday?' today':'')+'" data-act="practice-select-day" data-day="'+key+'"><span>'+d.getDate()+'</span>'+(list.length?'<i class="practice-dots">'+list.slice(0,3).map(t=>'<em class="'+(t.status==='done'?'done':(t.status==='active'?'active':''))+'"></em>').join('')+'</i>':'')+'</button>';}).join('')+'</div>'+ 
    '<div class="practice-calendar-legend"><span><i></i>'+esc(pt('planned'))+'</span><span><i class="done"></i>'+esc(pt('done'))+'</span></div><div class="muted practice-calendar-hint">'+esc(pt('calendar_hint'))+'</div>';
}

function practiceTaskCardHtml(task) {
  const refs=(task.references||[]).slice(0,4);
  const scheduled=task.scheduled_at?new Intl.DateTimeFormat(UL()==='zh'?'zh-CN':(UL()==='ru'?'ru-RU':'en-US'),{dateStyle:'medium',timeStyle:'short'}).format(new Date(task.scheduled_at)):'';
  const status=task.status;
  const filters=[task.book_title,task.filter_tag?'#'+task.filter_tag:''].filter(Boolean).join(' · ');
  return '<article class="practice-task-card"><div class="practice-task-top"><div><b>'+esc(practiceTaskTitle(task))+'</b><div class="muted">'+esc(scheduled)+' · '+task.rounds+' × '+task.duration_sec+esc(pt('seconds'))+'</div>'+(filters?'<div class="muted">'+esc(filters)+'</div>':'')+'</div><span class="practice-status '+esc(status)+'">'+esc(practiceStatus(status))+'</span></div>'+
    (task.needs_rebuild?'<div class="practice-task-warn">'+ic('alert',13)+' <span>'+esc(pt('missing_refs').replace('{0}',task.missing_count))+'</span></div>':'')+
    (refs.length?'<div class="practice-task-thumbs">'+refs.map(r=>'<img src="'+esc('/thumb/'+r.id+'?s=240')+'" alt="">').join('')+'</div>':'')+
    '<div class="practice-task-bottom">'+(task.status==='planned'?'<button class="btn sm primary" data-act="practice-start" data-id="'+task.id+'">'+ic('play',13)+' '+esc(pt('start'))+'</button>':'')+
    (task.needs_rebuild?'<button class="btn sm" data-act="practice-rebuild" data-id="'+task.id+'">'+esc(pt('rebuild'))+'</button>':'')+
    (task.status!=='active'?'<button class="ibtn danger" data-act="practice-delete" data-id="'+task.id+'" title="'+esc(pt('remove'))+'">'+ic('trash',15)+'</button>':'')+
    (task.status==='done'?'<span class="muted">'+esc(pt('tracked_active'))+': '+formatTracked(task.active_seconds||0)+'</span>':'')+'</div></article>';
}

function practiceDayTasksHtml() {
  const p=practiceState(), selected=p.selectedDay || dateKey(new Date());
  const tasks=(p.tasks||[]).filter(t=>taskCalendarDay(t)===selected).sort((a,b)=>new Date(a.scheduled_at)-new Date(b.scheduled_at));
  if(!tasks.length) return '<div class="muted practice-empty-day">'+esc(pt('no_tasks'))+'</div>';
  return '<div class="practice-task-list">'+tasks.map(practiceTaskCardHtml).join('')+'</div>';
}

function updatePracticeTimerDisplay() {
  const p=practiceState(); if(!p.active)return;
  const {task,session}=p.active;
  const elapsed=Math.max(0,Math.floor((Date.now()-p.clockStarted)/1000));
  const total=task.duration_sec*task.rounds;
  const round=Math.min(task.rounds,Math.floor(elapsed/task.duration_sec)+1);
  const remaining=Math.max(0,task.duration_sec-(elapsed%task.duration_sec));
  const c=$('#practice-countdown'), pr=$('#practice-progress'), el=$('#practice-elapsed'), roundEl=$('#practice-round');
  if(c)c.textContent=formatClock(remaining);
  if(pr)pr.style.width=Math.min(100,elapsed/total*100)+'%';
  if(el)el.textContent=formatTracked(elapsed);
  if(roundEl)roundEl.textContent=round+' / '+task.rounds;
  const monitor=$('#practice-monitor-state'); if(monitor)monitor.textContent=practiceMonitorText(p.monitor);
  if(round!==p.lastRound){p.lastRound=round;if(S.tab==='practice')renderPracticeView();}
  if(elapsed>=total && !p.finishing) finishPractice(true);
}

function startPracticeTicker() {
  const p=practiceState(); if(p.timer)clearInterval(p.timer);
  p.heartbeatAt=0;
  p.timer=setInterval(async()=>{
    updatePracticeTimerDisplay();
    if(p.active && Date.now()-p.heartbeatAt>=5000){
      p.heartbeatAt=Date.now();
      try{
        const task=p.active.task;
        const elapsed=Math.max(0,Math.floor((Date.now()-p.clockStarted)/1000));
        const round=Math.min(task.rounds,Math.floor(elapsed/task.duration_sec)+1);
        const d=await post('practice/sessions/'+p.active.session.id+'/heartbeat',{current_round:round,elapsed_seconds:elapsed});
        p.monitor=d.monitor||{};
        const at=$('#practice-active-time'); if(at)at.textContent=formatTracked(d.active_seconds||0);
        const mt=$('#practice-monitor-state'); if(mt)mt.textContent=practiceMonitorText(p.monitor);
        p.active.session.active_seconds=d.active_seconds||0;
      }catch(e){ /* an ended session is reconciled on the next view load */ }
    }
  },500);
}
function stopPracticeTicker(){const p=practiceState();if(p.timer){clearInterval(p.timer);p.timer=null;}}

async function finishPractice(completed) {
  const p=practiceState(); if(!p.active || p.finishing)return;
  p.finishing=true; stopPracticeTicker();
  try{const task=p.active.task;const elapsed=Math.max(0,Math.floor((Date.now()-p.clockStarted)/1000));const round=Math.min(task.rounds,Math.floor(elapsed/task.duration_sec)+1);await post('practice/sessions/'+p.active.session.id+'/heartbeat',{current_round:round,elapsed_seconds:elapsed});await post('practice/sessions/'+p.active.session.id+'/finish',{completed:!!completed});}
  catch(e){toast(practiceErrorText(e.message),'err');p.finishing=false;startPracticeTicker();return;}
  p.active=null;p.finishing=false;p.lastRound=0;
  await loadPractice();if(S.tab==='practice')renderPracticeView();
  toast(completed?pt('task_done'):pt('task_cancelled'));
}

async function practiceAct(action, el) {
  const p=practiceState();
  if(action==='practice-create' || action==='practice-week'){
    if(p.busy)return true;p.busy=true;
    const mode=$('#pr_mode')?.value||'random_topic';
    const localDate=$('#pr_schedule')?.value||p.scheduleValue||dateInputValue(new Date());
    let baseDate; try { baseDate=parseLocalDateTime(localDate); } catch(e) { p.busy=false; toast(e.message,'err'); return true; }
    const appChoice=$('#pr_app')?.value||'krita.exe';
    const selectedApp=appChoice==='custom'?($('#pr_app_custom')?.value||'').trim():appChoice;
    if(!selectedApp){p.busy=false;toast(pt('err_app'),'err');return true;}
    const basePayload={mode,topic:$('#pr_topic')?.value||'',subject:$('#pr_subject')?.value||'',filter_tag:$('#pr_tag')?.value||'',book_id:$('#pr_book')?.value||null,duration_sec:+($('#pr_duration')?.value||60),rounds:+($('#pr_rounds')?.value||10),app_exe:selectedApp,scheduled_day:localDate.slice(0,10)};
    try{
      if(action==='practice-create'){
        const d=await post('practice/tasks',Object.assign({},basePayload,{scheduled_at:baseDate.toISOString()}));
        p.tasks.unshift(d.task);p.selectedDay=taskCalendarDay(d.task)||localDate.slice(0,10);p.month=dateFromKey(p.selectedDay);p.scheduleValue=localDate;renderPracticeView();toast(pt('task_saved'));
        if(d.task.rounds<basePayload.rounds)toast(pt('shortened'),'warn');
      } else {
        if(baseDate.getTime()<Date.now())baseDate.setDate(baseDate.getDate()+1);
        let count=0, first=null;
        for(let i=0;i<7;i++){
          const slot=new Date(baseDate);slot.setDate(baseDate.getDate()+i);
          const d=await post('practice/tasks',Object.assign({},basePayload,{scheduled_at:slot.toISOString(),scheduled_day:dateKey(slot)}));
          p.tasks.unshift(d.task);count++;if(!first)first=d.task;
        }
        if(first){p.selectedDay=taskCalendarDay(first)||dateKey(baseDate);p.month=dateFromKey(p.selectedDay);p.scheduleValue=dateInputValue(baseDate);}
        renderPracticeView();toast(pt('week_created').replace('{0}',count));
      }
    }catch(e){renderPracticeView();toast(practiceErrorText(e.message),'err');}finally{p.busy=false;}
    return true;
  }
  if(action==='practice-rebuild'){
    const id=+el.dataset.id;
    try{await post('practice/tasks/'+id+'/rebuild',{});await loadPractice();renderPracticeView();toast(pt('task_rebuilt'));}catch(e){toast(practiceErrorText(e.message),'err');}return true;
  }
  if(action==='practice-start'){
    if(p.active){toast(pt('active_exists'),'err');return true;}
    const startTask=(p.tasks||[]).find(x=>x.id===+el.dataset.id);
    if(startTask&&startTask.missing_count>0){
      const left=(startTask.references||[]).length;
      if(!left){toast(pt('err_no_refs_left'),'err');return true;}
      if(!await confirmDialog(pt('start'),pt('start_missing_confirm').replace('{0}',left).replace('{1}',startTask.image_ids.length),pt('start')))return true;
    }
    try{
      const d=await post('practice/tasks/'+(+el.dataset.id)+'/start',{});
      await loadPractice();
      if(p.active){p.clockStarted=Date.now()-(p.active.session.elapsed_seconds||0)*1000;p.lastRound=1;startPracticeTicker();renderPracticeView();toast(pt('task_started'));}
    }catch(e){toast(practiceErrorText(e.message),'err');}return true;
  }
  if(action==='practice-finish'){await finishPractice(true);return true;}
  if(action==='practice-stop'){await finishPractice(false);return true;}
  if(action==='practice-theme'){const next=S.cfg.theme==='light'?'dark':'light';await saveCfg({theme:next});applyTheme();const b=el;b.innerHTML=ic(next==='light'?'moon':'sun',18);b.title=next==='light'?pt('theme_dark'):pt('theme_light');return true;}
  if(action==='practice-mirror'){p.mirror=!p.mirror;applyPracticeFocusImage();return true;}
  if(action==='practice-rotate'){p.rotation=((p.rotation||0)+90)%360;applyPracticeFocusImage();return true;}
  if(action==='practice-size'){p.originalSize=!p.originalSize;applyPracticeFocusImage();return true;}
  if(action==='practice-next'){
    if(p.active){const task=p.active.task;const elapsed=Math.max(0,Math.floor((Date.now()-p.clockStarted)/1000));const next=(Math.floor(elapsed/task.duration_sec)+1)*task.duration_sec;p.clockStarted=Date.now()-next*1000;p.lastRound=0;updatePracticeTimerDisplay();}return true;
  }
  if(action==='practice-month-prev'){p.month=new Date(p.month.getFullYear(),p.month.getMonth()-1,1);renderPracticeView();return true;}
  if(action==='practice-month-next'){p.month=new Date(p.month.getFullYear(),p.month.getMonth()+1,1);renderPracticeView();return true;}
  if(action==='practice-today'){const now=new Date();p.month=new Date(now.getFullYear(),now.getMonth(),1);p.selectedDay=dateKey(now);p.scheduleValue=dateTimeForDay(p.selectedDay,p.scheduleValue||dateInputValue(now));renderPracticeView();return true;}
  if(action==='practice-select-day'){const key=String(el.dataset.day||'');const picked=dateFromKey(key);if(/^\d{4}-\d{2}-\d{2}$/.test(key)&&dateKey(picked)===key){p.selectedDay=key;p.month=new Date(picked.getFullYear(),picked.getMonth(),1);p.scheduleValue=dateTimeForDay(key,p.scheduleValue);}renderPracticeView();return true;}
  if(action==='practice-delete'){
    const id=+el.dataset.id;if(!await confirmDialog(pt('remove'),pt('delete_confirm'),pt('remove'),true))return true;
    try{await api('practice/tasks/'+id,'DELETE');p.tasks=p.tasks.filter(t=>t.id!==id);renderPracticeView();toast(pt('task_deleted'));}catch(e){toast(practiceErrorText(e.message),'err');}return true;
  }
  return false;
}

document.addEventListener('change', e=>{
  const tg=e.target;
  const formIds={pr_mode:'mode',pr_topic:'topic',pr_subject:'subject',pr_book:'book_id',pr_tag:'filter_tag',pr_duration:'duration_sec',pr_rounds:'rounds',pr_app:'app_exe',pr_app_custom:'app_custom'};
  if(formIds[tg.id]){const p=practiceState();p.form=p.form||{};p.form[formIds[tg.id]]=tg.value;}
  if(tg.id==='pr_mode'){
    const wrap=$('#pr_topic_wrap');if(wrap)wrap.style.display=tg.value==='topic'?'flex':'none';
  }
  if(tg.id==='pr_schedule' && tg.value){const p=practiceState();p.scheduleValue=tg.value;p.selectedDay=tg.value.slice(0,10);p.month=dateFromKey(p.selectedDay);renderPracticeView();}
  if(tg.id==='pr_app'){
    const custom=$('#pr_app_custom');if(custom)custom.disabled=tg.value!=='custom';
  }
});
