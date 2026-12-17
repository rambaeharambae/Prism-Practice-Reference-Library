# -*- coding: utf-8 -*-
"""Regression tests for the three-language background-task log localization."""
import unittest

import log_i18n
from jobs import Job, progress_from_line
import taxonomy


class LogLocalizationTests(unittest.TestCase):
    def test_russian_is_unchanged(self):
        line = "Перевод карточек на «Russian»: 111 шт., запросов: 16."
        self.assertEqual(log_i18n.localize_line(line, "ru"), line)

    def test_task_lifecycle_and_title(self):
        title = log_i18n.localize_title("Перевод → ru: Taco Secret manga lesson", "en")
        self.assertEqual(title, "Translate → ru: Taco Secret manga lesson")
        self.assertEqual(
            log_i18n.localize_line("В очереди: " + title, "en"),
            "Queued: Translate → ru: Taco Secret manga lesson",
        )
        self.assertEqual(
            log_i18n.localize_line("Остановлено пользователем. Всё, что уже сохранено, остаётся в библиотеке.", "zh"),
            "用户已停止任务。已保存的内容仍保留在资料库中。",
        )

    def test_dynamic_progress_preserves_counts_eta_and_progress_fraction(self):
        raw = "  [13/16] стр. 768: Голова + Нос / Пропорции, Кости · Радость, улыбка (уверенность 0.82), осталось ~19 с"
        localized_en = log_i18n.localize_line(raw, "en")
        localized_zh = log_i18n.localize_line(raw, "zh")
        self.assertIn("[13/16]", localized_en)
        self.assertIn("page 768", localized_en)
        self.assertIn("~19 s remaining", localized_en)
        self.assertIn("[13/16]", localized_zh)
        self.assertIn("第 768 页", localized_zh)
        self.assertIn("预计剩余约 19 秒", localized_zh)
        self.assertAlmostEqual(progress_from_line(raw), progress_from_line(localized_en))

    def test_page_translation_progress_and_warning(self):
        raw = "  стр. 42 (с картинки): 120 симв. — ответ оборван по лимиту токенов — ВНИМАНИЕ: ответ не на «English», повторите перевод этой страницы"
        en = log_i18n.localize_line(raw, "en")
        zh = log_i18n.localize_line(raw, "zh")
        self.assertIn("Page 42 (from image): 120 chars", en)
        self.assertIn("response truncated by token limit", en)
        self.assertIn("第 42 页（图片识读）：120 个字符", zh)
        self.assertIn("回答因 token 限制而被截断", zh)
        self.assertIn("并非使用“英语”", zh)

    def test_errors_are_localized_but_provider_details_are_kept(self):
        raw = "Ошибка: LM Studio не отвечает по адресу http://localhost:1234/v1. Откройте вкладку Developer и нажмите Start Server, затем загрузите модель."
        en = log_i18n.localize_line(raw, "en")
        zh = log_i18n.localize_line(raw, "zh")
        self.assertIn("Error:", en)
        self.assertIn("http://localhost:1234/v1", en)
        self.assertIn("LM Studio is not responding", en)
        self.assertIn("错误：", zh)
        self.assertIn("http://localhost:1234/v1", zh)
        self.assertIn("LM Studio 未在", zh)
        self.assertIn("连接被拒绝", log_i18n.translate_error("ConnectionError: Connection refused", "zh"))

    def test_resume_message_distinguishes_analysis_and_translation(self):
        analysis = "Прогресс сохранён — запустите команду ещё раз, и разметка продолжится."
        translation = "Прогресс сохранён — запустите команду ещё раз, перевод продолжится."
        self.assertIn("resume analysis", log_i18n.localize_line(analysis, "en"))
        self.assertIn("继续分析", log_i18n.localize_line(analysis, "zh"))
        self.assertIn("resume translation", log_i18n.localize_line(translation, "en"))
        self.assertIn("继续翻译", log_i18n.localize_line(translation, "zh"))

    def test_ocr_status_diagnostics(self):
        status = (
            "easyocr: не установлен (установите локально: .venv\\Scripts\\python.exe -m pip install easyocr); "
            "tesseract: не установлен Python-пакет pytesseract; "
            "rapidocr: пакет найден, но тестовый запуск не удался: RuntimeError: failed to load model"
        )
        en = log_i18n.translate_ocr_status(status, "en")
        zh = log_i18n.translate_ocr_status(status, "zh")
        self.assertIn("not installed", en)
        self.assertIn("Python package pytesseract is not installed", en)
        self.assertIn("test run failed", en)
        self.assertIn(".venv\\Scripts\\python.exe -m pip install easyocr", en)
        self.assertIn("未安装", zh)
        self.assertIn("未安装 Python 包 pytesseract", zh)
        self.assertIn("测试运行失败", zh)

    def test_ocr_tesseract_language_and_binary_errors(self):
        self.assertIn("missing language data: rus", log_i18n.translate_ocr_status("нет языковых данных: rus", "en"))
        self.assertIn("缺少语言数据：rus", log_i18n.translate_ocr_status("нет языковых данных: rus", "zh"))
        self.assertIn("Tesseract-OCR executable", log_i18n.translate_ocr_status("не найден исполняемый файл Tesseract-OCR", "en"))
        self.assertIn("Tesseract 启动失败", log_i18n.translate_ocr_status("Tesseract не запускается: RuntimeError: test", "zh"))

    def test_metadata_is_not_translated(self):
        raw = "Книга: «(Korean) Taco Secret manga lesson», страниц: 768."
        en = log_i18n.localize_line(raw, "en")
        zh = log_i18n.localize_line(raw, "zh")
        for localized in (en, zh):
            self.assertIn("(Korean) Taco Secret manga lesson", localized)
            self.assertIn("768", localized)

    def test_job_uses_captured_locale_for_lines_and_stage(self):
        job = Job(7, "translate", "Translate → ru: book", [], locale="zh")
        job.add("Перевод карточек на «Russian»: 111 шт., запросов: 16.")
        self.assertIn("正在将卡片翻译为俄语", job.log[-1])
        self.assertEqual(job.stage, job.log[-1])
        self.assertEqual(job.locale, "zh")


if __name__ == "__main__":
    unittest.main()
