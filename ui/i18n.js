'use strict';
/* Тексты интерфейса: русский, английский, китайский. Названия категорий (теги) берутся из таксономии:
   в русском — по-русски, в английском — по-английски, в китайском — по-китайски. */
const I18N = {
ru: {tab_board:'Доска референсов',
add_tag:'Добавить тег…', add_tag_bulk:'Тег для всех выбранных…', advanced:'Дополнительно', all_books:'Все книги', all_items:'Все изображения',
an_all_domains:'Все области', an_below:'Только неуверенные (ниже)', an_below_hint:'Например 0.5: перепроверить только картинки, где уверенность ниже 0.5.',
an_domain:'Ограничить областью', an_hint:'Новые картинки размечаются всегда. Остальное — по желанию. Исправленное вручную модель не трогает.',
an_new:'Новые и неразмеченные', an_only_usable:'Только годные как референс', an_reanalyze:'Переразметить всё заново', analysis_level:'Уровень анализа',
analyze_book:'Разметить / доразметить…', analyze_title:'Разметка моделью', book:'Книга', book_deleted:'Книга удалена (картинок: {0})', book_hint:'О чём книга',
book_hint_hint:'Одна фраза — модель лучше поймёт контекст.', book_hint_ph:'например: акварельный пейзаж для начинающих', book_title:'Название книги',
browse:'Выбрать файл…', bulk_hint:'Изменения применяются ко всем выбранным.', bw_only:'Ч/б', bye:'Prism Practice закрыт. Можно закрыть это окно.',
cancel:'Отмена', caption:'Подпись', change_file:'Выбрать другой файл', choose_lang:'Укажите язык перевода', choose_pdf_first:'Сначала выберите PDF-файл',
choose_what:'Выберите, что переводить', classification:'Разметка', clear_filters:'Сбросить фильтры', clear_finished:'Очистить завершённые', close:'Закрыть',
color:'Цвет', color_only:'Цветные', confidence:'Уверенность', copied:'Скопировано', copy_text:'Копировать текст', create:'Создать', create_notes:'Создать конспекты',
default_level:'Уровень анализа по умолчанию', default_level_hint:'Быстрый — только категории; средний — плюс описание и заметка из книги; полный — максимум деталей.',
delete:'Удалить', delete_book:'Удалить книгу', delete_book_q:'Книга «{0}» будет удалена из библиотеки вместе с картинками ({1}), разметкой, переводами и конспектами. PDF-файл останется на диске.',
delete_collection:'Удалить подборку', delete_collection_q:'Подборка «{0}» будет удалена. Картинки останутся в библиотеке.', description:'Описание', deselect:'Снять выделение',
details:'Сведения', diff_n:'Сложность {0}', difficulty:'Сложность', drop_pdf:'Перетащите PDF сюда', drop_to_import:'Отпустите, чтобы импортировать',
drop_to_import_s:'PDF-книга будет добавлена в библиотеку', embed_hint:'Нужна только для поиска по смыслу.', embed_model:'Модель эмбеддингов', embed_none:'Не использовать',
emotions:'Эмоции лица', export_report:'HTML-отчёт для обмена', f_book:'Книга', f_col:'Подборка', favorite:'В избранное', favorites:'Избранное',
font_auto:'подобрать автоматически', font_file:'Файл шрифта для перевода на картинке', font_for:'Шрифт: {0}',
font_none_warn:'Не найден ни один подходящий шрифт — вписать перевод в картинку не получится. Укажите файл шрифта в настройках (например, C:\\Windows\\Fonts\\arial.ttf).',
fonts_status:'Шрифты', from_book:'В книге', import:'Импорт', import_mode:'Какие картинки брать', import_pdf:'Импорт PDF', in_favorites:'В избранном',
insp_hint:'Выберите картинку, чтобы увидеть и изменить её свойства. Ctrl/Shift — выбрать несколько.', inspector:'Панель свойств', instruction:'На что обратить внимание',
items_n:'Изображений: {0}', job_cancelled:'Остановлено', job_done:'Готово', job_failed:'Ошибка', job_started:'Задача запущена', kind:'Тип', layout:'Раскладка',
level_none:'Без анализа', level_fast:'Быстро', level_medium:'Средне', level_full:'Полный',
level_hint_none:'Только вырезать картинки и подписи — без модели. Разметить можно позже.',
level_hint_fast:'Только категории (предмет, тема, эмоции, тип). Самый быстрый — для первого прохода по большой книге.',
level_hint_medium:'Плюс техника, сложность, короткое описание и заметка «в книге». Хороший баланс.',
level_hint_full:'Подробное описание и «на что смотреть». Медленнее всего — для нужных разделов.',
library_folder:'Папка библиотеки', lm_checking:'Проверка…', lm_connected:'Подключено. Моделей в LM Studio: {0}.', lm_off:'LM Studio не подключена', lm_unavailable:'Не удалось подключиться к LM Studio по адресу {0}. Откройте Developer, нажмите Start Server и загрузите модель.', lm_service_error:'LM Studio вернула ошибку: {0}', lm_unknown_error:'Не удалось проверить LM Studio: {0}',
lm_tips:'В LM Studio загрузите vision-модель (понимающую картинки), на вкладке Developer нажмите Start Server. Для скорости включите параллельные запросы у модели и поставьте Context Length 8192 и больше.',
lm_url:'Адрес LM Studio', lm_warn:'LM Studio не подключена — анализ моделью не запустится. Импорт без анализа работает.', log:'Журнал',
lvl1:'быстро', lvl2:'средне', lvl3:'полно', mark_unusable:'Не годится как референс', mark_usable:'Годится как референс', medium:'Техника', missing:'не найден',
mode_auto:'Авто: иллюстрации, сканы — страницами', mode_figures:'Только иллюстрации', mode_pages:'Каждая страница целиком', model:'Модель',
model_auto:'Автоматически (загруженная vision-модель)', model_hint:'Для разметки нужна vision-модель.', my_note:'Моя заметка', my_note_ph:'Что важно запомнить об этой картинке…',
name:'Название', needs_review:'На проверку', new_collection:'Новая подборка', no_books:'В библиотеке пока нет книг', no_collections:'Подборок пока нет',
no_emotions:'Эмоции появятся после анализа лиц', no_tasks:'Задач пока нет', no_vector:'Не искать векторные рисунки', not_found:'не найден',
notes_all_subjects:'Все предметы', notes_book:'Конспекты по книге…', notes_chapter:'Или глава по названию', notes_chapter_hint:'Часть названия раздела. Можно несколько через запятую.',
notes_chapter_ph:'например: Нос, Рот', notes_chars:'Объём текста за запрос', notes_chars_hint:'Знаков. Пусто — по длине контекста модели. Чем больше контекст, тем больше глава берётся целиком.',
notes_chars_ph:'авто', notes_check:'Проверьте в своём рисунке', notes_choose:'Выберите предметы или темы (или укажите главу)',
notes_empty_d:'Конспект — это краткий пересказ главы книги о выбранной части тела или теме: главное, частые ошибки и вопросы для самопроверки, со ссылками на страницы и иллюстрации.',
notes_empty_t:'Конспектов пока нет', notes_find:'Найти предмет или тему…', notes_imgs:'Иллюстрации, на которые опирается конспект',
notes_intro:'Модель прочитает главу книги по выбранной теме целиком (если она помещается в контекст) и выпишет главное со ссылками на страницы. Нужен текстовый слой в PDF или предварительно переведённые страницы.',
notes_lang:'Язык конспекта', notes_mistakes:'Частые ошибки', notes_pick:'О чём конспект', notes_points:'Что запомнить', notes_refresh:'Пересоздать уже готовые',
notes_title:'Создать конспекты', nothing_found:'Ничего не найдено', nothing_found_hint:'Попробуйте изменить запрос или сбросить фильтры.',
ocr_auto:'Авто (лучший из установленных)', ocr_tesseract:'Tesseract', ocr_easyocr:'EasyOCR', ocr_rapidocr:'RapidOCR', ocr_vlm:'Встроенный поиск + vision-модель',
ocr_engine:'Чем находить текст на картинке', ocr_lang:'Язык текста на странице', ocr_lang_hint:'Для OCR: коды через запятую, например ko,en или ja,en.',
ocr_none_warn:'OCR-движки не найдены — текст на картинках будет читать vision-модель (медленнее и хуже на мелком шрифте). Для корейского и японского поставьте Tesseract: Настройки → OCR и шрифты.',
ocr_status:'OCR-движки', ocr_install_title:'Установка OCR в папку программы', ocr_install_intro:'Сначала запустите PrismPractice.bat — он создаст локальное окружение .venv и установит основные зависимости. Затем откройте CMD в папке Prism Practice и выполните команду:', ocr_install_note:'Эта команда устанавливает EasyOCR, RapidOCR и модуль pytesseract именно в .venv программы. Глобальные установки Python использоваться не будут.', ocr_tesseract_binary:'Важно: для Tesseract нужен отдельный файл tesseract.exe — pip его не устанавливает. Установите Tesseract-OCR (UB Mannheim) с нужными языками или распакуйте портативную версию в Prism Practice/tools/Tesseract-OCR. Программа найдёт её автоматически.', ocr_python_hint:'Для EasyOCR рекомендуется Python 3.12. На Python 3.15 часть зависимостей PyTorch/scikit-image может не иметь готовых сборок. Если .venv уже создана на Python 3.15, удалите папку .venv и запустите PrismPractice.bat заново при установленном Python 3.12.', ocr_missing_package:'Пакет {0} не установлен в локальном окружении программы.', ocr_wrapper_missing:'Не установлен пакет pytesseract в локальном окружении.', ocr_binary_missing:'Не найден tesseract.exe. Установите саму программу Tesseract-OCR или поместите её в tools/Tesseract-OCR.', ocr_languages_missing:'В установке Tesseract нет языковых данных: {0}. Измените компоненты Tesseract-OCR и добавьте эти языки.', ocr_import_failed:'Пакет установлен, но не импортируется: {0}', ocr_init_failed:'Пакет установлен, но тестовый запуск не удался: {0}', ocr_run_failed:'Tesseract не запускается: {0}', only_pdf:'Нужен файл PDF', open_library:'Папка библиотеки', open_notes:'Папка конспектов', open_pdf:'PDF с переводом', open_preview:'Открыть',
open_reader:'Читалка (HTML)', open_settings:'Открыть настройки', open_tasks:'Показать', open_translations:'Папка переводов', or:'или', original:'Оригинал',
other_lang:'Другой язык…', other_lang_ph:'например: Japanese или японский', page:'Страница', page_n:'стр. {0}', page_n_list:'стр. {0}',
pages_empty_d:'Здесь появятся страницы PDF, переведённые на выбранный язык: текстом или прямо на картинке (для сканов и манги).',
pages_empty_t:'Переводов страниц пока нет', pages_need_book:'Для перевода страниц выберите книгу', pages_range:'Страницы', pages_range_hint:'Пусто — вся книга. Для пробы возьмите 1-20.',
pages_range_ph:'например 1-40', palette:'Палитра', platform:'Система', quit:'Выход', quit_q:'Закрыть приложение? Идущие задачи будут остановлены.', ready:'готов',
rename:'Переименовать', rename_book:'Переименовать книгу', rename_collection:'Переименовать подборку', reveal:'Показать в папке', reveal_pdf:'Показать PDF в папке',
save:'Сохранить', saved:'Сохранено', search_ph:'Поиск по подписям, описаниям, тегам…', sec_books:'Книги', sec_collections:'Подборки', sec_color:'Цвет',
sec_diff:'Сложность', sec_emotions:'Эмоции лица', sec_kind:'Тип', sec_library:'Библиотека', sec_medium:'Техника', sec_smart:'Области и предметы', sec_tags:'Теги', sec_topics:'Темы',
see_above:'иллюстрации — выше', selected_n:'Выбрано: {0}', settings:'Настройки', show_images:'Показать картинки в библиотеке', show_titles:'Показывать подписи под картинками',
size:'Размер', sort:'Порядок', sort_page:'По порядку в книге', sort_new:'Сначала новые', sort_rate:'По рейтингу', sort_fav:'Избранное сверху', sort_conf:'Сомнительные сверху', sort_name:'По названию',
src_blank:'пустая', src_dup:'дубль', src_heuristic:'по словам', src_llm:'модель', src_manual:'вручную', src_read:'чтение с картинки', src_render:'текст на картинке', src_rule:'правило',
src_skip:'пропущена', src_text:'текст', st_general:'Основные', st_ocr:'OCR и шрифты', st_system:'Система', st_queued:'в очереди', st_running:'идёт', st_done:'готово', st_error:'ошибка',
st_cancelled:'остановлено', start:'Запустить', stat_books:'книг', stat_images:'изображений', stat_usable:'годятся как референс',
step1_t:'Импортируйте PDF', step1_d:'Перетащите книгу в окно или нажмите «Импорт». Иллюстрации вырезаются автоматически.',
step2_t:'Разметка моделью', step2_d:'Локальная модель из LM Studio определит предмет, тему, эмоции, цвет и добавит заметку из книги.',
step3_t:'Изучайте', step3_d:'Фильтры, подборки, конспекты по главам и перевод страниц прямо на картинках.', stop:'Остановить', subject:'Предмет',
tab_library:'Библиотека', tab_notes:'Конспекты', tab_pages:'Переводы страниц', tags:'Теги', target_lang:'Язык перевода', target_lang_hint:'Любой язык: выберите из списка или укажите свой.',
tasks:'Задачи', tess_howto:'Tesseract — отдельная программа для Windows, а pytesseract — только Python-модуль для связи с ней. Установите Tesseract-OCR (сборка UB Mannheim) и выберите нужные языки; путь к tesseract.exe будет найден автоматически, в том числе в папке Prism Practice/tools/Tesseract-OCR.',
test_conn:'Проверить', text_lang:'Язык описаний и конспектов', text_lang_hint:'На этом языке модель пишет описания, подсказки и конспекты.', theme:'Тема', theme_dark:'Тёмная', theme_light:'Светлая',
thumb_size:'Размер превью', tk_missing:'нет (файлы выбираются через окно браузера)', topic:'Тема', tp_hint:'Только для страниц. Для пробы 1-10.', tr_mode:'Как переводить страницы',
tr_refresh:'Перевести заново уже переведённое', translate_book:'Перевести…', translate_note:'Перевести конспект', translate_pages_btn:'Перевести страницы',
translate_title:'Перевод через модель', translate_what:'Что переводить', translation:'Перевод',
trm_auto:'Авто: текст — текстом, картинки — на самой картинке', trm_text:'Только текстовый слой', trm_render:'Всегда менять текст на картинке', trm_read:'Только прочитать и перевести (картинка не меняется)',
tw_pages:'Страницы PDF', tw_cards:'Тексты карточек', tw_notes:'Конспекты',
tw_hint:'Страницы — прямо на картинках или текстом; тексты карточек и конспекты — чтобы интерфейс на этом языке показывал и сами описания.',
ui_language:'Язык интерфейса', unfavorite:'Убрать из избранного', unusable:'Не годится как референс', upload_failed:'Не удалось загрузить файл', uploading:'Загрузка файла…',
usable:'Годится как референс', welcome_text:'Превратите PDF-книги по рисованию в библиотеку референсов: картинки, теги, цвета, эмоции, конспекты и перевод.',

delete_image:'Удалить изображение', delete_images:'Удалить изображения', delete_image_q:'Удалить это изображение из библиотеки? Файл будет удалён с диска.', delete_images_q:'Удалить выбранные изображения ({0}) из библиотеки? Файлы будут удалены с диска.', images_deleted:'Удалено изображений: {0}', bulk_limit_warn:'Обработано {0} из {1}: за один раз — не больше {2} картинок. Повторите действие для остальных.', bulk_limit_delete_note:'За один раз удаляется не более {0} картинок — остальные останутся выбранными.',
resume_book:'Продолжить импорт и анализ', translate_cards_after_import:'Переводить подписи и описания после импорта', translate_cards_after_import_hint:'Автоматически перевести поля карточек (например, «В книге» и «На что обратить внимание») на язык интерфейса. Требуется подключённая языковая модель.',
note_delete:'Удалить конспект', note_delete_q:'Удалить конспект «{0}» для книги «{1}» вместе со всеми его языковыми версиями?', note_deleted:'Конспект удалён',
ocr_recheck:'Проверить OCR сейчас', ocr_checking:'Проверка OCR…', about:'О программе', about_developer:'Разработчик логики и тестировщик', about_development:'Разработка и код', about_contact:'Контакт', about_website:'Сайт', about_description:'Описание', about_license:'Лицензия', python_executable:'Интерпретатор Python', about_edit_hint:'.', version:'Версия',
welcome_title:'Добро пожаловать в Prism Practice', what_to_do:'Что сделать', workers:'Параллельных запросов', workers_hint:'2–4 ускоряют работу, если в LM Studio включены параллельные предсказания.',
},
en: {tab_board:'Reference Board',
add_tag:'Add a tag…', add_tag_bulk:'Tag for all selected…', advanced:'Advanced', all_books:'All books', all_items:'All images',
an_all_domains:'All domains', an_below:'Only uncertain (below)', an_below_hint:'E.g. 0.5: re-check only images with confidence below 0.5.',
an_domain:'Limit to a domain', an_hint:'New images are always analyzed. Options below are optional. Manually corrected items are never overwritten.',
an_new:'New and unanalyzed', an_only_usable:'Only usable references', an_reanalyze:'Re-analyze everything', analysis_level:'Analysis level',
analyze_book:'Analyze / upgrade…', analyze_title:'Analyze with the model', book:'Book', book_deleted:'Book deleted ({0} images)', book_hint:'What the book is about',
book_hint_hint:'One sentence — helps the model understand the context.', book_hint_ph:'e.g. watercolor landscape for beginners', book_title:'Book title',
browse:'Choose file…', bulk_hint:'Changes apply to all selected items.', bw_only:'B/W', bye:'Prism Practice has quit. You can close this window.',
cancel:'Cancel', caption:'Caption', change_file:'Choose another file', choose_lang:'Choose the target language', choose_pdf_first:'Choose a PDF file first',
choose_what:'Choose what to translate', classification:'Classification', clear_filters:'Clear filters', clear_finished:'Clear finished', close:'Close',
color:'Color', color_only:'Color', confidence:'Confidence', copied:'Copied', copy_text:'Copy text', create:'Create', create_notes:'Create notes',
default_level:'Default analysis level', default_level_hint:'Fast: categories only; medium: plus description and a book note; full: maximum detail.',
delete:'Delete', delete_book:'Delete book', delete_book_q:'The book “{0}” will be removed from the library together with its images ({1}), tags, translations and notes. The PDF file stays on disk.',
delete_collection:'Delete collection', delete_collection_q:'The collection “{0}” will be deleted. Images stay in the library.', description:'Description', deselect:'Deselect',
details:'Details', diff_n:'Difficulty {0}', difficulty:'Difficulty', drop_pdf:'Drop a PDF here', drop_to_import:'Drop to import',
drop_to_import_s:'The PDF book will be added to the library', embed_hint:'Only needed for semantic search.', embed_model:'Embedding model', embed_none:'Not used',
emotions:'Facial expressions', export_report:'Export HTML report', f_book:'Book', f_col:'Collection', favorite:'Favorite', favorites:'Favorites',
font_auto:'detect automatically', font_file:'Font for text on translated images', font_for:'Font: {0}',
font_none_warn:'No suitable font found — text cannot be placed on images. Set a font file in Settings (e.g. C:\\Windows\\Fonts\\arial.ttf).',
fonts_status:'Fonts', from_book:'From the book', import:'Import', import_mode:'What to extract', import_pdf:'Import PDF', in_favorites:'Favorited',
insp_hint:'Select an image to view and edit its properties. Ctrl/Shift to select several.', inspector:'Inspector', instruction:'What to look at',
items_n:'{0} items', job_cancelled:'Stopped', job_done:'Done', job_failed:'Failed', job_started:'Task started', kind:'Type', layout:'Layout',
level_none:'No analysis', level_fast:'Fast', level_medium:'Medium', level_full:'Full',
level_hint_none:'Only extract images and captions — no model. You can analyze later.',
level_hint_fast:'Categories only (subject, topic, expressions, type). Fastest — good for a first pass over a big book.',
level_hint_medium:'Adds medium, difficulty, a short description and a “from the book” note. A good balance.',
level_hint_full:'Detailed description and “what to look at”. Slowest — use it for the sections you need.',
library_folder:'Library folder', lm_checking:'Checking…', lm_connected:'Connected. Models in LM Studio: {0}.', lm_off:'LM Studio not connected', lm_unavailable:'Could not connect to LM Studio at {0}. Open Developer, press Start Server and load a model.', lm_service_error:'LM Studio returned an error: {0}', lm_unknown_error:'Could not check LM Studio: {0}',
lm_tips:'In LM Studio load a vision model (one that understands images) and press Start Server on the Developer tab. For speed enable parallel requests for the model and set Context Length to 8192 or more.',
lm_url:'LM Studio address', lm_warn:'LM Studio is not connected — model analysis will not run. Import without analysis still works.', log:'Log',
lvl1:'fast', lvl2:'medium', lvl3:'full', mark_unusable:'Mark as not usable', mark_usable:'Mark as usable', medium:'Medium', missing:'missing',
mode_auto:'Auto: illustrations, scans as pages', mode_figures:'Illustrations only', mode_pages:'Every page as a whole', model:'Model',
model_auto:'Automatic (loaded vision model)', model_hint:'A vision model is required for analysis.', my_note:'My note', my_note_ph:'What to remember about this image…',
name:'Name', needs_review:'Needs review', new_collection:'New collection', no_books:'No books in the library yet', no_collections:'No collections yet',
no_emotions:'Expressions appear after faces are analyzed', no_tasks:'No tasks yet', no_vector:'Do not look for vector drawings', not_found:'not found',
notes_all_subjects:'All subjects', notes_book:'Create notes for this book…', notes_chapter:'Or a chapter by title', notes_chapter_hint:'Part of a section title. Several separated by commas.',
notes_chapter_ph:'e.g. Nose, Mouth', notes_chars:'Text size per request', notes_chars_hint:'Characters. Empty — based on the model context. The larger the context, the more of a chapter is taken whole.',
notes_chars_ph:'auto', notes_check:'Check in your drawing', notes_choose:'Pick subjects or topics (or enter a chapter)',
notes_empty_d:'A note is a short summary of the book’s chapter on a chosen body part or topic: key points, common mistakes and self-check questions, linked to pages and illustrations.',
notes_empty_t:'No notes yet', notes_find:'Find a subject or topic…', notes_imgs:'Illustrations the notes are based on',
notes_intro:'The model reads the book’s whole chapter on the chosen topic (if it fits the context) and writes the essentials with page references. Requires a text layer in the PDF or pages translated beforehand.',
notes_lang:'Notes language', notes_mistakes:'Common mistakes', notes_pick:'What the notes are about', notes_points:'Key points', notes_refresh:'Recreate existing notes',
notes_title:'Create notes', nothing_found:'Nothing found', nothing_found_hint:'Try a different query or clear the filters.',
ocr_auto:'Auto (best installed)', ocr_tesseract:'Tesseract', ocr_easyocr:'EasyOCR', ocr_rapidocr:'RapidOCR', ocr_vlm:'Built-in detection + vision model',
ocr_engine:'Text detection engine', ocr_lang:'Language of the text on the page', ocr_lang_hint:'For OCR: codes separated by commas, e.g. ko,en or ja,en.',
ocr_none_warn:'No OCR engine found — the vision model will read text on images (slower and weaker on small fonts). For Korean/Japanese install Tesseract: Settings → OCR & fonts.',
ocr_status:'OCR engines', ocr_install_title:'Install OCR inside the app folder', ocr_install_intro:'Run PrismPractice.bat first. It creates the local .venv environment and installs the app requirements. Then open CMD in the Prism Practice folder and run:', ocr_install_note:'This command installs EasyOCR, RapidOCR and the pytesseract wrapper into the app’s .venv. Packages installed into other Python installations will not be used.', ocr_tesseract_binary:'Important: Tesseract also requires the separate tesseract.exe program; pip cannot install it. Install Tesseract-OCR (UB Mannheim) with the languages you need, or extract a portable copy to Prism Practice/tools/Tesseract-OCR. The app searches there automatically.', ocr_python_hint:'Python 3.12 is recommended for EasyOCR. On Python 3.15, some PyTorch/scikit-image dependencies may not have prebuilt wheels. If .venv was created with Python 3.15, delete the .venv folder and run PrismPractice.bat again with Python 3.12 installed.', ocr_missing_package:'Package {0} is not installed in the app’s local environment.', ocr_wrapper_missing:'The pytesseract package is not installed in the local environment.', ocr_binary_missing:'tesseract.exe was not found. Install Tesseract-OCR or place it in tools/Tesseract-OCR.', ocr_languages_missing:'The Tesseract installation is missing language data: {0}. Modify the Tesseract-OCR components and add these languages.', ocr_import_failed:'The package is installed but cannot be imported: {0}', ocr_init_failed:'The package is installed but its test run failed: {0}', ocr_run_failed:'Tesseract could not start: {0}', only_pdf:'A PDF file is required', open_library:'Library folder', open_notes:'Notes folder', open_pdf:'Translated PDF', open_preview:'Open',
open_reader:'Reader (HTML)', open_settings:'Open settings', open_tasks:'Show', open_translations:'Translations folder', or:'or', original:'Original',
other_lang:'Other language…', other_lang_ph:'e.g. Japanese', page:'Page', page_n:'p. {0}', page_n_list:'p. {0}',
pages_empty_d:'Pages of the PDF translated into the language you choose will appear here — as text or directly on the image (for scans and manga).',
pages_empty_t:'No translated pages yet', pages_need_book:'Choose a book to translate its pages', pages_range:'Pages', pages_range_hint:'Empty — the whole book. Try 1-20 first.',
pages_range_ph:'e.g. 1-40', palette:'Palette', platform:'Platform', quit:'Quit', quit_q:'Quit the app? Running tasks will be stopped.', ready:'ready',
rename:'Rename', rename_book:'Rename book', rename_collection:'Rename collection', reveal:'Show in folder', reveal_pdf:'Show PDF in folder',
save:'Save', saved:'Saved', search_ph:'Search captions, descriptions, tags…', sec_books:'Books', sec_collections:'Collections', sec_color:'Color',
sec_diff:'Difficulty', sec_emotions:'Facial expressions', sec_kind:'Type', sec_library:'Library', sec_medium:'Medium', sec_smart:'Domains & subjects', sec_tags:'Tags', sec_topics:'Topics',
see_above:'illustrations above', selected_n:'{0} selected', settings:'Settings', show_images:'Show images in library', show_titles:'Show titles under thumbnails',
size:'Size', sort:'Sort', sort_page:'Book order', sort_new:'Newest first', sort_rate:'By rating', sort_fav:'Favorites first', sort_conf:'Low confidence first', sort_name:'By title',
src_blank:'blank', src_dup:'duplicate', src_heuristic:'keyword guess', src_llm:'model', src_manual:'manual', src_read:'read from image', src_render:'text on image', src_rule:'rule',
src_skip:'skipped', src_text:'text', st_general:'General', st_ocr:'OCR & fonts', st_system:'System', st_queued:'queued', st_running:'running', st_done:'done', st_error:'error',
st_cancelled:'stopped', start:'Start', stat_books:'books', stat_images:'images', stat_usable:'usable references',
step1_t:'Import a PDF', step1_d:'Drag a book into the window or press Import. Illustrations are extracted automatically.',
step2_t:'Let the model tag it', step2_d:'A local LM Studio model detects subject, topic, expressions, color and adds a note from the book.',
step3_t:'Study', step3_d:'Filters, collections, chapter notes and page translation right on the images.', stop:'Stop', subject:'Subject',
tab_library:'Library', tab_notes:'Notes', tab_pages:'Translated pages', tags:'Tags', target_lang:'Target language', target_lang_hint:'Any language: pick from the list or type your own.',
tasks:'Tasks', tess_howto:'Tesseract is a separate Windows program; pytesseract is only the Python wrapper. Install Tesseract-OCR (UB Mannheim) and select the languages you need. The app finds tesseract.exe automatically, including under Prism Practice/tools/Tesseract-OCR.',
test_conn:'Test', text_lang:'Language of descriptions & notes', text_lang_hint:'The model writes descriptions, hints and notes in this language.', theme:'Theme', theme_dark:'Dark', theme_light:'Light',
thumb_size:'Thumbnail size', tk_missing:'missing (files are picked via the browser)', topic:'Topic', tp_hint:'Pages only. Try 1-10 first.', tr_mode:'How to translate pages',
tr_refresh:'Redo existing translations', translate_book:'Translate…', translate_note:'Translate note', translate_pages_btn:'Translate pages',
translate_title:'Translate with the model', translate_what:'What to translate', translation:'Translation',
trm_auto:'Auto: text as text, images edited in place', trm_text:'Text layer only', trm_render:'Always edit text on the image', trm_read:'Read and translate only (image unchanged)',
tw_pages:'PDF pages', tw_cards:'Card texts', tw_notes:'Notes',
tw_hint:'Pages — on the images or as text; card texts and notes — so the interface in that language also shows the descriptions.',
ui_language:'Interface language', unfavorite:'Remove from favorites', unusable:'Not usable as reference', upload_failed:'Upload failed', uploading:'Uploading…',
usable:'Usable as reference', welcome_text:'Turn drawing PDFs into a reference library: images, tags, colors, expressions, notes and translation.',

delete_image:'Delete image', delete_images:'Delete images', delete_image_q:'Remove this image from the library? Its file will be deleted from disk.', delete_images_q:'Remove the {0} selected images from the library? Their files will be deleted from disk.', images_deleted:'Images deleted: {0}', bulk_limit_warn:'Processed {0} of {1}: at most {2} images at a time. Repeat the action for the rest.', bulk_limit_delete_note:'At most {0} images are deleted at a time — the rest stay selected.',
resume_book:'Resume import and analysis', translate_cards_after_import:'Translate captions and descriptions after import', translate_cards_after_import_hint:'Automatically translate card fields (such as “In the book” and “What to pay attention to”) into the interface language. A language model connection is required.',
note_delete:'Delete note', note_delete_q:'Delete the note “{0}” for “{1}”, including all language versions?', note_deleted:'Note deleted',
ocr_recheck:'Recheck OCR now', ocr_checking:'Checking OCR…', about:'About', about_developer:'Logic developer and tester', about_development:'Development and code', about_contact:'Contact', about_website:'Website', about_description:'Description', about_license:'License', python_executable:'Python interpreter', about_edit_hint:'Edit these details manually in about.py in the Prism Practice folder. Fill in the ABOUT values: developer, development, contact, website, description and license.', version:'Version',
welcome_title:'Welcome to Prism Practice', what_to_do:'What to do', workers:'Parallel requests', workers_hint:'2–4 speeds things up if parallel predictions are enabled in LM Studio.',
},
zh: {tab_board:'参考图板',
add_tag:'添加标签…', add_tag_bulk:'为所选项添加标签…', advanced:'高级选项', all_books:'全部书籍', all_items:'全部图片',
an_all_domains:'全部领域', an_below:'仅低置信度（低于）', an_below_hint:'例如 0.5：只重新检查置信度低于 0.5 的图片。',
an_domain:'限定领域', an_hint:'新图片总会被分析，其余选项可选。手动修正过的内容不会被覆盖。',
an_new:'新图片与未分析图片', an_only_usable:'仅可用作参考的图片', an_reanalyze:'全部重新分析', analysis_level:'分析级别',
analyze_book:'分析 / 升级分析…', analyze_title:'用模型分析', book:'书籍', book_deleted:'已删除书籍（{0} 张图片）', book_hint:'书籍简介',
book_hint_hint:'一句话说明，帮助模型理解上下文。', book_hint_ph:'例如：面向初学者的水彩风景', book_title:'书名',
browse:'选择文件…', bulk_hint:'修改将应用于所有选中项。', bw_only:'黑白', bye:'Prism Practice 已退出，可关闭此窗口。',
cancel:'取消', caption:'图注', change_file:'更换文件', choose_lang:'请选择目标语言', choose_pdf_first:'请先选择 PDF 文件',
choose_what:'请选择要翻译的内容', classification:'分类', clear_filters:'清除筛选', clear_finished:'清除已完成', close:'关闭',
color:'颜色', color_only:'彩色', confidence:'置信度', copied:'已复制', copy_text:'复制文本', create:'创建', create_notes:'生成笔记',
default_level:'默认分析级别', default_level_hint:'快速：仅分类；中等：增加描述和书中说明；完整：最详细。',
delete:'删除', delete_book:'删除书籍', delete_book_q:'书籍《{0}》将从资料库中移除，包括图片（{1} 张）、标签、翻译和笔记。PDF 文件保留在磁盘上。',
delete_collection:'删除收藏集', delete_collection_q:'收藏集“{0}”将被删除，图片仍保留在资料库中。', description:'描述', deselect:'取消选择',
details:'详情', diff_n:'难度 {0}', difficulty:'难度', drop_pdf:'将 PDF 拖到这里', drop_to_import:'松开以导入',
drop_to_import_s:'PDF 书籍将添加到资料库', embed_hint:'仅用于语义搜索。', embed_model:'嵌入模型', embed_none:'不使用',
emotions:'面部表情', export_report:'导出 HTML 报告', f_book:'书籍', f_col:'收藏集', favorite:'收藏', favorites:'收藏夹',
font_auto:'自动选择', font_file:'译文所用字体文件', font_for:'字体：{0}',
font_none_warn:'未找到可用字体，无法把译文写入图片。请在设置中指定字体文件（例如 C:\\Windows\\Fonts\\arial.ttf）。',
fonts_status:'字体', from_book:'书中说明', import:'导入', import_mode:'提取内容', import_pdf:'导入 PDF', in_favorites:'已收藏',
insp_hint:'选择一张图片以查看和编辑其属性。按 Ctrl/Shift 可多选。', inspector:'属性面板', instruction:'观察要点',
items_n:'{0} 张图片', job_cancelled:'已停止', job_done:'已完成', job_failed:'失败', job_started:'任务已开始', kind:'类型', layout:'布局',
level_none:'不分析', level_fast:'快速', level_medium:'中等', level_full:'完整',
level_hint_none:'仅提取图片和图注，不使用模型，之后可再分析。',
level_hint_fast:'仅分类（主体、主题、表情、类型），速度最快，适合先粗略过一遍大部头。',
level_hint_medium:'增加媒介、难度、简短描述和“书中说明”，速度与质量均衡。',
level_hint_full:'详细描述和观察要点，速度最慢，适合重点章节。',
library_folder:'资料库文件夹', lm_checking:'检查中…', lm_connected:'已连接。LM Studio 中的模型数：{0}。', lm_off:'未连接 LM Studio', lm_unavailable:'无法连接到 LM Studio（地址：{0}）。请打开 Developer，点击 Start Server，然后加载模型。', lm_service_error:'LM Studio 返回错误：{0}', lm_unknown_error:'无法检查 LM Studio：{0}',
lm_tips:'在 LM Studio 中加载视觉模型（能理解图片），并在 Developer 页点击 Start Server。为提速，请为模型开启并行请求，并将 Context Length 设为 8192 或更高。',
lm_url:'LM Studio 地址', lm_warn:'未连接 LM Studio，无法使用模型分析；不分析的导入仍可使用。', log:'日志',
lvl1:'快速', lvl2:'中等', lvl3:'完整', mark_unusable:'标记为不可用', mark_usable:'标记为可用', medium:'媒介', missing:'缺失',
mode_auto:'自动：插图，扫描件按页', mode_figures:'仅插图', mode_pages:'每页整页', model:'模型',
model_auto:'自动（已加载的视觉模型）', model_hint:'分析需要视觉模型。', my_note:'我的备注', my_note_ph:'关于这张图片要记住的内容…',
name:'名称', needs_review:'待检查', new_collection:'新建收藏集', no_books:'资料库中还没有书籍', no_collections:'还没有收藏集',
no_emotions:'分析人脸后将显示表情', no_tasks:'暂无任务', no_vector:'不查找矢量图', not_found:'未找到',
notes_all_subjects:'所有主体', notes_book:'为此书生成笔记…', notes_chapter:'或按标题选择章节', notes_chapter_hint:'章节标题的一部分，可用逗号分隔多个。',
notes_chapter_ph:'例如：鼻子，嘴', notes_chars:'单次请求文本量', notes_chars_hint:'字符数。留空则按模型上下文长度。上下文越大，越能整章读取。',
notes_chars_ph:'自动', notes_check:'自检清单', notes_choose:'请选择主体或主题（或填写章节）',
notes_empty_d:'笔记是对书中某个部位或主题章节的简要总结：要点、常见错误和自检问题，并附有页码和插图。',
notes_empty_t:'还没有笔记', notes_find:'查找主体或主题…', notes_imgs:'笔记所依据的插图',
notes_intro:'模型会整章阅读所选主题的内容（若能放入上下文），并附页码写出要点。需要 PDF 含文字层，或先翻译页面。',
notes_lang:'笔记语言', notes_mistakes:'常见错误', notes_pick:'笔记主题', notes_points:'要点', notes_refresh:'重新生成已有笔记',
notes_title:'生成笔记', nothing_found:'没有找到内容', nothing_found_hint:'请尝试更换关键词或清除筛选。',
ocr_auto:'自动（选用已安装的最佳引擎）', ocr_tesseract:'Tesseract', ocr_easyocr:'EasyOCR', ocr_rapidocr:'RapidOCR', ocr_vlm:'内置检测 + 视觉模型',
ocr_engine:'文字识别引擎', ocr_lang:'页面上的文字语言', ocr_lang_hint:'OCR 用：以逗号分隔的语言代码，例如 ko,en 或 ja,en。',
ocr_none_warn:'未找到 OCR 引擎，将由视觉模型读取图片文字（更慢，小字更差）。处理韩文/日文建议安装 Tesseract：设置 → OCR 与字体。',
ocr_status:'OCR 引擎', ocr_install_title:'在程序目录中安装 OCR', ocr_install_intro:'请先运行 PrismPractice.bat。它会创建本地 .venv 环境并安装程序所需依赖。然后在 Prism Practice 文件夹中打开 CMD 并执行：', ocr_install_note:'此命令会将 EasyOCR、RapidOCR 和 pytesseract 模块安装到程序自己的 .venv 中，不会使用其他 Python 环境里的全局安装。', ocr_tesseract_binary:'注意：Tesseract 还需要独立的 tesseract.exe 程序，pip 无法安装它。请安装带有所需语言的 Tesseract-OCR（UB Mannheim），或将便携版解压到 Prism Practice/tools/Tesseract-OCR。程序会自动查找。', ocr_python_hint:'建议使用 Python 3.12 安装 EasyOCR。Python 3.15 上部分 PyTorch/scikit-image 依赖可能没有可用的预编译包。如果 .venv 是使用 Python 3.15 创建的，请删除 .venv 文件夹，并在安装 Python 3.12 后重新运行 PrismPractice.bat。', ocr_missing_package:'程序本地环境中未安装 {0} 软件包。', ocr_wrapper_missing:'本地环境中未安装 pytesseract 软件包。', ocr_binary_missing:'未找到 tesseract.exe。请安装 Tesseract-OCR，或将其放入 tools/Tesseract-OCR。', ocr_languages_missing:'Tesseract 安装中缺少语言数据：{0}。请修改 Tesseract-OCR 安装组件并添加这些语言。', ocr_import_failed:'软件包已安装，但无法导入：{0}', ocr_init_failed:'软件包已安装，但测试启动失败：{0}', ocr_run_failed:'Tesseract 无法启动：{0}', only_pdf:'需要 PDF 文件', open_library:'打开资料库文件夹', open_notes:'笔记文件夹', open_pdf:'译文 PDF', open_preview:'打开',
open_reader:'阅读器 (HTML)', open_settings:'打开设置', open_tasks:'查看', open_translations:'译文文件夹', or:'或', original:'原文',
other_lang:'其他语言…', other_lang_ph:'例如：Japanese', page:'页码', page_n:'第 {0} 页', page_n_list:'第 {0} 页',
pages_empty_d:'这里会显示译成所选语言的 PDF 页面：文字译文，或直接改写在图片上（适用于扫描件和漫画）。',
pages_empty_t:'还没有页面译文', pages_need_book:'翻译页面需要先选择书籍', pages_range:'页码范围', pages_range_hint:'留空表示整本书。建议先试 1-20。',
pages_range_ph:'例如 1-40', palette:'色板', platform:'系统', quit:'退出', quit_q:'退出应用？正在运行的任务将被停止。', ready:'就绪',
rename:'重命名', rename_book:'重命名书籍', rename_collection:'重命名收藏集', reveal:'在文件夹中显示', reveal_pdf:'在文件夹中显示 PDF',
save:'保存', saved:'已保存', search_ph:'搜索图注、描述、标签…', sec_books:'书籍', sec_collections:'收藏集', sec_color:'颜色',
sec_diff:'难度', sec_emotions:'面部表情', sec_kind:'类型', sec_library:'资料库', sec_medium:'媒介', sec_smart:'领域与主体', sec_tags:'标签', sec_topics:'主题',
see_above:'插图见上', selected_n:'已选 {0} 项', settings:'设置', show_images:'在资料库中查看图片', show_titles:'在缩略图下方显示标题',
size:'尺寸', sort:'排序', sort_page:'按书中顺序', sort_new:'最新优先', sort_rate:'按评分', sort_fav:'收藏优先', sort_conf:'低置信度优先', sort_name:'按标题',
src_blank:'空白', src_dup:'重复', src_heuristic:'关键词推测', src_llm:'模型', src_manual:'手动', src_read:'图像识读', src_render:'图中替换', src_rule:'规则',
src_skip:'已跳过', src_text:'文本', st_general:'常规', st_ocr:'OCR 与字体', st_system:'系统', st_queued:'排队中', st_running:'运行中', st_done:'已完成', st_error:'出错',
st_cancelled:'已停止', start:'开始', stat_books:'书籍', stat_images:'图片', stat_usable:'可用参考',
step1_t:'导入 PDF', step1_d:'把书拖进窗口或点击“导入”，插图会自动提取。',
step2_t:'模型自动标注', step2_d:'本地 LM Studio 模型识别主体、主题、表情、颜色，并添加书中说明。',
step3_t:'开始学习', step3_d:'筛选、收藏集、章节笔记，以及直接在图片上翻译页面。', stop:'停止', subject:'主体',
tab_library:'资料库', tab_notes:'笔记', tab_pages:'页面译文', tags:'标签', target_lang:'目标语言', target_lang_hint:'可选任意语言：从列表选择或自行输入。',
tasks:'任务', tess_howto:'Tesseract 是独立的 Windows 程序；pytesseract 只是 Python 调用模块。请安装 Tesseract-OCR（UB Mannheim）并选择所需语言。程序会自动查找 tesseract.exe，包括 Prism Practice/tools/Tesseract-OCR 文件夹。',
test_conn:'测试连接', text_lang:'描述与笔记语言', text_lang_hint:'模型将用此语言撰写描述、提示和笔记。', theme:'主题', theme_dark:'深色', theme_light:'浅色',
thumb_size:'缩略图大小', tk_missing:'缺失（将通过浏览器选择文件）', topic:'主题', tp_hint:'仅用于页面翻译，建议先试 1-10。', tr_mode:'页面翻译方式',
tr_refresh:'重新翻译已有内容', translate_book:'翻译…', translate_note:'翻译笔记', translate_pages_btn:'翻译页面',
translate_title:'用模型翻译', translate_what:'翻译内容', translation:'译文',
trm_auto:'自动：文字页翻译文本，图片页直接改图', trm_text:'仅文字层', trm_render:'始终改写图片上的文字', trm_read:'仅识读并翻译（不改图）',
tw_pages:'PDF 页面', tw_cards:'卡片文字', tw_notes:'笔记',
tw_hint:'页面：直接改图或输出文本；卡片文字与笔记：让该语言的界面同时显示描述内容。',
ui_language:'界面语言', unfavorite:'取消收藏', unusable:'不可用作参考', upload_failed:'上传失败', uploading:'正在上传…',
usable:'可用作参考', welcome_text:'把绘画类 PDF 变成参考图资料库：图片、标签、颜色、表情、笔记与翻译。',

delete_image:'删除图片', delete_images:'删除图片', delete_image_q:'确定从资料库中删除这张图片吗？对应文件也会从磁盘删除。', delete_images_q:'确定从资料库中删除所选的 {0} 张图片吗？对应文件也会从磁盘删除。', images_deleted:'已删除图片：{0}', bulk_limit_warn:'已处理 {0} / {1}：一次最多处理 {2} 张图片，请对其余图片重复操作。', bulk_limit_delete_note:'一次最多删除 {0} 张图片，其余图片仍保持选中。',
resume_book:'继续导入与分析', translate_cards_after_import:'导入后翻译图注和描述', translate_cards_after_import_hint:'自动将卡片字段（例如“书中说明”和“观察要点”）翻译成当前界面语言。需要连接语言模型。',
note_delete:'删除笔记', note_delete_q:'确定删除《{1}》中的笔记“{0}”及其所有语言版本吗？', note_deleted:'笔记已删除',
ocr_recheck:'立即重新检测 OCR', ocr_checking:'正在检测 OCR…', about:'关于', about_developer:'逻辑开发与测试', about_development:'开发与代码', about_contact:'联系方式', about_website:'网站', about_description:'简介', about_license:'许可证', python_executable:'Python 解释器', about_edit_hint:'可在 Prism Practice 文件夹中的 about.py 文件里手动修改这些信息。请填写 ABOUT 中的 developer、development、contact、website、description 和 license。', version:'版本',
welcome_title:'欢迎使用 Prism Practice', what_to_do:'操作内容', workers:'并行请求数', workers_hint:'若 LM Studio 已启用并行预测，设为 2–4 可提速。',
},
};

