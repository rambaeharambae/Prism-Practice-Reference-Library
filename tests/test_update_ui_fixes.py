import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class UpdateUiFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dialogs = (ROOT / 'ui' / 'dialogs.js').read_text(encoding='utf-8')
        cls.i18n = (ROOT / 'ui' / 'i18n.js').read_text(encoding='utf-8')

    def test_update_controls_are_in_system_pane(self):
        system_pane = self.dialogs.index("} else if (i === 3) {")
        button = self.dialogs.index('id="s_update_check"')
        toggle = self.dialogs.index('id="s_skip_updates"')
        about = self.dialogs.index('async function openAbout()')
        self.assertGreater(button, system_pane)
        self.assertGreater(toggle, system_pane)
        self.assertGreater(about, button)
        self.assertNotIn('about_skip_updates', self.dialogs)

    def test_system_toggle_has_accessible_state_and_keyboard_support(self):
        self.assertIn('role="switch"', self.dialogs)
        self.assertIn('aria-checked=', self.dialogs)
        self.assertIn("skipToggle.addEventListener('keydown'", self.dialogs)
        self.assertIn("$('#s_skip_updates_label', m.el).addEventListener('click', changeSkipUpdates)", self.dialogs)
        self.assertIn("skipToggle.setAttribute('aria-busy', 'true')", self.dialogs)

    def test_toggle_text_and_control_use_separate_responsive_flex_columns(self):
        self.assertIn('flex:1 1 220px;min-width:0', self.dialogs)
        self.assertIn('overflow-wrap:anywhere', self.dialogs)
        self.assertIn('flex:0 0 auto;margin-top:2px', self.dialogs)
        self.assertIn('flex-wrap:wrap', self.dialogs)

    def test_manual_check_reports_latest_and_failure(self):
        self.assertIn("toast(t('update_no_update'), 'ok')", self.dialogs)
        self.assertIn("toast(t('update_check_failed'), 'err')", self.dialogs)
        self.assertIn("toast(t('update_repository_ahead'), 'ok')", self.dialogs)

    def test_update_strings_exist_in_all_locales(self):
        for locale in ('ru', 'en', 'zh'):
            self.assertRegex(self.i18n, rf'Object\.assign\(I18N\.{locale},\s*\{{[\s\S]*?\bupdate_skip_startup\s*:')
            self.assertRegex(self.i18n, rf'Object\.assign\(I18N\.{locale},\s*\{{[\s\S]*?\bupdate_check_failed\s*:')
            self.assertRegex(self.i18n, rf'Object\.assign\(I18N\.{locale},\s*\{{[\s\S]*?\bupdate_repository_ahead\s*:')


if __name__ == '__main__':
    unittest.main()
