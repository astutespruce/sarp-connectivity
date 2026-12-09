import time
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pyarrow as pa
import pytest
from pyarrow.csv import ConvertOptions, read_csv

from api.constants import CUSTOM_TIER_FIELDS, STATES
from api.settings import CUSTOM_DOWNLOAD_DIR

DELAY = 0.5  # seconds
POLL_ATTEMPTS = 30
TMP_DIR = Path("/tmp/sarp-download-test")
TMP_DIR.mkdir(exist_ok=True)


download_url = "/api/v1/internal/{barrier_type}/csv"


def get_csv_filename(barrier_type):
    return "road_stream_crossings.csv" if barrier_type == "road_crossings" else f"{barrier_type}.csv"


def verify_zip_contents(barrier_type, zip_filename):
    with ZipFile(zip_filename) as zf:
        names = set(zf.namelist())
        assert get_csv_filename(barrier_type) in names
        assert "README.txt" in names
        assert "TERMS_OF_USE.txt" in names
        assert "nacc_logo.svg" in names


async def download_zip(client, path, outfilename):
    response = await client.get(path)
    assert response.status_code == 200

    filename = Path(path).name
    zip_filename = TMP_DIR / filename
    print(f"downloading to: {zip_filename}")
    with open(outfilename, "wb") as out:
        _ = out.write(response.read())


def extract_csv(barrier_type, zip_filename):
    buffer = BytesIO()
    with ZipFile(zip_filename) as zf:
        buffer.write(zf.read(get_csv_filename(barrier_type)))

    buffer.seek(0)
    return read_csv(
        buffer, convert_options=ConvertOptions(column_types={"HUC6": pa.string(), "HUC12": pa.string()})
    ).to_pandas()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "barrier_type,params,message,field",
    [
        ["INVALID", None, "enum", "barrier_type"],
        ["dams", {"INVALID": None}, "value_error", "query"],
        # must provide at least one id
        ["dams", {"HUC2": None}, "too_short", "HUC2"],
        ["dams", {"HUC2": "01", "custom_rank": "INVALID"}, "bool_parsing", "custom_rank"],
        ["dams", {"HUC2": "01", "ranked_only": "INVALID"}, "bool_parsing", "ranked_only"],
        ["dams", {"HUC2": "01", "sort": "INVALID"}, "enum", "sort"],
    ],
)
async def test_barrier_download_invalid(client, barrier_type, params, message, field):
    response = await client.post(download_url.format(barrier_type=barrier_type), params=params)
    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == message
    assert detail["loc"][-1] == field


@pytest.mark.anyio
@pytest.mark.parametrize(
    "barrier_type,params",
    [
        ["dams", {"HUC6": "010100"}],
        ["dams", {"HUC6": "010100", "ranked_only": True}],
        ["dams", {"HUC6": "010100", "ranked_only": True, "custom_rank": True}],
        ["dams", {"HUC6": "010100", "percentunalteredclass": "3,4"}],
        ["dams", {"HUC6": "010100,010200"}],
        ["dams", {"HUC6": "010100", "removed": 1}],
        ["dams", {"HUC6": "010100", "gainmilesclass": 1}],
        ["dams", {"HUC6": "010100", "gainmilesclass": 1, "barrierownertype": 4}],
        ["dams", {"HUC6": "171100", "disadvantagedcommunity": "tribal"}],
        ["dams", {"HUC6": "171100", "disadvantagedcommunity": "tribal,tract"}],
        ["small_barriers", {"HUC6": "010100"}],
        ["combined_barriers", {"HUC6": "010100"}],
        ["road_crossings", {"HUC12": "180201230102"}],
    ],
)
async def test_barrier_download_immediate(client, barrier_type, params):
    response = await client.post(download_url.format(barrier_type=barrier_type), params=params)
    assert response.status_code == 200

    try:
        path = response.json().get("path")
        assert path

        # fetch the file and inspect the contents
        filename = Path(path).name
        zip_filename = TMP_DIR / filename
        await download_zip(client, path, zip_filename)

        verify_zip_contents(barrier_type, zip_filename)

        df = extract_csv(barrier_type, zip_filename)

        unit_field = [x for x in params.keys() if x.startswith("HUC")][0]

        assert set(df[unit_field].unique()) == set(params[unit_field].split(","))

    finally:
        # cleanup any files created above
        for p in CUSTOM_DOWNLOAD_DIR.glob("*.zip"):
            p.unlink()

        for p in TMP_DIR.glob("*.zip"):
            p.unlink()


# NOTE: this requires arq to be running
@pytest.mark.anyio
# NOTE: this needs to use a state that is over the threshold (MAX_IMMEDIATE_DOWNLOAD_RECORDS)
# for each type
@pytest.mark.parametrize(
    "barrier_type,params",
    [
        ["dams", {"State": "AR"}],
        ["dams", {"State": "AR", "ranked_only": True}],
        ["dams", {"State": "AR", "ranked_only": True, "custom_rank": True}],
        ["dams", {"State": "AR", "percentunalteredclass": "3,4"}],
        ["small_barriers", {"State": "OR"}],
        ["combined_barriers", {"State": "AR"}],
        ["smallfish_barriers", {"State": "AR"}],
        ["largefish_barriers", {"State": "AR"}],
        ["road_crossings", {"State": "PR"}],
    ],
)
async def test_barrier_download_background_task(client, barrier_type, params):
    try:
        response = await client.post(f"/api/v1/internal/{barrier_type}/csv", params=params)
        assert response.status_code == 200

        job_id = response.json()["job"]

        # poll until job is done
        for i in range(POLL_ATTEMPTS):
            r = await client.get(f"/api/v1/internal/downloads/status/{job_id}")
            assert r.status_code == 200

            json = r.json()
            status = json.get("status")
            progress = json.get("progress")
            message = json.get("message")

            if status == "success":
                path = json.get("path")
                assert path

                print(f"Path: {path}")

                # fetch the file and inspect the contents
                filename = Path(path).name
                zip_filename = TMP_DIR / filename
                await download_zip(client, path, zip_filename)

                verify_zip_contents(barrier_type, zip_filename)

                df = extract_csv(barrier_type, zip_filename)
                assert np.array_equal(df.State.unique(), [STATES[params["State"]]])
                if params.get("custom_rank"):
                    assert len(set(CUSTOM_TIER_FIELDS).difference(df.columns)) == 0

                break

            if status == "failed":
                pytest.fail(f"task failed: {json['detail']}")

            status_info = f" ({json.get('queue_position')} ahead in queue)" if status == "queued" else ""
            print(f"status: {status}{status_info}, progress: {progress}, message: {message}")

            time.sleep(DELAY)

        # fail if we hit max number of polling attempts
        assert i < POLL_ATTEMPTS

    finally:
        # cleanup any files created above
        for p in CUSTOM_DOWNLOAD_DIR.glob("*.zip"):
            p.unlink()

        for p in TMP_DIR.glob("*.zip"):
            p.unlink()
