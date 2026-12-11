from io import BytesIO

import numpy as np
import pytest
from pyarrow.csv import read_csv

from api.constants import STATES

query_url = "/api/v1/public/{barrier_type}/state"
removed_dams_url = "/api/v1/public/removed_dams"
metadata_url = "/api/v1/public/{barrier_type}/metadata"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "barrier_type,params,message,field",
    [
        ["INVALID", None, "enum", "barrier_type"],
        ["dams", None, "missing", "id"],
        # must provide at least one id
        ["dams", {"id": None}, "too_short", "id"],
        ["dams", {"id": "INVALID"}, "value_error", "id"],
        ["dams", {"id": "WA,INVALID"}, "value_error", "id"],
        # only dams and small_barriers supported for this endpoint
        ["combined_barriers", {"id": "AR"}, "enum", "barrier_type"],
    ],
)
async def test_public_barrier_query_invalid(client, barrier_type, params, message, field):
    response = await client.get(query_url.format(barrier_type=barrier_type), params=params)
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][-1] == field


@pytest.mark.anyio
@pytest.mark.parametrize(
    "barrier_type,states",
    [
        ["dams", "WA"],
        ["dams", "MA,NJ"],
        # NOTE: barriers is an alias for small_barriers for public endpoint
        ["barriers", "AR"],
    ],
)
async def test_public_barrier_query(client, barrier_type, states):
    response = await client.get(query_url.format(barrier_type=barrier_type), params={"id": states})
    assert response.status_code == 200

    table = read_csv(BytesIO(response.content))
    assert len(set(np.unique(table["state"])).difference(STATES[state] for state in states.split(","))) == 0


@pytest.mark.anyio
async def test_removed_dams(client):
    response = await client.get(removed_dams_url)
    assert response.status_code == 200

    table = read_csv(BytesIO(response.content))
    assert len(table) > 0


@pytest.mark.anyio
@pytest.mark.parametrize("barrier_type", ["dams", "barriers"])
async def test_metadata(client, barrier_type):
    response = await client.get(metadata_url.format(barrier_type=barrier_type))
    assert response.status_code == 200

    data = response.json()
    assert data.get("count", 0) > 0
    assert len(data.get("available_states", [])) > 0
    assert len(data.get("fields", [])) > 0

    for field in [
        "url",
        "data_version",
        "data_publish_date",
        "contact_person",
        "contact_email",
        "citation",
        "description",
        "terms_of_use",
    ]:
        assert field in data
