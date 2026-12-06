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


class SearchTests(unittest.TestCase):
    """El buscador entiende lo que enseña la web, no sólo lo que guarda la base."""

    def setUp(self):
        self.db = memory_session()
        self.person = seed_declarant(self.db, trades=4)  # compras y ventas de ACME

    def tearDown(self):
        self.db.close()

    def search(self, query):
        page = main.home(make_request("/", f"q={query}".encode()), self.db, q=query)
        return page.context

    def test_types_in_the_language_of_the_page(self):
        sales = self.search("venta")
        self.assertEqual(sales["total_trades"], 2)
        self.assertEqual(sales["side_counts"]["sell"], 2)
        self.assertEqual(self.search("compras")["side_counts"]["buy"], 2)
        self.assertEqual(self.search("sell")["side_counts"]["sell"], 2)

    def test_the_company_name(self):
        self.assertEqual(self.search("acme corp")["total_trades"], 4)

    def test_nothing_unrelated(self):
        self.assertEqual(self.search("zzz")["total_trades"], 0)
