import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pandas as pd
from pyogrio import read_dataframe

from analysis.constants import REGION_STATES

URL = "https://www2.census.gov/geo/tiger/TIGER2025/COUSUB/tl_2025_{statefips}_cousub.zip"
MAX_WORKERS = 4
CONNECTION_TIMEOUT = 120  # seconds


async def download_county_subdivisions(state_fips_codes: list[str]):
    executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)
    loop = asyncio.get_event_loop()

    async with httpx.AsyncClient() as client:
        for i in range(0, len(state_fips_codes), MAX_WORKERS):
            chunk = state_fips_codes[i : i + MAX_WORKERS]
            futures = [
                await loop.run_in_executor(executor, download_county_subdivision, fips, client) for fips in chunk
            ]
            await asyncio.gather(*futures)


async def download_county_subdivision(fips, client):
    outzipname = tmp_dir / f"{fips}.zip"
    if outzipname.exists():
        # skip existing
        return

    r = await client.get(URL.format(statefips=fips), timeout=CONNECTION_TIMEOUT)
    r.raise_for_status()

    with open(outzipname, "wb") as out:
        out.write(r.content)

    print(f"Downloaded {fips} ({outzipname.stat().st_size >> 20} MB)")


data_dir = Path("data")
out_dir = data_dir / "boundaries"
out_dir.mkdir(exist_ok=True)
src_dir = data_dir / "boundaries/source"
tmp_dir = Path("/tmp/county_subdivisions")
tmp_dir.mkdir(exist_ok=True)

# states that have strong administrative townships
northeast_township_states = [state for state in REGION_STATES["northeast"] if state not in {"DC", "DE", "MD"}]


states = read_dataframe(
    src_dir / "tl_2025_us_state.zip",
    columns=["STUSPS", "STATEFP"],
    where=f"STUSPS in {tuple(northeast_township_states)}",
    use_arrow=True,
    read_geometry=False,
)

asyncio.run(download_county_subdivisions(sorted(states.STATEFP)))

merged = None
for filename in tmp_dir.glob("*.zip"):
    df = read_dataframe(filename, use_arrow=True)
    if merged is None:
        merged = df
    else:
        merged = pd.concat([merged, df], ignore_index=True)

merged.sort_values(by="GEOID").reset_index(drop=True).to_feather(src_dir / "northeast_townships.feather")
