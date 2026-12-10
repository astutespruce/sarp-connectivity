from typing import Annotated

from fastapi import APIRouter, Path, Query
from fastapi.requests import Request
from pydantic import AfterValidator, BeforeValidator, Field

from api.constants import (
    DAM_PUBLIC_EXPORT_FIELDS,
    SB_PUBLIC_EXPORT_FIELDS,
    STATES,
    PublicAPIBarrierTypes,
)
from api.db import DuckDBConnection
from api.dependencies import parse_comma_delimited
from api.lib.domains import unpack_domains
from api.logger import log, log_request
from api.response import csv_response

router = APIRouter()

EXPORT_FIELDS = {"dams": DAM_PUBLIC_EXPORT_FIELDS, "small_barriers": SB_PUBLIC_EXPORT_FIELDS}


def verify_states(values):
    values = [value.upper() for value in values]
    for value in values:
        if not value in STATES:
            raise ValueError(f"state abbreviation is not valid: {value}")

    return values


CommaDelimitedStates = Annotated[
    list[str],
    BeforeValidator(parse_comma_delimited),
    AfterValidator(verify_states),
    Field(min_length=1),
]


@router.get("/{barrier_type}/state")
async def query_by_state(
    db: DuckDBConnection,
    request: Request,
    barrier_type: Annotated[PublicAPIBarrierTypes, Path()],
    states: Annotated[CommaDelimitedStates, Query(alias="id")],
):
    """Return subset of barrier_type based on state abbreviations.

    Query parameters:
    id: list of state abbreviations
    """

    log_request(request)

    table_name = barrier_type.value.replace("barriers", "small_barriers")

    col_expr = ", ".join(EXPORT_FIELDS[table_name])
    states_placeholder = ", ".join(["?"] * len(states))
    table = db.sql(
        f"SELECT {col_expr} FROM {table_name} WHERE State in ({states_placeholder})", params=states
    ).to_arrow_table()

    table = unpack_domains(table)

    log.info(f"public query selected {len(table):,} {table_name.replace('_', ' ')}")

    return csv_response(table)


@router.get("/removed_dams")
async def query_removed_dams(
    db: DuckDBConnection,
    request: Request,
):
    """Return dams that were removed for conservation"""

    log_request(request)

    table = db.sql("SELECT * from removed_dams").to_arrow_table().combine_chunks()
    table = unpack_domains(table)

    return csv_response(table)
