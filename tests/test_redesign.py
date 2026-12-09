"""Lo que añadió el rediseño: cribas de la tabla, plazo y nombres legibles."""
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

from app import main
from app.models import Politician, Ticker, Trade
from tests.support import memory_session
from tests.test_public_pages import make_request


class RedesignTests(unittest.TestCase):
    def setUp(self):
        self.db = memory_session()
        self.person = Politician(name="Ana Ruiz", chamber="House", state="WA", party="Democrat", category="congress")
        self.ticker = Ticker(symbol="PEP", name="PEPSICO INC")
        self.db.add_all([self.person, self.ticker])
        self.db.flush()
        today = date.today()
        # Compra a tiempo, venta fuera de plazo y una compra grande.
        for kind, amount, filed, lag in (
            ("Purchase", 8000, 10, 12),
            ("Sale", 32500, 20, 90),
            ("Purchase", 3000000, 400, 30),
        ):
            self.db.add(Trade(
                politician_id=self.person.id, ticker_id=self.ticker.id, trade_type=kind, amount=amount,
                reported_date=today - timedelta(days=filed), transaction_date=today - timedelta(days=filed + lag),
            ))
        self.db.flush()

    def tearDown(self):
        self.db.close()

    def home(self, query=b"", **params):
        return main.home(make_request("/", query), self.db, **params)

    def test_the_trade_table_can_be_screened(self):
        self.assertEqual(len(self.home().context["recent_trades"]), 3)
        self.assertEqual([t.trade_type for t in self.home(ops="sell").context["recent_trades"]], ["Sale"])
        self.assertEqual([t.amount for t in self.home(ops="late").context["recent_trades"]], [32500])
        self.assertEqual([t.amount for t in self.home(ops="big").context["recent_trades"]], [3000000])
        # Un valor inventado no criba nada.
        self.assertEqual(len(self.home(ops="nada").context["recent_trades"]), 3)

    def test_the_share_disclosed_late(self):
        page = self.home()
        self.assertAlmostEqual(page.context["late_share"], 100 / 3)
        self.assertIn("del Congreso, declaradas fuera del plazo de 45 días", page.body.decode())

    def test_the_last_filing_ignores_the_screen(self):
        # La fecha del último filing es la de la selección, no la de la criba.
        self.assertEqual(
            self.home(ops="big").context["last_reported"], self.home().context["last_reported"]
        )

    def test_screen_links_keep_the_rest_of_the_query(self):
        request = make_request("/", b"category=congress&ops=late&page=2")
        self.assertEqual(main.ops_url(request, "buy"), "/?category=congress&ops=buy#operaciones")
        self.assertEqual(main.ops_url(request, ""), "/?category=congress#operaciones")

    def test_company_names_read_like_names(self):
        name = lambda raw: main.company_name(SimpleNamespace(name=raw, symbol="X"))
        self.assertEqual(name("PEPSICO INC"), "Pepsico")
        self.assertEqual(name("VERTEX PHARMACEUTICALS INC / MA"), "Vertex Pharmaceuticals")
        self.assertEqual(name("TJX Companies INC /de/"), "TJX Companies")
        self.assertEqual(main.company_name(SimpleNamespace(name="X", symbol="X")), "")

    def test_the_profile_shows_activity_by_year(self):
        page = main.politician_detail_page(make_request(f"/politicians/{self.person.id}"), self.person.id, self.db)
        activity = page.context["year_activity"]
        self.assertEqual(sum(item["buy"] + item["sell"] for item in activity), 3)
        self.assertEqual(max(item["buy_pct"] + item["sell_pct"] for item in activity), 100)
        self.assertIn('id="actividad"', page.body.decode())


class FaviconTests(unittest.TestCase):
    def test_the_root_favicon_is_served(self):
        response = main.favicon()
        self.assertTrue(str(response.path).endswith("favicon.ico"))


if __name__ == "__main__":
    unittest.main()


class DeployIgnoreTests(unittest.TestCase):
    """Lo que .vercelignore deja fuera no puede ser parte de la web."""

    def test_no_ignore_pattern_drops_files_the_site_serves(self):
        import fnmatch
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        served = [path.relative_to(root).as_posix() for path in (root / "app").rglob("*") if path.is_file()]
        for raw in (root / ".vercelignore").read_text().splitlines():
            pattern = raw.strip()
            if not pattern or pattern.startswith("#") or pattern.startswith("!"):
                continue
            anchored = pattern.startswith("/")
            name = pattern.strip("/")
            for path in served:
                if "__pycache__" in path or path.endswith(".pyc"):
                    continue
                parts = path.split("/")
                # Sin barra delante, el patrón vale para cualquier nivel.
                candidates = [path] if anchored else ["/".join(parts[i:]) for i in range(len(parts))]
                for candidate in candidates:
                    head = candidate.split("/")[0] if pattern.endswith("/") else candidate
                    self.assertFalse(
                        fnmatch.fnmatch(head, name) and (pattern.endswith("/") or head == candidate),
                        f"{pattern!r} de .vercelignore deja fuera {path}",
                    )
