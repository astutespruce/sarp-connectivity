from contextlib import contextmanager
from typing import Annotated

import duckdb
from fastapi import Depends

from api.settings import API_DATA_PATH

_db: duckdb.DuckDBPyConnection | None = None


def open_db() -> None:
    global _db
    _db = duckdb.connect(str(API_DATA_PATH / "api.db"), read_only=True)


def close_db() -> None:
    global _db
    if _db is not None:
        _db.close()
        _db = None


def get_db():
    """Get database connection as a fastapi dependency"""
    if _db is None:
        raise RuntimeError("api.db not open")
    with _db.cursor() as cursor:
        yield cursor


# Get database connection for arq background tasks as a context manager
get_db_background_task = contextmanager(get_db)


# type annotation to allow easy usage in API endpoints
DuckDBConnection = Annotated[duckdb.DuckDBPyConnection, Depends(get_db)]
