"""Rebuild the battles database from the raw CSV files.

Usage:
    export DATABASE_URL=postgresql://battles:battles@localhost:5433/battles
    python scripts/build_database.py

The build drops and recreates every table in one transaction, so running it
again always produces the same result.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from battles_db import load, transform  # noqa: E402

DEFAULT_DSN = "postgresql://battles:battles@localhost:5433/battles"


def main() -> None:
    dsn = os.environ.get("DATABASE_URL", DEFAULT_DSN)
    data_dir = Path(os.environ.get("RAW_DATA_DIR", ROOT / "data" / "raw"))
    schema_path = ROOT / "sql" / "schema.sql"

    tables = transform.build_tables(data_dir)
    with psycopg.connect(dsn) as conn:
        counts = load.build_database(conn, schema_path, tables)

    print("Loaded rows per table:")
    for table, n in counts.items():
        print(f"  {table:22s} {n:6d}")


if __name__ == "__main__":
    main()
