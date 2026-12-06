from pathlib import Path

import duckdb
import pandas as pd

from analysis.constants import STATES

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
    for network_type in ["dams", "combined_barriers", "largefish_barriers", "smallfish_barriers", "road_crossings"]:
        print(f"Creating {network_type} table")
        df = pd.read_feather(tmp_dir / f"{network_type}.feather")
        _ = con.execute(f"CREATE TABLE {network_type} AS SELECT * from df")
        del df

        _ = con.execute(f"CREATE UNIQUE INDEX {network_type}_sarpid_index ON {network_type} (SARPID)")

    print("Creating waterfalls table")
    df = pd.read_feather(tmp_dir / "waterfalls.feather")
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

    # join in full state name (used for calculating search keys for some units)
    ix = df.layer.isin(["County", "State", "CongressionalDistrict"])
    df.loc[ix, "state_name"] = df.loc[ix].state.map(STATES)

    # for units with multiple states, create space delimited list of state names (used for search key)
    ix = df.layer.isin(["HUC2", "HUC6", "HUC8", "HUC10", "HUC12"])
    df.loc[ix, "state_name"] = df.loc[ix].state.apply(
        lambda x: " ".join([STATES[s] for s in x.split(",") if s]).strip()
    )

    _ = con.execute("CREATE TABLE map_units as SELECT * from df")
    del df
    _ = con.execute(init_map_units_query)
