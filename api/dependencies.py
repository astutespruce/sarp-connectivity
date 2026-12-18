from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, status
from fastapi.requests import Request
from pydantic import BaseModel, BeforeValidator, Field

from api.constants import (
    BOOLEAN_FILTER_FIELDS,
    COMBINED_FILTER_FIELD_MAP,
    DAM_FILTER_FIELD_MAP,
    MULTIPLE_VALUE_DICT_FIELDS,
    ROAD_CROSSING_FILTER_FIELD_MAP,
    SB_FILTER_FIELD_MAP,
    FullySupportedBarrierTypes,
)


def parse_comma_delimited(value: str | list[str]) -> list[str]:
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    if isinstance(value, list):
        out = []
        for item in value:
            out.extend([v.strip() for v in item.split(",") if v.strip()])
        return out
    return value


CommaDelimitedList = Annotated[
    list[str],
    BeforeValidator(parse_comma_delimited),
    Field(min_length=1),
]


class MapUnitQueryParams(BaseModel):
    HUC2: CommaDelimitedList | None = None
    HUC6: CommaDelimitedList | None = None
    HUC8: CommaDelimitedList | None = None
    HUC10: CommaDelimitedList | None = None
    HUC12: CommaDelimitedList | None = None
    State: CommaDelimitedList | None = None
    # alias County query param to COUNTYFIPS data field
    COUNTYFIPS: CommaDelimitedList | None = Field(default=None, alias="County")
    CongressionalDistrict: CommaDelimitedList | None = None
    TOWNFIPS: CommaDelimitedList | None = Field(default=None, alias="Township")
    StateWRA: CommaDelimitedList | None = None
    # FishHabitatPartnership specifically excluded here; is handled as a filter below


def get_unit_ids(params: Annotated[MapUnitQueryParams, Query()]):
    """Extract unit ids for each unit type from the URL query parameters"""
    return {unit: ids for unit, ids in params.model_dump(exclude_none=True, exclude_unset=True).items()}


def get_filters(
    request: Request,
    barrier_type: Annotated[FullySupportedBarrierTypes, Path()],
    unit_ids: Annotated[dict, Depends(get_unit_ids)],
) -> tuple[list[str], list]:
    """Get the SQL filter conditions for any map units and their IDs as well as
    any additional filter fields and their values for fields allowed for a given
    barrier type.

    Returns
    -------
    tuple[list[str], list]
        list of filter conditions including parameter placeholders as input to a
        where clause and list of SQL parameter values.

    Raises
    ------
    400:
        raised if there is an error parsing boolean or integer values
    """

    # skip any map units already extracted directly
    prefiltered_units = set(MapUnitQueryParams.model_fields.keys())

    match barrier_type:
        case "dams":
            field_map = DAM_FILTER_FIELD_MAP
        case "small_barriers":
            field_map = SB_FILTER_FIELD_MAP
        case "combined_barriers" | "largefish_barriers" | "smallfish_barriers":
            field_map = COMBINED_FILTER_FIELD_MAP
        case "road_crossings":
            field_map = ROAD_CROSSING_FILTER_FIELD_MAP

    conditions = []
    params = []

    # construct filter conditions from (selected) map units
    if unit_ids:
        unit_conditions = []
        for layer, ids in unit_ids.items():
            if ids and layer in prefiltered_units:
                placeholders = ", ".join(["?"] * len(ids))
                unit_conditions.append(f"{layer} IN ({placeholders})")
                params.extend(ids)
        if unit_conditions:
            conditions.append(f"({' OR '.join(unit_conditions)})")

    # construct filter conditions from remaining query parameters and map units not covered above
    filter_keys = {q for q in request.query_params if q in field_map and q not in prefiltered_units}

    for key in filter_keys:
        raw_value = request.query_params.get(key)
        if not raw_value:
            continue

        field = field_map[key]
        raw_items = [v.strip() for v in raw_value.split(",") if v.strip()]
        if not raw_items:
            continue

        if field in MULTIPLE_VALUE_DICT_FIELDS:
            contains_conditions = [f"contains({field}, ?)" for item in raw_items]
            conditions.append(f"({' OR '.join(contains_conditions)})")
            params.extend(raw_items)

        elif field in BOOLEAN_FILTER_FIELDS:
            try:
                bool_values = [bool(v) for v in raw_items]
            except ValueError as ex:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid boolean for {key}: {raw_value}"
                ) from ex

            placeholders = ", ".join(["?"] * len(bool_values))
            conditions.append(f"{field} IN ({placeholders})")
            params.extend(bool_values)

        else:
            # covers most filter classes
            try:
                int_values = [int(v) for v in raw_items]
            except ValueError as ex:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid integer for {key}: {raw_value}"
                ) from ex

            placeholders = ", ".join(["?"] * len(int_values))
            conditions.append(f"{field} IN ({placeholders})")
            params.extend(int_values)

    return conditions, params
