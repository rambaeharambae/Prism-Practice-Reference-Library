# -*- coding: utf-8 -*-
"""Локализация журналов фоновых задач Prism Practice (ru/en/zh).

Сообщения переводятся до записи в Job.log. Имена книг, модели, пути, OCR-коды,
числа и содержимое, которое сгенерировала модель, сохраняются без изменений.
"""
from __future__ import annotations

import re
from typing import Callable

_LANGS = {"ru", "en", "zh"}

# pattern, English renderer, Simplified Chinese renderer. Patterns describe the
# Russian source messages emitted by import_book/analyzer/translate/notes/pageimage.
_RULES: list[tuple[re.Pattern, Callable[[re.Match], str], Callable[[re.Match], str]]] = []

def _rule(pattern: str, en: Callable[[re.Match], str] | str, zh: Callable[[re.Match], str] | str) -> None:
    _RULES.append((re.compile(pattern), (lambda m, x=en: x(m) if callable(x) else x),
                   (lambda m, x=zh: x(m) if callable(x) else x)))

# Queue and task lifecycle.
_rule(r"В очереди: (?P<x>.+)", lambda m: f"Queued: {m['x']}", lambda m: f"排队中：{m['x']}")
_rule(r"Отменено до запуска\.", "Cancelled before start.", "启动前已取消。")
_rule(r"Остановлено пользователем\. Всё, что уже сохранено, остаётся в библиотеке\.",
      "Stopped by the user. Everything already saved remains in the library.", "用户已停止任务。已保存的内容仍保留在资料库中。")
_rule(r"Готово\.", "Done.", "已完成。")
_rule(r"Уровень разметки не выбран \(--level\): картинки не дорабатываю, перевожу только карточки\.",
      "No analysis level selected (--level): not reprocessing images, translating cards only.",
      "未选择分析级别（--level）：不重新处理图片，仅翻译卡片。")
_rule(r"Не удалось открыть PDF «(?P<f>.+)»: файл повреждён, это не PDF или он защищён паролем(?: \((?P<d>.*)\))?",
      lambda m: f"Could not open PDF “{m['f']}”: the file is damaged, is not a PDF, or is password-protected" + (f" ({m['d']})" if m['d'] else ""),
      lambda m: f"无法打开 PDF「{m['f']}」：文件已损坏、不是 PDF 或受密码保护" + (f"（{m['d']}）" if m['d'] else ""))
_rule(r"Ошибка: (?P<x>.*)", lambda m: f"Error: {translate_error(m['x'], 'en')}",
      lambda m: f"错误：{translate_error(m['x'], 'zh')}")
_rule(r"код завершения (?P<x>\d+)", lambda m: f"exit code {m['x']}", lambda m: f"退出代码 {m['x']}")
_rule(r"ошибка запуска", "startup error", "启动错误")
_rule(r"Traceback \(most recent call last\):", "Traceback (most recent call last):", "调用堆栈（最近一次调用最后）：")
_rule(r"The above exception was the direct cause of the following exception:",
      "The above exception was the direct cause of the following exception:", "以上异常是下列异常的直接原因：")
_rule(r"During handling of the above exception, another exception occurred:",
      "During handling of the above exception, another exception occurred:", "处理上述异常时，又发生了另一个异常：")

# PDF import / extraction.
_rule(r"…(?P<a>\d+)/(\d+) \(процессов: (?P<p>\d+)\)",
      lambda m: f"…{m['a']}/{m[2]} (workers: {m['p']})", lambda m: f"…{m['a']}/{m[2]}（并行进程：{m['p']}）")
_rule(r"Параллельное чтение не удалось \((?P<e>.+)\), читаю по одной странице…",
      lambda m: f"Parallel reading failed ({m['e']}); falling back to one page at a time…",
      lambda m: f"并行读取失败（{m['e']}），改为逐页读取…")
_rule(r"Читаю текст и картинки: страницы (?P<a>\d+)–(?P<b>\d+) из (?P<n>\d+)…",
      lambda m: f"Reading text and images: pages {m['a']}–{m['b']} of {m['n']}…",
      lambda m: f"正在读取文本和图片：第 {m['a']}–{m['b']} 页，共 {m['n']} 页…")
_rule(r"Похоже, это скан: на (?P<a>\d+) из (?P<b>\d+) страниц картинка занимает весь лист\.",
      lambda m: f"This appears to be a scan: the image fills the page on {m['a']} of {m['b']} pages.",
      lambda m: f"这似乎是扫描件：{m['b']} 页中有 {m['a']} 页的图片占满整页。")
_rule(r"Каждая страница будет одной единицей разметки\.",
      "Each page will be treated as one item for analysis.", "每一页都将作为一个独立的分析项目。")
_rule(r"Разделов найдено: (?P<n>\d+) \((?P<s>.+)\)\.",
      lambda m: f"Sections found: {m['n']} ({'PDF bookmarks' if m['s']=='закладки PDF' else 'font-size headings' if m['s']=='заголовки по размеру шрифта' else m['s']}).",
      lambda m: f"找到章节：{m['n']}（{'PDF 书签' if m['s']=='закладки PDF' else '按字体大小识别的标题' if m['s']=='заголовки по размеру шрифта' else m['s']}）。")
_rule(r"…страницы (?P<a>\d+)/(\d+)", lambda m: f"…pages {m['a']}/{m[2]}", lambda m: f"…页面 {m['a']}/{m[2]}")
_rule(r"…(?P<a>\d+)/(\d+)", lambda m: f"…{m['a']}/{m[2]}", lambda m: f"…{m['a']}/{m[2]}")
_rule(r"Новых картинок в библиотеке: (?P<n>\d+)\.",
      lambda m: f"New images added to the library: {m['n']}.", lambda m: f"新增图片：{m['n']} 张。")
_rule(r"Пропущено страниц-сканов: (?P<n>\d+) \(используйте --mode auto или pages\)\.",
      lambda m: f"Scanned pages skipped: {m['n']} (use --mode auto or pages).",
      lambda m: f"已跳过扫描页面：{m['n']} 页（请使用 --mode auto 或 pages）。")
_rule(r"Картинок не найдено, но на страницах есть изображения на весь лист \(похоже на скан с текстовым слоем\)\.",
      "No figures were found, but some pages contain full-page images (possibly scans with a text layer).",
      "未找到插图，但部分页面包含整页图片（可能是带有文本层的扫描件）。")
_rule(r"Запустите с --mode auto или --mode pages\.", "Run with --mode auto or --mode pages.", "请使用 --mode auto 或 --mode pages 重新运行。")
_rule(r"Считаю embeddings: (?P<n>\d+) шт\.", lambda m: f"Computing embeddings: {m['n']}.", lambda m: f"正在计算向量嵌入：{m['n']} 项。")
_rule(r"Итого в библиотеке(?P<book> по этой книге)?: (?P<n>\d+) картинок,",
      lambda m: f"Library total{' for this book' if m['book'] else ''}: {m['n']} images,",
      lambda m: f"资料库总计{'（本书）' if m['book'] else ''}：{m['n']} 张图片，")
_rule(r"размечено по новой схеме: (?P<n>\d+)\.", lambda m: f"tagged with the current schema: {m['n']}.", lambda m: f"按当前分类方案完成标注：{m['n']} 张。")
_rule(r"Уровни разметки: (?P<x>.+)", lambda m: f"Analysis levels: {_level_labels(m['x'], 'en')}", lambda m: f"分析级别：{_level_labels(m['x'], 'zh')}")
_rule(r"Эмоции: (?!у )(?P<x>.+)", lambda m: f"Expressions: {_taxonomy_labels(m['x'], 'en')}", lambda m: f"表情：{_taxonomy_labels(m['x'], 'zh')}")
_rule(r"В библиотеке (?P<n>\d+) картинок с разметкой по старой схеме — она сохранена и переведена в новые категории; при запуске с моделью такие картинки будут размечены заново\.",
      lambda m: f"The library contains {m['n']} images tagged with the old schema. Existing tags were migrated; these images will be re-tagged when the model runs.",
      lambda m: f"资料库中有 {m['n']} 张图片使用旧分类。旧标注已迁移；运行模型时将重新标注这些图片。")
_rule(r"Посчитал палитру и отпечатки для (?P<n>\d+) ранее импортированных картинок\.",
      lambda m: f"Computed color palettes and fingerprints for {m['n']} previously imported images.",
      lambda m: f"已为 {m['n']} 张之前导入的图片计算色板和图像指纹。")
_rule(r"Правки применены: (?P<a>\d+)(?:, пропущено: (?P<b>\d+))?\.",
      lambda m: f"Changes applied: {m['a']}" + (f", skipped: {m['b']}" if m['b'] else "") + ".",
      lambda m: f"已应用修改：{m['a']}" + (f"，跳过：{m['b']}" if m['b'] else "") + "。")
