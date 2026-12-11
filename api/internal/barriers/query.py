from time import time
from typing import Annotated

import pyarrow.compute as pc
from fastapi import APIRouter, Depends, Path
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request

from api.constants import (
    COMBINED_FILTER_FIELDS,
    DAM_FILTER_FIELDS,
    ROAD_CROSSING_FILTER_FIELDS,
    SB_FILTER_FIELDS,
    FullySupportedBarrierTypes,
)
from api.db import DuckDBConnection
from api.dependencies import get_filters
from api.logger import log, log_request
from api.response import arrow_response

# NOTE: BarrierType is used for counting barriers by type after applying filters
FILTER_FIELDS = {
    "dams": DAM_FILTER_FIELDS,
    "small_barriers": SB_FILTER_FIELDS,
    "combined_barriers": ["BarrierType"] + COMBINED_FILTER_FIELDS,
    "largefish_barriers": ["BarrierType"] + COMBINED_FILTER_FIELDS,
    "smallfish_barriers": ["BarrierType"] + COMBINED_FILTER_FIELDS,
    "road_crossings": ROAD_CROSSING_FILTER_FIELDS,
}


router = APIRouter()


@router.get("/{barrier_type}/query")
async def query(
    db: DuckDBConnection,
    request: Request,
    barrier_type: Annotated[FullySupportedBarrierTypes, Path()],
    sql_filters: Annotated[tuple[list[str], list], Depends(get_filters)],
):
    log_request(request)

    start = time()

    table_name = barrier_type.value

    filter_conditions, filter_params = sql_filters
    if len(filter_conditions) == 0:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ["query"],
                    "msg": "At least one summary unit layer must have ids present or at least one filter must be defined",
                    "input": None,
                }
            ]
        )

    # always extract ranked barriers unless type is road_crossings (not applicable)
    if table_name != "road_crossings":
        filter_conditions.append("Ranked=TRUE")

    where = " AND ".join(filter_conditions)

    ### Extract bounds into comma-delimited list with 5 decimal places
    bounds_query = f"""
    SELECT FORMAT(
        '{{:.7g}},{{:.7g}},{{:.7g}},{{:.7g}}',
        MIN("lon"), MIN("lat"), MAX("lon"), MAX("lat")
    )
    FROM {table_name}
    WHERE {where}
    """
    bounds = db.sql(bounds_query, params=filter_params).fetchall()[0][0] or ""

    ### Extract cartesian product of counts of unique values across all filter columns
    col_expr = ", ".join(FILTER_FIELDS[table_name])
    counts_query = f"""
    SELECT {col_expr}, CAST(COUNT("id") AS UINTEGER) AS _count FROM {table_name}
    WHERE {where}
    GROUP BY {col_expr}
    """

    counts = db.sql(counts_query, params=filter_params).to_arrow_table().combine_chunks()
    num_records = pc.sum(counts["_count"]).as_py() if len(counts) else 0

    log.info(
        f"query selected {num_records:,} {table_name.replace('_', ' ')} ({len(counts):,} unique combinations of fields) in {time() - start:}s"
    )

    return arrow_response(counts, {"bounds": bounds})
