import unittest
from unittest.mock import Mock

import update_checker


class FakePageResponse:
    def __init__(self, body, final_url):
        self.body = body.encode('utf-8')
        self.final_url = final_url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body

    def geturl(self):
        return self.final_url


class UpdateCheckerFallbackTests(unittest.TestCase):
    def test_falls_back_to_github_release_page_when_api_is_unavailable(self):
        page = FakePageResponse(
            '<html><meta property="og:title" content="Prism Practice 1.5.0">'
            '<a href="/rambaeharambae/Prism-Practice-Reference-Library/releases/tag/1.5.0">release</a></html>',
            'https://github.com/rambaeharambae/Prism-Practice-Reference-Library/releases/tag/prism-release-1.5.0',
        )
        opener = Mock(side_effect=[OSError('API host unavailable'), page])
        result = update_checker.check_for_update('1.4.2', opener=opener)
        self.assertTrue(result['available'])
        self.assertEqual(result['release']['version'], '1.5.0')
        self.assertEqual(result['release']['url'],
                         'https://github.com/rambaeharambae/Prism-Practice-Reference-Library/releases/tag/prism-release-1.5.0')
        self.assertEqual(opener.call_count, 2)
        self.assertEqual(opener.call_args_list[1].args[0].full_url, update_checker.LATEST_RELEASE_PAGE)

    def test_uses_final_redirect_url_if_page_has_no_release_link(self):
        page = FakePageResponse('<html><title>Release page</title></html>',
            'https://github.com/rambaeharambae/Prism-Practice-Reference-Library/releases/tag/prism-release-1.6.0')
        opener = Mock(side_effect=[OSError('API blocked'), page])
        result = update_checker.fetch_latest_release(opener)
        self.assertEqual(result['version'], '1.6.0')

    def test_rejects_non_github_redirect_url(self):
        page = FakePageResponse('<html></html>', 'https://example.com/releases/tag/1.6.0')
        opener = Mock(side_effect=[OSError('API blocked'), page])
        with self.assertRaises(RuntimeError):
            update_checker.fetch_latest_release(opener)


class FakeTextResponse:
    def __init__(self, body, final_url=None):
        self.body = body.encode("utf-8")
        self.final_url = final_url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body

    def geturl(self):
        return self.final_url or update_checker._repository_version_url("main")


class RepositoryVersionFallbackTests(unittest.TestCase):
    def test_reads_version_from_remote_server_py_after_release_sources_fail(self):
        source = 'import os\nVERSION = "1.6.0"\n'
        opener = Mock(side_effect=[
            OSError("API unavailable"),
            OSError("release page unavailable"),
            FakeTextResponse(source),
        ])
        result = update_checker.check_for_update("1.4.2", opener=opener)
        self.assertEqual(result["source"], "repository")
        self.assertEqual(result["repository_version"], "1.6.0")
        self.assertTrue(result["repository_ahead"])
        self.assertFalse(result["available"])
        self.assertIsNone(result["release"])
        self.assertEqual(opener.call_count, 3)
        self.assertEqual(opener.call_args_list[2].args[0].full_url,
                         update_checker._repository_version_url("main"))

    def test_repository_version_is_not_treated_as_published_release(self):
        source = 'VERSION = "1.4.2"\n'
        opener = Mock(side_effect=[OSError("API unavailable"), OSError("page unavailable"),
                                  FakeTextResponse(source)])
        result = update_checker.check_for_update("1.4.2", opener=opener)
        self.assertFalse(result["available"])
        self.assertFalse(result["repository_ahead"])

    def test_rejects_non_numeric_remote_version(self):
        with self.assertRaises(RuntimeError):
            update_checker.fetch_repository_version(
                Mock(side_effect=[FakeTextResponse('VERSION = "development"'),
                                  FakeTextResponse('no version')])
            )

    def test_rejects_untrusted_redirect_from_raw_github(self):
        response = FakeTextResponse('VERSION = "1.6.0"', "https://example.com/server.py")
        with self.assertRaises(RuntimeError):
            update_checker.fetch_repository_version(Mock(side_effect=[response, response]))


if __name__ == '__main__':
    unittest.main()
