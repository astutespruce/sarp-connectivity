import re
from io import BytesIO
from time import time

from fastapi import APIRouter, Response
from fastapi.requests import Request
from pyarrow.feather import write_feather

from api.constants import BARRIER_SEARCH_RESULT_FIELDS
from api.data import db
from api.logger import log, log_request

router = APIRouter()


SARPID_REGEX = re.compile(r"^\S\S\d+")

DEFAULT_BARRIER_SEARCH_RESULTS = 10
MAX_BARRIER_SEARCH_RESULTS = 25


@router.get("/barriers/search")
async def search(request: Request, query: str):
    """Return top 10 barriers based on text search of name fields or by SARPID
    (combined name search field created in advance)

    Query parameters:
    query: text search
    """

    log_request(request)

    query = query.strip()
    raw_query = query
    total = 0

    col_expr = ", ".join([f"search_barriers.{col} AS {col.lower()}" for col in BARRIER_SEARCH_RESULT_FIELDS])

    # search on SARPID
    if SARPID_REGEX.match(query):
        # NOTE: case must match

        # strip whitespace if user copy/pasted from sidebar
        query = query.replace(" ", "") + "%"

        total = db.sql("SELECT COUNT(*) FROM search_barriers WHERE SARPID LIKE ? LIMIT 1", params=(query,)).fetchall()[
            0
        ]

        matches = db.sql(
            f"""SELECT {col_expr} FROM search_barriers
            WHERE SARPID LIKE ?
            ORDER BY length(SARPID) ASC, SARPID ASC
            LIMIT {DEFAULT_BARRIER_SEARCH_RESULTS}""",
            params=(query,),
        ).to_arrow_table()

        # discard pandas metadata and store total count
        matches = matches.replace_schema_metadata({"count": str(total)})

    else:
        # use case invariant search; all search keys are lowercase
        query = query.lower()

        # use a simple like query for faster performance, and Jaccard similarity
        # NOTE: we use the row_number() to preserve the row order through the join
        start = time()
        total = db.sql(
            "SELECT count(*) FROM search_barriers_name WHERE search_key LIKE ? LIMIT 1",
            params=(f"%{query.replace(' ', '%')}%",),
        ).fetchall()[0]

        max_results = DEFAULT_BARRIER_SEARCH_RESULTS if len(query) < 6 else MAX_BARRIER_SEARCH_RESULTS

        sql_query = f"""WITH hits AS (
            SELECT SARPID, priority, search_key,
                jaccard(search_key, ?) as similarity,
                instr(search_key, ?) AS ipos,
                length(search_key) as len,
                row_number() over (ORDER BY similarity DESC, len ASC, ipos ASC, priority ASC) as ix
                FROM search_barriers_name
                WHERE search_key LIKE ?
                ORDER BY ix
                LIMIT {max_results}
            )
            SELECT {col_expr}
            FROM hits INNER JOIN search_barriers
            ON (search_barriers.SARPID = hits.SARPID)
            ORDER BY ix
        """
        matches = (
            db.sql(
                sql_query,
                params=(
                    query,
                    query,
                    f"%{query.replace(' ', '%')}%",
                ),
            )
            .to_arrow_table()
            .combine_chunks()
        )

        log.info(f"query by name: {raw_query} => {total} results in {time() - start}s")

    # discard pandas metadata and store total count
    matches = matches.replace_schema_metadata({"count": str(total)})

    stream = BytesIO()
    write_feather(
        matches,
        stream,
        compression="uncompressed",
    )
    return Response(content=stream.getvalue(), media_type="application/octet-stream")
