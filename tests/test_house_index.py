"""La fecha de publicación del Congreso sale del índice oficial de la Cámara.

El `disclosure_date` del dataset es la fecha de notificación de cada línea del
PTR, no la de publicación: un mismo filing llegaba con varias "publicaciones"
distintas y la web decía que Pelosi declaraba el mismo día en que operaba.
"""
import io
import json
import tempfile
import unittest
import zipfile
from datetime import date

from sqlalchemy import text

from app.database import get_engine
from app.house_index import parse_filing_index
from app.sources import dataset_years, ingest_real_dataset, parse_real_dataset

INDEX_XML = """<?xml version="1.0" encoding="utf-8"?>
<FinancialDisclosure>
  <Member><Last>Pelosi</Last><FilingType>P</FilingType>
    <FilingDate>8/21/2026</FilingDate><DocID>20035143</DocID></Member>
  <Member><Last>Pelosi</Last><FilingType>P</FilingType>
    <FilingDate>9/30/2026</FilingDate><DocID>20035999</DocID></Member>
  <Member><Last>Nadie</Last><FilingType>C</FilingType>
    <FilingDate></FilingDate><DocID>10000001</DocID></Member>
</FinancialDisclosure>
"""


def index_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("2026FD.xml", INDEX_XML)
        archive.writestr("2026FD.txt", "ignorado")
    return buffer.getvalue()


def row(notified, traded, filing_id="20035143", ticker="BE", amount="$500,001 - $1,000,000"):
    return {
        "transaction_date": traded,
        "disclosure_date": notified,
        "ticker": ticker,
        "type": "Purchase",
        "amount": amount,
        "representative": "Nancy Pelosi",
        "district": "CA11",
        "filing_id": filing_id,
    }


class FilingIndexTests(unittest.TestCase):
    def test_the_index_gives_one_date_per_filing(self):
        dates = parse_filing_index(index_zip())
        self.assertEqual(dates["20035143"], date(2026, 8, 21))
        # Una entrada sin fecha no se inventa.
        self.assertNotIn("10000001", dates)

    def test_the_years_to_ask_for_include_the_next_one(self):
        payload = json.dumps([row("12/30/2024", "12/20/2024")])
        self.assertEqual(dataset_years(payload) & {2024, 2025}, {2024, 2025})


class FilingDateTests(unittest.TestCase):
    def setUp(self):
        self.dates = parse_filing_index(index_zip())
        # Las dos líneas del mismo filing, con notificaciones distintas.
        self.payload = json.dumps([row("07/24/2026", "07/24/2026"), row("07/28/2026", "07/28/2026", ticker="INTC")])

    def test_every_line_of_a_filing_is_published_on_the_filing_date(self):
        records = parse_real_dataset(self.payload, self.dates)
        self.assertEqual({record["reported_date"] for record in records}, {"2026-08-21"})
        self.assertEqual([record["notified_date"] for record in records], ["2026-07-24", "2026-07-28"])

    def test_without_the_index_the_notification_date_stays(self):
        records = parse_real_dataset(self.payload)
        self.assertEqual([record["reported_date"] for record in records], ["2026-07-24", "2026-07-28"])

    def test_stored_trades_move_to_the_filing_date_without_duplicating(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            database_url = f"sqlite:///{tmp_dir}/filing_dates.db"
            # Primero como se guardaban: con la notificación como publicación.
            first = ingest_real_dataset(raw_json=self.payload, database_url=database_url)
            self.assertEqual(len(first), 2)
            engine = get_engine(database_url)
            with engine.begin() as connection:
                connection.execute(text("UPDATE trades SET ingested_at = '2026-08-01 10:00:00'"))

            again = ingest_real_dataset(
                raw_json=self.payload, database_url=database_url, filing_dates=self.dates
            )
            self.assertEqual(again, [])
            with engine.begin() as connection:
                rows = connection.execute(
                    text("SELECT reported_date, transaction_date, ingested_at FROM trades ORDER BY id")
                ).all()
            self.assertEqual([str(reported) for reported, _, _ in rows], ["2026-08-21", "2026-08-21"])
            self.assertEqual([str(traded) for _, traded, _ in rows], ["2026-07-24", "2026-07-28"])
            # Conservan cuándo se leyeron: el feed no las anuncia como nuevas.
            self.assertTrue(all(str(ingested).startswith("2026-08-01") for _, _, ingested in rows))

            # Y la siguiente pasada ya no mueve nada.
            self.assertEqual(
                ingest_real_dataset(raw_json=self.payload, database_url=database_url, filing_dates=self.dates),
                [],
            )

    def test_an_amendment_does_not_delay_the_original(self):
        # El original se publicó el 21/08 y la enmienda, con la misma
        # notificación, el 30/09: la operación se supo el 21/08.
        payload = json.dumps([
            row("08/21/2026", "07/24/2026"),
            row("08/21/2026", "07/24/2026", filing_id="20035999"),
        ])
        with tempfile.TemporaryDirectory() as tmp_dir:
            database_url = f"sqlite:///{tmp_dir}/amendments.db"
            ingest_real_dataset(raw_json=payload, database_url=database_url)
            for _ in range(2):
                ingest_real_dataset(raw_json=payload, database_url=database_url, filing_dates=self.dates)
            with get_engine(database_url).begin() as connection:
                stored = connection.execute(text("SELECT reported_date FROM trades")).scalars().all()
        self.assertEqual([str(day) for day in stored], ["2026-08-21"])


if __name__ == "__main__":
    unittest.main()