// Duplicate-search tab: keep all visible copy in the same three application locales.
Object.assign(I18N.ru, {
 tab_duplicates:'Похожие изображения', dup_kicker:'УПРАВЛЕНИЕ БИБЛИОТЕКОЙ', dup_title:'Похожие изображения и умное объединение',
 dup_find:'Найти похожие', dup_intro:'Поиск сравнивает 64-битные визуальные отпечатки изображений. Сканирование выполняется в фоне, а результаты загружаются страницами. Объединение доступно только внутри одной книги.',
 dup_threshold:'Порог сходства', dup_threshold_help:'Значение преобразуется в расстояние Хэмминга для 64-битных dHash: 1,0 соответствует 8 различающимся битам; 0,1 — примерно 1 бит; 2,0 — до 16 бит. Для обычного поиска начните с 0,1–1,0. Чем выше порог, тем больше кандидатов и риск ложных совпадений.', dup_threshold_invalid:'Введите число от 0,1 до 2,0 с шагом 0,1.',
 dup_scan:'Сканировать', dup_press_find:'Нажмите «Найти похожие», чтобы запустить фоновый поиск.', dup_wide_radius_warning:'Значения выше 1,0 допускают больше различий и повышают риск ложных совпадений.',
 dup_status_queued:'в очереди', dup_status_running:'выполняется', dup_status_done:'готово', dup_status_error:'ошибка', dup_status_cancelled:'остановлено', dup_status_interrupted:'прервано', dup_stage_queue:'В очереди', dup_stage_prepare:'Подготовка индекса', dup_stage_index:'Построение индекса', dup_stage_read:'Чтение индекса', dup_stage_match:'Сопоставление хэшей', dup_stage_quality:'Оценка найденных групп', dup_stage_done:'Готово', dup_stage_cancelled:'Отменено', dup_stage_error:'Ошибка', dup_stage_resume:'Повторная постановка в очередь',
 dup_search_number:'Поиск #{0}', dup_cancel:'Отменить поиск', dup_retry:'Повторить поиск', dup_owned_elsewhere:'Задача выполняется другим экземпляром приложения.',
 dup_no_groups:'Похожих групп не найдено.', dup_results_summary:'Проверено записей: {0}. Групп похожих изображений: {1}. Показаны группы {2}–{3}.', dup_keeper_auto:'Рекомендуемый оригинал выбран автоматически.',
 dup_group_title:'Группа {0} · {1} изображений', dup_cross_book:'Разные книги — только просмотр', dup_can_merge:'Можно объединить', dup_original:'Оригинал', dup_image_alt:'Предпросмотр изображения #{0}', dup_unknown_book:'Без названия книги',
 dup_image_details:'Стр. {0} · {1} × {2} · #{3}', dup_quality_details:'Анализ: {0} · уверенность: {1} · размер: {2} Б', dup_merge_into_keeper:'Объединить в оригинал', dup_cross_book_note:'Объединение между книгами отключено: оно изменило бы исходную страницу и контекст.', dup_preview_merge:'Проверить объединение', dup_pagination:'Страницы групп похожих изображений', dup_previous:'Назад', dup_next:'Далее', dup_page_range:'Группы {0}–{1} из {2}',
 dup_queuing:'Постановка фонового поиска…', dup_select_member_error:'Выберите хотя бы один дубликат.', dup_preview_title:'Предварительный просмотр объединения', dup_keeper_remains:'Останется изображение', dup_will_merge:'Будут объединены', dup_tags:'Тегов и классификаций', dup_collections:'Связей с подборками', dup_user_notes:'Заметок пользователя', dup_translations:'Переводов', dup_metadata_fields:'Пустых полей оригинала для заполнения', dup_fields_to_fill:'Заполняемые поля', dup_confirm_merge:'Подтвердить умное объединение', dup_preview_first:'Сначала выполните предварительную проверку.', dup_merge_title:'Умное объединение', dup_merge_confirm_text:'Оригинал останется в библиотеке. Файлы и полные записи дубликатов будут помещены в duplicate_archive. Продолжить?', dup_merge_confirm_button:'Объединить', dup_merge_done_hint:'Объединение завершено. Запустите поиск повторно, чтобы обновить список.', dup_merged_toast:'Объединено изображений: {0}. Архив: duplicate_archive'
});
Object.assign(I18N.en, {
 tab_duplicates:'Similar images', dup_kicker:'LIBRARY MANAGEMENT', dup_title:'Similar images & smart merge',
 dup_find:'Find similar', dup_intro:'The search compares 64-bit visual image fingerprints. Scanning runs in the background and results are loaded page by page. Merging is available only within the same book.',
 dup_threshold:'Similarity threshold', dup_threshold_help:'The value is converted to a Hamming distance for 64-bit dHash: 1.0 corresponds to 8 differing bits; 0.1 to about 1 bit; 2.0 to up to 16 bits. For typical searches, start between 0.1 and 1.0. Higher values find more candidates and increase false-match risk.', dup_threshold_invalid:'Enter a value from 0.1 to 2.0 in 0.1 increments.',
 dup_scan:'Scan', dup_press_find:'Select “Find similar” to start a background search.', dup_wide_radius_warning:'Values above 1.0 allow more differences and increase the risk of false matches.',
 dup_status_queued:'queued', dup_status_running:'running', dup_status_done:'done', dup_status_error:'error', dup_status_cancelled:'cancelled', dup_status_interrupted:'interrupted', dup_stage_queue:'Queued', dup_stage_prepare:'Preparing index', dup_stage_index:'Building index', dup_stage_read:'Reading index', dup_stage_match:'Matching hashes', dup_stage_quality:'Scoring matched groups', dup_stage_done:'Done', dup_stage_cancelled:'Cancelled', dup_stage_error:'Error', dup_stage_resume:'Queued for retry',
 dup_search_number:'Search #{0}', dup_cancel:'Cancel search', dup_retry:'Retry search', dup_owned_elsewhere:'This task is running in another app instance.',
 dup_no_groups:'No similar groups found.', dup_results_summary:'Records checked: {0}. Similar-image groups: {1}. Showing groups {2}–{3}.', dup_keeper_auto:'The recommended original is selected automatically.',
 dup_group_title:'Group {0} · {1} images', dup_cross_book:'Different books — preview only', dup_can_merge:'Ready to merge', dup_original:'Original', dup_image_alt:'Preview of image #{0}', dup_unknown_book:'Untitled book',
 dup_image_details:'Page {0} · {1} × {2} · #{3}', dup_quality_details:'Analysis: {0} · confidence: {1} · size: {2} B', dup_merge_into_keeper:'Merge into original', dup_cross_book_note:'Cross-book merging is disabled because it would change the original page context.', dup_preview_merge:'Review merge', dup_pagination:'Similar-image group pages', dup_previous:'Previous', dup_next:'Next', dup_page_range:'Groups {0}–{1} of {2}',
 dup_queuing:'Queueing background search…', dup_select_member_error:'Select at least one duplicate.', dup_preview_title:'Merge preview', dup_keeper_remains:'Image that will remain', dup_will_merge:'Items to merge', dup_tags:'Tags and classifications', dup_collections:'Collection links', dup_user_notes:'User notes', dup_translations:'Translations', dup_metadata_fields:'Empty original fields to fill', dup_fields_to_fill:'Fields to be filled', dup_confirm_merge:'Confirm smart merge', dup_preview_first:'Review the merge preview first.', dup_merge_title:'Smart merge', dup_merge_confirm_text:'The original will remain in the library. Duplicate files and full records will be stored in duplicate_archive. Continue?', dup_merge_confirm_button:'Merge', dup_merge_done_hint:'Merge completed. Run the search again to refresh the list.', dup_merged_toast:'Images merged: {0}. Archive: duplicate_archive'
});
Object.assign(I18N.zh, {
 tab_duplicates:'相似图片', dup_kicker:'资料库管理', dup_title:'相似图片与智能合并',
 dup_find:'查找相似图片', dup_intro:'搜索会比较图片的 64 位视觉指纹。扫描在后台运行，结果按页加载。仅允许合并同一本书中的图片。',
 dup_threshold:'相似度阈值', dup_threshold_help:'该数值会换算为 64 位 dHash 的汉明距离：1.0 对应 8 个不同位；0.1 约对应 1 个不同位；2.0 最多对应 16 个不同位。常规搜索建议从 0.1 到 1.0 之间开始。阈值越高，候选结果越多，但误匹配的风险也越高。', dup_threshold_invalid:'请输入 0.1 至 2.0 之间的数值，步长为 0.1。',
 dup_scan:'扫描', dup_press_find:'点击“查找相似图片”以启动后台搜索。', dup_wide_radius_warning:'高于 1.0 的值允许更大差异，也会增加误匹配风险。',
 dup_status_queued:'排队中', dup_status_running:'运行中', dup_status_done:'已完成', dup_status_error:'出错', dup_status_cancelled:'已取消', dup_status_interrupted:'已中断', dup_stage_queue:'排队中', dup_stage_prepare:'正在准备索引', dup_stage_index:'正在建立索引', dup_stage_read:'正在读取索引', dup_stage_match:'正在匹配哈希', dup_stage_quality:'正在评估匹配组', dup_stage_done:'已完成', dup_stage_cancelled:'已取消', dup_stage_error:'出错', dup_stage_resume:'已重新加入队列',
 dup_search_number:'搜索 #{0}', dup_cancel:'取消搜索', dup_retry:'重新搜索', dup_owned_elsewhere:'此任务正在应用的另一个实例中运行。',
 dup_no_groups:'未找到相似图片组。', dup_results_summary:'已检查记录：{0}。相似图片组：{1}。当前显示第 {2}–{3} 组。', dup_keeper_auto:'已自动选择推荐保留的原图。',
 dup_group_title:'第 {0} 组 · {1} 张图片', dup_cross_book:'不同书籍 — 仅供查看', dup_can_merge:'可以合并', dup_original:'原图', dup_image_alt:'图片 #{0} 的预览', dup_unknown_book:'未命名书籍',
 dup_image_details:'第 {0} 页 · {1} × {2} · #{3}', dup_quality_details:'分析级别：{0} · 置信度：{1} · 大小：{2} B', dup_merge_into_keeper:'合并到原图', dup_cross_book_note:'已禁用跨书籍合并，因为这会改变原始页面上下文。', dup_preview_merge:'检查合并内容', dup_pagination:'相似图片组分页', dup_previous:'上一页', dup_next:'下一页', dup_page_range:'第 {0}–{1} 组，共 {2} 组',
 dup_queuing:'正在加入后台搜索队列…', dup_select_member_error:'请至少选择一张重复图片。', dup_preview_title:'合并预览', dup_keeper_remains:'将保留图片', dup_will_merge:'将合并内容', dup_tags:'标签与分类', dup_collections:'收藏集关联', dup_user_notes:'用户备注', dup_translations:'翻译', dup_metadata_fields:'需要填充的原图空字段', dup_fields_to_fill:'将填充的字段', dup_confirm_merge:'确认智能合并', dup_preview_first:'请先检查合并预览。', dup_merge_title:'智能合并', dup_merge_confirm_text:'原图将保留在资料库中。重复图片文件及完整记录将存入 duplicate_archive。是否继续？', dup_merge_confirm_button:'合并', dup_merge_done_hint:'合并完成。请重新搜索以刷新列表。', dup_merged_toast:'已合并图片：{0}。归档位置：duplicate_archive'
});


