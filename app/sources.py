from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime
from html import unescape
from typing import Any, Optional
from urllib.request import Request, urlopen

from app.amounts import congress_amount
from app.ingestion import load_trade_records_into_db

LOGGER = logging.getLogger(__name__)

REAL_DATASET_URL = "https://raw.githubusercontent.com/TattooedHead/house-stock-watcher-data/master/data/all_transactions.json"


def _iso_from_us_date(value: Any) -> Optional[str]:
    """Convierte la fecha MM/DD/YYYY de la fuente a ISO, o None si no lo es.

    Sin valor por defecto a propósito: una fecha inventada en el hueco de una
    que falta es indistinguible de un dato declarado.
    """
    try:
        return datetime.strptime(str(value).strip(), "%m/%d/%Y").date().isoformat()
    except (TypeError, ValueError):
        return None


def dataset_years(raw_json: str) -> set[int]:
    """Años de los filings que cubre el dataset, para pedir sus índices.

    Un filing se publica el mismo año de su primera notificación o el
    siguiente, y la Cámara indexa cada filing en el año en que se presentó.
    """
    try:
        payload = json.loads(raw_json or "[]")
    except json.JSONDecodeError:
        return set()
    years: set[int] = set()
    for item in payload if isinstance(payload, list) else []:
        notified = _iso_from_us_date(item.get("disclosure_date"))
        if notified:
            year = int(notified[:4])
            years.update((year, year + 1))
    current = date.today().year
    return {year for year in years if year <= current}


def parse_real_dataset(
    raw_json: str, filing_dates: Optional[dict[str, date]] = None
) -> list[dict[str, Any]]:
    """Operaciones del dataset público de la Cámara.

    `filing_dates` es el índice oficial `filing_id` → fecha de publicación
    (app/house_index.py). Sin él, o si el filing no aparece, se cae a la fecha
    de notificación de la fuente, que es anterior: nunca posterior a la real.
    """
    filing_dates = filing_dates or {}
    try:
        payload = json.loads(raw_json or "[]")
    except json.JSONDecodeError:
        return []

    if not isinstance(payload, list):
        return []

    records: list[dict[str, Any]] = []
    for item in payload:
        ticker = (item.get("ticker") or "").strip()
        if not ticker:
            continue

        representative = (item.get("representative") or "Unknown Representative").strip()
        trade_type = str(item.get("type") or "Unknown")
        # Punto medio del tramo declarado. El `amount_mid` de la fuente no
        # sirve solo: cuando el PDF llega recortado ("$15,001") trae el límite
        # inferior, y la misma operación valía 15.001 o 32.500 según el caso.
        amount = congress_amount(item.get("amount"), item.get("amount_mid"))

        # `disclosure_date` NO es cuándo se publicó el filing: es la fecha de
        # notificación de cada línea del PTR, y suele ser la misma de la
        # operación. La publicación es una sola por filing y sale del índice
        # oficial de la Cámara. Sin ninguna de las dos el registro no se puede
        # situar en el tiempo, así que se descarta.
        notified_date = _iso_from_us_date(item.get("disclosure_date"))
        if notified_date is None:
            continue
        filing_id = str(item.get("filing_id") or "").strip()
        filed = filing_dates.get(filing_id)
        reported_date = filed.isoformat() if filed else notified_date
        transaction_date = _iso_from_us_date(item.get("transaction_date"))

        # El district viene como "PA16": los dos primeros caracteres son el estado.
        district = str(item.get("district") or "").strip().upper()
        state = district[:2] if len(district) >= 2 and district[:2].isalpha() else ""

        records.append(
            {
                "politician_name": representative,
                "ticker": ticker.upper(),
                "trade_type": trade_type.title(),
                "amount": float(amount),
                "reported_date": reported_date,
                "notified_date": notified_date,
                "filing_id": filing_id or None,
                "transaction_date": transaction_date,
                "chamber": "House",
                "state": state or "Unknown",
            }
        )

    return records