_rule(r"Книга: «(?P<t>.+)», страниц: (?P<n>\d+)\.", lambda m: f"Book: “{m['t']}”, pages: {m['n']}.", lambda m: f"书籍：“{m['t']}”，页数：{m['n']}。")
_rule(r"Книга уже в библиотеке: извлечение и разметку пропускаю \(чтобы выполнить их снова — добавьте --reimport\)\.",
      "This book is already in the library. Skipping extraction and tagging (add --reimport to run them again).",
      "该书已在资料库中，跳过提取和标注（如需重新执行，请添加 --reimport）。")
_rule(r"Отчёт (?P<status>обновлён|готов): (?P<p>.+)",
      lambda m: f"Report {'updated' if m['status']=='обновлён' else 'ready'}: {m['p']}",
      lambda m: f"报告{'已更新' if m['status']=='обновлён' else '已生成'}：{m['p']}")

# Translation tasks.
_rule(r"Карточки: (?P<n>\d+) переводов написаны не на «(?P<lang>.+)» \(модель съехала на другой язык\) — переведу их заново\.",
      lambda m: f"Cards: {m['n']} translations are not in “{_language_label(m['lang'], 'en')}” (the model switched languages); they will be translated again.",
      lambda m: f"卡片：有 {m['n']} 条译文并非“{_language_label(m['lang'], 'zh')}”（模型切换了语言），将重新翻译。")
_rule(r"Карточки: переводить нечего \(всё уже переведено на «(?P<lang>.+)» или у картинок нет текстов\)\.",
      lambda m: f"Cards: nothing to translate (everything is already in “{_language_label(m['lang'], 'en')}” or the images have no text).",
      lambda m: f"卡片：没有需要翻译的内容（内容已是“{_language_label(m['lang'], 'zh')}”，或图片没有文本）。")
_rule(r"Перевод карточек на «(?P<lang>.+)»: (?P<n>\d+) шт\., запросов: (?P<q>\d+)\.",
      lambda m: f"Translating cards into {_language_label(m['lang'], 'en')}: {m['n']} items, {m['q']} requests.",
      lambda m: f"正在将卡片翻译为{_language_label(m['lang'], 'zh')}：{m['n']} 项，{m['q']} 次请求。")
_rule(r"\[(?P<k>\d+)/(\d+)\] переведено карточек: (?P<n>\d+), осталось ~(?P<eta>\d+) с",
      lambda m: f"[{m['k']}/{m[2]}] cards translated: {m['n']}, ~{m['eta']} s remaining",
      lambda m: f"[{m['k']}/{m[2]}] 已翻译卡片：{m['n']}，预计剩余约 {m['eta']} 秒")
_rule(r"Перевод конспектов на «(?P<lang>.+)»: (?P<n>\d+) шт\.",
      lambda m: f"Translating notes into {_language_label(m['lang'], 'en')}: {m['n']} items.", lambda m: f"正在将笔记翻译为{_language_label(m['lang'], 'zh')}：{m['n']} 项。")
_rule(r"конспект «(?P<t>.+)»: модель ответила не на «(?P<lang>.+)» — пропускаю \(повторите позже\)",
      lambda m: f"Note “{m['t']}”: the model did not respond in “{_language_label(m['lang'], 'en')}”; skipping (retry later).",
      lambda m: f"笔记“{m['t']}”：模型的回答不是“{_language_label(m['lang'], 'zh')}”，已跳过（请稍后重试）。")
_rule(r"конспект «(?P<t>.+)»: ошибка (?P<e>.+)",
      lambda m: f"Note “{m['t']}”: error {translate_error(m['e'], 'en')}",
      lambda m: f"笔记“{m['t']}”：错误：{translate_error(m['e'], 'zh')}")
_rule(r"стр\. (?P<p>\d+): найдено блоков текста: (?P<n>\d+) \(поиск (?P<t>[\d.]+) с\), читаю…",
      lambda m: f"Page {m['p']}: found {m['n']} text blocks (search: {m['t']} s); reading…",
      lambda m: f"第 {m['p']} 页：找到 {m['n']} 个文本块（搜索耗时 {m['t']} 秒），正在读取…")
_rule(r"стр\. (?P<p>\d+): бюджет времени страницы вышел — остальные блоки пропущены \(--page-budget\)",
      lambda m: f"Page {m['p']}: page time budget exceeded; remaining blocks skipped (--page-budget).",
      lambda m: f"第 {m['p']} 页：已超出页面时间预算，跳过其余文本块（--page-budget）。")
_rule(r"стр\. (?P<p>\d+): прочитано блоков (?P<a>\d+)/(\d+)",
      lambda m: f"Page {m['p']}: read {m['a']}/{m[3]} blocks", lambda m: f"第 {m['p']} 页：已读取 {m['a']}/{m[3]} 个文本块")
_rule(r"стр\. (?P<p>\d+): OCR \((?P<engine>[^)]+)\) нашёл блоков текста: (?P<n>\d+) за (?P<t>[\d.]+) с, перевожу…",
      lambda m: f"Page {m['p']}: OCR ({m['engine']}) found {m['n']} text blocks in {m['t']} s; translating…",
      lambda m: f"第 {m['p']} 页：OCR（{m['engine']}）在 {m['t']} 秒内找到 {m['n']} 个文本块，正在翻译…")
_rule(r"Страницы: переводить нечего \(всё уже переведено на «(?P<lang>.+)»\)\.",
      lambda m: f"Pages: nothing to translate (everything is already translated into “{m['lang']}”).",
      lambda m: f"页面：没有需要翻译的内容（所有页面都已翻译为“{m['lang']}”）。")
_rule(r"PDF не найден по пути (?P<p>.+) — страницы без текстового слоя перевести нельзя\.",
      lambda m: f"PDF not found at {m['p']}; pages without a text layer cannot be translated.",
      lambda m: f"未在路径 {m['p']} 找到 PDF；无法翻译没有文本层的页面。")
_rule(r"Не найден шрифт для языка «(?P<lang>.+)», поэтому вписать перевод в картинку нельзя\. Укажите файл шрифта:",
      lambda m: f"No font found for “{m['lang']}”; translated text cannot be rendered onto the image. Specify a font file:",
      lambda m: f"未找到“{m['lang']}”字体，无法将译文写入图片。请指定字体文件：")
_rule(r"--font C:\\Windows\\Fonts\\arial\.ttf \(для китайского — msyh\.ttc, для корейского — malgun\.ttf\)\.",
      "--font C:\\Windows\\Fonts\\arial.ttf (for Chinese use msyh.ttc; for Korean use malgun.ttf).",
      "--font C:\\Windows\\Fonts\\arial.ttf（中文使用 msyh.ttc；韩文使用 malgun.ttf）。")
_rule(r"Пока страницы будут прочитаны и переведены текстом \(режим read\)\.",
      "For now, pages will be read and translated as text (read mode).", "目前将以文本方式读取并翻译页面（read 模式）。")
_rule(r"Перевод страниц на «(?P<lang>.+)»: (?P<n>\d+) шт\. \(текст: (?P<text>\d+), замена текста на картинке: (?P<render>\d+), чтение с картинки: (?P<read>\d+)\)\.",
      lambda m: f"Translating pages into {_language_label(m['lang'], 'en')}: {m['n']} total (text: {m['text']}, replace text on image: {m['render']}, read from image: {m['read']}).",
      lambda m: f"正在将页面翻译为{_language_label(m['lang'], 'zh')}：共 {m['n']} 页（文本：{m['text']}，替换图片文字：{m['render']}，识读图片：{m['read']}）。")
_rule(r"Где искать текст на картинке: (?P<engine>.+) \(язык оригинала для OCR: (?P<lang>.+); меняется --ocr-lang ko,en\)",
      lambda m: f"Image text detection: {_engine_label(m['engine'], 'en')} (OCR source language: {m['lang']}; change with --ocr-lang ko,en)",
      lambda m: f"图片文字检测：{_engine_label(m['engine'], 'zh')}（OCR 原文语言：{m['lang']}；使用 --ocr-lang ko,en 修改）")
_rule(r"стр\. (?P<p>\d+): начинаю \(замена текста на картинке\)…",
      lambda m: f"Page {m['p']}: starting (replace text on image)…", lambda m: f"第 {m['p']} 页：开始处理（替换图片文字）…")
_rule(r"Прогресс сохранён — запустите команду ещё раз, (?:и )?(?P<task>перевод|разметка) продолжится\.",
      lambda m: "Progress saved — run the task again to resume " + ("translation." if m['task'] == "перевод" else "analysis."),
      lambda m: "进度已保存——再次运行任务即可继续" + ("翻译。" if m['task'] == "перевод" else "分析。"))