/* Reference Board UI strings (kept separate from the main library vocabulary). */
Object.assign(I18N.ru, {
 rb_default_board:'Моя доска', rb_new_board:'Новая доска', rb_board:'Доска', rb_add_to_board_context:'Добавить на доску референсов', rb_add_library:'Из библиотеки', rb_add_selected_title:'Добавить выделенные из библиотеки', rb_note:'Заметка', rb_arrange:'Упорядочить', rb_theme_title:'Светлая / тёмная тема', rb_full_mode:'Полный режим', rb_minimal_mode:'Минимальный режим', rb_show_toolbar:'Показать панель', rb_hint_canvas:'Колесо — масштаб · Средняя кнопка / Space + перетаскивание — перемещение холста', rb_hint_empty:'Перетащите сюда изображения из библиотеки или нажмите «Из библиотеки»', rb_fit:'Подогнать', rb_status_items:'{0} элементов · Изображения связаны с библиотекой, файлы не копируются', rb_note_label:'Заметка', rb_remove_board:'Убрать с доски', rb_image_fallback:'Изображение #{0}', rb_add_toast:'Добавлено на доску: {0}', rb_select_first:'Сначала выделите изображения в библиотеке', rb_new_board_prompt:'Название новой доски', rb_new_note:'Новая заметка', rb_note_prompt:'Текст заметки', rb_drop_title:'Перенести на доску', rb_drop_hint:'Отпустите выделенные референсы', rb_drop_empty:'Не выбраны изображения', rb_board_name_required:'Укажите название доски.'
});
Object.assign(I18N.en, {
 rb_default_board:'My board', rb_new_board:'New board', rb_board:'Board', rb_add_to_board_context:'Add to Reference Board', rb_add_library:'From library', rb_add_selected_title:'Add selected images from the library', rb_note:'Note', rb_arrange:'Arrange', rb_theme_title:'Light / dark theme', rb_full_mode:'Full mode', rb_minimal_mode:'Minimal mode', rb_show_toolbar:'Show toolbar', rb_hint_canvas:'Scroll to zoom · Middle mouse / Space + drag to pan the canvas', rb_hint_empty:'Drag images here from the library or click “From library”', rb_fit:'Fit', rb_status_items:'{0} items · Images are linked to the library; files are not copied', rb_note_label:'Note', rb_remove_board:'Remove from board', rb_image_fallback:'Image #{0}', rb_add_toast:'Added to board: {0}', rb_select_first:'Select images in the library first', rb_new_board_prompt:'New board name', rb_new_note:'New note', rb_note_prompt:'Note text', rb_drop_title:'Add to reference board', rb_drop_hint:'Release to add selected references', rb_drop_empty:'No images selected', rb_board_name_required:'Enter a board name.'
});
Object.assign(I18N.zh, {
 rb_default_board:'我的画板', rb_new_board:'新建画板', rb_board:'画板', rb_add_to_board_context:'添加到参考图板', rb_add_library:'从资料库添加', rb_add_selected_title:'从资料库添加所选图片', rb_note:'备注', rb_arrange:'整理布局', rb_theme_title:'浅色 / 深色主题', rb_full_mode:'完整模式', rb_minimal_mode:'极简模式', rb_show_toolbar:'显示工具栏', rb_hint_canvas:'滚轮缩放 · 鼠标中键 / 按住 Space 拖动以平移画布', rb_hint_empty:'将资料库中的图片拖到这里，或点击“从资料库添加”', rb_fit:'适应画布', rb_status_items:'{0} 个项目 · 图片链接到资料库，不会复制文件', rb_note_label:'备注', rb_remove_board:'从画板移除', rb_image_fallback:'图片 #{0}', rb_add_toast:'已添加到画板：{0}', rb_select_first:'请先在资料库中选择图片', rb_new_board_prompt:'新画板名称', rb_new_note:'新备注', rb_note_prompt:'备注内容', rb_drop_title:'添加到参考画板', rb_drop_hint:'松开鼠标以添加所选参考图', rb_drop_empty:'未选择图片', rb_board_name_required:'请输入画板名称。'
});
Object.assign(I18N.ru, {rb_brand:'Доска референсов'});
Object.assign(I18N.en, {rb_brand:'Reference Board'});
Object.assign(I18N.zh, {rb_brand:'参考板'});

