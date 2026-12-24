import unittest
from unittest import mock

from tests.test_http import call


class CdnCacheTest(unittest.TestCase):
    def test_public_pages_are_cacheable(self):
        for path, query in (("/", b""), ("/legal", b""), ("/feed.xml", b""), ("/", b"lang=en")):
            status, headers, _body = call("GET", path, query)
            self.assertEqual(status, 200, path)
            self.assertIn(b"s-maxage=21600", headers[b"cache-control"], path)
            self.assertNotIn(b"set-cookie", headers, path)

    def test_cookie_never_changes_the_language_of_a_url(self):
        # La CDN no distingue cookies: el inglés acabaría servido a todos.
        _status, _headers, body = call("GET", "/legal", cookie=b"twf_lang=en")
        self.assertIn(b'<html lang="es">', body)
        _status, _headers, body = call("GET", "/legal", b"lang=en")
        self.assertIn(b'<html lang="en">', body)

    def test_errors_and_health_are_not_cached(self):
        for path in ("/no-existe", "/politicians/99999999", "/health"):
            _status, headers, _body = call("GET", path)
            self.assertNotIn(b"s-maxage", headers.get(b"cache-control", b""), path)

    def test_snapshot_is_cached_briefly(self):
        with mock.patch("app.database.using_snapshot", return_value=True):
            _status, headers, _body = call("GET", "/legal")
        self.assertIn(b"s-maxage=600", headers[b"cache-control"])
        self.assertNotIn(b"stale", headers[b"cache-control"])


if __name__ == "__main__":
    unittest.main()
