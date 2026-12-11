import pyarrow as pa
import pytest

rank_url = "/api/v1/internal/{barrier_type}/rank"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "barrier_type,params,message,field",
    [
        ["INVALID", None, "enum", "barrier_type"],
        ["dams", {"INVALID": None}, "value_error", "query"],
        # must provide at least one id
        ["dams", {"HUC2": None}, "too_short", "HUC2"],
    ],
)
async def test_barrier_rank_invalid(client, barrier_type, params, message, field):
    response = await client.get(rank_url.format(barrier_type=barrier_type), params=params)
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][-1] == field


@pytest.mark.anyio
@pytest.mark.parametrize(
    "barrier_type,params",
    [
        ["dams", {"HUC6": "010100"}],
        ["dams", {"HUC6": "010100,010200"}],
        ["dams", {"HUC6": "010100", "percentunalteredclass": "3,4"}],
        # NOTE: removed will always return 0 because Ranked is always true for dams / combined barriers and is mutually exclusive of removed
        # we test it here because it is the only boolean filter
        ["dams", {"HUC6": "010100", "removed": 1}],
        ["dams", {"HUC6": "010100", "gainmilesclass": 1}],
        ["dams", {"HUC6": "010100", "gainmilesclass": 1, "barrierownertype": 4}],
        ["dams", {"HUC6": "171100", "disadvantagedcommunity": "tribal"}],
        ["dams", {"HUC6": "171100", "disadvantagedcommunity": "tribal,tract"}],
        ["small_barriers", {"HUC6": "010100"}],
        ["combined_barriers", {"HUC6": "010100"}],
    ],
)
async def test_barrier_rank(client, barrier_type, params):
    response = await client.get(rank_url.format(barrier_type=barrier_type), params=params)
    assert response.status_code == 200

    with pa.ipc.open_file(pa.BufferReader(response.content)) as reader:
        table = reader.read_all()

    assert b"bounds" in table.schema.metadata
    assert set(table.column_names) == {"id", "full", "perennial", "mainstem"}