_rule(r"стр\. (?P<p>\d+): ошибка — (?P<e>.+)",
      lambda m: f"Page {m['p']}: error — {translate_error(m['e'], 'en')}",
      lambda m: f"第 {m['p']} 页：错误——{translate_error(m['e'], 'zh')}")
_rule(r"стр\. (?P<p>\d+) \(замена на картинке\): (?P<note>.+)",
      lambda m: f"Page {m['p']} (image text replacement): {_render_note(m['note'], 'en')}",
      lambda m: f"第 {m['p']} 页（替换图片文字）：{_render_note(m['note'], 'zh')}")
_rule(r"стр\. (?P<p>\d+) \((?P<kind>текст|с картинки)\): (?P<n>\d+) симв\.(?P<extra>.*)",
      lambda m: f"Page {m['p']} ({'text' if m['kind']=='текст' else 'from image'}): {m['n']} chars{_translate_progress_suffix(m['extra'], 'en')}",
      lambda m: f"第 {m['p']} 页（{'文本' if m['kind']=='текст' else '图片识读'}）：{m['n']} 个字符{_translate_progress_suffix(m['extra'], 'zh')}")
_rule(r"…(?P<a>\d+)/(\d+) страниц, осталось ~(?P<eta>\d+) с", lambda m: f"…{m['a']}/{m[2]} pages, ~{m['eta']} s remaining", lambda m: f"…{m['a']}/{m[2]} 页，预计剩余约 {m['eta']} 秒")
_rule(r"Страниц переведено: (?P<n>\d+), за (?P<t>\d+) с\.",
      lambda m: f"Pages translated: {m['n']} in {m['t']} s.", lambda m: f"已翻译页面：{m['n']} 页，耗时 {m['t']} 秒。")
_rule(r"Неизвестные значения --translate-what: (?P<x>.+) \(допустимо: pages, cards, notes, all\)\.",
      lambda m: f"Unknown --translate-what values: {m['x']} (allowed: pages, cards, notes, all).",
      lambda m: f"未知的 --translate-what 参数：{m['x']}（允许值：pages、cards、notes、all）。")
_rule(r"Чтобы перевести страницы, укажите PDF в команде \(и при желании --pages 10-30\)\.",
      "To translate pages, provide a PDF in the command (optionally add --pages 10-30).",
      "要翻译页面，请在命令中指定 PDF（也可添加 --pages 10-30）。")
_rule(r"В библиотеке нет книг — сначала импортируйте PDF\.",
      "There are no books in the library — import a PDF first.", "资料库中没有书籍——请先导入 PDF。")
_rule(r"Перевод на «(?P<lang>.+)» \((?P<code>[^)]+)\), модель «(?P<model>.+)»: (?P<what>.+)\.",
      lambda m: f"Translation to {_language_label(m['lang'], 'en')} ({m['code']}), model “{m['model']}”: {_translate_what(m['what'], 'en')}.",
      lambda m: f"翻译目标：{_language_label(m['lang'], 'zh')}（{m['code']}），模型：“{m['model']}”；内容：{_translate_what(m['what'], 'zh')}。")
_rule(r"Конспектов переведено: (?P<n>\d+)\.", lambda m: f"Notes translated: {m['n']}.", lambda m: f"已翻译笔记：{m['n']} 份。")
_rule(r"Читалка с переводом «(?P<t>.+)»: (?P<p>.+)", lambda m: f"Translated reader for “{m['t']}”: {m['p']}", lambda m: f"“{m['t']}”译文阅读器：{m['p']}")
_rule(r"PDF со страницами, где текст заменён переводом: (?P<p>.+)", lambda m: f"PDF with translated text rendered on the pages: {m['p']}", lambda m: f"已将译文替换到页面图片中的 PDF：{m['p']}")
_rule(r"Подпись: в report\.html переключатель языков ru / en / 中文; тексты на других языках видны в читалке\.",
      "Note: report.html has a ru / en / 中文 language switch; other translated text is available in the reader.",
      "提示：report.html 中可切换 ru / en / 中文；其他语言的译文可在阅读器中查看。")

# Analysis.
_rule(r"Нечего анализировать: всё уже размечено на этом уровне или выше\.",
      "Nothing to analyze: everything is already tagged at this level or higher.", "无需分析：所有内容已达到此级别或更高级别的标注。")
_rule(r"(?P<n>\d+) картинок размечены по старой схеме \(только части тела\) — размечаю заново по новой\.",
      lambda m: f"Re-tagging {m['n']} images that use the old schema (body parts only) with the current schema.",
      lambda m: f"正在使用当前分类方案重新标注 {m['n']} 张旧方案图片（旧方案仅包含身体部位）。")
_rule(r"(?P<n>\d+) картинок размечены на более низком уровне — дорабатываю до уровня «(?P<level>.+)»\.",
      lambda m: f"Upgrading {m['n']} images from a lower analysis level to “{_level_word(m['level'], 'en')}”.",
      lambda m: f"正在将 {m['n']} 张图片从较低分析级别升级到“{_level_word(m['level'], 'zh')}”。")
_rule(r"Разметка моделью «(?P<model>.+)», уровень «(?P<level>.+)»: (?P<n>\d+) картинок",
      lambda m: f"Tagging with model “{m['model']}”, level “{_level_word(m['level'], 'en')}”: {m['n']} images",
      lambda m: f"使用模型“{m['model']}”进行标注，级别“{_level_word(m['level'], 'zh')}”：{m['n']} 张图片")
_rule(r"Без модели: пустых/декоративных (?P<a>\d+), дублей (?P<b>\d+)\.",
      lambda m: f"Without a model: {m['a']} blank/decorative, {m['b']} duplicates.", lambda m: f"未使用模型：空白/装饰图 {m['a']} 张，重复图 {m['b']} 张。")
_rule(r"стр\. (?P<p>\d+): ошибка — (?P<e>.+)", lambda m: f"Page {m['p']}: error — {translate_error(m['e'], 'en')}", lambda m: f"第 {m['p']} 页：错误——{translate_error(m['e'], 'zh')}")
_rule(r"Размечено моделью: (?P<n>\d+), ошибок: (?P<e>\d+), за (?P<t>\d+) с\.",
      lambda m: f"Images tagged by the model: {m['n']}; errors: {m['e']}; time: {m['t']} s.",
      lambda m: f"模型标注完成：{m['n']} 张；错误：{m['e']} 个；耗时：{m['t']} 秒。")
_rule(r"В среднем (?P<sec>[\d.]+) с на картинку; токенов на запрос: промпт ~(?P<p>\d+), ответ ~(?P<a>\d+)\.",
      lambda m: f"Average: {m['sec']} s/image; tokens per request: prompt ~{m['p']}, response ~{m['a']}.",
      lambda m: f"平均每张图片 {m['sec']} 秒；每次请求的 token 数：提示词约 {m['p']}，回答约 {m['a']}。")
_rule(r"Подсказка: время в основном уходит на текст ответа\. «--level fast» сокращает его в 3–4 раза;",
      "Tip: most time is spent generating the response text. “--level fast” reduces it by 3–4×;",
      "提示：大部分时间用于生成回答文本。使用“--level fast”可将耗时缩短约 3–4 倍；")
_rule(r"Подсказка: попробуйте --workers 3 \(и включите параллельные запросы у модели в LM Studio\)\.",
      "Tip: try --workers 3 (and enable parallel requests for the model in LM Studio).",
      "提示：尝试 --workers 3（并在 LM Studio 中为模型启用并行请求）。")
_rule(r"Эмоции: у (?P<n>\d+) картинок лиц быть не может \(пейзаж, схемы, предметы…\), модель не нужна\.",
      lambda m: f"Expressions: {m['n']} images cannot contain faces (landscapes, diagrams, objects, etc.); no model call needed.",
      lambda m: f"表情分析：{m['n']} 张图片不可能包含人脸（风景、示意图、物品等），无需调用模型。")
_rule(r"Определяю эмоции на лицах: (?P<n>\d+) картинок \(быстрый проход\)\.",
      lambda m: f"Detecting facial expressions in {m['n']} images (quick pass).", lambda m: f"正在快速识别 {m['n']} 张图片中的面部表情。")
_rule(r"Эмоции определены для (?P<n>\d+) картинок\.", lambda m: f"Facial expressions detected for {m['n']} images.", lambda m: f"已识别 {m['n']} 张图片中的面部表情。")
_rule(r"Заметки «что сказано в книге»: (?P<n>\d+) картинок \(по тексту рядом\), без текста: (?P<e>\d+)\.",
      lambda m: f"“In the book” notes: {m['n']} images (based on nearby text); without text: {m['e']}.",
      lambda m: f"“书中说明”备注：{m['n']} 张图片（根据附近文本）；无文本：{m['e']} 张。")
_rule(r"Заметок добавлено: (?P<n>\d+)\.", lambda m: f"Notes added: {m['n']}.", lambda m: f"新增备注：{m['n']} 条。")

