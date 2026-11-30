-- Schema for the Civil War battlefields database (PostgreSQL 16 + PostGIS 3.4).
-- Every table is dropped and recreated, so running this file always produces
-- the same empty schema. scripts/build_database.py runs it inside a transaction.

DROP TABLE IF EXISTS
    battle_casualties, battle_commanders, battle_belligerents, battle_campaigns,
    battle_counties, battle_summaries, battle_names, battle_core_areas,
    battles, impact_classes, counties, states, commanders, campaigns,
    belligerents, theaters
CASCADE;

CREATE EXTENSION IF NOT EXISTS postgis;

-- Lookup tables -------------------------------------------------------------

CREATE TABLE theaters (
    theater_id    integer PRIMARY KEY,
    theater_name  text NOT NULL UNIQUE
);

CREATE TABLE belligerents (
    belligerent_id    integer PRIMARY KEY,
    belligerent_name  text NOT NULL UNIQUE
);

CREATE TABLE campaigns (
    campaign_id    integer PRIMARY KEY,
    campaign_name  text NOT NULL,
    theater_id     integer NOT NULL REFERENCES theaters (theater_id),
    start_date     date,
    end_date       date,
    CHECK (start_date <= end_date)
);

CREATE TABLE commanders (
    commander_id    integer PRIMARY KEY,
    commander_name  text NOT NULL,
    belligerent_id  integer NOT NULL REFERENCES belligerents (belligerent_id)
);

CREATE TABLE impact_classes (
    class_character  char(1) PRIMARY KEY,
    class_value      smallint NOT NULL UNIQUE,
    class_label      text NOT NULL,
    class_desc       text NOT NULL
);

CREATE TABLE states (
    state_fp    char(2) PRIMARY KEY,
    state_abbr  char(2) NOT NULL UNIQUE,
    state_name  text NOT NULL
);

CREATE TABLE counties (
    state_fp     char(2) NOT NULL REFERENCES states (state_fp),
    county_fp    char(3) NOT NULL,
    county_name  text NOT NULL,
    PRIMARY KEY (state_fp, county_fp)
);

-- Core tables ---------------------------------------------------------------

CREATE TABLE battles (
    battle_code  text PRIMARY KEY,
    battle_name  text NOT NULL,
    start_date   date NOT NULL,
    end_date     date NOT NULL,
    impact       char(1) NOT NULL REFERENCES impact_classes (class_character),
    -- Kept as text rather than a belligerent foreign key: the source labels
    -- ("Union", "Confederate", "Inconclusive") do not match belligerent names.
    victory      text NOT NULL CHECK (victory IN ('Union', 'Confederate', 'Inconclusive')),
    -- Battle point location. NULL for 7 battles the source does not locate.
    location     geometry(Point, 4326),
    CHECK (start_date <= end_date)
);
CREATE INDEX battles_location_gix ON battles USING GIST (location);

-- Every battle has one row per name variant; name_idx 1 is the primary name.
CREATE TABLE battle_names (
    battle_code  text NOT NULL REFERENCES battles (battle_code),
    name_idx     integer NOT NULL,
    name         text NOT NULL,
    PRIMARY KEY (battle_code, name_idx)
);

CREATE TABLE battle_summaries (
    battle_code  text PRIMARY KEY REFERENCES battles (battle_code),
    summary      text NOT NULL
);

-- One campaign per battle: the primary key enforces it.
CREATE TABLE battle_campaigns (
    battle_code  text PRIMARY KEY REFERENCES battles (battle_code),
    campaign_id  integer NOT NULL REFERENCES campaigns (campaign_id)
);

-- Bridge tables -------------------------------------------------------------

CREATE TABLE battle_belligerents (
    battle_code     text NOT NULL REFERENCES battles (battle_code),
    belligerent_id  integer NOT NULL REFERENCES belligerents (belligerent_id),
    PRIMARY KEY (battle_code, belligerent_id)
);

CREATE TABLE battle_commanders (
    battle_code   text NOT NULL REFERENCES battles (battle_code),
    commander_id  integer NOT NULL REFERENCES commanders (commander_id),
    PRIMARY KEY (battle_code, commander_id)
);

-- Casualties only exist for a belligerent that fought in that battle.
-- A NULL count means the source did not report a figure.
CREATE TABLE battle_casualties (
    battle_code     text NOT NULL,
    belligerent_id  integer NOT NULL,
    casualties      integer CHECK (casualties >= 0),
    PRIMARY KEY (battle_code, belligerent_id),
    FOREIGN KEY (battle_code, belligerent_id)
        REFERENCES battle_belligerents (battle_code, belligerent_id)
);

CREATE TABLE battle_counties (
    battle_code  text NOT NULL REFERENCES battles (battle_code),
    state_fp     char(2) NOT NULL,
    county_fp    char(3) NOT NULL,
    PRIMARY KEY (battle_code, state_fp, county_fp),
    FOREIGN KEY (state_fp, county_fp) REFERENCES counties (state_fp, county_fp)
);

-- Spatial -------------------------------------------------------------------

-- Core areas are stored as MultiPolygon. The source mixes Polygon and
-- MultiPolygon, and the loader wraps single polygons with ST_Multi.
CREATE TABLE battle_core_areas (
    battle_code  text PRIMARY KEY REFERENCES battles (battle_code),
    geom         geometry(MultiPolygon, 4326) NOT NULL
);
CREATE INDEX battle_core_areas_geom_gix ON battle_core_areas USING GIST (geom);
