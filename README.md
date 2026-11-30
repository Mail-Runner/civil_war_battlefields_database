# Civil War Battlefields Database

A PostgreSQL/PostGIS database of 382 Civil War battles, rebuilt from the raw
CSV tables derived from the Civil War Sites Advisory Commission's assessment
of battlefields. Running the build script recreates the database from the
CSV files, and the test suite checks what lands in it.

## Why this project exists

When I was a social studies teacher, I often searched online for reliable,
accurate resources to supplement my lessons. Finding them was a constant
struggle. The resources I kept coming back to, such as the American
Battlefield Trust and the *Reading Like a Historian* curriculum from Digital
Inquiry Group, showed me what good historical materials could look like, and
they made me want to make historical data more accessible to people beyond
the classroom.

This project applies that goal to the Civil War Sites Advisory Commission's
assessment of Civil War battlefields. Cleaning and synthesizing that data
also gave me a way to build the skills I needed for my career transition from
teaching to GIS research, particularly in Python, SQL, and project
organization. My first pass at the data was haphazard and could not be
reproduced. This repository is the rebuilt version: a single build script,
an explicit schema, and tests that check the results.

## Quick start

```bash
# 1. Start PostgreSQL 16 with PostGIS 3.4 (listens on port 5433)
docker compose up -d

# 2. Install Python dependencies
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Build the database from data/raw/
export DATABASE_URL=postgresql://battles:battles@localhost:5433/battles
python scripts/build_database.py

# 4. Run the tests (the database tests run only when DATABASE_URL is set)
pytest

# 5. Try the example analysis queries
psql "$DATABASE_URL" -f sql/example_queries.sql
```

## Layout

```
sql/schema.sql             Table definitions, keys, constraints, spatial indexes
sql/example_queries.sql    Analysis queries that exercise the schema and PostGIS
src/battles_db/transform.py  Raw CSV -> cleaned tables (pure pandas, no database)
src/battles_db/load.py       Cleaned tables -> PostgreSQL, in one transaction
scripts/build_database.py    Entry point: transform, then load
tests/test_transform.py      Unit tests for the cleaning rules
tests/test_database.py       Integration tests against the built database
data/raw/                    The 16 source CSV files
```

## Schema

The 16 tables fall into four groups. Lookup tables (theaters, belligerents,
campaigns, commanders, impact classes, states, counties) hold reference data.
The `battles` table holds one row per battle, with its point location. Child
tables (names, summaries, and the campaign link) hang off `battles`. Bridge
tables link battles to belligerents, commanders, and counties, and
`battle_casualties` records casualty counts per belligerent. Core-area
polygons live in `battle_core_areas`.

## Design decisions

- **The build is atomic.** Each run drops and recreates every table inside a
  single transaction. A failure rolls back, so the database never ends up half
  built. The build is repeatable: rerunning it produces the same row counts.
- **Normalized tables are the source of truth.** `battles.csv` also contains
  campaign names, commander lists, and geometry duplicated from other tables.
  The cleaning step drops those columns, and the normalized tables are the
  only copies in the database.
- **Each battle has exactly one campaign.** `battle_campaigns` uses the battle
  code as its primary key. If a future source assigns several campaigns to a
  battle, this key has to change.
- **Victory is text, not a foreign key.** The source uses "Union" and
  "Confederate," which don't match the belligerent names. A CHECK constraint
  restricts the values to the three the source uses.
- **Core areas are stored as MultiPolygon.** The source mixes Polygon and
  MultiPolygon geometries, and the loader wraps single polygons with `ST_Multi`.
  Everything is in EPSG:4326.
- **Missing values stay missing.** Blank casualty counts are NULL, not zero.
  Seven battles with no location are NULL in `battles.location`.

## Data issues and how they are handled

| Issue | Handling | Status |
|---|---|---|
| Leftover `Unnamed: 0` index column in `battles.csv` | Not selected | Resolved |
| Denormalized campaign, commander, and geometry copies in `battles.csv` | Dropped; normalized tables used | Resolved |
| 7 battles without a point location or core area | Stored as NULL; pinned by a test | Documented |
| 309 of 764 casualty values blank | Kept as NULL, never filled | Documented |
| 9 casualty rows keyed to the Confederacy at battles it did not fight | Corrected to the battle's actual opposing party (see below) | **Needs verification** |
| Inconsistent belligerent labels between `battles.csv` and the belligerents table | Belligerents table is canonical; `victory` is text | Documented |

### The nine casualty corrections need checking

Nine casualty rows record belligerent 2 (Confederate States) at battles the
Confederacy did not fight: Sand Creek, Bear River, Fort Ridgely, Wood Lake,
and five Dakota War battles in North Dakota. In each case the battle's
actual opposing party has no casualty row, and that party is the only
unmatched one. The rows were most likely keyed by position rather than by
ID, so `src/battles_db/transform.py` maps each one to the battle's real
opponent. These corrections are inferred from the data, pending confirmation of each one
against the CWSAC report. The test
`test_casualty_corrections_match_the_orphan_rows_in_source` fails if the
correction list stops matching the source.

## Source attribution

TODO: Cite the CWSAC report and record core area geometry sources.
