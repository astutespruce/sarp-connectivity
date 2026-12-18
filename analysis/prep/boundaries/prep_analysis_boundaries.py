import warnings
from pathlib import Path

import geopandas as gp
import numpy as np
import pandas as pd
import pyarrow.compute as pc
import shapely
from pyarrow.dataset import dataset
from pyogrio import read_dataframe

from analysis.constants import CRS, GEO_CRS, REGION_STATES, SARP_STATES, STATES
from analysis.lib.geometry import dissolve, make_valid, to_multipolygon, unwrap_antimeridian

warnings.filterwarnings("ignore", message=".*more than 100 parts.*")


def add_bounds(df):
    geo_df = df[["geometry"]].to_crs(GEO_CRS).explode(ignore_index=False)

    # unwrap around meridian if needed
    geo_df["geometry"] = unwrap_antimeridian(geo_df.geometry.values)
    bounds = (
        geo_df.bounds.rename(columns={"minx": "xmin", "miny": "ymin", "maxx": "xmax", "maxy": "ymax"})
        .groupby(level=0)
        .agg({"xmin": "min", "ymin": "min", "xmax": "max", "ymax": "max"})
        .astype("float32")
    )

    return df.join(bounds)


def add_overlapping_states(df, states):
    left, right = shapely.STRtree(df.geometry.values).query(states.geometry.values, predicate="intersects")
    overlapping_states = (
        pd.DataFrame(
            {
                "state": states.id.values.take(left),
            },
            index=df.index.values.take(right),
        )
        .groupby(level=0)
        .agg({"state": "unique"})
    )
    overlapping_states["state"] = overlapping_states.state.apply(sorted).apply(",".join)

    df = df.join(overlapping_states)
    df["state"] = df.state.fillna("")
    return df


data_dir = Path("data")
out_dir = data_dir / "boundaries"
out_dir.mkdir(exist_ok=True)
src_dir = data_dir / "boundaries/source"

wbd_gdb = data_dir / "nhd/source/wbd/WBD_National_GDB_2026.gdb"

################################################################################
### Construct region boundary from states
################################################################################
# Note: STATEFIPS is needed to join to counties
print("Processing states...")
states = (
    read_dataframe(
        src_dir / "tl_2025_us_state.zip",
        columns=["STUSPS", "STATEFP", "NAME"],
        where=f"STUSPS in {tuple(STATES)}",
        use_arrow=True,
    )
    .to_crs(CRS)
    .rename(columns={"STUSPS": "id", "NAME": "name", "STATEFP": "STATEFIPS"})
    .sort_values(by="id")
    .reset_index(drop=True)
)
states["geometry"] = to_multipolygon(states.geometry.values)
states = add_bounds(states)
states.to_feather(out_dir / "states.feather")

# unwrap the parts on the other side of the antimeridian
tmp = states.to_crs(GEO_CRS).explode(ignore_index=True)
tmp["geometry"] = unwrap_antimeridian(tmp.geometry.values)

# dissolve to create outer state boundary for total analysis area and regions
bnd_df = gp.GeoDataFrame(
    [
        {"geometry": shapely.union_all(tmp.geometry.values), "id": "total"},
    ]
    + [
        {
            "geometry": shapely.union_all(tmp.loc[tmp.id.isin(REGION_STATES[region])].geometry.values),
            "id": region,
        }
        for region in REGION_STATES
    ],
    crs=GEO_CRS,
)
bnd_df["geometry"] = to_multipolygon(bnd_df.geometry.values)
bnd_df = add_bounds(bnd_df)
bnd_df.to_feather(out_dir / "region_boundary.feather")

bnd = bnd_df.loc[bnd_df.id == "total"].to_crs(CRS).geometry.values[0]
shapely.prepare(bnd)


################################################################################
### Extract HUC2 units that intersect boundaries
################################################################################
print("Extracting HUC2...")
huc2 = (
    read_dataframe(wbd_gdb, layer="WBDHU2", columns=["huc2", "name"], use_arrow=True)
    .to_crs(CRS)
    .rename(columns={"huc2": "HUC2"})
)

ix = np.unique(shapely.STRtree(huc2.geometry.values).query(states.geometry.values, predicate="intersects")[1])
huc2 = huc2.take(ix).sort_values(by="HUC2").reset_index(drop=True)

# drop holes within HUC2s (04, 19)
huc2 = huc2.explode(ignore_index=True)
huc2["geometry"] = shapely.polygons(shapely.get_exterior_ring(huc2.geometry.values))
huc2 = gp.GeoDataFrame(
    huc2.groupby("HUC2").agg({"name": "first", "geometry": shapely.multipolygons}),
    geometry="geometry",
    crs=huc2.crs,
).reset_index()
huc2 = add_overlapping_states(huc2, states)
huc2 = add_bounds(huc2)
huc2.to_feather(out_dir / "huc2.feather")

