import unittest
from unittest import mock

from fastapi.testclient import TestClient

from app.main import app


class CdnCacheTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_public_pages_are_cacheable(self):
        for path in ("/", "/legal", "/feed.xml", "/sitemap.xml", "/?lang=en"):
            response = self.client.get(path)
            self.assertIn("s-maxage=21600", response.headers["cache-control"], path)
            self.assertNotIn("set-cookie", response.headers, path)

    def test_cookie_never_changes_the_language_of_a_url(self):
        # La CDN no distingue cookies: el inglés acabaría servido a todos.
        response = self.client.get("/legal", headers={"cookie": "twf_lang=en"})
        self.assertIn('<html lang="es">', response.text)
        self.assertIn('<html lang="en">', self.client.get("/legal?lang=en").text)

    def test_errors_and_health_are_not_cached(self):
        for path in ("/no-existe", "/politicians/99999999", "/health"):
            self.assertNotIn("s-maxage", self.client.get(path).headers.get("cache-control", ""))

    def test_snapshot_is_cached_briefly(self):
        with mock.patch("app.database.using_snapshot", return_value=True):
            header = self.client.get("/legal").headers["cache-control"]
        self.assertIn("s-maxage=600", header)
        self.assertNotIn("stale", header)


if __name__ == "__main__":
    unittest.main()
