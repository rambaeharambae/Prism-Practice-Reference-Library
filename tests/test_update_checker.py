import json
import unittest
from unittest.mock import Mock

import update_checker
from pathlib import Path


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode('utf-8')


class UpdateVersionTests(unittest.TestCase):
    def test_newer_version(self):
        self.assertTrue(update_checker.is_newer_version('1.5.0', '1.4.2'))

    def test_same_version_is_not_newer(self):
        self.assertFalse(update_checker.is_newer_version('1.4.2', '1.4.2'))

    def test_older_version_is_not_newer(self):
        self.assertFalse(update_checker.is_newer_version('1.3.9', '1.4.2'))

    def test_v_prefix_and_zero_padding(self):
        self.assertFalse(update_checker.is_newer_version('v1.4', '1.4.0'))
        self.assertTrue(update_checker.is_newer_version('v1.4.1', '1.4'))

    def test_invalid_versions_are_not_offered(self):
        self.assertFalse(update_checker.is_newer_version('latest', '1.4.2'))


class UpdateReleaseTests(unittest.TestCase):
    def test_fetch_release_metadata(self):
        payload = {
            'tag_name': 'v1.5.0', 'name': 'Prism Practice 1.5.0',
            'body': 'Bug fixes', 'html_url': 'https://github.com/example/release',
            'published_at': '2026-12-20T10:00:00Z', 'draft': False, 'prerelease': False,
        }
        opener = Mock(return_value=FakeResponse(payload))
        result = update_checker.check_for_update('1.4.2', opener=opener)
        self.assertTrue(result['available'])
        self.assertEqual(result['release']['version'], '1.5.0')
        self.assertEqual(result['release']['body'], 'Bug fixes')
        request = opener.call_args.args[0]
        kwargs = opener.call_args.kwargs
        self.assertEqual(request.full_url, update_checker.RELEASE_API)
        self.assertEqual(kwargs['timeout'], update_checker.TIMEOUT_SECONDS)

    def test_current_version_returns_no_update(self):
        payload = {'tag_name': '1.4.2', 'draft': False, 'prerelease': False}
        result = update_checker.check_for_update('1.4.2', opener=lambda *a, **k: FakeResponse(payload))
        self.assertFalse(result['available'])

    def test_project_prefixed_release_tag_is_parsed(self):
        payload = {'tag_name': 'prism-release-1.4.2',
                   'html_url': 'https://github.com/rambaeharambae/Prism-Practice-Reference-Library/releases/tag/prism-release-1.4.2',
                   'draft': False, 'prerelease': False}
        result = update_checker.check_for_update('1.4.2', opener=lambda *a, **k: FakeResponse(payload))
        self.assertFalse(result['available'])
        self.assertEqual(result['release']['version'], '1.4.2')
        self.assertTrue(result['release']['url'].endswith('/prism-release-1.4.2'))

    def test_invalid_release_tag_is_rejected(self):
        payload = {'tag_name': 'nightly', 'draft': False, 'prerelease': False}
        with self.assertRaises(ValueError):
            update_checker.fetch_latest_release(opener=lambda *a, **k: FakeResponse(payload))

    def test_prerelease_is_rejected(self):
        payload = {'tag_name': '1.5.0-beta', 'draft': False, 'prerelease': True}
        with self.assertRaises(ValueError):
            update_checker.fetch_latest_release(opener=lambda *a, **k: FakeResponse(payload))

    def test_release_link_is_restricted_to_github(self):
        payload = {'tag_name': '1.5.0', 'html_url': 'https://example.com/fake',
                   'draft': False, 'prerelease': False}
        result = update_checker.fetch_latest_release(opener=lambda *a, **k: FakeResponse(payload))
        self.assertEqual(result['url'], update_checker.RELEASE_PAGE)


class UpdateTranslationsTests(unittest.TestCase):
    def test_update_checker_strings_exist_in_all_supported_languages(self):
        source = (Path(__file__).resolve().parents[1] / 'ui' / 'i18n.js').read_text(encoding='utf-8')
        keys = ('updates_title', 'update_check_now', 'update_checking', 'update_daily_hint',
                'update_skip_startup', 'update_skip_hint', 'update_title', 'update_installed',
                'update_available', 'update_changes', 'update_open_release', 'update_no_update',
                'update_repository_ahead', 'later')
        for locale in ('ru', 'en', 'zh'):
            for key in keys:
                with self.subTest(locale=locale, key=key):
                    self.assertRegex(source, rf'Object\.assign\(I18N\.{locale},\s*\{{[\s\S]*?\b{key}\s*:')


if __name__ == '__main__':
    unittest.main()