# Notes generation.
_rule(r"PDF «(?P<t>.+)» не найден по пути (?P<p>.+) — беру только уже сохранённый текст\.",
      lambda m: f"PDF “{m['t']}” was not found at {m['p']}; using only text already saved.",
      lambda m: f"未在路径 {m['p']} 找到 PDF“{m['t']}”；仅使用已保存的文本。")
_rule(r"Контекст модели в LM Studio: (?P<ctx>\d+) токенов → за один запрос можно отдать до ~(?P<chars>\d+) знаков текста\.",
      lambda m: f"LM Studio context: {m['ctx']} tokens → up to ~{m['chars']} text characters per request.",
      lambda m: f"LM Studio 上下文长度：{m['ctx']} tokens → 每次请求最多可提供约 {m['chars']} 个文本字符。")
_rule(r"Чтобы брать главу целиком, увеличьте Context Length в настройках загрузки модели \(16384–32768\)\.",
      "To process a whole chapter at once, increase Context Length in the model loading settings (16384–32768).",
      "如需一次处理整章，请在模型加载设置中增大 Context Length（16384–32768）。")
_rule(r"контекст модели переполнен — режу кусок пополам \((?P<n>\d+) знаков\)",
      lambda m: f"model context limit exceeded — splitting the chunk in half ({m['n']} characters)",
      lambda m: f"模型上下文已满——将文本块拆分为两半（{m['n']} 个字符）")
_rule(r"Прочитал текст страниц из PDF «(?P<t>.+)»: (?P<n>\d+)\.", lambda m: f"Read page text from PDF “{m['t']}”: {m['n']}.", lambda m: f"已从 PDF“{m['t']}”读取页面文本：{m['n']}。")
_rule(r"В «(?P<t>.+)» почти нет текста \(страницы — картинки, у PDF нет текстового слоя\)\. Конспект строится по тексту рядом с иллюстрациями, если он есть\.",
      lambda m: f"“{m['t']}” contains almost no text (its pages are images; the PDF has no text layer). Notes will use text near illustrations, if available.",
      lambda m: f"“{m['t']}”几乎没有文本（页面为图片，PDF 没有文本层）。如有可用内容，将根据插图附近的文本生成笔记。")
_rule(r"Неизвестный ключ «(?P<k>.+)» — допустимы предметы и темы из taxonomy\.py \(например nose, head,",
      lambda m: f"Unknown key “{m['k']}” — use subjects and topics from taxonomy.py (for example nose, head,",
      lambda m: f"未知键“{m['k']}”——请使用 taxonomy.py 中定义的主体或主题（例如 nose、head、")
_rule(r"Конспекты: (?P<n>\d+) шт\., модель «(?P<model>.+)», язык: (?P<lang>.+)\.",
      lambda m: f"Notes: {m['n']} items, model “{m['model']}”, language: {_language_label(m['lang'], 'en')}.", lambda m: f"笔记：{m['n']} 项，模型“{m['model']}”，语言：{_language_label(m['lang'], 'zh')}。")
_rule(r"«(?P<label>.+)» — «(?P<book>.+)»: уже есть \(--notes-refresh пересоздаст\)",
      lambda m: f"“{_taxonomy_labels(m['label'], 'en')}” — “{m['book']}”: already exists (--notes-refresh will regenerate it)",
      lambda m: f"“{_taxonomy_labels(m['label'], 'zh')}”——“{m['book']}”：已存在（--notes-refresh 将重新生成）")
_rule(r"«(?P<label>.+)» — «(?P<book>.+)»: в книге не нашлось подходящего текста",
      lambda m: f"“{_taxonomy_labels(m['label'], 'en')}” — “{m['book']}”: no relevant text found in the book",
      lambda m: f"“{_taxonomy_labels(m['label'], 'zh')}”——“{m['book']}”：书中未找到相关文本")
_rule(r"«(?P<label>.+)» — «(?P<book>.+)»: (?P<p>\d+) стр\., (?P<c>\d+) знаков, запросов к модели: (?P<q>\d+)",
      lambda m: f"“{_taxonomy_labels(m['label'], 'en')}” — “{m['book']}”: {m['p']} pages, {m['c']} characters, model requests: {m['q']}",
      lambda m: f"“{_taxonomy_labels(m['label'], 'zh')}”——“{m['book']}”：{m['p']} 页，{m['c']} 个字符，模型请求：{m['q']} 次")
_rule(r"ошибка модели: (?P<e>.+)", lambda m: f"model error: {translate_error(m['e'], 'en')}", lambda m: f"模型错误：{translate_error(m['e'], 'zh')}")
_rule(r"модель не нашла в тексте полезного по этой теме", "the model found no useful information on this topic in the text", "模型未能在文本中找到与此主题相关的有用信息")
_rule(r"Конспекты сохранены: (?P<p>.+) \(и показываются в report\.html при выборе предмета\)\.",
      lambda m: f"Notes saved to: {m['p']} (also shown in report.html when a subject is selected).",
      lambda m: f"笔记已保存至：{m['p']}（在 report.html 中选择主体后也会显示）。")

_rule(r"В «(?P<title>.+)» почти нет текста \(страницы — картинки, у PDF нет текстового слоя\)\. Конспект строится по тексту, поэтому сначала пусть модель прочитает страницы: python import_book\.py (?P<cmd>.+)",
      lambda m: f"“{m['title']}” contains almost no text (its pages are images and the PDF has no text layer). Notes require text, so first let the model read the pages: python import_book.py {m['cmd']}",
      lambda m: f"“{m['title']}”几乎没有文本（页面为图片，PDF 没有文本层）。笔记需要文本内容，请先让模型读取页面：python import_book.py {m['cmd']}")
# Compound lines and per-item progress (the dynamic part includes taxonomy labels).
_rule(r"Похоже, это скан: на (?P<a>\d+) из (?P<b>\d+) страниц картинка занимает весь лист\. Каждая страница будет одной единицей разметки\.",
      lambda m: f"This appears to be a scan: the image fills the page on {m['a']} of {m['b']} pages. Each page will be treated as one analysis item.",
      lambda m: f"这似乎是扫描件：{m['b']} 页中有 {m['a']} 页的图片占满整页。每一页都将作为一个独立的分析项目。")
_rule(r"Разметка моделью «(?P<model>.+)», уровень «(?P<level>.+)»: (?P<n>\d+) картинок \(картинка для модели (?P<side>\d+) px, параллельных запросов: (?P<w>\d+)\)\.",
      lambda m: f"Tagging with model “{m['model']}”, level “{_level_word(m['level'], 'en')}”: {m['n']} images (model image size: {m['side']} px, parallel requests: {m['w']}).",
      lambda m: f"使用模型“{m['model']}”进行标注，级别“{_level_word(m['level'], 'zh')}”：{m['n']} 张图片（模型图片尺寸：{m['side']} px，并行请求：{m['w']}）。")
_rule(r"Без модели: пустых/декоративных (?P<a>\d+), дублей (?P<b>\d+)\. В модель уйдёт (?P<n>\d+)\.",
      lambda m: f"Without a model: {m['a']} blank/decorative images, {m['b']} duplicates. Images sent to the model: {m['n']}.",
      lambda m: f"无需模型：空白/装饰图 {m['a']} 张，重复图 {m['b']} 张。将发送给模型：{m['n']} 张。")
_rule(r"\[(?P<k>\d+)/(\d+)\] стр\. (?P<p>\d+): (?P<detail>.+) \(уверенность (?P<c>[\d.]+)\), осталось ~(?P<eta>\d+) с",
      lambda m: f"[{m['k']}/{m[2]}] page {m['p']}: {_taxonomy_labels(m['detail'], 'en')} (confidence {m['c']}), ~{m['eta']} s remaining",
      lambda m: f"[{m['k']}/{m[2]}] 第 {m['p']} 页：{_taxonomy_labels(m['detail'], 'zh')}（置信度 {m['c']}），预计剩余约 {m['eta']} 秒")
_rule(r"Без модели: пустых/декоративных (?P<a>\d+), дублей (?P<b>\d+)\.",
      lambda m: f"Without a model: {m['a']} blank/decorative images, {m['b']} duplicates.",
      lambda m: f"无需模型：空白/装饰图 {m['a']} 张，重复图 {m['b']} 张。")
_rule(r"Контекст модели в LM Studio: (?P<ctx>\d+) токенов → за один запрос можно отдать до ~(?P<chars>\d+) знаков текста\. Чтобы брать главу целиком, увеличьте Context Length в настройках загрузки модели \((?P<range>\d+–\d+)\)\.",
      lambda m: f"  LM Studio context: {m['ctx']} tokens → up to ~{m['chars']} text characters per request. To fit a whole chapter, increase Context Length in model loading settings ({m['range']}).",
      lambda m: f"  LM Studio 上下文长度：{m['ctx']} tokens → 每次请求最多可提供约 {m['chars']} 个字符。若要放入整章，请在模型加载设置中增大 Context Length（{m['range']}）。")
