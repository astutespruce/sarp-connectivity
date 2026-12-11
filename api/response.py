from io import BytesIO

from fastapi.responses import Response
from pyarrow.csv import write_csv
from pyarrow.feather import write_feather


def csv_response(df, bounds=None):
    """Write data frame to CSV and return Response with proper headers

    Parameters
    ----------
    df : pyarrow Table
    bounds : list-like of [xmin, ymin, xmax, ymax], optional (default: None)

    Returns
    -------
    fastapi Response
    """

    csv_stream = BytesIO()
    cols = [c.lower() for c in df.schema.names]
    write_csv(df.rename_columns(cols).combine_chunks(), csv_stream)

    response = Response(content=csv_stream.getvalue(), media_type="text/csv")

    if bounds is not None:
        response.headers["X-BOUNDS"] = ",".join(str(b) for b in bounds)

    return response


def arrow_response(table, metadata=None):
    """Write data frame to Arrow IPC and return Response with proper headers.


    Parameters
    ----------
    table : pyarrow Table
    metadata: dict, optional
        if present, will be set into the table's schema.  Must be string key / value pairs.


    Returns
    -------
    fastapi Response
    """

    cols = [c.lower() for c in table.schema.names]
    table = table.rename_columns(cols)

    # discard pandas metadata and set bounds
    table = table.replace_schema_metadata(metadata)

    stream = BytesIO()
    write_feather(table, stream, compression="uncompressed")
    response = Response(content=stream.getvalue(), media_type="application/octet-stream")

    return response