/* Reference Board interaction and accessibility copy. */
Object.assign(I18N.ru, {
 rb_choose_board:'Выбрать доску', rb_fit_title:'Показать все элементы на холсте', rb_canvas_label:'Холст доски референсов', rb_zoom_in:'Увеличить', rb_zoom_out:'Уменьшить',
 rb_saved:'Сохранено', rb_saving:'Сохранение…', rb_save_error:'Ошибка сохранения', rb_delete_note:'Удалить заметку', rb_note_placeholder:'Напишите заметку…', rb_page:'стр. {0}', rb_shortcuts:'Ctrl+A — выбрать всё · Ctrl+0 — вписать в холст · Space + перетаскивание — панорама · [ / ] — размер'
});
Object.assign(I18N.en, {
 rb_choose_board:'Choose board', rb_fit_title:'Fit all items in the canvas', rb_canvas_label:'Reference board canvas', rb_zoom_in:'Zoom in', rb_zoom_out:'Zoom out',
 rb_saved:'Saved', rb_saving:'Saving…', rb_save_error:'Save failed', rb_delete_note:'Delete note', rb_note_placeholder:'Write a note…', rb_page:'p. {0}', rb_shortcuts:'Ctrl+A — select all · Ctrl+0 — fit canvas · Space + drag — pan · [ / ] — resize'
});
Object.assign(I18N.zh, {
 rb_choose_board:'选择画板', rb_fit_title:'在画布中显示所有项目', rb_canvas_label:'参考画板画布', rb_zoom_in:'放大', rb_zoom_out:'缩小',
 rb_saved:'已保存', rb_saving:'正在保存…', rb_save_error:'保存失败', rb_delete_note:'删除备注', rb_note_placeholder:'写点备注…', rb_page:'第 {0} 页', rb_shortcuts:'Ctrl+A — 全选 · Ctrl+0 — 适应画布 · Space + 拖动 — 平移 · [ / ] — 调整大小'
});

