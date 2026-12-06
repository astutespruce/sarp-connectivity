import pyarrow as pa
import pytest

from api.constants import SUMMARY_UNIT_FIELDS

search_url = "/api/v1/internal/units/search"


unit_cols = [c.lower() for c in SUMMARY_UNIT_FIELDS]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "data,message,field",
    [
        [{}, "missing", "layer"],
        [{"layer": "State"}, "missing", "query"],
        [{"layer": "INVALID", "query": "Wash"}, "enum", "layer"],
        [{"layer": "State", "query": ""}, "string_too_short", "query"],
        [{"layer": "State", "query": "A"}, "string_too_short", "query"],
        [{"layer": "State", "query": 12}, "string_too_short", "query"],
        [{"layer": "State", "query": "totally valid"}, "string_too_short", "query"],
    ],
)
async def test_search_invalid_query(client, data, message, field):
    response = await client.get(search_url, params=data)
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][1] == field


@pytest.mark.anyio
@pytest.mark.parametrize(
    "layers,query,min_total_count,record_count",
    [
        ["State", "Wash", 1, 1],
        ["County", "Wash", 75, 10],
        [["State", "County"], "Wash", 76, 10],
        ["HUC8", "Creek", 23, 10],
        [["HUC8", "HUC10"], "Creek", 8900, 10],
        [["HUC8", "HUC10", "HUC12"], "Creek", 62000, 10],
        ["CongressionalDistrict", "wash 1", 2, 2],
    ],
)
async def test_search(client, layers, query, min_total_count, record_count):
    response = await client.get(search_url, params={"layer": layers, "query": query})
    assert response.status_code == 200

    with pa.ipc.open_file(pa.BufferReader(response.content)) as reader:
        table = reader.read_all()

    assert b"count" in table.schema.metadata
    assert int(table.schema.metadata.get(b"count")) >= min_total_count
    assert len(table) == record_count

    assert table.column_names == unit_cols
