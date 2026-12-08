CREATE TABLE search_barriers(
    barriertype barrier_type_enum,
    sarpid varchar,
    name varchar,
    river varchar,
    state state_enum,
    lat float,
    lon float,
    priority UTINYINT,
    search_key varchar,
    trigram_mask UBIGINT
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

-- create lowercased search key for name search (set fields null if they are empty so they are skipped by concat)
UPDATE
    search_barriers
SET
    search_key = lcase(concat_ws(' ', NULLIF(search_barriers.name, ''), NULLIF(river, ''), states.name))
FROM
    states
WHERE (search_barriers.name != '' OR river != '')
    AND search_barriers.state = states.id;

UPDATE
    search_barriers
SET
    trigram_mask = COALESCE(list_reduce(list_transform(generate_series(1, length(search_key) - 2), lambda i: 1::UBIGINT <<(md5_number_lower(substr(search_key, i, 3)) & 63)), lambda acc, x: acc | x), 0::UBIGINT)
WHERE
    search_key != '';

CREATE UNIQUE INDEX search_barriers_sarpid_index ON search_barriers(sarpid);

