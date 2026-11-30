-- Example analysis queries against the battles database.
-- Run with: psql "$DATABASE_URL" -f sql/example_queries.sql

-- 1. Battles and median core-area size by CWSAC impact class (A = most decisive).
SELECT i.class_character,
       i.class_label,
       count(*)                                        AS battles,
       round(percentile_cont(0.5) WITHIN GROUP (
           ORDER BY ST_Area(c.geom::geography) / 1e6)::numeric, 2) AS median_core_km2
FROM battles b
JOIN impact_classes i ON i.class_character = b.impact
LEFT JOIN battle_core_areas c ON c.battle_code = b.battle_code
GROUP BY i.class_character, i.class_label
ORDER BY i.class_character;

-- 2. Battles per state, counting each battle once per county it touches.
SELECT s.state_name,
       count(DISTINCT bc.battle_code) AS battles
FROM battle_counties bc
JOIN states s ON s.state_fp = bc.state_fp
GROUP BY s.state_name
ORDER BY battles DESC, s.state_name
LIMIT 10;

-- 3. Total casualties by belligerent, excluding battles with no reported figure.
SELECT bl.belligerent_name,
       sum(bc.casualties) AS reported_casualties,
       count(*) FILTER (WHERE bc.casualties IS NULL) AS unreported_rows
FROM battle_casualties bc
JOIN belligerents bl ON bl.belligerent_id = bc.belligerent_id
GROUP BY bl.belligerent_name
ORDER BY reported_casualties DESC NULLS LAST;

-- 4. Battles whose point location falls outside the mapped core area (should be none).
SELECT b.battle_code, b.battle_name
FROM battles b
JOIN battle_core_areas c USING (battle_code)
WHERE b.location IS NOT NULL
  AND NOT ST_Covers(c.geom, b.location);

-- 5. The ten largest core areas, in square kilometers, on an equal-area projection.
SELECT b.battle_name,
       round((ST_Area(ST_Transform(c.geom, 5070)) / 1e6)::numeric, 2) AS core_km2
FROM battle_core_areas c
JOIN battles b USING (battle_code)
ORDER BY core_km2 DESC
LIMIT 10;
