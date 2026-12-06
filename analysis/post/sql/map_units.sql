ALTER TABLE map_units
    ADD COLUMN priority UTINYINT;

-- NOTE: Region, FishHabitatPartnership are not used in search
UPDATE
    map_units
SET
    priority = CASE WHEN layer = 'State' THEN
        1
    WHEN layer = 'County' THEN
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
    layer IN ('State', 'County', 'HUC2', 'HUC6', 'HUC8', 'HUC10', 'HUC12', 'StateWRA', 'CongressionalDistrict');

ALTER TABLE map_units
    ADD COLUMN search_key varchar;

UPDATE
    map_units
SET
    search_key = CASE WHEN layer = 'State' THEN
        lcase(name)
    WHEN layer IN ('County', 'CongressionalDistrict') THEN
        lcase(concat_ws(' ', name, state_name))
    WHEN layer IN ('HUC2', 'HUC6', 'HUC8', 'HUC10', 'HUC12')
        AND id = name THEN
        lcase(concat_ws(' ', name, state_name))
    WHEN layer IN ('HUC2', 'HUC6', 'HUC8', 'HUC10', 'HUC12')
        AND id != name THEN
        lcase(concat_ws(' ', id, name, state_name))
    WHEN layer = 'StateWRA' THEN
        lcase(translate(name, '()', ''))
    END
WHERE
    layer IN ('State', 'County', 'HUC2', 'HUC6', 'HUC8', 'HUC10', 'HUC12', 'StateWRA', 'CongressionalDistrict');

ALTER TABLE map_units
    DROP state_name;

-- must be done last to prevent locking table for removing columns
CREATE UNIQUE INDEX map_units_id ON map_units(layer, id);

