import pytest
from httpx import ASGITransport, AsyncClient

from api.db import close_db, open_db
from api.server import app


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(name="db", scope="session")
async def database_fixture():
    db = open_db()

    yield db

    close_db()


@pytest.fixture(name="client", scope="session")
async def client_fixture(db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:5000") as client:
        yield client