def parse_official_html_filing(raw_html: str, politician_name: str) -> list[dict[str, Any]]:
    """Parse a disclosure page exported as HTML from a public official source.

    The goal is to support the actual pattern seen in Senate/House disclosures:
    repeated transaction blocks, each containing Ticker/Type/Amount/Date fields.
    """
    cleaned_html = unescape(raw_html or "")
    text = re.sub(r"<script.*?</script>", " ", cleaned_html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = re.sub(r"\s+", " ", text)

    entries: list[dict[str, Any]] = []
    blocks = re.findall(
        r"(?:Transaction\s*\d*[:\-]?\s*.*?)(?=(?:Transaction\s*\d*[:\-]?|$))",
        cleaned_html,
        flags=re.IGNORECASE | re.DOTALL,
    )

    if not blocks:
        blocks = [cleaned_html]

    for block in blocks:
        plain = re.sub(r"<[^>]+>", "\n", block)
        plain = unescape(plain)
        plain = re.sub(r"\s+", " ", plain).strip()
        if not plain:
            continue

        ticker_match = re.search(r"Ticker\s*[:\-]\s*([A-Za-z0-9.-]+)", plain, flags=re.IGNORECASE)
        type_match = re.search(r"Type\s*[:\-]\s*(Buy|Sell|Purchase|Sale)", plain, flags=re.IGNORECASE)
        amount_match = re.search(r"Amount\s*[:\-]\s*\$?\s*([0-9,]+(?:\.\d+)?)", plain, flags=re.IGNORECASE)
        date_match = re.search(r"Date\s*[:\-]\s*(\d{4}-\d{2}-\d{2})", plain, flags=re.IGNORECASE)

        # Sin ticker no hay operación, y sin fecha no hay forma de fecharla:
        # antes se rellenaba con el 1 de enero, que no lo había declarado nadie.
        if not ticker_match or not date_match:
            continue

        amount_text = amount_match.group(1).replace(",", "") if amount_match else "0"
        trade_type = type_match.group(1).title() if type_match else "Unknown"
        reported_date = date_match.group(1)

        entries.append(
            {
                "politician_name": politician_name,
                "ticker": ticker_match.group(1).upper(),
                "trade_type": trade_type,
                "amount": float(amount_text),
                "reported_date": reported_date,
            }
        )

    if not entries:
        fallback_match = re.search(r"Ticker\s*[:\-]\s*([A-Za-z0-9.-]+).*?Type\s*[:\-]\s*(Buy|Sell|Purchase|Sale).*?Amount\s*[:\-]\s*\$?\s*([0-9,]+(?:\.\d+)?) .*?Date\s*[:\-]\s*(\d{4}-\d{2}-\d{2})",
            text, flags=re.IGNORECASE | re.DOTALL)
        if fallback_match:
            return [{
                "politician_name": politician_name,
                "ticker": fallback_match.group(1).upper(),
                "trade_type": fallback_match.group(2).title(),
                "amount": float(fallback_match.group(3).replace(",", "")),
                "reported_date": fallback_match.group(4),
            }]

    return entries


def fetch_official_filing(url: str) -> str:
    """Download a filing page from a public URL."""
    request = Request(url, headers={"User-Agent": "TheWhaleFiles/1.0"})
    with urlopen(request, timeout=20) as response:
        payload = response.read()
    return payload.decode("utf-8", errors="ignore")


def ingest_official_filing(url: str, politician_name: str, database_url: str | None = None) -> list[dict[str, Any]]:
    """Fetch and import a single official filing."""
    raw_html = fetch_official_filing(url)
    parsed = parse_official_html_filing(raw_html, politician_name)
    return load_trade_records_into_db(parsed, database_url=database_url)


def fetch_real_dataset(url: str = REAL_DATASET_URL) -> str:
    """Download the public House Stock Watcher JSON export."""
    request = Request(url, headers={"User-Agent": "TheWhaleFiles/1.0"})
    with urlopen(request, timeout=30) as response:
        payload = response.read()
    return payload.decode("utf-8", errors="ignore")


def normalise_congress_amounts(database_url: str | None = None) -> int:
    """Pasa al punto medio de su tramo los importes guardados como límite inferior.

    Hasta que la ingesta leyó el tramo del texto, un filing recortado se
    guardaba con el límite inferior (15.001) y uno completo con el punto medio
    (32.500): la misma operación valía distinto según el PDF. Se corrige en la
    base antes de cada ingesta —si no, la siguiente pasada vería la operación
    corregida como nueva y la duplicaría—, y a partir de ahí no encuentra nada.

    Si la versión corregida ya existe, la del límite inferior es la misma
    operación leída dos veces y se retira en lugar de chocar con el índice.
    """
    from sqlalchemy import text

    from app.amounts import BRACKETS
    from app.database import DATABASE_URL, get_engine, prepare_database

    engine = get_engine(database_url or DATABASE_URL)
    prepare_database(engine)
    congress = "politician_id IN (SELECT id FROM politicians WHERE category = 'congress')"
    fixed = 0
    with engine.begin() as connection:
        for lower, _upper, mid in BRACKETS:
            if lower == mid:
                continue
            params = {"lower": float(lower), "mid": float(mid)}
            connection.execute(
                text(
                    f"DELETE FROM trades WHERE amount = :lower AND {congress} AND EXISTS ("
                    " SELECT 1 FROM trades keep"
                    " WHERE keep.politician_id = trades.politician_id"
                    " AND keep.ticker_id = trades.ticker_id"
                    " AND keep.trade_type = trades.trade_type"
                    " AND keep.amount = :mid"
                    " AND keep.reported_date = trades.reported_date"
                    " AND (keep.transaction_date = trades.transaction_date"
                    "      OR (keep.transaction_date IS NULL AND trades.transaction_date IS NULL)))"
                ),
                params,
            )
            result = connection.execute(
                text(f"UPDATE trades SET amount = :mid WHERE amount = :lower AND {congress}"),
                params,
            )
            fixed += result.rowcount or 0
    if fixed:
        LOGGER.info("Importes del Congreso llevados al punto medio de su tramo: %s", fixed)
    return fixed


def relocate_to_filing_dates(
    records: list[dict[str, Any]], database_url: str | None = None
) -> dict[str, int]:
    """Lleva a la fecha oficial del filing las operaciones ya guardadas.

    Hasta ahora se guardaban con la fecha de notificación como si fuera la de
    publicación. La fecha forma parte de la identidad de una operación, así que
    sin este paso la siguiente ingesta las vería como nuevas y las duplicaría.
    Se actualizan en su sitio en vez de borrarlas y reimportarlas: conservan su
    id y su `ingested_at`, y el feed no anuncia como nuevas veinte mil
    operaciones viejas.

    Si la versión con la fecha buena ya existe —dos líneas del mismo filing con
    notificaciones distintas que ahora son la misma—, la otra se retira.
    """
    from sqlalchemy import bindparam, select, update

    from app.database import DATABASE_URL, get_engine, prepare_database
    from app.ingestion import _clean_dates
    from app.insiders import TRANSACTION_CODES
    from app.models import Politician, Ticker, Trade
    from app.money import money
    from app.names import clean_person_name

    stats = {"relocated": 0, "merged": 0}
    if not any(
        record.get("notified_date") and record["notified_date"] != record["reported_date"]
        for record in records
    ):
        return stats

    engine = get_engine(database_url or DATABASE_URL)
    prepare_database(engine)
    today = date.today()
    with engine.begin() as connection:
        people = dict(connection.execute(select(Politician.name, Politician.id)).all())
        tickers = dict(connection.execute(select(Ticker.symbol, Ticker.id)).all())
        stored = {
            (pid, tid, kind, money(amount), reported, traded): trade_id
            for trade_id, pid, tid, kind, amount, reported, traded in connection.execute(
                select(
                    Trade.id,
                    Trade.politician_id,
                    Trade.ticker_id,
                    Trade.trade_type,
                    Trade.amount,
                    Trade.reported_date,
                    Trade.transaction_date,
                ).join(Politician, Politician.id == Trade.politician_id)
                .where(Politician.category == "congress")
            ).all()
        }

        pairs = []
        for record in records:
            person = people.get(clean_person_name(str(record.get("politician_name") or "")))
            ticker = tickers.get(str(record.get("ticker") or "").strip().upper())
            new_dates = _clean_dates(record)
            if person is None or ticker is None or new_dates is None or not record.get("notified_date"):
                continue
            notified = date.fromisoformat(record["notified_date"])
            traded = date.fromisoformat(record["transaction_date"]) if record.get("transaction_date") else None
            # Como se guardó: sin fecha de operación si era posterior a la de
            # notificación, que entonces hacía de publicación.
            old_traded = traded if traded and traded <= notified and traded <= today else None
            kind = str(record.get("trade_type") or "Unknown")
            kind = TRANSACTION_CODES.get(kind, kind)
            amount = money(record.get("amount"))
            pairs.append(
                (
                    (person, ticker, kind, amount, notified, old_traded),
                    (person, ticker, kind, amount, *new_dates),
                )
            )
        # Una fila que ya está donde la quiere algún registro no se mueve. Es
        # el caso de una enmienda: repite la notificación del filing original,
        # y llevarse la fila a la fecha de la enmienda la publicaría más tarde
        # de lo que se supo.
        wanted = {new_key for _old, new_key in pairs}

        updates: list[dict[str, Any]] = []
        deletions: list[dict[str, Any]] = []
        for old_key, new_key in pairs:
            trade_id = stored.get(old_key)
            if trade_id is None or old_key == new_key or old_key in wanted:
                continue
            del stored[old_key]
            if new_key in stored:
                deletions.append({"b_id": trade_id})
                stats["merged"] += 1
                continue
            stored[new_key] = trade_id
            updates.append({"b_id": trade_id, "b_reported": new_key[4], "b_traded": new_key[5]})
            stats["relocated"] += 1

        table = Trade.__table__
        for start in range(0, len(deletions), 1000):
            connection.execute(
                table.delete().where(table.c.id == bindparam("b_id")), deletions[start : start + 1000]
            )
        statement = (
            update(table)
            .where(table.c.id == bindparam("b_id"))
            .values(reported_date=bindparam("b_reported"), transaction_date=bindparam("b_traded"))
        )
        for start in range(0, len(updates), 1000):
            connection.execute(statement, updates[start : start + 1000])

    if any(stats.values()):
        LOGGER.info("Operaciones del Congreso llevadas a la fecha oficial de su filing: %s", stats)
    return stats


def ingest_real_dataset(
    url: str = REAL_DATASET_URL,
    database_url: str | None = None,
    raw_json: str | None = None,
    filing_dates: Optional[dict[str, date]] = None,
) -> list[dict[str, Any]]:
    """Importa el dataset público de la Cámara con la fecha oficial de cada filing.

    Sin `raw_json` se descargan el dataset y los índices de filings de la
    Cámara. Con él —pruebas, reparaciones— sólo se usa el índice que se pase:
    nada sale a la red que no se haya pedido.
    """
    if raw_json is None:
        raw_json = fetch_real_dataset(url)
        if filing_dates is None:
            from app.house_index import fetch_filing_dates

            filing_dates = fetch_filing_dates(dataset_years(raw_json))
    normalise_congress_amounts(database_url)
    parsed = parse_real_dataset(raw_json, filing_dates)
    relocate_to_filing_dates(parsed, database_url)
    return load_trade_records_into_db(
        parsed,
        database_url=database_url,
        notes="Imported from House Stock Watcher dataset",
    )


def poll_official_sources(database_url: str | None = None) -> list[dict[str, Any]]:
    """Relee las fuentes públicas y guarda las operaciones que aún no estén.

    Sólo entra aquí lo que venga firmado por una persona identificada en el
    propio filing. Antes esta función también rascaba los buscadores del Senado
    y de la Cámara y atribuía lo que saliera a un nombre de ejemplo fijo: hoy
    no parseaban nada, pero el día que lo hubieran hecho habrían escrito en la
    base operaciones a nombre de alguien que no existe.
    """
    try:
        return ingest_real_dataset(database_url=database_url)
    except Exception:
        # La ingesta corre en un hilo de fondo y en un endpoint de
        # administración: un fallo de red no debe tumbar ninguno de los dos,
        # pero tampoco puede pasar en silencio.
        LOGGER.exception("Fallo al releer el dataset público")
        return []


if __name__ == "__main__":
    # Lo lanza el refresco programado contra producción. Aquí un fallo sí debe
    # romper: si se tragara la excepción, el workflow saldría en verde con los
    # datos del Congreso congelados.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    print("Releyendo el dataset público del Congreso...")
    imported = ingest_real_dataset()
    print(f"Listo: {len(imported)} operaciones nuevas")
