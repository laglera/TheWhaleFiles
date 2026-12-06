"""Cribar operaciones, exportarlas y recibir avisos: lo que se pide para usar
los datos, además de leerlos. Y los tramos y retrasos, a la vista."""

import unittest
from datetime import date, timedelta

from app import main
from app.amounts import volume_range
from app.models import Politician, Ticker, Trade
from tests.support import memory_session
from tests.test_public_pages import make_request


def filters(**values):
    defaults = dict(side=None, ticker=None, politician_id=None, category=None, min_amount=None, since_days=None)
    defaults.update(values)
    return main.TradeFilters(**defaults)


class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.db = memory_session()
        self.ana = Politician(name="Ana", chamber="House", state="WA", category="congress")
        self.ceo = Politician(name="Bea", chamber="CEO", state="Acme", category="business")
        self.acme = Ticker(symbol="ACME", name="Acme")
        self.nvda = Ticker(symbol="NVDA", name="Nvidia")
        self.db.add_all([self.ana, self.ceo, self.acme, self.nvda])
        self.db.flush()
        today = date.today()
        for person, ticker, kind, amount, days_ago in (
            (self.ana, self.acme, "Purchase", 75_000, 2),
            (self.ana, self.nvda, "Sale", 8_000, 3),
            (self.ceo, self.nvda, "Purchase", 1_000_000, 30),
            (self.ceo, self.acme, "Grant", 5_000_000, 1),
        ):
            self.db.add(Trade(politician_id=person.id, ticker_id=ticker.id, trade_type=kind,
                              amount=amount, reported_date=today - timedelta(days=days_ago),
                              transaction_date=today - timedelta(days=days_ago + 20)))
        self.db.flush()

    def tearDown(self):
        self.db.close()

    def tickers(self, **values):
        payload = main.get_trades(self.db, limit=100, offset=0, filters=filters(**values))
        return sorted((row["ticker"], row["trade_type"]) for row in payload["results"])

    def test_big_recent_buys(self):
        self.assertEqual(self.tickers(side="buy", min_amount=50_000, since_days=7), [("ACME", "Purchase")])

    def test_by_ticker_and_by_profile(self):
        self.assertEqual(len(self.tickers(ticker="nvda")), 2)
        self.assertEqual(self.tickers(category="business", side="buy"), [("NVDA", "Purchase")])
        self.assertEqual(len(self.tickers(politician_id=self.ana.id)), 2)

    def test_records_carry_the_lag(self):
        row = main.get_trades(self.db, limit=1, offset=0, filters=filters(ticker="ACME", side="buy"))["results"][0]
        self.assertEqual(row["disclosure_lag_days"], 20)
        self.assertEqual(row["side"], "buy")

    def csv_lines(self, **values):
        import asyncio

        response = main.export_trades_csv(self.db, **values)

        async def collect():
            return "".join([chunk async for chunk in response.body_iterator])

        self.assertIn("text/csv", response.media_type)
        return asyncio.run(collect()).strip().splitlines()

    def test_csv_has_the_same_rows_and_the_bracket(self):
        self.db.commit()
        lines = self.csv_lines(limit=100, offset=0, filters=filters(category="congress"))
        self.assertTrue(lines[0].startswith("id,reported_date"))
        self.assertEqual(len(lines), 3)

    def test_csv_exports_everything_in_batches(self):
        # Con 1.000 filas por defecto y 5.000 como tope, el CSV dejaba fuera
        # la mayor parte de la base.
        from unittest import mock

        self.db.commit()
        with mock.patch.object(main, "CSV_BATCH_ROWS", 1):
            self.assertEqual(len(self.csv_lines(limit=None, offset=0, filters=filters())), 5)
            self.assertEqual(len(self.csv_lines(limit=2, offset=1, filters=filters())), 3)

    def test_the_feed_is_atom_with_one_entry_per_trade(self):
        response = main.trades_feed(make_request("/feed.xml"), self.db, filters=filters(side="buy"))
        body = response.body.decode()
        self.assertIn('<feed xmlns="http://www.w3.org/2005/Atom">', body)
        self.assertEqual(body.count("<entry>"), 2)
        # Cada entrada con su fecha de publicación y la de actualización.
        self.assertEqual(body.count("<published>"), 2)
        self.assertEqual(body.count("<updated>"), 3)

    def test_the_api_rejects_unknown_sides(self):
        from tests.test_http import call

        status, _headers, _body = call("GET", "/api/trades", b"side=short")
        self.assertEqual(status, 422)


class BracketTests(unittest.TestCase):
    def test_the_range_behind_the_midpoints(self):
        # Dos operaciones de $1K-$15K y una de $15K-$50K.
        self.assertEqual(volume_range([8_000, 8_000, 32_500]), {"min": 17_003, "max": 80_000, "trades": 3})

    def test_the_top_bracket_has_no_ceiling(self):
        self.assertIsNone(volume_range([50_000_001])["max"])

    def test_exact_amounts_are_not_brackets(self):
        self.assertIsNone(volume_range([1234.5]))


class LagTests(unittest.TestCase):
    def test_the_profile_shows_lag_and_late_filings(self):
        db = memory_session()
        person = Politician(name="Ana", chamber="House", state="WA", category="congress")
        ticker = Ticker(symbol="ACME", name="Acme")
        db.add_all([person, ticker])
        db.flush()
        today = date.today()
        for lag in (10, 60):
            db.add(Trade(politician_id=person.id, ticker_id=ticker.id, trade_type="Purchase", amount=8_000 + lag,
                         reported_date=today - timedelta(days=1), transaction_date=today - timedelta(days=1 + lag)))
        db.flush()
        page = main.politician_detail_page(make_request(f"/politicians/{person.id}"), person.id, db)
        db.close()
        self.assertEqual(page.context["typical_lag"], 35)
        self.assertEqual(page.context["late_filings"], 1)
        html = page.body.decode()
        self.assertIn("declarada 60 días después", html)
        self.assertIn("Suele declarar 35 días después de operar", html)

    def test_dates_read_unambiguously_in_each_language(self):
        from datetime import datetime as dt

        render = lambda lang, value, style="long": main.templates.env.from_string(
            "{{ value|fdate(style) }}"
        ).render(lang=lang, value=value, style=style)
        self.assertEqual(render("es", date(2026, 9, 2)), "02/09/2026")
        # En inglés "02/09/2026" sería el 9 de febrero.
        self.assertEqual(render("en", date(2026, 9, 2)), "Sep 2, 2026")
        self.assertEqual(render("en", date(2026, 9, 2), "short"), "Sep 2")
        self.assertEqual(render("es", "2025-06-24"), "24/06/2025")
        self.assertEqual(render("es", dt(2026, 10, 2, 17, 59), "time"), "02/10/2026 17:59 UTC")

    def test_old_quotes_say_their_age_in_days(self):
        t = main.get_translations("es")
        self.assertEqual(main.age_text(t, 30), "30 horas")
        self.assertEqual(main.age_text(t, 1552), "64 días")

    def test_one_day_and_the_same_day_read_as_such(self):
        t = main.get_translations("es")
        self.assertEqual(main.days_text(t, "trade_lag", 1), "declarada 1 día después")
        self.assertEqual(main.days_text(t, "trade_lag", 0), "declarada el mismo día")
        self.assertEqual(main.days_text(t, "stat_lag", 12), "Suele declarar 12 días después de operar")
