import pyarrow as pa
import pytest

from api.constants import SUMMARY_UNIT_FIELDS

search_url = "/api/v1/internal/units/search"
list_url = "/api/v1/internal/units/{layer}"
detail_url = "/api/v1/internal/units/{layer}/{id}"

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
    ],
)
async def test_map_unit_search_invalid_params(client, data, message, field):
    response = await client.get(search_url, params=data)
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][1] == field


@pytest.mark.anyio
async def test_map_unit_search_no_terms(client):
    response = await client.get(search_url, params={"layer": "State", "query": "       "})
    assert response.status_code == 400
    assert response.json()["detail"] == "no query terms provided"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "layers,query,estimated_total,record_count",
    [
        ["State", "Wash", 1, 1],
        ["County", "Wash", 20, 10],
        [["State", "County"], "Wash", 20, 10],
        ["HUC8", "Creek", 20, 10],
        [["HUC8", "HUC10"], "Creek", 20, 10],
        [["HUC8", "HUC10", "HUC12"], "Creek", 20, 10],
        ["HUC12", "Deer Creek", 20, 10],
        ["CongressionalDistrict", "wash 1", 2, 2],
        ["HUC12", "INVALID", 0, 0],
    ],
)
async def test_map_unit_search(client, layers, query, estimated_total, record_count):
    response = await client.get(search_url, params={"layer": layers, "query": query})
    assert response.status_code == 200

    with pa.ipc.open_file(pa.BufferReader(response.content)) as reader:
        table = reader.read_all()

    assert b"estimated_total" in table.schema.metadata
    assert int(table.schema.metadata.get(b"estimated_total")) >= estimated_total
    assert len(table) == record_count

    assert table.column_names == unit_cols


@pytest.mark.anyio
@pytest.mark.parametrize(
    "layer,ids,message,field",
    [
        ["INVALID", None, "enum", "layer"],
        ["State", None, "missing", "id"],
    ],
)
async def test_map_unit_list_invalid_params(client, layer, ids, message, field):
    response = await client.get(list_url.format(layer=layer), params={"id": ids} if ids else None)
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][1] == field


@pytest.mark.anyio
@pytest.mark.parametrize(
    "layer,ids,record_count",
    [
        ["State", "WA", 1],
        ["State", "MA,NJ", 2],
        ["State", "INVALID", 0],
    ],
)
async def test_map_unit_list(client, layer, ids, record_count):
    response = await client.get(list_url.format(layer=layer), params={"id": ids})
    assert response.status_code == 200

    with pa.ipc.open_file(pa.BufferReader(response.content)) as reader:
        table = reader.read_all()

    assert len(table) == record_count
    assert table.column_names == unit_cols

    if record_count > 0:
        assert set(table["id"].to_pylist()) == set(ids.split(","))


@pytest.mark.anyio
async def test_map_unit_details_invalid_params(client):
    response = await client.get(detail_url.format(layer="INVALID", id="bogus"))
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == "enum"
    assert detail["loc"][1] == "layer"


@pytest.mark.anyio
async def test_map_unit_details_not_found(client):
    response = await client.get(detail_url.format(layer="State", id="INVALID"))
    assert response.status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize(
    "layer,id,name",
    [
        ["State", "WA", "Washington"],
        ["County", "02188", "Northwest Arctic Borough"],
        ["HUC2", "01", "New England Region"],
        ["HUC6", "030300", "Cape Fear"],
        ["HUC8", "03090204", "Big Cypress Swamp"],
        ["HUC10", "0309020213", "Shark Valley Slough"],
        ["HUC12", "130900011112", "Kelsey Lake-Rio Grande"],
        ["FishHabitatPartnership", "SARP", "Southeast Aquatic Resources Partnership"],
        ["CongressionalDistrict", "AL01", "Congressional District 1"],
    ],
)
async def test_map_unit_details(client, layer, id, name):
    response = await client.get(detail_url.format(layer=layer, id=id))
    assert response.status_code == 200

    data = response.json()
    assert data["id"] == id
    assert data["name"] == name
