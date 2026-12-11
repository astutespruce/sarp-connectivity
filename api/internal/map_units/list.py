from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.requests import Request

from api.constants import Layers
from api.db import DuckDBConnection
from api.logger import log_request
from api.response import arrow_response

MAX_RECORDS = 100

router = APIRouter()


@router.get("/units/{layer}")
async def unit_list(
    db: DuckDBConnection,
    request: Request,
    layer: Layers,
    id: Annotated[str, Query()],
):
    """Return list of units within a layer by ID

    Query parameters:
    -----------------
    id: comma-separated list of ids

    Returns
    -------
    Arrow table
    """

    log_request(request)

    ids = id.split(",")
    id_placeholder = ", ".join(["?"] * len(ids))

    table = (
        db.sql(
            f"SELECT * EXCLUDE(priority, search_key, trigram_mask) FROM map_units WHERE layer=? AND id IN ({id_placeholder})",
            params=[layer.value] + ids,
        )
        .to_arrow_table()
        .combine_chunks()
    )

    if len(table) > MAX_RECORDS:
        raise HTTPException(400, "Too many records requested")

    return arrow_response(table)
