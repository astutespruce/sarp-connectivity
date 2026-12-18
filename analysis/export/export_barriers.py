"""Helper script to export data in same structure as if downloaded from API"""

from datetime import datetime
from pathlib import Path

import duckdb
import geopandas as gp
import pyarrow as pa
import pyarrow.compute as pc
import shapely
from pyarrow.csv import write_csv
from pyogrio import write_dataframe

from api.constants import (
    COMBINED_EXPORT_FIELDS,
    CUSTOM_TIER_FIELDS,
    DAM_EXPORT_FIELDS,
    ROAD_CROSSING_EXPORT_FIELDS,
    SB_EXPORT_FIELDS,
    STATE_TIER_FIELDS,
    TIERS,
)
from api.lib.domains import unpack_domains
from api.lib.tiers import calculate_tiers

EXTRA_FIELDS = ["ActiveList", "KeepOnActiveList"]


EXPORT_FIELDS = {
    "dams": DAM_EXPORT_FIELDS + EXTRA_FIELDS,
    "small_barriers": SB_EXPORT_FIELDS + EXTRA_FIELDS,
    "combined_barriers": COMBINED_EXPORT_FIELDS + EXTRA_FIELDS,
    "largefish_barriers": COMBINED_EXPORT_FIELDS + EXTRA_FIELDS,
    "smallfish_barriers": COMBINED_EXPORT_FIELDS + EXTRA_FIELDS,
    "road_crossings": ROAD_CROSSING_EXPORT_FIELDS,
}


STATE_WRA_TIER_FIELDS = [f"StateWRA_{tier}_tier" for tier in TIERS]


data_dir = Path("data")
master_dir = data_dir / "barriers/master"
api_dir = data_dir / "api"
out_dir = Path("/tmp/sarp")
out_dir.mkdir(exist_ok=True)

#  one of "dams", "small_barriers", "combined_barriers", "road_crossings"
barrier_type = "combined_barriers"
suffix = ""  # use to set a filename suffix if filtering further
custom_rank = False  # true to calculate custom ranks in this subset
state_rank = True  # true to calculate state ranks
state_wra_rank = True  # true to calculate ranks by StateWRA


with duckdb.connect(api_dir / "api.db", read_only=True) as db:
    cols = [
        c
        for c in EXPORT_FIELDS[barrier_type]
        if c not in CUSTOM_TIER_FIELDS + STATE_TIER_FIELDS + STATE_WRA_TIER_FIELDS
    ]
    # NOTE: add id field here to use for join with tiers but drop before final output
    col_expr = ", ".join(["id"] + cols)
    table = db.sql(query=f"SELECT {col_expr} from {barrier_type}").to_arrow_table()


if state_rank or custom_rank or state_wra_rank:
    to_rank = table.filter(pc.equal(table["Ranked"], True))

    if state_rank:
        merged = []
        for state in to_rank["State"].unique().to_pylist():
            subset = to_rank.filter(pc.equal(to_rank["State"], state))
            tiers = calculate_tiers(subset).add_column(0, subset.schema.field("id"), subset["id"])
            merged.append(tiers)

        state_tiers = (
            pa.concat_tables(merged)
            .combine_chunks()
            .rename_columns({col: f"State_{col}" for col in CUSTOM_TIER_FIELDS})
        )

        table = table.join(state_tiers, "id")
        table = pa.Table.from_pydict(
            {
                **{c: table[c] for c in table.column_names if c not in STATE_TIER_FIELDS},
                **{c: pc.fill_null(pc.cast(table[c], pa.int8()), -1) for c in STATE_TIER_FIELDS},
            }
        )

    if custom_rank:
        tiers = calculate_tiers(to_rank).add_column(0, to_rank.schema.field("id"), to_rank["id"])
        table = table.join(tiers, "id")
        table = pa.Table.from_pydict(
            {
                **{c: table[c] for c in table.column_names if c not in CUSTOM_TIER_FIELDS},
                **{c: pc.fill_null(pc.cast(table[c], pa.int8()), -1) for c in CUSTOM_TIER_FIELDS},
            }
        )

    if state_wra_rank:
        merged = []
        for wra in to_rank["StateWRA"].unique().to_pylist():
            if not wra:
                continue

            subset = to_rank.filter(pc.equal(to_rank["StateWRA"], wra))
            tiers = calculate_tiers(subset).add_column(0, subset.schema.field("id"), subset["id"])
            merged.append(tiers)

        state_wra_tiers = (
            pa.concat_tables(merged)
            .combine_chunks()
            .rename_columns({col: f"StateWRA_{col}" for col in CUSTOM_TIER_FIELDS})
        )

        table = table.join(state_wra_tiers, "id")
        table = pa.Table.from_pydict(
            {
                **{c: table[c] for c in table.column_names if c not in STATE_WRA_TIER_FIELDS},
                **{c: pc.fill_null(pc.cast(table[c], pa.int8()), -1) for c in STATE_WRA_TIER_FIELDS},
            }
        )


# this drops id column
cols = [c for c in EXPORT_FIELDS[barrier_type] + ["upNetID", "downNetID"] if c in table.column_names]
if state_rank:
    cols.extend(STATE_TIER_FIELDS)
if custom_rank:
    cols.extend(CUSTOM_TIER_FIELDS)
if state_wra_rank:
    cols.extend(STATE_WRA_TIER_FIELDS)

table = unpack_domains(table.select(cols))


# to write as csv
print("Exporting to CSV")
write_csv(table, out_dir / f"{barrier_type}{suffix}__{datetime.today().strftime('%m_%d_%Y')}.csv")


# Kat needs these as FGDB
print("Exporting to FGDB")
df = table.to_pandas()
df = gp.GeoDataFrame(df, geometry=shapely.points(df.lon.values, df.lat.values), crs="EPSG:4326")

write_dataframe(
    df,
    out_dir / f"{barrier_type}{suffix}__{datetime.today().strftime('%m_%d_%Y')}.gdb",
    driver="OpenFileGDB",
    layer_options={"TARGET_ARCGIS_VERSION": "ARCGIS_PRO_3_2_OR_LATER"},
)