/* Reference Board: board management, image transforms, and resizing. */
Object.assign(I18N.ru, {
 rb_delete_board:'Удалить доску', rb_delete_board_confirm:'Удалить доску «{0}» и все её элементы? Исходные изображения останутся в библиотеке.',
 rb_resize:'Изменить размер изображения', rb_context_mirror:'Отразить по горизонтали', rb_context_grayscale:'Чёрно-белое изображение',
 rb_context_original_size:'Оригинальное разрешение', rb_context_fit_image:'Вернуть размер на доске'
});
Object.assign(I18N.en, {
 rb_delete_board:'Delete board', rb_delete_board_confirm:'Delete “{0}” and all its board items? Original images will remain in the library.',
 rb_resize:'Resize image', rb_context_mirror:'Mirror horizontally', rb_context_grayscale:'Black and white',
 rb_context_original_size:'Original resolution', rb_context_fit_image:'Use board size'
});
Object.assign(I18N.zh, {
 rb_delete_board:'删除画板', rb_delete_board_confirm:'删除“{0}”及其所有画板项目？原始图片仍会保留在资料库中。',
 rb_resize:'调整图片大小', rb_context_mirror:'水平镜像', rb_context_grayscale:'黑白图像',
 rb_context_original_size:'原始分辨率', rb_context_fit_image:'恢复画板大小'
});

