"""Fecha oficial de publicación de cada filing de la Cámara.

El dataset público del Congreso trae, por cada operación, un `disclosure_date`
que no es la fecha en que se publicó el filing: es la *Notification Date* de
cada línea del PTR, el día en que avisaron al congresista de la operación.
Suele coincidir con la de operación, y por eso la web enseñaba a Pelosi
"declarando 0 días después" compras que el House Clerk publicó cuatro semanas
más tarde. Dentro de un mismo filing llegaba a haber cinco fechas de
"publicación" distintas.

La de verdad la publica el propio House Clerk en un índice anual
(`{año}FD.zip`, con un XML de una entrada por filing): `FilingDate` por
`DocID`, que es el `filing_id` del dataset. Pesa menos de 100 KB por año.
"""
from __future__ import annotations

import io
import logging
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime
from typing import Iterable

from app.insiders import USER_AGENT

LOGGER = logging.getLogger(__name__)

INDEX_URL = "https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip"


def parse_filing_index(payload: bytes) -> dict[str, date]:
    """`DocID` → `FilingDate` a partir del ZIP del índice anual."""
    dates: dict[str, date] = {}
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for name in archive.namelist():
            if not name.lower().endswith(".xml"):
                continue
            root = ET.fromstring(archive.read(name))
            for member in root.iter("Member"):
                doc_id = (member.findtext("DocID") or "").strip()
                raw = (member.findtext("FilingDate") or "").strip()
                try:
                    filed = datetime.strptime(raw, "%m/%d/%Y").date()
                except ValueError:
                    continue
                if doc_id:
                    dates[doc_id] = filed
    return dates


# Un año cerrado ya no recibe filings nuevos: su índice se baja una vez por
# proceso. El del año en curso se relee en cada pasada.
_CLOSED_YEARS: dict[int, dict[str, date]] = {}


def fetch_filing_dates(years: Iterable[int]) -> dict[str, date]:
    """Fechas de publicación de los filings de esos años.

    Un año que no se pueda leer se salta: sus operaciones se quedan con la
    fecha de notificación, como antes, y la siguiente pasada lo vuelve a
    intentar.
    """
    dates: dict[str, date] = {}
    current = date.today().year
    for year in sorted(set(years)):
        if year in _CLOSED_YEARS:
            dates.update(_CLOSED_YEARS[year])
            continue
        url = INDEX_URL.format(year=year)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                year_dates = parse_filing_index(response.read())
        except (OSError, zipfile.BadZipFile, ET.ParseError) as error:
            LOGGER.warning("Sin índice de filings de la Cámara de %s: %s", year, error)
            continue
        if year < current:
            _CLOSED_YEARS[year] = year_dates
        dates.update(year_dates)
    return dates
