"""Turn the raw CSV exports into tables ready to load.

Every function here is plain pandas: no database and no network access.
That keeps the cleaning rules small enough to test directly.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

# Table name -> raw CSV filename. The table names match schema.sql exactly.
RAW_FILES: dict[str, str] = {
    "theaters": "theaters.csv",
    "belligerents": "belligerents.csv",
    "campaigns": "campaigns.csv",
    "commanders": "commanders.csv",
    "impact_classes": "battle_impact.csv",
    "states": "states.csv",
    "counties": "counties.csv",
    "battles": "battles.csv",
    "battle_names": "battle_names.csv",
    "battle_summaries": "battle_summaries.csv",
    "battle_campaigns": "battle_campaigns.csv",
    "battle_belligerents": "battle_belligerents.csv",
    "battle_commanders": "battle_commanders.csv",
    "battle_casualties": "battle_casualties.csv",
    "battle_counties": "battle_counties.csv",
    "battle_core_areas": "battle_core_areas.csv",
}

# Parent tables come before the tables that reference them.
LOAD_ORDER: list[str] = list(RAW_FILES)

# FIPS codes are zero-padded text ("01", "043"). Read them as strings
# so pandas does not turn them into integers and drop the leading zeros.
STRING_COLUMNS = {"state_fp": str, "county_fp": str}


def read_raw(data_dir: Path) -> dict[str, pd.DataFrame]:
    """Read every raw CSV in data_dir, keyed by table name."""
    frames = {}
    for table, filename in RAW_FILES.items():
        path = data_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing raw file for {table}: {path}")
        frames[table] = pd.read_csv(path, dtype=STRING_COLUMNS)
    return frames


def _to_date(series: pd.Series) -> pd.Series:
    """Parse ISO dates. Missing values stay missing (NaT)."""
    return pd.to_datetime(series).dt.date


def clean_battles(raw: pd.DataFrame) -> pd.DataFrame:
    """Keep the normalized battle columns and drop the denormalized copies.

    battles.csv also carries campaign_name, commanders, and a leftover
    pandas index column ("Unnamed: 0"). Those values already live in the
    campaign and commander tables, so this function does not select them.
    """
    df = raw[
        ["battle_code", "battle_name", "start_date", "end_date", "impact", "victory", "geom"]
    ].rename(columns={"geom": "location"})
    df = df.assign(start_date=_to_date(df["start_date"]), end_date=_to_date(df["end_date"]))
    return df.reset_index(drop=True)


def clean_campaigns(raw: pd.DataFrame) -> pd.DataFrame:
    """Parse campaign dates. Campaigns with no dates keep NULL."""
    return raw.assign(start_date=_to_date(raw["start_date"]), end_date=_to_date(raw["end_date"]))


# Nine casualty rows record the opposing side as belligerent 2 (Confederate
# States) at battles where the Confederacy did not fight. Each one is the only
# party to its battle that has no casualty row, and the same party appears in
# battle_belligerents, so the rows were most likely keyed by position rather
# than by ID. These corrections are INFERRED from the data. They have not been
# checked against the CWSAC report, so verify them before publishing.
CASUALTY_BELLIGERENT_CORRECTIONS: dict[tuple[str, int], int] = {
    ("CO001", 2): 3,  # Sand Creek: Cheyenne and Arapaho
    ("ID001", 2): 4,  # Bear River: Shoshone
    ("MN001", 2): 5,  # Fort Ridgely: Dakota
    ("MN002", 2): 5,  # Wood Lake: Dakota
    ("ND001", 2): 5,  # Big Mound: Dakota
    ("ND002", 2): 5,  # Dead Buffalo Lake: Dakota
    ("ND003", 2): 5,  # Stony Lake: Dakota
    ("ND004", 2): 5,  # Whitestone Hill: Dakota
    ("ND005", 2): 5,  # Killdeer Mountain: Dakota
}


def clean_casualties(raw: pd.DataFrame) -> pd.DataFrame:
    """Apply the documented belligerent corrections and store counts as nullable integers.

    A blank casualty count means the source did not report a figure. It is kept
    as NULL, not filled with zero.
    """
    belligerent_ids = [
        CASUALTY_BELLIGERENT_CORRECTIONS.get((code, bid), bid)
        for code, bid in zip(raw["battle_code"], raw["belligerent_id"])
    ]
    return raw.assign(
        belligerent_id=belligerent_ids,
        casualties=raw["casualties"].astype("Int64"),
    )


def clean_core_areas(raw: pd.DataFrame) -> pd.DataFrame:
    """Keep only battles that have a core-area geometry (7 do not)."""
    return raw.dropna(subset=["geom"]).reset_index(drop=True)


def build_tables(data_dir: Path) -> dict[str, pd.DataFrame]:
    """Return every table cleaned and ordered for loading."""
    raw = read_raw(data_dir)
    cleaners = {
        "battles": clean_battles,
        "campaigns": clean_campaigns,
        "battle_casualties": clean_casualties,
        "battle_core_areas": clean_core_areas,
    }
    return {
        table: cleaners[table](raw[table]) if table in cleaners else raw[table]
        for table in LOAD_ORDER
    }