_rule(r"(?P<prefix>\s*)Прочитал текст страниц из PDF «(?P<t>.+)»: (?P<n>\d+)\.",
      lambda m: f"{m['prefix']}Read page text from PDF “{m['t']}”: {m['n']}.",
      lambda m: f"{m['prefix']}已从 PDF“{m['t']}”读取页面文本：{m['n']}。")
_rule(r"  стр\. (?P<p>\d+): (?P<kind>ошибка|не удалось) — (?P<e>.+)",
      lambda m: f"  Page {m['p']}: {m['kind']} — {translate_error(m['e'], 'en')}",
      lambda m: f"  第 {m['p']} 页：{('error' if m['kind']=='ошибка' else 'failed')}——{translate_error(m['e'], 'zh')}")
_rule(r"\[(?P<k>\d+)/(\d+)\] (?P<kind>ошибка): (?P<e>.+)",
      lambda m: f"[{m['k']}/{m[2]}] error: {translate_error(m['e'], 'en')}",
      lambda m: f"[{m['k']}/{m[2]}] 错误：{translate_error(m['e'], 'zh')}")
_rule(r"Не удалось перевести подписи карточек: (?P<e>.+)",
      lambda m: f"Could not translate card captions: {translate_error(m['e'], 'en')}",
      lambda m: f"无法翻译卡片说明：{translate_error(m['e'], 'zh')}")
_rule(r"Ошибка перевода подписей карточек: (?P<e>.+)",
      lambda m: f"Card caption translation error: {translate_error(m['e'], 'en')}",
      lambda m: f"卡片说明翻译错误：{translate_error(m['e'], 'zh')}")
_rule(r"Ошибка LM Studio: (?P<e>.+)", lambda m: f"LM Studio error: {translate_error(m['e'], 'en')}",
      lambda m: f"LM Studio 错误：{translate_error(m['e'], 'zh')}")

# Remaining compound progress/status messages used by importer, analyzer and notes.
_rule(r"Итого в библиотеке(?P<book> по этой книге)?: (?P<n>\d+) картинок, размечено по новой схеме: (?P<a>\d+)\.",
      lambda m: f"Library total{' for this book' if m['book'] else ''}: {m['n']} images; tagged with the current schema: {m['a']}.",
      lambda m: f"资料库总计{'（本书）' if m['book'] else ''}：{m['n']} 张图片；按当前分类方案完成标注：{m['a']} 张。")
_rule(r"Картинок не найдено, но на страницах есть изображения на весь лист \(похоже на скан с текстовым слоем\)\. Запустите с --mode auto или --mode pages\.",
      "No figures were found, but some pages contain full-page images (possibly scans with a text layer). Run with --mode auto or --mode pages.",
      "未找到插图，但部分页面包含整页图片（可能是带文本层的扫描件）。请使用 --mode auto 或 --mode pages 重新运行。")
_rule(r"(?P<n>\d+) картинок размечены по старой схеме \(только части тела\) — размечаю заново по новой\.",
      lambda m: f"Re-tagging {m['n']} images that use the old schema (body parts only) with the current schema.",
      lambda m: f"正在使用当前分类方案重新标注 {m['n']} 张旧方案图片（旧方案仅包含身体部位）。")
_rule(r"(?P<n>\d+) картинок размечены на более низком уровне — дорабатываю до уровня «(?P<level>.+)»\.",
      lambda m: f"Upgrading {m['n']} images from a lower analysis level to “{_level_word(m['level'], 'en')}”.",
      lambda m: f"正在将 {m['n']} 张图片从较低分析级别升级到“{_level_word(m['level'], 'zh')}”。")
_rule(r"\[(?P<k>\d+)/(\d+)\] стр\. (?P<p>\d+): (?P<detail>.+) \(уверенность (?P<c>[\d.]+)\), осталось ~(?P<eta>\d+) с",
      lambda m: f"[{m['k']}/{m[2]}] page {m['p']}: {_taxonomy_labels(m['detail'], 'en')} (confidence {m['c']}), ~{m['eta']} s remaining",
      lambda m: f"[{m['k']}/{m[2]}] 第 {m['p']} 页：{_taxonomy_labels(m['detail'], 'zh')}（置信度 {m['c']}），预计剩余约 {m['eta']} 秒")
_rule(r"\[(?P<k>\d+)/(\d+)\] стр\. (?P<p>\d+): ошибка — (?P<e>.+)",
      lambda m: f"[{m['k']}/{m[2]}] page {m['p']}: error — {translate_error(m['e'], 'en')}",
      lambda m: f"[{m['k']}/{m[2]}] 第 {m['p']} 页：错误——{translate_error(m['e'], 'zh')}")
_rule(r"Контекст модели в LM Studio: (?P<ctx>\d+) токенов → за один запрос можно отдать до ~(?P<chars>\d+) знаков текста\. Чтобы брать главу целиком, увеличьте Context Length в настройках загрузки модели \((?P<range>\d+–\d+)\)\.",
      lambda m: f"LM Studio context: {m['ctx']} tokens → up to ~{m['chars']} text characters per request. To fit a whole chapter, increase Context Length in model loading settings ({m['range']}).",
      lambda m: f"LM Studio 上下文长度：{m['ctx']} tokens → 每次请求最多可提供约 {m['chars']} 个字符。若要放入整章，请在模型加载设置中增大 Context Length（{m['range']}）。")
_rule(r"(?P<lead>\s*)Контекст модели в LM Studio: (?P<ctx>\d+) токенов → за один запрос можно отдать до ~(?P<chars>\d+) знаков текста\. Чтобы брать главу целиком, увеличьте Context Length в настройках загрузки модели \((?P<range>\d+–\d+)\)\.",
      lambda m: f"{m['lead']}LM Studio context: {m['ctx']} tokens → up to ~{m['chars']} text characters per request. To fit a whole chapter, increase Context Length in model loading settings ({m['range']}).",
      lambda m: f"{m['lead']}LM Studio 上下文长度：{m['ctx']} tokens → 每次请求最多可提供约 {m['chars']} 个字符。若要放入整章，请在模型加载设置中增大 Context Length（{m['range']}）。")
_rule(r"«(?P<label>.+)» — «(?P<book>.+)»: (?P<p>\d+) стр\., (?P<c>\d+) знаков, запросов к модели: (?P<q>\d+)(?P<extra>.*)",
      lambda m: f"“{m['label']}” — “{m['book']}”: {m['p']} pages, {m['c']} characters, model requests: {m['q']}{' (whole chapter in one request)' if 'глава целиком в одном запросе' in m['extra'] else ''}{_notes_how(m['extra'], 'en')}",
      lambda m: f"“{m['label']}”——“{m['book']}”：{m['p']} 页，{m['c']} 个字符，模型请求：{m['q']} 次{'（整章在一次请求中处理）' if 'глава целиком в одном запросе' in m['extra'] else ''}{_notes_how(m['extra'], 'zh')}")
_rule(r"Не найден шрифт для языка «(?P<lang>.+)», поэтому вписать перевод в картинку нельзя\. Укажите файл шрифта: --font (?P<font>[^ ]+) \(для китайского — (?P<zh>[^,]+), для корейского — (?P<ko>[^)]+)\)\. Пока страницы будут прочитаны и переведены текстом \(режим read\)\.",
      lambda m: f"No font found for “{m['lang']}”, so translated text cannot be rendered onto images. Specify a font file: --font {m['font']} (for Chinese use {m['zh']}; for Korean use {m['ko']}). Pages will be read and translated as text for now (read mode).",
      lambda m: f"未找到“{m['lang']}”字体，因此无法将译文写入图片。请指定字体文件：--font {m['font']}（中文使用 {m['zh']}；韩文使用 {m['ko']}）。目前将以文本方式读取并翻译页面（read 模式）。")
_rule(r"OCR-движки не найдены \((?P<status>.+)\)\. Использую встроенный поиск текста \+ vision-модель — это медленнее и хуже на мелком тексте\. Как поставить Tesseract на Windows — README, «OCR на Windows»\.",
      lambda m: f"No OCR engines found ({translate_ocr_status(m['status'], 'en')}). Using built-in text detection + vision model; this is slower and less accurate on small text. See README, “OCR on Windows” for Tesseract installation.",
      lambda m: f"未找到 OCR 引擎（{translate_ocr_status(m['status'], 'zh')}）。将使用内置文本检测 + 视觉模型；速度较慢，对小字的识别效果也较差。Tesseract 安装说明请参阅 README 中的“OCR on Windows”。")
