CREATE TABLE search_barriers(
    barriertype barrier_type_enum,
    sarpid varchar,
    name varchar,
    river varchar,
    state state_enum,
    lat float,
    lon float,
    priority UTINYINT,
    search_key varchar
);

-- insert combined set of dams, surveyed road crossings (small_barriers), waterfalls, unsurveyed road crossings (road_crossings)
INSERT INTO search_barriers(barriertype, sarpid, name, river, state, lat, lon, priority)(
    SELECT
        barriertype,
        sarpid,
        name,
        river,
        state::state_enum AS state,
        lat,
        lon,
        0 AS priority
    FROM
        combined_barriers
    WHERE
        barriertype = 'dams')
UNION (
    SELECT
        barriertype,
        sarpid,
        name,
        river,
        state::state_enum AS state,
        lat,
        lon,
        2 AS priority
    FROM
        combined_barriers
    WHERE
        barriertype = 'small_barriers')
UNION (
    SELECT
        'waterfalls' AS barriertype,
        sarpid,
        name,
        river,
        state::state_enum AS state,
        lat,
        lon,
        1 AS priority
    FROM
        waterfalls
    WHERE
        network_type = 'combined_barriers')
UNION (
    SELECT
        'road_crossings' AS barriertype,
        sarpid,
        name,
        river,
        state::state_enum AS state,
        lat,
        lon,
        3 AS priority
    FROM
        road_crossings
    WHERE
        surveyed = 0)
ORDER BY
    priority,
    sarpid;

-- create lowercased search key for name search
UPDATE
    search_barriers
SET
    search_key = lcase(concat_ws(' ', name, river))
WHERE
    name != '' and river != '';

CREATE UNIQUE INDEX search_barriers_sarpid_index ON search_barriers(sarpid);

