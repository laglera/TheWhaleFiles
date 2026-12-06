"""Las listas largas se recorren en la web, no sólo en el JSON de la API."""
import unittest

from app import main
from tests.support import memory_session, seed_declarant
from tests.test_public_pages import make_request


class PaginationTests(unittest.TestCase):
    def test_pages_keep_filters_and_go_back_to_the_list(self):
        request = make_request("/", b"category=congress&page=1&lang=en")
        pages = main.pagination(request, 2, 283, 24, "perfiles")
        self.assertEqual((pages["first"], pages["last"], pages["pages"]), (25, 48, 12))
        self.assertEqual(pages["prev"], "/?category=congress&lang=en#perfiles")
        self.assertEqual(pages["next"], "/?category=congress&lang=en&page=3#perfiles")

    def test_switching_tabs_starts_on_the_first_page(self):
        request = make_request("/", b"page=3&q=nvda")
        self.assertEqual(main.scope_url(request, "congress"), "/?q=nvda&category=congress#perfiles")

    def test_a_page_past_the_end_shows_the_last_one(self):
        pages = main.pagination(make_request("/"), 99, 50, 24, "perfiles")
        self.assertEqual((pages["page"], pages["first"], pages["last"], pages["next"]), (3, 49, 50, None))

    def test_the_profile_history_goes_past_sixty_trades(self):
        db = memory_session()
        person = seed_declarant(db, trades=70)
        second = main.politician_detail_page(
            make_request(f"/politicians/{person.id}", b"page=2"), person.id, db, page=2
        )
        first = main.politician_detail_page(make_request(f"/politicians/{person.id}"), person.id, db)
        db.close()
        self.assertEqual(len(second.context["trades"]), 10)
        html = second.body.decode()
        self.assertIn("Operaciones 61–70 de 70", html)
        self.assertIn(f"/politicians/{person.id}#historial", html)
        # La última publicación de la cabecera no cambia con la página.
        self.assertEqual(
            second.context["latest_trade"].reported_date, first.context["trades"][0].reported_date
        )
        self.assertNotIn("/api/politicians/", first.body.decode().split("historial", 1)[1])


if __name__ == "__main__":
    unittest.main()