_rule(r"OCR «(?P<engine>.+)» недоступен: (?P<status>.+)\. Использую встроенный поиск текста \+ vision-модель\.",
      lambda m: f"OCR “{m['engine']}” is unavailable: {translate_ocr_status(m['status'], 'en')}. Using built-in text detection + vision model.",
      lambda m: f"OCR“{m['engine']}”不可用：{translate_ocr_status(m['status'], 'zh')}。将使用内置文本检测 + 视觉模型。")
_rule(r"Неизвестный ключ «(?P<k>.+)» — допустимы предметы и темы из taxonomy\.py \(например nose, head, landscape, composition\) или all\.",
      lambda m: f"Unknown key “{m['k']}” — use subjects and topics from taxonomy.py (for example nose, head, landscape, composition, or all).",
      lambda m: f"未知键“{m['k']}”——请使用 taxonomy.py 中定义的主体或主题（例如 nose、head、landscape、composition 或 all）。")
_rule(r"Заметки «что сказано в книге»: (?P<n>\d+) картинок \(по тексту рядом\), без текста: (?P<e>\d+)\.",
      lambda m: f"“In the book” notes: {m['n']} images (based on nearby text); without text: {m['e']}.",
      lambda m: f"“书中说明”备注：{m['n']} 张图片（根据附近文本）；无文本：{m['e']} 张。")
_rule(r"Эмоции: у (?P<n>\d+) картинок лиц быть не может \(пейзаж, схемы, предметы…\), модель не нужна\.",
      lambda m: f"Expressions: {m['n']} images cannot contain faces (landscapes, diagrams, objects, etc.); no model call needed.",
      lambda m: f"表情分析：{m['n']} 张图片不可能包含人脸（风景、示意图、物品等），无需调用模型。")
_rule(r"Подсказка: время в основном уходит на текст ответа\. «--level fast» сокращает его в 3–4 раза; потом нужные предметы можно доработать: --level full --only-subject nose,mouth\.",
      "Tip: most time is spent generating response text. “--level fast” reduces this by 3–4×; you can later refine specific subjects with --level full --only-subject nose,mouth.",
      "提示：大部分时间用于生成回答文本。“--level fast”可将耗时缩短约 3–4 倍；之后可使用 --level full --only-subject nose,mouth 深入分析指定主体。")
# OCR engine messages.
_rule(r"OCR «(?P<e>.+)» недоступен: (?P<s>.+)\. Использую встроенный поиск текста \+ vision-модель\.",
      lambda m: f"OCR “{m['e']}” is unavailable: {translate_ocr_status(m['s'], 'en')}. Using built-in text detection + vision model.",
      lambda m: f"OCR“{m['e']}”不可用：{translate_ocr_status(m['s'], 'zh')}。将使用内置文本检测 + 视觉模型。")
_rule(r"OCR-движки не найдены \((?P<s>.+)\)\. Использую встроенный поиск текста \+ vision-модель\.",
      lambda m: f"No OCR engines found ({translate_ocr_status(m['s'], 'en')}). Using built-in text detection + vision model.",
      lambda m: f"未找到 OCR 引擎（{translate_ocr_status(m['s'], 'zh')}）。将使用内置文本检测 + 视觉模型。")



def _engine_label(value: str, lang: str) -> str:
    value = value.strip()
    known = {
        "встроенный поиск + vision-модель": ("built-in detection + vision model", "内置文本检测 + 视觉模型"),
        "встроенный поиск текста + vision-модель": ("built-in text detection + vision model", "内置文本检测 + 视觉模型"),
    }
    pair = known.get(value)
    return pair[0 if lang == "en" else 1] if pair else value


def _translate_what(value: str, lang: str) -> str:
    labels = {"pages": ("pages", "页面"), "cards": ("cards", "卡片"),
              "notes": ("notes", "笔记"), "all": ("all", "全部")}
    rendered = [labels.get(part.strip(), (part.strip(), part.strip()))[0 if lang == "en" else 1]
                for part in value.split(",")]
    return ", ".join(rendered) if lang == "en" else "、".join(rendered)


def _language_label(value: str, lang: str) -> str:
    """Показывает названия поддерживаемых языков на языке интерфейса."""
    key = value.strip().lower()
    known = {
        "russian": ("Russian", "俄语"), "русский": ("Russian", "俄语"),
        "english": ("English", "英语"), "английский": ("English", "英语"),
        "chinese": ("Chinese", "中文"), "китайский": ("Chinese", "中文"),
        "korean": ("Korean", "韩语"), "корейский": ("Korean", "韩语"),
        "japanese": ("Japanese", "日语"), "японский": ("Japanese", "日语"),
        "german": ("German", "德语"), "немецкий": ("German", "德语"),
        "french": ("French", "法语"), "французский": ("French", "法语"),
        "spanish": ("Spanish", "西班牙语"), "испанский": ("Spanish", "西班牙语"),
    }
    pair = known.get(key)
    return pair[0 if lang == "en" else 1] if pair else value


def _level_word(value: str, lang: str) -> str:
    key = value.strip().lower()
    return {"быстрый": "fast" if lang == "en" else "快速", "средний": "medium" if lang == "en" else "中等",
            "полный": "full" if lang == "en" else "完整"}.get(key, value)


def _level_labels(text: str, lang: str) -> str:
    for ru, en, zh in (("быстрый", "fast", "快速"), ("средний", "medium", "中等"), ("полный", "full", "完整"),
                       ("не указан", "not specified", "未指定")):
        text = text.replace(ru, en if lang == "en" else zh)
    return text


def _taxonomy_labels(text: str, lang: str) -> str:
    try:
        import taxonomy as tx
        groups = [
            (tx._EN_DOMAINS, tx._ZH_DOMAINS), (tx._EN_SUBJECTS, tx._ZH_SUBJECTS),
            (tx._EN_TOPICS, tx._ZH_TOPICS), (tx._EN_EXPRESSIONS, tx._ZH_EXPRESSIONS),
            (tx._EN_KINDS, tx._ZH_KINDS), (tx._EN_MEDIUMS, tx._ZH_MEDIUMS),
        ]
        replacements: dict[str, str] = {}
        for en_map, zh_map in groups:
            ru_map = None
            if en_map is tx._EN_DOMAINS: ru_map = tx.DOMAINS
            elif en_map is tx._EN_SUBJECTS: ru_map = tx.SUBJECTS
            elif en_map is tx._EN_TOPICS: ru_map = tx.TOPICS
            elif en_map is tx._EN_EXPRESSIONS: ru_map = tx.EXPRESSIONS
            elif en_map is tx._EN_KINDS: ru_map = tx.KINDS
            elif en_map is tx._EN_MEDIUMS: ru_map = tx.MEDIUMS
            if ru_map:
                for key, ru in ru_map.items():
                    if key in en_map:
                        replacements[ru] = en_map[key] if lang == "en" else zh_map[key]
        for ru, en, zh in ((g, tx._EN_TOPIC_GROUPS[g], tx._ZH_TOPIC_GROUPS[g]) for g in tx._EN_TOPIC_GROUPS):
            replacements[ru] = en if lang == "en" else zh
        for ru in sorted(replacements, key=len, reverse=True):
            text = text.replace(ru, replacements[ru])
    except Exception:
        pass
    return text


def _notes_how(text: str, lang: str) -> str:
    if not text:
        return ""
    # The titles themselves are book metadata and intentionally stay unchanged;
    # localize the explanatory framing and dynamic page-count fragments.
    if lang == "en":
        text = re.sub(r"глава целиком: (.*?) — (\d+) стр\.", r"whole chapter: \1 — \2 pages", text)
        text = re.sub(r"разделы по запросу «(.*?)»: (.*?) — целиком, (\d+) стр\.",
                      r"sections matching “\1”: \2 — full sections, \3 pages", text)
        text = re.sub(r"ещё по смыслу \(картинки и упоминания\): (\d+) стр\.",
                      r"additional semantic matches (images and mentions): \1 pages", text)
    else:
        text = re.sub(r"глава целиком: (.*?) — (\d+) стр\.", r"整章：\1 — \2 页", text)
        text = re.sub(r"разделы по запросу «(.*?)»: (.*?) — целиком, (\d+) стр\.",
                      r"匹配查询“\1”的章节：\2 — 完整章节，共 \3 页", text)
        text = re.sub(r"ещё по смыслу \(картинки и упоминания\): (\d+) стр\.",
                      r"其他语义匹配（图片和提及）：\1 页", text)
    text = text.replace("по заголовкам", "by headings" if lang == "en" else "按标题")
    text = re.sub(r"(\d+) стр\.", r"\1 pages" if lang == "en" else r"\1 页", text)
    text = text.replace("глава целиком в одном запросе", "whole chapter in one request" if lang == "en" else "整章在一次请求中处理")
    return text


