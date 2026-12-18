# -*- coding: utf-8 -*-
"""Regression checks for the similar-images tab presentation and localization."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DuplicateUiRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i18n = (ROOT / "ui" / "i18n.js").read_text(encoding="utf-8")
        cls.ui = (ROOT / "ui" / "duplicates.js").read_text(encoding="utf-8")
        cls.app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")

    def test_duplicate_tab_label_uses_application_localization(self):
        self.assertIn("['duplicates', 'copy', t('tab_duplicates')]", self.app)
        for locale in ("ru", "en", "zh"):
            match = re.search(rf"Object\.assign\(I18N\.{locale},\s*\{{(.*?)\n\}}\);", self.i18n, re.S)
            self.assertIsNotNone(match, locale)
            self.assertRegex(match.group(1), rf"tab_duplicates\s*:")

    def test_all_duplicate_ui_keys_are_defined_for_three_languages(self):
        required = {
            "dup_title", "dup_find", "dup_intro", "dup_threshold", "dup_threshold_help",
            "dup_scan", "dup_press_find", "dup_status_queued", "dup_status_running",
            "dup_status_done", "dup_status_error", "dup_status_cancelled", "dup_status_interrupted",
            "dup_cancel", "dup_retry", "dup_no_groups", "dup_group_title", "dup_original",
            "dup_merge_into_keeper", "dup_preview_merge", "dup_previous", "dup_next",
            "dup_confirm_merge", "dup_merge_confirm_text", "dup_merge_confirm_button",
            "dup_stage_queue", "dup_stage_prepare", "dup_stage_index", "dup_stage_read",
            "dup_stage_match", "dup_stage_quality", "dup_stage_done", "dup_stage_cancelled",
            "dup_stage_error", "dup_stage_resume", "tab_duplicates",
        }
        # The three locale overlays are independent; every visible key must exist in each.
        for locale in ("ru", "en", "zh"):
            match = re.search(rf"Object\.assign\(I18N\.{locale},\s*\{{(.*?)\n\}}\);", self.i18n, re.S)
            self.assertIsNotNone(match, locale)
            block = match.group(1)
            for key in required:
                with self.subTest(locale=locale, key=key):
                    self.assertRegex(block, rf"\b{re.escape(key)}\s*:")

    def test_threshold_help_is_attached_to_question_mark_control(self):
        self.assertIn("class=\"dup-help\"", self.ui)
        self.assertIn("data-tooltip=\"'+dupEsc(t('dup_threshold_help'))+'\"", self.ui)
        self.assertIn("dup_wide_radius_warning", self.ui)

    def test_card_text_and_grid_have_overflow_and_responsive_rules(self):
        self.assertIn(".dup-book-title", self.css)
        self.assertIn("overflow-wrap:anywhere", self.css)
        self.assertIn(".dup-image-grid", self.css)
        self.assertIn("@media(max-width:480px)", self.css)

    def test_threshold_input_uses_theme_aware_field_styles(self):
        self.assertIn('class="field" id="dup-threshold"', self.ui)
        self.assertIn(":root[data-theme=light] .dup-threshold-row .field", self.css)
        self.assertIn("color-scheme:light", self.css)
        self.assertIn("background:#fff;color:#1c1d22", self.css)

    def test_background_progress_stage_is_localized_instead_of_showing_russian_server_text(self):
        self.assertIn("function duplicateStageLabel(stage)", self.ui)
        self.assertIn("dupEsc(duplicateStageLabel(tsk.stage))", self.ui)

    def test_visible_duplicate_copy_uses_translation_keys(self):
        self.assertIn("dupEsc(t('dup_title'))", self.ui)
        self.assertIn("dupEsc(t('dup_preview_title'))", self.ui)
        self.assertNotIn("Похожие изображения и умное объединение</h2>", self.ui)
        self.assertNotIn("Оригинал</b>", self.ui)

    def test_similarity_threshold_range_step_and_default(self):
        self.assertIn("threshold:1", self.ui)
        self.assertIn('min="0.1" max="2" step="0.1"', self.ui)
        self.assertIn("thresholdInput.checkValidity()", self.ui)
        self.assertIn("dup_threshold_invalid", self.ui)

    def test_ui_threshold_maps_to_existing_hamming_contract(self):
        self.assertIn("Math.round(DUP.threshold*8)", self.ui)
        self.assertIn("Math.max(1,Math.min(16", self.ui)
        self.assertIn("threshold:hammingThreshold", self.ui)

    def test_book_threshold_and_action_controls_use_stable_grid_columns(self):
        self.assertIn("grid-template-columns:minmax(0,1fr) minmax(180px,220px) auto", self.css)
        self.assertIn(".dup-control-action{display:flex;align-items:flex-end", self.css)
        self.assertIn("@media(max-width:760px)", self.css)
        self.assertIn(".duplicates-control-grid{grid-template-columns:1fr}", self.css)

    def test_tab_name_is_specific_in_all_locales(self):
        expected = {"ru": "Похожие изображения", "en": "Similar images", "zh": "相似图片"}
        for locale, label in expected.items():
            match = re.search(rf"Object\.assign\(I18N\.{locale},\s*\{{(.*?)\n\}}\);", self.i18n, re.S)
            self.assertIsNotNone(match, locale)
            self.assertIn(f"tab_duplicates:'{label}'", match.group(1))

    def test_threshold_guidance_documents_recommended_and_maximum_values(self):
        for locale in ("ru", "en", "zh"):
            match = re.search(rf"Object\.assign\(I18N\.{locale},\s*\{{(.*?)\n\}}\);", self.i18n, re.S)
            block = match.group(1)
            self.assertRegex(block, r"dup_threshold_help\s*:")
            self.assertRegex(block, r"dup_threshold_invalid\s*:")
            self.assertRegex(block, r"dup_wide_radius_warning\s*:")


if __name__ == "__main__":
    unittest.main()
