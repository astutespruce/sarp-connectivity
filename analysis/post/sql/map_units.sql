ALTER TABLE map_units
    ADD COLUMN priority UTINYINT;

-- NOTE: Region, FishHabitatPartnership are not used in search
UPDATE
    map_units
SET
    priority = CASE WHEN layer = 'State' THEN
        1
    WHEN layer in ('County','Township') THEN
        2
    WHEN layer = 'HUC2' THEN
        3
    WHEN layer = 'HUC6' THEN
        4
    WHEN layer = 'HUC8' THEN
        5
    WHEN layer = 'HUC10' THEN
        6
    WHEN layer = 'HUC12' THEN
        7
    WHEN layer = 'StateWRA' THEN
        8
    WHEN layer = 'CongressionalDistrict' THEN
        9
    END
WHERE
    layer IN ('State', 'County', 'HUC2', 'HUC6', 'HUC8', 'HUC10', 'HUC12', 'StateWRA', 'CongressionalDistrict', 'Township');

ALTER TABLE map_units
    ADD COLUMN search_key varchar;

-- create a lookup of all distinct state values (which may be comma-delimited) to state names
WITH states AS (
    SELECT
        d.state AS id,
(
            SELECT
                string_agg(COALESCE(l.name, trim(u.code)), ' ' ORDER BY u.pos)
            FROM
                UNNEST(string_split(d.state, ','))
                WITH ORDINALITY AS u(code, pos)
                LEFT JOIN states AS l ON trim(u.code) = l.id) AS name
        FROM ( SELECT DISTINCT
                state
            FROM
                map_units
            WHERE
                state IS NOT NULL) AS d)
    UPDATE
        map_units
    SET
        search_key = CASE WHEN layer IN ('State', 'HUC2') THEN
            lcase(map_units.name)
        WHEN layer IN ('County', 'CongressionalDistrict', 'Township') THEN
            lcase(concat_ws(' ', map_units.name, states.name))
        WHEN layer IN ('HUC6', 'HUC8', 'HUC10', 'HUC12')
            AND map_units.id = map_units.name THEN
            lcase(concat_ws(' ', map_units.name, states.name))
        WHEN layer IN ('HUC6', 'HUC8', 'HUC10', 'HUC12')
            AND map_units.id != map_units.name THEN
            lcase(concat_ws(' ', map_units.id, map_units.name, states.name))
        WHEN layer = 'StateWRA' THEN
            lcase(translate(map_units.name, '()', ''))
        END
    FROM
        states
    WHERE
        layer IN ('State', 'County', 'HUC2', 'HUC6', 'HUC8', 'HUC10', 'HUC12', 'StateWRA', 'CongressionalDistrict', 'Township')
        AND map_units.state = states.id;

ALTER TABLE map_units
    ADD COLUMN trigram_mask UBIGINT;

UPDATE
    map_units
SET
    trigram_mask = COALESCE(list_reduce(list_transform(generate_series(1, length(search_key) - 2), lambda i: 1::UBIGINT <<(md5_number_lower(substr(search_key, i, 3)) & 63)), lambda acc, x: acc | x), 0::UBIGINT);

CREATE UNIQUE INDEX map_units_id ON map_units(layer, id);

