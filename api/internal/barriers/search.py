import re
from time import time
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.requests import Request

from api.db import DuckDBConnection
from api.lib.search import calculate_trigram_mask
from api.logger import log, log_request
from api.response import arrow_response

router = APIRouter()


SARPID_REGEX = re.compile(r"^\S\S\d+")

DEFAULT_BARRIER_SEARCH_RESULTS = 10
MAX_BARRIER_SEARCH_RESULTS = 25

sarpid_search_query = """
WITH top_matches AS (
    SELECT
        rowid,
    FROM
        search_barriers
    WHERE
        sarpid LIKE ?
    ORDER BY
        length(sarpid) ASC,
        sarpid ASC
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
    search_barriers.*
    EXCLUDE (trigram_mask, priority, search_key),
    estimated_total
FROM
    results
    JOIN search_barriers USING (rowid)
ORDER BY
    final_rank;
"""


name_search_query = """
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
        search_barriers
    WHERE (trigram_mask & ?::UBIGINT) = ?::UBIGINT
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
    search_barriers.*
    EXCLUDE (trigram_mask, priority, search_key),
    estimated_total
FROM
    results
    JOIN search_barriers USING (rowid)
ORDER BY
    final_rank ASC;
"""


@router.get("/barriers/search")
async def search(
    db: DuckDBConnection,
    request: Request,
    query: Annotated[str, Query(min_length=3)],
):
    """Return top 10-25 barriers based on text search of name fields or by SARPID
    (combined name search field created in advance)

    Query parameters:
    query: text search
    """

    log_request(request)
    start = time()

    query = query.strip()

    # search on SARPID
    if SARPID_REGEX.match(query):
        # NOTE: case must match

        # strip whitespace if user copy/pasted from sidebar
        query = query.replace(" ", "") + "%"

        matches = db.sql(
            sarpid_search_query, params=[query, DEFAULT_BARRIER_SEARCH_RESULTS + 100, DEFAULT_BARRIER_SEARCH_RESULTS]
        ).to_arrow_table()

        estimated_total = matches["estimated_total"][0].as_py() if len(matches) > 0 else 0

        return arrow_response(matches.drop("estimated_total"), {"estimated_total": f"{estimated_total}"})

    # TODO: update this to take a set of barrier types to filter against, if any (e.g., if in dams view of explore, only search dams and waterfalls)

    # save raw query to log out below
    raw_query = query

    # use case invariant search; all search keys are lowercase
    query = query.lower()
    terms = [term.strip() for term in query.replace(",", " ").split(" ") if term.strip()]
    if len(terms) == 0:
        raise HTTPException(400, detail="no query terms provided")

    query_like = f"%{query.replace(',', ' ').replace(' ', '%')}%"
    trigram_mask = calculate_trigram_mask(terms)

    # sort terms by descending word size to put most selective first
    first_term = terms[0]
    terms = sorted(terms, key=lambda x: (-len(x), x))
    contains_placeholder = " AND ".join(["contains(search_key, ?)"] * len(terms))

    # return more results when user is more specific
    max_results = DEFAULT_BARRIER_SEARCH_RESULTS if len(query) < 6 else MAX_BARRIER_SEARCH_RESULTS

    matches = (
        db.sql(
            name_search_query.format(contains_placeholder=contains_placeholder),
            params=[
                query,
                query_like,
                first_term,
                trigram_mask,
                trigram_mask,
                *terms,
                max_results + 100,
                max_results,
            ],
        )
        .to_arrow_table()
        .combine_chunks()
    )

    estimated_total = matches["estimated_total"][0].as_py() if len(matches) > 0 else 0

    log.info(f"query by name: {raw_query} => at least {estimated_total} in {time() - start}s")

    return arrow_response(matches.drop("estimated_total"), {"estimated_total": f"{estimated_total}"})