################################################################################
### Use all HUC4s in these HUC2s except those only in Mexico
################################################################################
print("Extracting HUC4...")

# HUC4s in Mexico that are not available from NHD (HUC4s in Canada are available)
missing_huc4 = ["1310", "1311", "1312"]

huc4 = (
    read_dataframe(
        wbd_gdb,
        layer="WBDHU4",
        columns=["huc4"],
        where=f"SUBSTR(huc4, 0, 2) IN {tuple(huc2.HUC2)} AND huc4 not in {tuple(missing_huc4)}",
        use_arrow=True,
    )
    .rename(columns={"huc4": "HUC4"})
    .to_crs(CRS)
    .sort_values(by="HUC4")
    .reset_index(drop=True)
)
huc4["HUC2"] = huc4.HUC4.str[:2]
huc4 = add_overlapping_states(huc4, states)
huc4["in_region"] = shapely.intersects(bnd, huc4.geometry.values)
huc4 = add_bounds(huc4)
huc4.to_feather(out_dir / "huc4.feather")

################################################################################
### Extract HUC6-HUC2 within these HUC4
################################################################################
for huc_level in range(6, 13, 2):
    print(f"Processing HUC{huc_level}...")
    hucs = (
        read_dataframe(
            wbd_gdb,
            layer=f"WBDHU{huc_level}",
            columns=[f"huc{huc_level}", "name"],
            where=f"SUBSTR(huc{huc_level}, 0, 4) IN {tuple(huc4.HUC4)}",
            use_arrow=True,
        )
        .rename(columns={f"huc{huc_level}": f"HUC{huc_level}"})
        .to_crs(CRS)
        .sort_values(f"HUC{huc_level}")
        .reset_index(drop=True)
    )
    hucs = add_overlapping_states(hucs, states)
    hucs = add_bounds(hucs)
    hucs["in_region"] = shapely.intersects(bnd, hucs.geometry.values)
    hucs.to_feather(out_dir / f"huc{huc_level}.feather")

    del hucs

del huc4

################################################################################
### Extract counties
################################################################################
print("Processing counties...")
counties = (
    read_dataframe(
        src_dir / "tl_2025_us_county.zip",
        columns=["NAMELSAD", "GEOID", "STATEFP"],
        where=f"STATEFP in {tuple(states.STATEFIPS)}",
        use_arrow=True,
    )
    .to_crs(CRS)
    .rename(columns={"NAMELSAD": "name", "GEOID": "COUNTYFIPS", "STATEFP": "STATEFIPS"})
    .sort_values(by="COUNTYFIPS")
    .reset_index(drop=True)
)
# use COUNTYFIPS as id; TODO: drop redundant COUNTYFIPS column and just use id
counties["id"] = counties.COUNTYFIPS.values
counties = counties.join(
    states.set_index("STATEFIPS")[["id", "name"]].rename(columns={"id": "state", "name": "state_name"}), on="STATEFIPS"
)

counties["geometry"] = to_multipolygon(counties.geometry.values)
counties = add_bounds(counties)
counties.to_feather(out_dir / "counties.feather")
del counties


################################################################################
### Extract congressional districts
################################################################################
print("Processing congressional districts...")
cd = (
    gp.read_feather(src_dir / "congressional_districts.feather", columns=["geometry", "STATEFP", "CD119FP", "NAMELSAD"])
    .to_crs(CRS)
    .rename(columns={"STATEFP": "STATEFIPS", "CD119FP": "District", "NAMELSAD": "name"})
)
cd = cd.join(
    states.set_index("STATEFIPS")[["id", "name"]].rename(columns={"id": "state", "name": "state_name"}),
    on="STATEFIPS",
    how="inner",
).reset_index(drop=True)

cd["id"] = cd.state + cd.District
cd["geometry"] = to_multipolygon(cd.geometry.values)
cd = add_bounds(cd)
cd.to_feather(out_dir / "congressional_districts.feather")
del cd


################################################################################
### Extract Northeast townships (county subdivisions)
################################################################################
towns = (
    gp.read_feather(src_dir / "northeast_townships.feather", columns=["geometry", "GEOID", "STATEFP", "NAMELSAD"])
    .to_crs(CRS)
    .rename(columns={"STATEFP": "STATEFIPS", "GEOID": "id", "NAMELSAD": "name"})
)
towns = (
    towns.join(
        states.set_index("STATEFIPS")[["id", "name"]].rename(columns={"id": "state", "name": "state_name"}),
        on="STATEFIPS",
        how="inner",
    )
    .drop(columns=["STATEFIPS"])
    .reset_index(drop=True)
)
towns["geometry"] = to_multipolygon(towns.geometry.values)
towns = add_bounds(towns)
towns.to_feather(out_dir / "northeast_townships.feather")
del towns

