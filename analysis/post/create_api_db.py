from pathlib import Path

import duckdb
import pandas as pd

from analysis.constants import STATES
from api.constants import FullySupportedBarrierTypes

data_dir = Path("data")
barriers_dir = data_dir / "barriers/master"
api_dir = data_dir / "api"
tmp_dir = Path("/tmp/sarp/api")
tmp_dir.mkdir(exist_ok=True)

script_dir = Path("analysis/post/sql")

with open(script_dir / "search_barriers.sql") as infile:
    init_search_barriers_query = infile.read()

with open(script_dir / "map_units.sql") as infile:
    init_map_units_query = infile.read()


out_db = api_dir / "api.db"
if out_db.exists():
    out_db.unlink()

with duckdb.connect(str(out_db)) as con:
    # add state lookup table
    states = pd.DataFrame(STATES.items(), columns=["id", "name"])
    _ = con.execute(f"CREATE TABLE states AS SELECT * from states")
    del states

    df = pd.read_feather(tmp_dir / "removed_dams.feather")
    _ = con.execute(f"CREATE TABLE removed_dams AS SELECT * from df")

    for barrier_type in [v.value for v in FullySupportedBarrierTypes]:
        print(f"Creating {barrier_type} table")
        df = pd.read_feather(tmp_dir / f"{barrier_type}.feather")
        _ = con.execute(f"CREATE TABLE {barrier_type} AS SELECT * from df")
        del df

        _ = con.execute(f"CREATE UNIQUE INDEX {barrier_type}_sarpid_index ON {barrier_type} (SARPID)")

    print("Creating waterfalls table")
    df = (
        pd.read_feather(tmp_dir / "waterfalls.feather")
        .sort_values(by=["network_type", "SARPID"])
        .reset_index(drop=True)
    )

    # FIXME: remove on next run of prepp
    if df.SARPID.str.startswith("f").any():
        df["SARPID"] = df.SARPID.str.replace("f", "wf")

    _ = con.execute(f"CREATE TABLE waterfalls AS SELECT * from df")
    del df

    print("Creating barriers search table")
    # create enums (used by search_barriers)
    _ = con.execute(f"CREATE TYPE state_enum AS ENUM {str(tuple(STATES.keys()))}")
    _ = con.execute("CREATE TYPE barrier_type_enum AS ENUM ('dams', 'small_barriers','waterfalls','road_crossings')")

    # create search_barriers table selecting from other tables above
    _ = con.execute(init_search_barriers_query)

    print("Creating map units table")
    # add map units summary stats (used to lookup specific unit as well as search)
    df = pd.read_feather(tmp_dir / "map_units_summary.feather")
    _ = con.execute("CREATE TABLE map_units as SELECT * from df")
    del df
    _ = con.execute(init_map_units_query)
