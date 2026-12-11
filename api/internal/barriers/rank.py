from time import time
from typing import Annotated

import pyarrow as pa
import pyarrow.compute as pc
from fastapi import APIRouter, Depends, Path
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request

from api.constants import RankedBarrierTypes
from api.db import DuckDBConnection
from api.dependencies import get_filters
from api.lib.compression import pack_bits
from api.lib.tiers import METRICS, calculate_tiers
from api.logger import log, log_request
from api.response import arrow_response

router = APIRouter()


@router.get("/{barrier_type}/rank")
async def rank(
    db: DuckDBConnection,
    request: Request,
    barrier_type: Annotated[RankedBarrierTypes, Path()],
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

    col_expr = ", ".join(["id", "lat", "lon"] + METRICS)
    query = f"""
    SELECT {col_expr} FROM {table_name}
    WHERE {where}
    """

    table = db.sql(query, params=filter_params).to_arrow_table().combine_chunks()

    if len(table) == 0:
        tiers = pa.Table.from_pydict(
            {
                "id": pa.array([], type=pa.uint32()),
                "full": pa.array([], type=pa.uint32()),
                "perennial": pa.array([], type=pa.uint32()),
                "mainstem": pa.array([], type=pa.uint32()),
            }
        )
        return arrow_response(tiers, {"bounds": ""})

    # extract extent
    xmin, xmax = pc.min_max(table["lon"]).as_py().values()
    ymin, ymax = pc.min_max(table["lat"]).as_py().values()
    bounds = ",".join(f"{v:.5f}" for v in [xmin, ymin, xmax, ymax])

    tiers = calculate_tiers(table)

    # pack each tier scenario into a separate 16 bit number to save space
    # 5 bits holds values 0...21 after subtracting offset
    tier_scenarios = ["NC", "WC", "NCWC"]
    full_tier_pack_bits = [{"field": f"{scenario}_tier", "bits": 5, "value_shift": 1} for scenario in tier_scenarios]
    perennial_tier_pack_bits = [
        {"field": f"P{scenario}_tier", "bits": 5, "value_shift": 1} for scenario in tier_scenarios
    ]
    mainstem_tier_pack_bits = [
        {"field": f"M{scenario}_tier", "bits": 5, "value_shift": 1} for scenario in tier_scenarios
    ]

    tiers = pa.Table.from_pydict(
        {
            "id": table["id"],
            "full": pack_bits(tiers, full_tier_pack_bits),
            "perennial": pack_bits(tiers, perennial_tier_pack_bits),
            "mainstem": pack_bits(tiers, mainstem_tier_pack_bits),
        }
    )

    log.info(f"ranked {len(table):,} {table_name.replace('_', ' ')} in {time() - start:}s")

    return arrow_response(tiers, {"bounds": bounds})
