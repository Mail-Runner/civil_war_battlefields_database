"""Integration tests: build the database and check what actually landed in PostGIS.

These need a running PostGIS database. Set DATABASE_URL to run them; without it
they are skipped. Each test module rebuilds the database from the raw CSVs first,
so the tests always check the current build.
"""
import os
from pathlib import Path

import psycopg
import pytest

from battles_db import load, transform

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="DATABASE_URL not set; skipping database tests")

# Known gaps in the source data. These tests pin them so a change shows up.
BATTLES_WITHOUT_LOCATION = {"MS012", "OK001", "OK005", "SC004", "SC008", "SC009", "TX002"}


@pytest.fixture(scope="module")
def conn():
    tables = transform.build_tables(ROOT / "data" / "raw")
    with psycopg.connect(DSN) as connection:
        load.build_database(connection, ROOT / "sql" / "schema.sql", tables)
        yield connection


def _scalar(conn, sql, params=None):
    return conn.execute(sql, params).fetchone()[0]


def test_row_counts_match_source(conn):
    raw = transform.read_raw(ROOT / "data" / "raw")
    assert _scalar(conn, "SELECT count(*) FROM battles") == len(raw["battles"]) == 382
    assert _scalar(conn, "SELECT count(*) FROM battle_names") == len(raw["battle_names"])
    assert _scalar(conn, "SELECT count(*) FROM battle_core_areas") == raw["battle_core_areas"]["geom"].notna().sum()
    assert _scalar(conn, "SELECT count(*) FROM battle_casualties") == len(raw["battle_casualties"])


def test_primary_name_matches_battle_name(conn):
    mismatches = _scalar(
        conn,
        """
        SELECT count(*) FROM battles b
        JOIN battle_names n ON n.battle_code = b.battle_code AND n.name_idx = 1
        WHERE n.name <> b.battle_name
        """,
    )
    assert mismatches == 0


def test_every_battle_has_belligerents_commanders_and_campaign(conn):
    missing = _scalar(
        conn,
        """
        SELECT count(*) FROM battles b
        WHERE NOT EXISTS (SELECT 1 FROM battle_belligerents x WHERE x.battle_code = b.battle_code)
           OR NOT EXISTS (SELECT 1 FROM battle_commanders x WHERE x.battle_code = b.battle_code)
           OR NOT EXISTS (SELECT 1 FROM battle_campaigns x WHERE x.battle_code = b.battle_code)
        """,
    )
    assert missing == 0


def test_all_geometries_are_valid_and_in_wgs84(conn):
    invalid = _scalar(conn, "SELECT count(*) FROM battle_core_areas WHERE NOT ST_IsValid(geom)")
    wrong_srid = _scalar(
        conn,
        """
        SELECT count(*) FROM battles WHERE location IS NOT NULL AND ST_SRID(location) <> 4326
        """,
    )
    assert invalid == 0
    assert wrong_srid == 0


def test_every_located_battle_lies_inside_its_core_area(conn):
    outside = _scalar(
        conn,
        """
        SELECT count(*) FROM battles b
        JOIN battle_core_areas c ON c.battle_code = b.battle_code
        WHERE b.location IS NOT NULL AND NOT ST_Covers(c.geom, b.location)
        """,
    )
    assert outside == 0


def test_battles_without_location_are_the_known_seven(conn):
    rows = conn.execute("SELECT battle_code FROM battles WHERE location IS NULL").fetchall()
    assert {r[0] for r in rows} == BATTLES_WITHOUT_LOCATION


def test_casualty_gaps_are_preserved_not_filled(conn):
    nulls = _scalar(conn, "SELECT count(*) FROM battle_casualties WHERE casualties IS NULL")
    negative = _scalar(conn, "SELECT count(*) FROM battle_casualties WHERE casualties < 0")
    assert nulls == 309
    assert negative == 0


def test_victory_values_are_within_allowed_set(conn):
    values = {r[0] for r in conn.execute("SELECT DISTINCT victory FROM battles")}
    assert values <= {"Union", "Confederate", "Inconclusive"}


def test_every_county_reference_resolves(conn):
    unresolved = _scalar(
        conn,
        """
        SELECT count(*) FROM battle_counties bc
        LEFT JOIN counties c ON c.state_fp = bc.state_fp AND c.county_fp = bc.county_fp
        WHERE c.state_fp IS NULL
        """,
    )
    assert unresolved == 0


def test_build_is_repeatable(conn):
    """Rebuilding from the same CSVs gives the same row counts (the reproducibility check)."""
    before = _scalar(conn, "SELECT count(*) FROM battle_core_areas")
    tables = transform.build_tables(ROOT / "data" / "raw")
    load.build_database(conn, ROOT / "sql" / "schema.sql", tables)
    assert _scalar(conn, "SELECT count(*) FROM battle_core_areas") == before