def _render_note(text: str, lang: str) -> str:
    for ru, en, zh in (("блоков текста:", "text blocks:", "文本块："), ("не поместились:", "overflow:", "未能放入："),
                       ("текст не найден", "no text found", "未找到文本")):
        text = text.replace(ru, en if lang == "en" else zh)
    return text


def _translate_progress_suffix(text: str, lang: str) -> str:
    if not text:
        return ""
    if "ответ оборван по лимиту токенов" in text:
        text = text.replace("ответ оборван по лимиту токенов", "response truncated by token limit" if lang == "en" else "回答因 token 限制而被截断")
    if "ВНИМАНИЕ: ответ не на «" in text:
        match = re.search(r"ВНИМАНИЕ: ответ не на «(.+?)»", text)
        if match:
            target = _language_label(match[1], lang)
            head = (f"WARNING: response is not in “{target}”" if lang == "en"
                    else f"注意：回答并非使用“{target}”")
            text = text[:match.start()] + head + text[match.end():]
        text = text.replace(", повторите перевод этой страницы", "; retry this page" if lang == "en" else "，请重新翻译此页")
    return text


def translate_ocr_status(text: str, lang: str) -> str:
    """Локализует диагностические статусы OCR, сохраняя pip-команды и детали исключений."""
    if not text or lang == "ru":
        return text
    pairs = [
        ("не установлен Python-пакет pytesseract", "Python package pytesseract is not installed", "未安装 Python 包 pytesseract"),
        ("не найден исполняемый файл Tesseract-OCR", "Tesseract-OCR executable was not found", "未找到 Tesseract-OCR 可执行文件"),
        ("программа Tesseract не найдена", "Tesseract executable was not found", "未找到 Tesseract 程序"),
        ("нет языковых данных: ", "missing language data: ", "缺少语言数据："),
        ("Tesseract не запускается: ", "Tesseract failed to start: ", "Tesseract 启动失败："),
        ("пакет найден, но тестовый запуск не удался: ", "package found, but the test run failed: ", "已找到软件包，但测试运行失败："),
        ("пакет найден, но не импортируется: ", "package found, but it cannot be imported: ", "已找到软件包，但无法导入："),
        ("не установлен (установите локально: ", "not installed (install locally: ", "未安装（请在本地环境中安装："),
        ("; для Python ", "; for Python ", "；对于 Python "),
        (" нет полного набора готовых зависимостей EasyOCR, создайте .venv на Python ", " EasyOCR dependencies are not all available as prebuilt packages; create the .venv with Python ", " 尚无完整的 EasyOCR 预编译依赖，请使用 Python "),
        ("пакет установлен", "package installed", "软件包已安装"),
        ("но импортировать не удалось", "but import failed", "但导入失败"),
        ("тестовый запуск не удался", "test run failed", "测试运行失败"),
        ("языки не установлены", "language data is not installed", "未安装语言数据"),
        ("ошибка импорта", "import error", "导入错误"),
        ("ошибка запуска", "startup error", "启动错误"),
        ("не установлен", "not installed", "未安装"),
        ("не найден", "not found", "未找到"),
    ]
    for ru, en, zh in pairs:
        text = text.replace(ru, en if lang == "en" else zh)
    # OCR diagnostics embed Python exception details after a translated prefix.
    # Translate their known wording too, while keeping exception class names.
    embedded = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception):\s*[^;]+")
    text = embedded.sub(lambda m: translate_error(m.group(0), lang), text)
    return text


def _translate_exception_detail(detail: str, lang: str) -> str:
    """Локализует узнаваемые сообщения Python/ОС, не меняя пути и имена модулей."""
    if not detail:
        return detail
    exact = {
        "пустое название подборки": ("Collection name cannot be empty", "收藏集名称不能为空"),
        "нет такой подборки": ("Collection not found", "未找到该收藏集"),
        "нет такой книги": ("Book not found", "未找到该书籍"),
        "Книга не найдена в библиотеке.": ("Book was not found in the library", "资料库中未找到该书籍"),
        "Файл не найден.": ("File not found", "未找到文件"),
    }
    if detail in exact:
        return exact[detail][0 if lang == "en" else 1]

    patterns = [
        (r"cannot access local variable '([^']+)' where it is not associated with a value",
         lambda m: f"cannot access local variable '{m[1]}': it has not been assigned a value",
         lambda m: f"无法访问局部变量 '{m[1]}'：该变量尚未赋值"),
        (r"""No module named ['"]?([^'"]+)['"]?""",
         lambda m: f"No module named '{m[1]}'",
         lambda m: f"缺少 Python 模块 '{m[1]}'"),
        (r"No such file or directory: (.+)",
         lambda m: f"No such file or directory: {m[1]}",
         lambda m: f"文件或目录不存在：{m[1]}"),
        (r"Permission denied: (.+)",
         lambda m: f"Permission denied: {m[1]}",
         lambda m: f"访问被拒绝：{m[1]}"),
        (r"invalid literal for int\(\) with base 10: (.+)",
         lambda m: f"Invalid decimal integer: {m[1]}",
         lambda m: f"无法将 {m[1]} 解析为十进制整数"),
        (r"cannot identify image file (.+)",
         lambda m: f"Cannot identify image file {m[1]}",
         lambda m: f"无法识别图像文件 {m[1]}"),
        (r"cannot open resource",
         lambda m: "Cannot open resource",
         lambda m: "无法打开资源"),
        (r"database is locked",
         lambda m: "Database is locked",
         lambda m: "数据库已被锁定"),
        (r"no such table: (.+)",
         lambda m: f"No such table: {m[1]}",
         lambda m: f"不存在此数据表：{m[1]}"),
    ]
    for pattern, en_render, zh_render in patterns:
        m = re.fullmatch(pattern, detail, re.S)
        if m:
            return en_render(m) if lang == "en" else zh_render(m)

    # Russian OS messages commonly seen in Windows exception text.
    russian_fragments = [
        ("Не удается найти указанный файл", "The system cannot find the file specified", "系统找不到指定的文件"),
        ("Системе не удается найти указанный путь", "The system cannot find the path specified", "系统找不到指定的路径"),
        ("Отказано в доступе", "Access is denied", "访问被拒绝"),
        ("Недостаточно места на диске", "Not enough disk space", "磁盘空间不足"),
        ("Файл занят другим процессом", "The file is being used by another process", "文件正被另一个进程占用"),
    ]
    for ru, en, zh in russian_fragments:
        detail = detail.replace(ru, en if lang == "en" else zh)
    return detail