Object.assign(I18N.ru, {
 rb_context_note:'Новая заметка', rb_context_fit:'Показать всё', rb_context_front:'На передний план', rb_context_back:'На задний план', rb_context_larger:'Увеличить', rb_context_smaller:'Уменьшить', rb_context_delete:'Удалить выбранное'
});
Object.assign(I18N.en, {
 rb_context_note:'New note', rb_context_fit:'Fit all', rb_context_front:'Bring to front', rb_context_back:'Send to back', rb_context_larger:'Make larger', rb_context_smaller:'Make smaller', rb_context_delete:'Delete selected'
});
Object.assign(I18N.zh, {
 rb_context_note:'新建备注', rb_context_fit:'显示全部', rb_context_front:'置于顶层', rb_context_back:'置于底层', rb_context_larger:'放大', rb_context_smaller:'缩小', rb_context_delete:'删除所选项目'
});


Object.assign(I18N.ru, { rb_removed:'Элемент удалён · Ctrl+Z — отменить', rb_undo_shortcut:'Ctrl+Z — отменить', rb_undo:'Вернуть', rb_restored:'Элемент возвращён', rb_undo_board_mismatch:'Переключитесь на исходную доску, чтобы восстановить элемент.' });
Object.assign(I18N.en, { rb_removed:'Item removed · Ctrl+Z to undo', rb_undo_shortcut:'Ctrl+Z to undo', rb_undo:'Undo', rb_restored:'Item restored', rb_undo_board_mismatch:'Switch to the original board to restore this item.' });
Object.assign(I18N.zh, { rb_removed:'项目已删除 · 按 Ctrl+Z 撤销', rb_undo_shortcut:'按 Ctrl+Z 撤销', rb_undo:'撤销', rb_restored:'项目已恢复', rb_undo_board_mismatch:'请切换回原画板以恢复此项目。' });

