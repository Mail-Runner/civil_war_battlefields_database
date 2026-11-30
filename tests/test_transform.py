"""Unit tests for the cleaning rules. These need no database."""
from pathlib import Path

import pandas as pd
import pytest

from battles_db import transform


def _battles_raw():
    """A two-row slice shaped like battles.csv, including the denormalized columns."""
    return pd.DataFrame(
        {
            "Unnamed: 0": [0, 1],
            "battle_code": ["AL001", "AL002"],
            "battle_name": ["Day's Gap", "Athens"],
            "campaign_name": ["Streight's Raid", "Operations in North Alabama"],
            "commanders": ["['Abel Streight']", "['Emil Adams']"],
            "start_date": ["1863-04-30", "1864-01-26"],
            "end_date": ["1863-04-30", "1864-01-26"],
            "impact": ["C", "D"],
            "victory": ["Union", "Union"],
            "geom": ["POINT (-86.95 34.21)", None],
        }
    )


def test_clean_battles_keeps_only_normalized_columns():
    df = transform.clean_battles(_battles_raw())
    assert list(df.columns) == [
        "battle_code", "battle_name", "start_date", "end_date", "impact", "victory", "location",
    ]


def test_clean_battles_parses_dates_to_date_objects():
    df = transform.clean_battles(_battles_raw())
    assert df.loc[0, "start_date"].isoformat() == "1863-04-30"


def test_clean_battles_keeps_missing_location_as_missing():
    df = transform.clean_battles(_battles_raw())
    assert pd.isna(df.loc[1, "location"])


def test_clean_casualties_uses_nullable_integers():
    raw = pd.DataFrame(
        {"battle_code": ["AL001", "AL001"], "belligerent_id": [1, 2], "casualties": [23.0, None]}
    )
    df = transform.clean_casualties(raw)
    assert str(df["casualties"].dtype) == "Int64"
    assert df.loc[0, "casualties"] == 23
    assert pd.isna(df.loc[1, "casualties"])


def test_clean_core_areas_drops_battles_without_geometry():
    raw = pd.DataFrame(
        {"battle_code": ["AL001", "MS012"], "geom": ["MULTIPOLYGON (((0 0, 1 0, 1 1, 0 0)))", None]}
    )
    df = transform.clean_core_areas(raw)
    assert df["battle_code"].tolist() == ["AL001"]


def test_read_raw_keeps_leading_zeros_in_fips_codes(tmp_path):
    (tmp_path / "states.csv").write_text("state_fp,state_abbr,state_name\n01,AL,Alabama\n")
    (tmp_path / "counties.csv").write_text("state_fp,county_fp,county_name\n01,043,Dekalb County\n")
    for name in transform.RAW_FILES.values():
        if name not in {"states.csv", "counties.csv"}:
            (tmp_path / name).write_text("placeholder\n1\n")
    frames = transform.read_raw(tmp_path)
    assert frames["states"]["state_fp"].tolist() == ["01"]
    assert frames["counties"]["county_fp"].tolist() == ["043"]


def test_read_raw_reports_missing_files(tmp_path):
    with pytest.raises(FileNotFoundError, match="Missing raw file"):
        transform.read_raw(tmp_path)


def test_casualty_corrections_match_the_orphan_rows_in_source():
    """The correction list must cover exactly the rows that break the foreign key.

    If the source data changes, this fails and points to the mismatch,
    so a correction is never silently kept or silently dropped.
    """
    raw = transform.read_raw(Path(__file__).resolve().parents[1] / "data" / "raw")
    pairs = raw["battle_belligerents"][["battle_code", "belligerent_id"]]
    cas = raw["battle_casualties"][["battle_code", "belligerent_id"]]
    orphans = cas.merge(pairs, how="left", indicator=True).query('_merge == "left_only"')
    orphan_keys = set(zip(orphans["battle_code"], orphans["belligerent_id"]))
    assert orphan_keys == set(transform.CASUALTY_BELLIGERENT_CORRECTIONS)


def test_clean_casualties_applies_corrections_and_leaves_others_alone():
    raw = pd.DataFrame(
        {
            "battle_code": ["CO001", "AL001"],
            "belligerent_id": [2, 2],
            "casualties": [200.0, None],
        }
    )
    df = transform.clean_casualties(raw)
    assert df["belligerent_id"].tolist() == [3, 2]