def translate_error(text: str, lang: str) -> str:
    """Переводит распространённые ошибки LM Studio/Python; технические коды и URL оставляет."""
    if not text:
        return text
    fixed = {
        "Таймаут ответа модели (увеличьте --timeout или возьмите модель поменьше).":
            ("Model response timed out (increase --timeout or use a smaller model).", "模型响应超时（请增大 --timeout 或使用更小的模型）。"),
        "Сервер вернул не JSON.": ("The server returned a non-JSON response.", "服务器返回的内容不是 JSON。"),
        "Не удалось получить ответ сервера.": ("Could not get a response from the server.", "无法获取服务器响应。"),
        "В LM Studio не загружено ни одной чат-модели. Загрузите vision-модель.":
            ("No chat model is loaded in LM Studio. Load a vision model.", "LM Studio 中未加载聊天模型。请加载视觉模型。"),
        "Неожиданный формат ответа сервера.": ("Unexpected server response format.", "服务器响应格式异常。"),
        "Не удалось получить ответ от модели.": ("Could not get a response from the model.", "无法获取模型响应。"),
        "Не задана embedding-модель (--embed-model).": ("No embedding model specified (--embed-model).", "未指定 embedding 模型（--embed-model）。"),
        "Число векторов не совпало с числом текстов.": ("The number of vectors does not match the number of texts.", "向量数量与文本数量不匹配。"),
        "В библиотеке нет книг — сначала импортируйте PDF.": ("There are no books in the library — import a PDF first.", "资料库中没有书籍——请先导入 PDF。"),
    }
    if text in fixed:
        return fixed[text][0 if lang == "en" else 1]

    # Messages raised by the application itself: translate the human-readable
    # framing, while preserving provider payloads, identifiers, paths and codes.
    wrapped = [
        (r"Отчёт (обновлён|готов): (.*)",
         lambda m: f"Report {'updated' if m[1] == 'обновлён' else 'ready'}: {m[2]}",
         lambda m: f"报告{'已更新' if m[1] == 'обновлён' else '已生成'}：{m[2]}"),
        (r"--pages: формат «5» или «1-60»", lambda m: "--pages: use the format “5” or “1-60”",
         lambda m: "--pages：格式应为“5”或“1-60”"),
        (r"--pages: в книге (\d+) страниц", lambda m: f"--pages: the book has {m[1]} pages",
         lambda m: f"--pages：本书共 {m[1]} 页"),
        (r"Файл не найден: (.*)", lambda m: f"File not found: {m[1]}", lambda m: f"找不到文件：{m[1]}"),
        (r"В библиотеке нет книги с номером (\d+)\.", lambda m: f"There is no book number {m[1]} in the library.",
         lambda m: f"资料库中没有编号为 {m[1]} 的书籍。"),
        (r"Не удалось разобрать JSON из ответа модели: (.*)",
         lambda m: f"Could not parse JSON from the model response: {m[1]}",
         lambda m: f"无法解析模型响应中的 JSON：{m[1]}"),
        (r"Сервер отклонил запрос: (.*)",
         lambda m: f"The server rejected the request: {m[1]}",
         lambda m: f"服务器拒绝了请求：{m[1]}"),
        (r"Не удалось открыть PDF «(?P<f>.+)»: файл повреждён, это не PDF или он защищён паролем(?: \((?P<d>.*)\))?",
         lambda m: f"Could not open PDF “{m['f']}”: the file is damaged, is not a PDF, or is password-protected" + (f" ({m['d']})" if m['d'] else ""),
         lambda m: f"无法打开 PDF「{m['f']}」：文件已损坏、不是 PDF 或受密码保护" + (f"（{m['d']}）" if m['d'] else "")),
        (r"Embedding-запрос отклонён: (.*)",
         lambda m: f"Embedding request rejected: {m[1]}",
         lambda m: f"Embedding 请求被拒绝：{m[1]}"),
        (r"LM Studio не отвечает по адресу (.+)\. Откройте вкладку Developer и нажмите Start Server, затем загрузите модель\.",
         lambda m: f"LM Studio is not responding at {m[1]}. Open the Developer tab, click Start Server, then load a model.",
         lambda m: f"LM Studio 未在 {m[1]} 响应。请打开 Developer 选项卡，点击 Start Server，然后加载模型。"),
    ]
    for pat, en_render, zh_render in wrapped:
        m = re.fullmatch(pat, text, re.S)
        if m:
            return en_render(m) if lang == "en" else zh_render(m)

    # Common network / OS error details emitted by requests, ONNX and Tesseract.
    fragments = [
        ("Connection refused", "Connection refused", "连接被拒绝"),
        ("Connection reset by peer", "Connection reset by peer", "连接被对端重置"),
        ("The read operation timed out", "The read operation timed out", "读取操作超时"),
        ("No such file or directory", "No such file or directory", "文件或目录不存在"),
        ("Permission denied", "Permission denied", "访问被拒绝"),
        ("database is locked", "database is locked", "数据库已被锁定"),
        ("no such table", "no such table", "不存在此数据表"),
        ("No module named", "No module named", "缺少 Python 模块"),
        ("DLL load failed while importing", "DLL load failed while importing", "导入时 DLL 加载失败"),
        ("DLL load failed", "DLL load failed", "DLL 加载失败"),
        ("while importing", "while importing", "导入时"),
        ("failed to load model", "failed to load model", "模型加载失败"),
    ]
    for source, en_text, zh_text in fragments:
        if source in text:
            text = text.replace(source, en_text if lang == "en" else zh_text)

    m = re.match(r"HTTP (\d+):\s*(.*)", text, re.S)
    if m:
        return f"HTTP {m[1]}: {m[2]}"
    m = re.match(r"Модель «(.+)» не понимает картинки \(тип llm\)\. Загрузите vision-модель \(VLM\) или укажите её через --model\.", text)
    if m:
        return (f'Model “{m[1]}” does not support images (type llm). Load a vision model (VLM) or specify it with --model.'
                if lang == "en" else f'模型“{m[1]}”不支持图片（类型 llm）。请加载视觉模型（VLM）或通过 --model 指定。')
    m = re.match(r"LM Studio не отвечает по адресу (.+)\. Откройте вкладку Developer и нажмите Start Server, затем загрузите модель\.", text)
    if m:
        return (f"LM Studio is not responding at {m[1]}. Open the Developer tab, click Start Server, then load a model."
                if lang == "en" else f"LM Studio 未在 {m[1]} 响应。请打开 Developer 选项卡，点击 Start Server，然后加载模型。")
    if text.startswith("Текст главы не помещается в контекст модели"):
        return ("The chapter text does not fit in the model context. Increase Context Length in LM Studio or reduce the chapter size."
                if lang == "en" else "章节文本超出模型上下文长度。请在 LM Studio 中增大 Context Length，或缩小章节范围。")
    m = re.match(r"неизвестный OCR-движок: (.+)", text)
    if m:
        return (f"Unknown OCR engine: {m[1]}" if lang == "en" else f"未知 OCR 引擎：{m[1]}")
    m = re.match(r"(?P<kind>[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception)):\s*(?P<details>.+)", text, re.S)
    if m:
        details = m['details']
        translated = translate_error(details, lang)
        if translated == details:
            translated = _translate_exception_detail(details, lang)
        return f"{m['kind']}: {translated}"
    # argparse and Python-generated errors have a stable English technical prefix;
    # localize the human-readable part while leaving paths, option names and codes intact.
    m = re.search(r"(?:import_book\.py: )?error: (.+)$", text, re.I)
    if m:
        human = m[1]
        known = {
            "укажите PDF-файл или --book-id / --report / --apply-corrections / --notes / --chapter / --translate / --fill-expressions / --fill-book-notes":
                ("specify a PDF file or one of the supported task options", "请指定 PDF 文件或有效的任务选项"),
            "--workers должно быть не меньше 1": ("--workers must be at least 1", "--workers 必须至少为 1"),
            "укажите PDF-файл или --book-id / --report / --apply-corrections / --notes / --chapter / --translate / --fill-expressions":
                ("specify a PDF file or one of the supported task options", "请指定 PDF 文件或有效的任务选项"),
        }
        translated = known.get(human, (human, human))[0 if lang == "en" else 1]
        return text[:m.start(1)] + translated
    return text


def _all_taxonomy_labels() -> set[str]:
    try:
        import taxonomy as tx
        labels = set(tx.DOMAINS.values()) | set(tx.SUBJECTS.values()) | set(tx.TOPICS.values())
        labels |= set(tx.EXPRESSIONS.values()) | set(tx.KINDS.values()) | set(tx.MEDIUMS.values())
        labels |= set(tx._EN_TOPIC_GROUPS)
        return labels
    except Exception:
        return set()


def localize_line(line: str, lang: str) -> str:
    """Translate one Russian log line. Unknown/user-generated payloads are preserved verbatim."""
    lang = lang if lang in _LANGS else "ru"
    if lang == "ru" or not line:
        return line
    prefix = line[:len(line) - len(line.lstrip())]
    body = line.strip()
    for pattern, en, zh in _RULES:
        m = pattern.fullmatch(body)
        if m:
            try:
                return prefix + (en(m) if lang == "en" else zh(m))
            except Exception:
                break
    # Plain category counters are emitted as “label — count” / “label    count”.
    category_labels = _all_taxonomy_labels()
    count_match = re.fullmatch(r"(.+?)\s+(?:—|–)\s+(\d+)", body)
    if count_match and count_match[1].strip() in category_labels:
        return prefix + f"{_taxonomy_labels(count_match[1].strip(), lang)} — {count_match[2]}"
    compact_count = re.fullmatch(r"(.+?)\s{2,}(\d+)", body)
    if compact_count and compact_count[1].strip() in category_labels:
        return prefix + f"{_taxonomy_labels(compact_count[1].strip(), lang)}  {compact_count[2]}"
    # Common model/API exception prose that can appear on a standalone line.
    converted = translate_error(body, lang)
    return prefix + converted


def localize_title(title: str, lang: str) -> str:
    if lang not in _LANGS or lang == "ru":
        return title
    patterns = [
        (r"Импорт: (.+)", lambda m: f"Import: {m[1]}", lambda m: f"导入：{m[1]}"),
        (r"Продолжить импорт: (.+)", lambda m: f"Resume import: {m[1]}", lambda m: f"继续导入：{m[1]}"),
        (r"Разметка: (.+)", lambda m: f"Analyze: {m[1]}", lambda m: f"分析：{m[1]}"),
        (r"Перевод → (.+)", lambda m: f"Translate → {m[1]}", lambda m: f"翻译 → {m[1]}"),
        (r"Конспекты: (.+)", lambda m: f"Notes: {m[1]}", lambda m: f"笔记：{m[1]}"),
    ]
    for pat, en, zh in patterns:
        m = re.fullmatch(pat, title)
        if m:
            return en(m) if lang == "en" else zh(m)
    return {
        "Дополнить эмоции и заметки «в книге»": ("Fill in expressions and “in the book” notes", "补充表情和“书中说明”备注"),
        "HTML-отчёт для обмена": ("Shareable HTML report", "可分享的 HTML 报告"),
    }.get(title, title)[0 if lang == "en" else 1]


def _lang_text(msg: str) -> str:
    return msg
