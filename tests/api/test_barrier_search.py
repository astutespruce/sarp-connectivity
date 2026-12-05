import pyarrow as pa
import pytest

search_url = "/api/v1/internal/barriers/search"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "query,message",
    [
        ["", "string_too_short"],
        ["A", "string_too_short"],
        [12, "string_too_short"],
    ],
)
async def test_search_invalid_query(client, query, message):
    response = await client.get(search_url, params={"query": query})
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][1] == "query"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "sarpid,min_total_count,record_count",
    [
        ["AL1", 10000, 10],
        ["f100", 100, 10],
        ["sm100", 100, 10],
        ["cr1", 10000, 10],
        ["cr176890816648663040", 1, 1],
        ["NO123", 0, 0],
    ],
)
async def test_search_by_SARPID(client, sarpid, min_total_count, record_count):
    response = await client.get(search_url, params={"query": sarpid})
    assert response.status_code == 200

    with pa.ipc.open_file(pa.BufferReader(response.content)) as reader:
        table = reader.read_all()

    assert b"count" in table.schema.metadata
    assert int(table.schema.metadata.get(b"count")) >= min_total_count
    assert len(table) == record_count

    assert table.column_names == ["sarpid", "name", "river", "state", "barriertype", "lat", "lon"]

    if min_total_count > 0:
        assert table["sarpid"][0].as_py().startswith(sarpid)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "name,min_total_count,record_count",
    [
        ["mead", 6000, 10],
        ["meadow", 100, 25],
        ["Lake George", 92, 25],
        ["Little Cedar Creek Falls", 1, 1],
        ["totallyunexpected", 0, 0],
    ],
)
async def test_search_by_name(client, name, min_total_count, record_count):
    response = await client.get(search_url, params={"query": name})
    assert response.status_code == 200

    with pa.ipc.open_file(pa.BufferReader(response.content)) as reader:
        table = reader.read_all()

    assert b"count" in table.schema.metadata
    assert int(table.schema.metadata.get(b"count")) >= min_total_count
    assert len(table) == record_count

    assert table.column_names == ["sarpid", "name", "river", "state", "barriertype", "lat", "lon"]

    if min_total_count > 0:
        target = table["name"][0].as_py().lower() + " " + table["river"][0].as_py().lower()
        for word in name.lower().split(" "):
            assert word in target