################################################################################
### Process Fish Habitat Partnership boundaries
################################################################################
# NOTE: these include overlapping areas
print("Extracting FHP boundaries")

fhp = (
    read_dataframe(
        src_dir / "FHP_2026.gdb",
        columns=["FHP_Name", "fhp_ab"],
        # intentionally drop SARP; we use SARP states below instead
        where="fhp_ab != 'SARP'",
        use_arrow=True,
    )
    .rename(columns={"FHP_Name": "name", "fhp_ab": "id"})
    .to_crs(CRS)
    .explode(ignore_index=True)
)

# only keep overlapping parts
fhp = fhp.take(shapely.STRtree(fhp.geometry.values).query(bnd, predicate="intersects"))

# drop small parts (islands)
fhp = fhp.loc[shapely.area(fhp.geometry.values) / 1e6 >= 1].reset_index(drop=True)

fhp["geometry"] = make_valid(fhp.geometry.values)
fhp = fhp.explode(ignore_index=True).explode(ignore_index=True)
fhp = dissolve(fhp.loc[fhp.geometry.type == "Polygon"], by="id", agg={"name": "first"})

# merge SARP states to create SARP boundary
fhp = pd.concat(
    [
        fhp,
        gp.GeoDataFrame(
            [{"id": "SARP", "name": "Southeast Aquatic Resources Partnership"}],
            geometry=[shapely.union_all(states.loc[states.id.isin(SARP_STATES)].geometry.values)],
            crs=CRS,
        ),
    ],
    ignore_index=True,
)
fhp = add_bounds(fhp)
fhp.to_feather(out_dir / "fhp_boundary.feather")
del fhp


################################################################################
### State water resource areas (Washington State only)
################################################################################
wa_wria = (
    read_dataframe(src_dir / "WA_WRIA.gdb", columns=["WRIA_ID", "WRIA_NM", "geometry"], use_arrow=True)
    .to_crs(CRS)
    .rename(columns={"WRIA_ID": "id", "WRIA_NM": "name"})
)
wa_wria["id"] = "WA" + wa_wria.id.values.astype("str")
wa_wria["state"] = "WA"

# WA is only one for now
state_wra = wa_wria
state_wra = add_bounds(state_wra)
state_wra.to_feather(out_dir / "state_water_resource_areas.feather")
del state_wra

################################################################################
### Compile all of analysis units above for use in the API
################################################################################
print("Compiling analysis units...")

bounds_cols = ["xmin", "ymin", "xmax", "ymax"]

regions = pd.read_feather(out_dir / "region_boundary.feather", columns=["id"] + bounds_cols)
regions["layer"] = "Region"
regions["name"] = ""  # not used
regions["state"] = ""  # not used

states = pd.read_feather(out_dir / "states.feather", columns=["id", "name"] + bounds_cols)
states["layer"] = "State"
states["state"] = ""

counties = pd.read_feather(out_dir / "counties.feather", columns=["id", "name", "state"] + bounds_cols)
counties["layer"] = "County"

cd = pd.read_feather(out_dir / "congressional_districts.feather", columns=["id", "name", "state"] + bounds_cols)
cd["layer"] = "CongressionalDistrict"

towns = pd.read_feather(out_dir / "northeast_townships.feather", columns=["id", "name", "state"] + bounds_cols)
towns["layer"] = "Township"

state_wra = pd.read_feather(
    out_dir / "state_water_resource_areas.feather", columns=["id", "name", "state"] + bounds_cols
)
state_wra["layer"] = "StateWRA"

fhp = pd.read_feather(out_dir / "fhp_boundary.feather", columns=["id", "name"] + bounds_cols)
fhp["state"] = ""  # not used
fhp["layer"] = "FishHabitatPartnership"


### Compile HUC levels (intentionally skipping HUC4)
hucs = pd.read_feather(out_dir / "huc2.feather", columns=["HUC2", "name", "state"] + bounds_cols).rename(
    columns={"HUC2": "id"}
)
hucs["layer"] = "HUC2"
for i, unit in enumerate(["HUC6", "HUC8", "HUC10", "HUC12"]):
    df = (
        dataset(out_dir / f"{unit.lower()}.feather", format="feather")
        .to_table(filter=pc.field("in_region") == True, columns=[unit, "name", "state"] + bounds_cols)
        .to_pandas()
        .rename(columns={unit: "id"})
    )

    df["layer"] = unit
    hucs = pd.concat([hucs, df], sort=False, ignore_index=True)


### Combine all
cols = ["layer", "id", "name", "state"] + bounds_cols
out = pd.concat(
    [
        states[cols],
        counties[cols],
        towns[cols],
        cd[cols],
        fhp[cols],
        regions[cols],
        state_wra[cols],
        hucs[cols],
    ],
    sort=False,
    ignore_index=True,
)

out.reset_index(drop=True).to_feather(out_dir / "map_units.feather")
