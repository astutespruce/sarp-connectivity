import re
from time import time
from typing import Annotated

from fastapi import APIRouter
from fastapi.requests import Request
from pydantic import StringConstraints

from api.data import db
from api.logger import log, log_request
from api.response import arrow_response

router = APIRouter()


SARPID_REGEX = re.compile(r"^\S\S\d+")

DEFAULT_BARRIER_SEARCH_RESULTS = 10
MAX_BARRIER_SEARCH_RESULTS = 25

# NOTE: all field are lowercase in database
BARRIER_SEARCH_RESULT_FIELDS = "sarpid, name, river, state, barriertype, lat, lon"

sarpid_search_count_query = "SELECT COUNT(*) FROM search_barriers WHERE sarpid LIKE ? LIMIT 1"

sarpid_search_query = f"""
SELECT {BARRIER_SEARCH_RESULT_FIELDS}
FROM search_barriers
WHERE sarpid LIKE ?
ORDER BY length(sarpid) ASC, sarpid ASC
LIMIT ?
"""

name_search_count_query = "SELECT count(*) FROM search_barriers WHERE search_key LIKE ? LIMIT 1"

name_search_sql_query = f"""
WITH hits AS (
    SELECT
        {BARRIER_SEARCH_RESULT_FIELDS},
        priority,
        search_key,
        jaccard(search_key, ?) AS similarity,
        instr(search_key, ?) AS ipos,
        length(search_key) AS len,
    FROM
        search_barriers
    WHERE
        search_key LIKE ?
    ORDER BY
        similarity DESC,
        len ASC,
        ipos ASC,
        priority ASC
    LIMIT ?
)
SELECT {BARRIER_SEARCH_RESULT_FIELDS} FROM hits
"""


@router.get("/barriers/search")
async def search(request: Request, query: Annotated[str, StringConstraints(min_length=3)]):
    """Return top 10 barriers based on text search of name fields or by SARPID
    (combined name search field created in advance)

    Query parameters:
    query: text search
    """

    log_request(request)

    query = query.strip()
    raw_query = query

    # search on SARPID
    if SARPID_REGEX.match(query):
        # NOTE: case must match

        # strip whitespace if user copy/pasted from sidebar
        query = query.replace(" ", "") + "%"

        total = db.sql(sarpid_search_count_query, params=(query,)).fetchall()[0][0]
        matches = db.sql(sarpid_search_query, params=(query, DEFAULT_BARRIER_SEARCH_RESULTS)).to_arrow_table()
        return arrow_response(matches, {"count": f"{total}"})

    # TODO: update this to take a set of barrier types to filter against, if any (e.g., if in dams view of explore, only search dams and waterfalls)

    # use case invariant search; all search keys are lowercase
    query = query.lower()

    # use a simple like query for faster performance, and Jaccard similarity
    # NOTE: we use the row_number() to preserve the row order through the join
    start = time()
    total = db.sql(name_search_count_query, params=(f"%{query.replace(' ', '%')}%",)).fetchall()[0][0]

    # return more results when user is more specific
    max_results = DEFAULT_BARRIER_SEARCH_RESULTS if len(query) < 6 else MAX_BARRIER_SEARCH_RESULTS

    matches = (
        db.sql(
            name_search_sql_query,
            params=(
                query,
                query,
                f"%{query.replace(' ', '%')}%",
                max_results,
            ),
        )
        .to_arrow_table()
        .combine_chunks()
    )

    log.info(f"query by name: {raw_query} => {total} results in {time() - start}s")

    return arrow_response(matches, {"count": f"{total}"})
