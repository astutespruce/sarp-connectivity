from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.requests import Request

from api.constants import Layers
from api.data import db
from api.logger import log_request
from api.response import arrow_response

NUM_UNIT_SEARCH_RESULTS = 10


router = APIRouter()

count_query = "SELECT count(*) FROM map_units WHERE layer IN ({layers_placeholder}) AND list_bool_and(list_transform(?, lambda w: contains(search_key, w))) LIMIT 1"

search_query = f"""
WITH hits AS (
    SELECT * EXCLUDE (priority, search_key),
        instr(search_key, ?) AS ipos,
        length(search_key) AS len
    FROM
        map_units
    WHERE
        layer IN ({{layers_placeholder}})
        AND list_bool_and(list_transform(?, lambda w: contains(search_key, w)))
    ORDER BY priority ASC, ipos ASC, len ASC, state ASC
    LIMIT ?
)
SELECT * EXCLUDE (ipos, len) FROM hits;
"""


@router.get("/units/search")
async def search_units(
    request: Request,
    layer: Annotated[list[Layers], Query()],
    query: Annotated[str, Query(min_length=3)],
):
    """Return top 10 units based on text search

    Query parameters:
    -----------------

    layer: list[Layers]
        list of one more layers to query against
    query: text search

    Returns
    -------
    Arrow table
    """

    log_request(request)

    layers = layer

    terms = [term.strip() for term in query.lower().strip().replace(",", " ").split(" ") if term.strip()]

    layers_placeholder = ", ".join(["?"] * len(layers))

    total_count = db.sql(count_query.format(layers_placeholder=layers_placeholder), params=(*layers, terms)).fetchall()[
        0
    ][0]

    matches = (
        db.sql(
            search_query.format(layers_placeholder=layers_placeholder),
            params=[query] + layers + [terms, NUM_UNIT_SEARCH_RESULTS],
        )
        .to_arrow_table()
        .combine_chunks()
    )

    return arrow_response(matches, {"count": f"{total_count}"})
