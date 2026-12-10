"""
Algorithm overview:

This uses a 64 bit trigram mask calculated as a column in the map_units table based on search_key
and a corresponding trigram_mask calculated in python using the same algorithm (MD5 hash).  The
trigram_mask allows us to do a fast bloom filter using bitwise operations to check if any of the
trigrams present in any of the search terms are present in the map_units table, before doing a
more expensive set of contains() checks for each search term.  This allows filtering out all
rows that definitely do not have matching rows.

This then orders results based on whether they contain the search query exactly as entered by the user
(highest value match), contain fragments of the search query in the correct order using a LIKE query ('%term1%term2%'),
the priority of the map unit layer (states are better), the position of the first term in search_key
(further left, lower index is better), and length of the search_key (shorter is better).

This uses an inner query to do the sorting and limit to N results before joining against the full set of columns,
since there are many columns to materialize.

This also combines the total count and results into a single query to ensure we can over the table only once.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.requests import Request

from api.constants import Layers
from api.db import DuckDBConnection
from api.lib.search import calculate_trigram_mask
from api.logger import log_request
from api.response import arrow_response

NUM_UNIT_SEARCH_RESULTS = 10


router = APIRouter()


search_query = """
WITH top_matches AS (
    SELECT
        rowid,
        CASE
            WHEN contains(search_key, ?) THEN 1
            WHEN search_key LIKE ? THEN 2
            ELSE 3
        END AS match_rank,
        priority,
        instr(search_key, ?) AS ipos,
        strlen(search_key) AS len
    FROM
        map_units
    WHERE
        layer IN ({layers_placeholder})
        AND (trigram_mask & ?::UBIGINT) = ?::UBIGINT
        AND {contains_placeholder}
ORDER BY
    match_rank ASC,
    priority ASC,
    ipos ASC,
    len ASC
LIMIT ?
),
results AS (
    SELECT
        rowid,
        count(*) OVER () AS estimated_total,
        row_number() OVER () AS final_rank
    FROM
        top_matches
    LIMIT ?
)
SELECT
    map_units.*
    EXCLUDE (trigram_mask, priority, search_key),
    estimated_total
FROM
    results
    JOIN map_units USING (rowid)
ORDER BY
    final_rank ASC;
"""


@router.get("/units/search")
async def search_units(
    db: DuckDBConnection,
    request: Request,
    layers: Annotated[list[Layers], Query(alias="layer")],
    query: Annotated[str, Query(min_length=3)],
):
    """Return top 10 units based on text search

    Query parameters:
    -----------------

    layers: list[Layers]
        list of one more layers to query against
    query: text search

    Returns
    -------
    Arrow table
    """

    log_request(request)

    query = query.lower().strip()
    terms = [term.strip() for term in query.replace(",", " ").split(" ") if term.strip()]
    if len(terms) == 0:
        raise HTTPException(400, detail="no query terms provided")

    query_like = f"%{query.replace(',', ' ').replace(' ', '%')}%"
    trigram_mask = calculate_trigram_mask(terms)

    # sort terms by descending word size to put most selective first
    first_term = terms[0]
    terms = sorted(terms, key=lambda x: (-len(x), x))

    # construct placeholders used to safely insert values from user-space into the query
    layers_placeholder = ", ".join(["?"] * len(layers))
    contains_placeholder = " AND ".join(["contains(search_key, ?)"] * len(terms))

    matches = (
        db.sql(
            search_query.format(layers_placeholder=layers_placeholder, contains_placeholder=contains_placeholder),
            params=[
                query,
                query_like,
                first_term,
                *layers,
                trigram_mask,
                trigram_mask,
                *terms,
                NUM_UNIT_SEARCH_RESULTS + 10,
                NUM_UNIT_SEARCH_RESULTS,
            ],
        )
        .to_arrow_table()
        .combine_chunks()
    )

    estimated_total = matches["estimated_total"][0].as_py() if len(matches) > 0 else 0

    return arrow_response(matches.drop("estimated_total"), {"estimated_total": f"{estimated_total}"})
