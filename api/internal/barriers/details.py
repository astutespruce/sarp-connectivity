from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from fastapi.requests import Request
from fastapi.responses import JSONResponse

from api.constants import NetworkTypes
from api.db import DuckDBConnection
from api.logger import log_request

router = APIRouter()


@router.get("/{network_type}/details/{sarpid}")
async def details(
    db: DuckDBConnection,
    request: Request,
    network_type: NetworkTypes,
    sarpid: Annotated[str, Path(min_length=2)],
):
    log_request(request)

    placeholders = ""
    params = [sarpid]

    if sarpid.startswith("cr"):
        table = "road_crossings"
    elif sarpid.startswith("wf"):
        table = "waterfalls"
        placeholders = "AND network_type=?"
        params.append(network_type.value)
    else:
        table = network_type.value

    record = db.sql(f"SELECT * FROM {table} WHERE SARPID=? {placeholders} LIMIT 1", params=params).to_arrow_table()

    if not len(record):
        raise HTTPException(404, detail=f"record not found for SARPID: {sarpid}")

    # use the bulk converter to dict (otherwise float32 serialization issues)
    # and return singular first item
    return JSONResponse(content=record.rename_columns([c.lower() for c in record.schema.names]).to_pylist()[0])
