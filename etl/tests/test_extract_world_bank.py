"""Offline tests for the ingestion engine (World Bank API is mocked)."""
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import extract_world_bank as etl  # noqa: E402


def _indicator_payload(value_usa=100.0):
    meta = {"page": 1, "pages": 1, "per_page": 10000, "total": 3}
    base = {"indicator": {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"},
            "unit": "", "obs_status": "", "decimal": 0}
    data = [
        {**base, "country": {"id": "US", "value": "United States"}, "countryiso3code": "USA",
         "date": "2020", "value": value_usa},
        {**base, "country": {"id": "US", "value": "United States"}, "countryiso3code": "USA",
         "date": "2019", "value": None},
        {**base, "country": {"id": "1W", "value": "World"}, "countryiso3code": "WLD",
         "date": "2020", "value": 5.0},
    ]
    return [meta, data]


COUNTRY_PAYLOAD = [
    {"page": 1, "pages": 1},
    [
        {"id": "USA", "iso2Code": "US", "name": "United States",
         "region": {"id": "NAC", "value": "North America"},
         "adminregion": {"id": "", "value": ""},
         "incomeLevel": {"id": "HIC", "value": "High income"},
         "lendingType": {"id": "LNX", "value": "Not classified"},
         "capitalCity": "Washington D.C.", "longitude": "-77.032", "latitude": "38.8895"},
        {"id": "WLD", "iso2Code": "1W", "name": "World",
         "region": {"id": "NA", "value": "Aggregates"}, "adminregion": {"id": "", "value": ""},
         "incomeLevel": {"id": "NA", "value": "Aggregates"},
         "lendingType": {"id": "", "value": ""},
         "capitalCity": "", "longitude": "", "latitude": ""},
    ],
]


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, state):
        self.state = state

    def get(self, url, params=None, timeout=None):
        if url.endswith("/country"):
            return FakeResponse(COUNTRY_PAYLOAD)
        return FakeResponse(_indicator_payload(self.state["usa_value"]))


def _counts(db):
    con = duckdb.connect(str(db), read_only=True)
    try:
        return (
            con.execute("select count(*) from bronze_raw.world_bank_indicators").fetchone()[0],
            con.execute("select count(*) from bronze_raw.world_bank_countries").fetchone()[0],
        )
    finally:
        con.close()


def test_idempotent_and_change_detection(tmp_path):
    db = tmp_path / "t.duckdb"
    state = {"usa_value": 100.0}
    kw = dict(db_path=db, indicators=["NY.GDP.MKTP.CD"], start_year=2019, end_year=2020,
              session=FakeSession(state))

    assert etl.run(**kw) == 0
    assert _counts(db) == (3, 2)

    assert etl.run(**kw) == 0            # unchanged upstream -> no new rows
    assert _counts(db) == (3, 2)

    state["usa_value"] = 111.0           # upstream revision -> exactly one update
    assert etl.run(**kw) == 0
    assert _counts(db) == (3, 2)

    con = duckdb.connect(str(db), read_only=True)
    try:
        val = con.execute(
            "select value from bronze_raw.world_bank_indicators "
            "where country_id='US' and obs_year='2020'").fetchone()[0]
        log = con.execute(
            "select rows_inserted, rows_updated, rows_unchanged from bronze_raw.ingestion_log "
            "where entity='NY.GDP.MKTP.CD' order by finished_at").fetchall()
    finally:
        con.close()
    assert val == 111.0
    assert log == [(3, 0, 0), (0, 0, 3), (0, 1, 2)]


def test_api_error_payload_raises():
    class ErrSession:
        def get(self, *a, **k):
            return FakeResponse([{"message": [{"id": "120", "key": "Invalid value"}]}])

    with pytest.raises(etl.WorldBankAPIError):
        etl.fetch_all_pages(ErrSession(), "https://x/y", {})