/* GitHub Releases update checker. */
Object.assign(I18N.ru, {
 updates_title:'Обновления программы', update_check_now:'Проверить обновления', update_checking:'Проверяем…',
 update_daily_hint:'Автоматическая проверка выполняется не чаще одного раза в сутки.',
 update_skip_startup:'Не проверять обновления при запуске',
 update_skip_hint:'Ручную проверку можно запустить в настройках в любое время.',
 update_title:'Доступно обновление Prism Practice', update_installed:'Установленная версия',
 update_available:'Новая версия', update_changes:'Что нового', update_open_release:'Открыть страницу загрузки',
 update_no_update:'Установлена последняя версия.', update_repository_ahead:'В репозитории есть более новая версия кода, но стабильный релиз ещё не опубликован.', update_check_failed:'Не удалось проверить обновления. Проверьте подключение к интернету и попробуйте ещё раз.', later:'Позже'
});
Object.assign(I18N.en, {
 updates_title:'Application updates', update_check_now:'Check for updates', update_checking:'Checking…',
 update_daily_hint:'Automatic update checks run no more than once every 24 hours.',
 update_skip_startup:'Do not check for updates at startup',
 update_skip_hint:'You can still check manually from Settings at any time.',
 update_title:'Prism Practice update available', update_installed:'Installed version',
 update_available:'New version', update_changes:'What’s new', update_open_release:'Open download page',
 update_no_update:'You are using the latest version.', update_repository_ahead:'A newer code version exists in the repository, but no stable release has been published yet.', update_check_failed:'Could not check for updates. Check your internet connection and try again.', later:'Later'
});
Object.assign(I18N.zh, {
 updates_title:'程序更新', update_check_now:'检查更新', update_checking:'正在检查…',
 update_daily_hint:'自动更新检查每 24 小时最多执行一次。',
 update_skip_startup:'启动时不检查更新',
 update_skip_hint:'仍可随时在设置中手动检查更新。',
 update_title:'Prism Practice 有可用更新', update_installed:'当前版本',
 update_available:'新版本', update_changes:'更新内容', update_open_release:'打开下载页面',
 update_no_update:'当前已是最新版本。', update_repository_ahead:'代码仓库中有更新版本，但尚未发布稳定版。', update_check_failed:'无法检查更新。请检查网络连接后重试。', later:'稍后'
});
