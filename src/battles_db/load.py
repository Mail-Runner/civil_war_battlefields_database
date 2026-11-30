"""Create the schema and insert the cleaned tables into PostgreSQL/PostGIS."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import psycopg

# Columns to insert, in order, for each table. These match schema.sql.
TABLE_COLUMNS: dict[str, list[str]] = {
    "theaters": ["theater_id", "theater_name"],
    "belligerents": ["belligerent_id", "belligerent_name"],
    "campaigns": ["campaign_id", "campaign_name", "theater_id", "start_date", "end_date"],
    "commanders": ["commander_id", "commander_name", "belligerent_id"],
    "impact_classes": ["class_character", "class_value", "class_label", "class_desc"],
    "states": ["state_fp", "state_abbr", "state_name"],
    "counties": ["state_fp", "county_fp", "county_name"],
    "battles": ["battle_code", "battle_name", "start_date", "end_date", "impact", "victory", "location"],
    "battle_names": ["battle_code", "name_idx", "name"],
    "battle_summaries": ["battle_code", "summary"],
    "battle_campaigns": ["battle_code", "campaign_id"],
    "battle_belligerents": ["battle_code", "belligerent_id"],
    "battle_commanders": ["battle_code", "commander_id"],
    "battle_casualties": ["battle_code", "belligerent_id", "casualties"],
    "battle_counties": ["battle_code", "state_fp", "county_fp"],
    "battle_core_areas": ["battle_code", "geom"],
}

# Geometry columns arrive as WKT text and are converted on insert.
GEOMETRY_SQL: dict[tuple[str, str], str] = {
    ("battles", "location"): "ST_GeomFromText(%s, 4326)",
    ("battle_core_areas", "geom"): "ST_Multi(ST_GeomFromText(%s, 4326))",
}


def to_rows(df: pd.DataFrame) -> list[tuple]:
    """Convert a DataFrame to plain Python tuples, with missing values as None.

    psycopg cannot adapt pandas missing-value markers (NaN, NaT, pd.NA),
    so they are replaced with None, which becomes SQL NULL.
    """
    clean = df.astype(object).where(df.notna(), None)
    return list(clean.itertuples(index=False, name=None))


def apply_schema(conn: psycopg.Connection, schema_path: Path) -> None:
    """Drop and recreate every table from schema.sql."""
    conn.execute(schema_path.read_text(encoding="utf-8"))


def load_tables(conn: psycopg.Connection, tables: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Insert each table in order. Returns the number of rows inserted per table."""
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for table, df in tables.items():
            columns = TABLE_COLUMNS[table]
            placeholders = ", ".join(GEOMETRY_SQL.get((table, c), "%s") for c in columns)
            sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
            rows = to_rows(df[columns])
            cur.executemany(sql, rows)
            counts[table] = len(rows)
    return counts


def build_database(
    conn: psycopg.Connection, schema_path: Path, tables: dict[str, pd.DataFrame]
) -> dict[str, int]:
    """Rebuild the whole database in one transaction.

    If any step fails, the transaction rolls back and the database is left
    as it was before the build.
    """
    with conn.transaction():
        apply_schema(conn, schema_path)
        return load_tables(conn, tables)
