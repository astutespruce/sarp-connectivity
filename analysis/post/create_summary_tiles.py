"""Update summary unit map tiles with summary statistics of dams and small barriers
within them.

Base summary unit map tile are created using `analysis/prep/boundaries/create_map_unit_tiles.py`.

These statistics are based on:
* dams: not dropped or duplicate
* small_barriers: not duplicate (dropped barriers are included in stats)
* road crossings

This is run AFTER running `aggregate_networks.py`

Inputs:
* `data/api/dams.feather`
* `data/api/combined_barriers.feather`
* `data/api/largefish_barriers.feather`
* `data/api/smallfish_barriers.feather`

* `data/api/road_crossings.feather`

Outputs:
* `/tiles/map_units_summary.pmtiles`
* `/data/api/map_units.feather`

"""

import subprocess
from pathlib import Path

import pandas as pd
import pyarrow as pa
from pyarrow.csv import write_csv

# Note: states are identified by name, whereas counties are uniquely identified by
# FIPS code.
# The values from these fields in the dams / small_barriers data must exactly match
# the IDs for those units set when the vector tiles of those units are created, otherwise
# they won't join properly in the frontend.

SUMMARY_UNITS = [
    "State",
    "COUNTYFIPS",
    "CongressionalDistrict",
    "HUC2",
    "HUC6",
    "HUC8",
    "HUC10",
    "HUC12",
    "StateWRA",
    # not shown thematically on map (units overlap)
    "FishHabitatPartnership",
]

INT_COLS = [
    "dams",
    "recon_dams",
    "ranked_dams",
    "removed_dams",
    "small_barriers",
    "total_small_barriers",
    "removed_small_barriers",
    "total_road_crossings",
    "unsurveyed_road_crossings",
    "ranked_small_barriers",
    "ranked_largefish_barriers_dams",
    "ranked_largefish_barriers_small_barriers",
    "ranked_smallfish_barriers_dams",
    "ranked_smallfish_barriers_small_barriers",
    "waterfalls",
]


tile_join = "tile-join"

data_dir = Path("data")
src_tile_dir = data_dir / "tiles"
out_tile_dir = Path("tiles")
tmp_dir = Path("/tmp/sarp/api")

# stats created by extract_summary_stats.py
stats = pd.read_feather(tmp_dir / "map_units_summary.feather")


### Output minimal subset and join to tiles

# create bitset field based on number of barriers present per unit; where false for a given barrier type,
# this is used to color the unit grey (see priority/Map.jsx for decoding)
# Can rank if:
# dams: ranked_dams > 0
# small_barriers: ranked_small_barriers > 0 AND total_small_barriers >= 10
# other *_barriers: dams ranked in scenario > 0 AND total_small_barriers >= 10 (may need to revisit this)

can_prioritize_dams = (stats.ranked_dams > 0).values.astype("uint8")
can_prioritize_small_barriers = ((stats.ranked_small_barriers > 0) & (stats.total_small_barriers >= 10)).values.astype(
    "uint8"
)
can_prioritize_combined_barriers = ((stats.ranked_dams > 0) & (stats.total_small_barriers >= 10)).values.astype("uint8")
can_prioritize_largefish_barriers = (
    (stats.ranked_largefish_barriers_dams > 0) & (stats.total_small_barriers >= 10)
).values.astype("uint8")
can_prioritize_smallfish_barriers = (
    (stats.ranked_smallfish_barriers_dams > 0) & (stats.total_small_barriers >= 10)
).values.astype("uint8")
can_select_road_crossings = (stats.total_road_crossings > 0).values.astype("uint8")

stats["has_data"] = (
    can_prioritize_dams
    | (can_prioritize_small_barriers << 1)
    | (can_prioritize_combined_barriers << 2)
    | (can_prioritize_largefish_barriers << 3)
    | (can_prioritize_smallfish_barriers << 4)
    | (can_select_road_crossings << 5)
)

# only write the fields used for rendering map units by color in the frontend
stats = stats[["id", "dams", "small_barriers", "removed_dams", "removed_small_barriers", "has_data"]]

csv_filename = tmp_dir / "map_units_summary.csv"
write_csv(pa.Table.from_pandas(stats), csv_filename)

print("Joining to tiles...")

# join stats to tiles
ret = subprocess.run(
    [
        tile_join,
        "-f",
        "-pg",
        "--no-tile-size-limit",
        "-o",
        f"{out_tile_dir}/map_units_summary.pmtiles",
        "-c",
        f"{tmp_dir}/map_units_summary.csv",
        f"{data_dir}/tiles/map_units.pmtiles",
    ],
    check=True,
)
ret.check_returncode()

csv_filename.unlink()

print("All done!")
