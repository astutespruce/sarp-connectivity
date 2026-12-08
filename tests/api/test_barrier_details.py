import pytest

from api.constants import COMBINED_API_FIELDS, DAM_API_FIELDS, ROAD_CROSSING_API_FIELDS, WF_API_FIELDS

details_url = "/api/v1/internal/{network_type}/details/{sarpid}"

expected_cols = {
    "dams": {
        "dams": DAM_API_FIELDS + ["id", "url"],
        "waterfalls": WF_API_FIELDS + ["id"],
    },
    "combined_barriers": {
        "dams": COMBINED_API_FIELDS + ["url"],
        "small_barriers": COMBINED_API_FIELDS + ["url"],
        "waterfalls": WF_API_FIELDS + ["id"],
        "road_crossings": ROAD_CROSSING_API_FIELDS + ["id"],
    },
}


@pytest.mark.anyio
@pytest.mark.parametrize(
    "network_type,sarpid,message,field",
    [
        ["INVALID", "f1", "enum", "network_type"],
        ["dams", "f", "string_too_short", "sarpid"],
    ],
)
async def test_barrier_details_invalid(client, network_type, sarpid, message, field):
    response = await client.get(details_url.format(network_type=network_type, sarpid=sarpid))
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][1] == field


@pytest.mark.anyio
@pytest.mark.parametrize(
    "sarpid",
    ["AL9999999999", "f9999999999", "sm999999999999", "cr999999999999"],
)
async def test_barrier_details_not_found(client, sarpid):
    response = await client.get(details_url.format(network_type="combined_barriers", sarpid=sarpid))
    assert response.status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize(
    "network_type, barrier_type,sarpid",
    [
        ("dams", "dams", "AL1"),
        ("dams", "waterfalls", "wf10"),
        ("combined_barriers", "dams", "AL1"),
        ("combined_barriers", "waterfalls", "wf10"),
        ("combined_barriers", "small_barriers", "sm100"),
        ("combined_barriers", "road_crossings", "cr176879152648676096"),
    ],
)
async def test_barrier_details(client, network_type, barrier_type, sarpid):
    response = await client.get(details_url.format(network_type=network_type, sarpid=sarpid))
    assert response.status_code == 200

    data = response.json()
    assert data["sarpid"] == sarpid

    # FIXME: enable after next clean run of prep / aggregate_networks
    # assert set(data.keys()) == set(c.lower() for c in expected_cols[network_type][barrier_type])

    if barrier_type == "waterfalls":
        assert data["network_type"] == network_type

    if network_type == "combined_barriers" and barrier_type in {"dams", "small_barriers"}:
        assert data["barriertype"] == barrier_type
