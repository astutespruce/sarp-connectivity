from pathlib import Path
from time import time

import geopandas as gp
import manby
import shapely

from analysis.constants import GEO_CRS
from analysis.post.lib.tiles import combine_sarpid_name, fill_na_fields, to_lowercase
from api.constants import (
    COMBINED_TILE_FILTER_FIELDS,
    DAM_TILE_FILTER_FIELDS,
    ROAD_CROSSING_TILE_FILTER_FIELDS,
    SB_TILE_FILTER_FIELDS,
)

MAX_ZOOM = 16

barriers_dir = Path("data/barriers/master")
results_dir = Path("data/barriers/networks")
out_dir = Path("tiles")
tmp_dir = Path("/tmp")


manby_kwargs = {
    "no_tile_stats": True,
    "preserve_input_order": True,
    "no_tile_size_limit": True,
    "no_feature_limit": True,
    "as_needed_per_tile": True,
    "hilbert": True,
    "generate_ids": True,
}

manby_join_args = [
    "-f",
    "--no-tile-stats",
    "--no-tile-size-limit",
    "--attribution",
    '<a href="https://southeastaquatics.net/">Southeast Aquatic Resources Partnership</>',
]


start = time()

####################################################################
### Create dams tiles
####################################################################
print("-----------------Creating dam tiles------------------------\n\n")
df = (
    gp.read_feather(results_dir / "dams.feather")
    .to_crs(GEO_CRS)
    .drop(columns=["County", "Township"])
    .rename(columns={"COUNTYFIPS": "County", "TOWNFIPS": "Township"})
    .sort_values(by=["TotDASqKm"], ascending=False)
)

# only show public barriers in tiles
df = df.loc[~df.Private].copy()

df = combine_sarpid_name(df)
fill_na_fields(df)


### Create tiles for ranked dams with networks for low zooms
print("Creating tiles for ranked dams with networks for zooms 2-7")
ranked_dams = df.loc[
    df.Ranked,
    ["geometry", "id", "SARPIDName", "upNetID", "TotDASqKm"] + DAM_TILE_FILTER_FIELDS,
]


# Below zoom 8, we only need filter fields; dams are not selectable so we
# can't show additional details including name
# NOTE: only show dams on flowlines with >= 1 km2 drainage area

tmp = ranked_dams.loc[df.TotDASqKm >= 1, ["geometry", "id"] + DAM_TILE_FILTER_FIELDS].reset_index(drop=True)
tmp = to_lowercase(tmp)

pmtiles_filename = tmp_dir / "dams_lt_z8.pmtiles"
tilesets = [pmtiles_filename]

manby.tile(
    tmp,
    pmtiles_filename,
    layer="ranked_dams",
    minimum_zoom=0,
    maximum_zoom=7,
    drop_rate=1.5,
    gamma=1.5,
    base_zoom=5,
    **manby_kwargs,  # type:ignore
)
del tmp


### Create tiles for ranked dams with networks
print(f"Creating tiles for {len(ranked_dams):,} ranked dams with networks")

# drainage area only used for selecting dams for low zooms; drop it
ranked_dams = to_lowercase(ranked_dams.drop(columns=["TotDASqKm"])).reset_index(drop=True)

pmtiles_filename = tmp_dir / "ranked_dams.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    ranked_dams,
    pmtiles_filename,
    layer="ranked_dams",
    minimum_zoom=8,
    maximum_zoom=MAX_ZOOM,
    base_zoom=8,
    **manby_kwargs,  # type:ignore
)
del ranked_dams


### Create tiles for unranked dams
# these are invasive barriers that have networks but are not filtered or ranked
print("Creating tiles for unranked dams with networks")

unranked_dams = to_lowercase(
    df.loc[
        df.HasNetwork & (~(df.Ranked | df.Removed)),
        ["geometry", "id", "SARPIDName", "upNetID", "symbol"],
    ]
).reset_index(drop=True)

pmtiles_filename = tmp_dir / "unranked_dams.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    unranked_dams,
    pmtiles_filename,
    layer="unranked_dams",
    minimum_zoom=8,
    maximum_zoom=MAX_ZOOM,
    base_zoom=8,
    **manby_kwargs,  # type:ignore
)
del unranked_dams


### Create tiles for removed dams (including off-network)
# these are not filtered
print("Creating tiles for removed dams")

removed_dams = to_lowercase(df.loc[df.Removed, ["geometry", "id", "SARPIDName"]]).reset_index(drop=True)

pmtiles_filename = tmp_dir / "removed_dams.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    removed_dams,
    pmtiles_filename,
    layer="removed_dams",
    minimum_zoom=6,
    maximum_zoom=MAX_ZOOM,
    base_zoom=6,
    **manby_kwargs,  # type:ignore
)
del removed_dams


### Create tiles for planned project dams
# NOTE: these are redundant with dams in other groups above (and may be unranked / off network)
print("Creating tiles for planned project dams")

planned_project_dams = to_lowercase(df.loc[df.PlannedProject, ["geometry", "id", "SARPIDName"]]).reset_index(drop=True)

pmtiles_filename = tmp_dir / "planned_project_dams.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    planned_project_dams,
    pmtiles_filename,
    layer="planned_project_dams",
    minimum_zoom=6,
    maximum_zoom=MAX_ZOOM,
    base_zoom=6,
    **manby_kwargs,  # type:ignore
)
del planned_project_dams


### Create tiles for all other dams
# these include remaining off-network / excluded dams; these are not filtered
print("Creating tiles for other dams")

other_dams = to_lowercase(
    df.loc[(~df.HasNetwork) & (~df.Removed), ["geometry", "id", "SARPIDName", "symbol"]]
).reset_index(drop=True)

pmtiles_filename = tmp_dir / "other_dams.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    other_dams,
    pmtiles_filename,
    layer="other_dams",
    minimum_zoom=6,
    maximum_zoom=MAX_ZOOM,
    base_zoom=8,
    **manby_kwargs,  # type:ignore
)
del other_dams
del df


print("Joining dams tilesets")
manby.run(
    "join",
    *manby_join_args,
    "-o",
    str(out_dir / "dams.pmtiles"),
    *[str(f) for f in tilesets],
)
for filename in tilesets:
    filename.unlink()


print(f"Created dam tiles in {time() - start:,.2f}s")

####################################################################
### Create small barrier tiles
####################################################################
# NOTE: small barriers don't have state tier fields

print("\n\n-----------------Creating small barrier tiles------------------------\n\n")
start = time()
df = (
    gp.read_feather(results_dir / "small_barriers.feather")
    .to_crs(GEO_CRS)
    .drop(columns=["County", "Township"])
    .rename(columns={"COUNTYFIPS": "County", "TOWNFIPS": "Township"})
    .sort_values(by=["TotDASqKm"], ascending=False)
    .drop(columns=["TotDASqKm"])
)

df = df.loc[~df.Private].copy()
df = combine_sarpid_name(df)
fill_na_fields(df)

### Create tiles for ranked small barriers at low zooms
print("Creating tiles for ranked small barriers with networks for zooms 2-7")

ranked_barriers = df.loc[df.Ranked, ["geometry", "id", "SARPIDName", "upNetID"] + SB_TILE_FILTER_FIELDS]


# Below zoom 8, we only need filter fields
pmtiles_filename = tmp_dir / "small_barriers_lt_z8.pmtiles"
tilesets = [pmtiles_filename]

tmp = to_lowercase(ranked_barriers[["geometry", "id"] + SB_TILE_FILTER_FIELDS]).reset_index(drop=True)
manby.tile(
    tmp,
    pmtiles_filename,
    layer="ranked_small_barriers",
    minimum_zoom=0,
    maximum_zoom=7,
    drop_rate=1.5,
    gamma=1.5,
    base_zoom=5,
    **manby_kwargs,  # type:ignore
)
del tmp


### Create tiles for ranked small barriers
print(f"Creating tiles for {len(ranked_barriers):,} ranked small barriers with networks")

pmtiles_filename = tmp_dir / "ranked_small_barriers.pmtiles"
tilesets.append(pmtiles_filename)

ranked_barriers = to_lowercase(ranked_barriers).reset_index(drop=True)
manby.tile(
    ranked_barriers,
    pmtiles_filename,
    layer="ranked_small_barriers",
    minimum_zoom=8,
    maximum_zoom=MAX_ZOOM,
    base_zoom=8,
    **manby_kwargs,  # type:ignore
)
del ranked_barriers


### Create tiles for unranked barriers with networks
# these are invasive barriers that have networks but are not filtered or ranked
print("Creating tiles for unranked small barriers with networks")

unranked_barriers = to_lowercase(
    df.loc[
        df.HasNetwork & (~(df.Ranked | df.Removed)),
        ["geometry", "id", "SARPIDName", "upNetID", "symbol"],
    ]
).reset_index(drop=True)

pmtiles_filename = tmp_dir / "unranked_barriers.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    unranked_barriers,
    pmtiles_filename,
    layer="unranked_small_barriers",
    minimum_zoom=8,
    maximum_zoom=MAX_ZOOM,
    base_zoom=8,
    **manby_kwargs,  # type:ignore
)
del unranked_barriers


### Create tiles for removed small barriers
print("Creating tiles for removed small barriers")

removed_barriers = to_lowercase(df.loc[df.Removed, ["geometry", "id", "SARPIDName"]]).reset_index(drop=True)

pmtiles_filename = tmp_dir / "removed_small_barriers.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    removed_barriers,
    pmtiles_filename,
    layer="removed_small_barriers",
    minimum_zoom=6,
    maximum_zoom=MAX_ZOOM,
    base_zoom=6,
    **manby_kwargs,  # type:ignore
)
del removed_barriers


### Create tiles for planned project small barriers
# NOTE: these are redundant with dams in other groups above (and may be unranked / off network)
print("Creating tiles for planned project barriers")

planned_project_barriers = to_lowercase(df.loc[df.PlannedProject, ["geometry", "id", "SARPIDName"]]).reset_index(
    drop=True
)

pmtiles_filename = tmp_dir / "planned_project_barriers.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    planned_project_barriers,
    pmtiles_filename,
    layer="planned_project_small_barriers",
    minimum_zoom=6,
    maximum_zoom=MAX_ZOOM,
    base_zoom=6,
    **manby_kwargs,  # type:ignore
)
del planned_project_barriers


### Create tiles all other small barriers
print("Creating tiles for other small barriers")

other_barriers = to_lowercase(
    df.loc[(~df.HasNetwork) & (~df.Removed), ["geometry", "id", "SARPIDName", "symbol"]]
).reset_index(drop=True)

pmtiles_filename = tmp_dir / "other_small_barriers.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    other_barriers,
    pmtiles_filename,
    layer="other_small_barriers",
    minimum_zoom=6,
    maximum_zoom=MAX_ZOOM,
    base_zoom=8,
    **manby_kwargs,  # type:ignore
)
del other_barriers
del df

print("Joining small barriers tilesets")
manby.run(
    "join",
    *manby_join_args,
    "-o",
    str(out_dir / "small_barriers.pmtiles"),
    *[str(f) for f in tilesets],
)
for filename in tilesets:
    filename.unlink()

print(f"Created small barrier tiles in {time() - start:,.2f}s")


####################################################################
### Create barrier tiles for other network_types
####################################################################
for network_type in ["combined_barriers", "largefish_barriers", "smallfish_barriers"]:
    print(f"\n\n-----------------Creating {network_type} tiles------------------------\n\n")
    df = (
        gp.read_feather(results_dir / f"{network_type}.feather")
        .to_crs(GEO_CRS)
        .drop(columns=["County", "Township"])
        .rename(columns={"COUNTYFIPS": "County", "TOWNFIPS": "Township"})
        .sort_values(by=["TotDASqKm"], ascending=False)
    )
    df = df.loc[~df.Private].copy()
    df = combine_sarpid_name(df)
    fill_na_fields(df)

    ### Create tiles for ranked combined barriers
    ranked_barriers = df.loc[
        df.Ranked,
        ["geometry", "BarrierType", "id", "SARPIDName", "upNetID", "TotDASqKm"] + COMBINED_TILE_FILTER_FIELDS,
    ]

    # create tiles for low zooms
    print(f"Creating tiles for ranked {network_type} with networks for zooms 2-7")
    tmp = to_lowercase(
        ranked_barriers.loc[ranked_barriers.TotDASqKm >= 1][
            ["geometry", "id", "BarrierType"] + COMBINED_TILE_FILTER_FIELDS
        ]
    ).reset_index(drop=True)

    pmtiles_filename = tmp_dir / "combined_barriers_lt_z8.pmtiles"
    tilesets = [pmtiles_filename]

    manby.tile(
        tmp,
        pmtiles_filename,
        layer=f"ranked_{network_type}",
        minimum_zoom=0,
        maximum_zoom=7,
        drop_rate=1.5,
        gamma=1.5,
        base_zoom=5,
        **manby_kwargs,  # type:ignore
    )
    del tmp

    ### Create tiles for ranked combined barriers with networks
    print(f"Creating tiles for {network_type} with networks")

    ranked_barriers = to_lowercase(ranked_barriers.drop(columns=["TotDASqKm"])).reset_index(drop=True)

    pmtiles_filename = tmp_dir / f"ranked_{network_type}.pmtiles"
    tilesets.append(pmtiles_filename)

    manby.tile(
        ranked_barriers,
        pmtiles_filename,
        layer=f"ranked_{network_type}",
        minimum_zoom=8,
        maximum_zoom=MAX_ZOOM,
        base_zoom=8,
        **manby_kwargs,  # type:ignore
    )
    del ranked_barriers

    ### Create tiles for unranked combined barriers with networks
    print(f"Creating tiles for unranked {network_type} with networks")

    unranked_barriers = to_lowercase(
        df.loc[
            df.HasNetwork & (~(df.Ranked | df.Removed)),
            ["geometry", "id", "SARPIDName", "BarrierType", "upNetID", "symbol"],
        ]
    ).reset_index(drop=True)

    pmtiles_filename = tmp_dir / f"unranked_{network_type}.pmtiles"
    tilesets.append(pmtiles_filename)

    manby.tile(
        unranked_barriers,
        pmtiles_filename,
        layer=f"unranked_{network_type}",
        minimum_zoom=8,
        maximum_zoom=MAX_ZOOM,
        base_zoom=8,
        **manby_kwargs,  # type:ignore
    )
    del unranked_barriers

    ### Create tiles for removed barriers
    print(f"Creating tiles for removed {network_type}")
    removed_barriers = to_lowercase(df.loc[df.Removed, ["geometry", "id", "SARPIDName", "BarrierType"]]).reset_index(
        drop=True
    )

    pmtiles_filename = tmp_dir / f"removed_{network_type}.pmtiles"
    tilesets.append(pmtiles_filename)

    manby.tile(
        removed_barriers,
        pmtiles_filename,
        layer=f"removed_{network_type}",
        minimum_zoom=6,
        maximum_zoom=MAX_ZOOM,
        base_zoom=6,
        **manby_kwargs,  # type:ignore
    )
    del removed_barriers

    ### Create tiles for planned project barriers
    print(f"Creating tiles for planned project {network_type}")

    planned_project_barriers = to_lowercase(
        df.loc[df.PlannedProject, ["geometry", "id", "SARPIDName", "BarrierType"]]
    ).reset_index(drop=True)

    pmtiles_filename = tmp_dir / f"planned_project_{network_type}.pmtiles"
    tilesets.append(pmtiles_filename)

    manby.tile(
        planned_project_barriers,
        pmtiles_filename,
        layer=f"planned_project_{network_type}",
        minimum_zoom=6,
        maximum_zoom=MAX_ZOOM,
        base_zoom=6,
        **manby_kwargs,  # type:ignore
    )
    del planned_project_barriers

    ### Create tiles for all other barriers; these don't have network info
    print(f"Creating tiles for other {network_type}")

    other_barriers = to_lowercase(
        df.loc[(~df.HasNetwork) & (~df.Removed), ["geometry", "id", "SARPIDName", "BarrierType", "symbol"]]
    ).reset_index(drop=True)

    pmtiles_filename = tmp_dir / f"other_{network_type}.pmtiles"
    tilesets.append(pmtiles_filename)

    manby.tile(
        other_barriers,
        pmtiles_filename,
        layer=f"other_{network_type}",
        minimum_zoom=6,
        maximum_zoom=MAX_ZOOM,
        base_zoom=8,
        **manby_kwargs,  # type:ignore
    )
    del other_barriers
    del df

    print(f"Joining {network_type} tilesets")

    manby.run(
        "join",
        *manby_join_args,
        "-o",
        str(out_dir / f"{network_type}.pmtiles"),
        *[str(f) for f in tilesets],
    )
    for filename in tilesets:
        filename.unlink()

    print(f"Created {network_type} tiles in {time() - start:,.2f}s")

####################################################################
### Create road crossing tiles
####################################################################
print("\n\n-----------------Creating road crossing tiles------------------------\n\n")

df = (
    gp.read_feather(
        results_dir / "road_crossings.feather",
        columns=["geometry", "SARPID", "Name"]
        + ROAD_CROSSING_TILE_FILTER_FIELDS
        + ["COUNTYFIPS", "TOWNFIPS", "StreamOrder", "symbol"],
    )
    .sort_values(
        # sort so that assumed culverts are first and bridges are last
        by=["CrossingType", "StreamOrder", "OnNetwork"],
        ascending=False,
    )
    .drop(columns=["County", "Township"])
    .rename(columns={"COUNTYFIPS": "County", "TOWNFIPS": "Township"})
)
df = combine_sarpid_name(df)
fill_na_fields(df)

# # Below zoom 8, we only need filter fields and only show on-network crossings
tmp = df.loc[df.OnNetwork][["geometry"] + ROAD_CROSSING_TILE_FILTER_FIELDS + ["symbol"]]
# snap to a 500m grid (aggressive!) and drop duplicate points
tmp["geometry"] = shapely.set_precision(tmp.geometry.values, 500)
tmp = to_lowercase(
    gp.GeoDataFrame(tmp.groupby("geometry").first().reset_index(), crs=df.crs).to_crs(GEO_CRS)
).reset_index(drop=True)

pmtiles_filename = tmp_dir / "road_crossings_lt_z8.pmtiles"
tilesets = [pmtiles_filename]

manby.tile(
    tmp,
    pmtiles_filename,
    layer="road_crossings",
    minimum_zoom=3,
    maximum_zoom=7,
    drop_rate=1.5,
    gamma=1.5,
    base_zoom=5,
    **manby_kwargs,  # type:ignore
)
del tmp


# For zooms 8-10, also show name, but not off-network road crossings
print("Creating tiles for road crossings for zooms 8-10")
tmp = df.loc[df.OnNetwork][["geometry"] + ROAD_CROSSING_TILE_FILTER_FIELDS + ["SARPIDName", "symbol"]]
# # snap to a 100m grid and drop duplicate points
tmp["geometry"] = shapely.set_precision(tmp.geometry.values, 100)
tmp = to_lowercase(
    gp.GeoDataFrame(tmp.groupby("geometry").first().reset_index(), crs=df.crs).to_crs(GEO_CRS)
).reset_index(drop=True)

pmtiles_filename = tmp_dir / "road_crossings_z8_z10.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    tmp,
    pmtiles_filename,
    layer="road_crossings",
    minimum_zoom=8,
    maximum_zoom=10,
    drop_rate=1.5,
    gamma=1.5,
    base_zoom=8,
    **manby_kwargs,  # type:ignore
)
del tmp


print("Creating tiles for road crossings for zooms 11+")
df = to_lowercase(
    df[["geometry"] + ROAD_CROSSING_TILE_FILTER_FIELDS + ["SARPIDName", "symbol"]].to_crs(GEO_CRS)
).reset_index(drop=True)

pmtiles_filename = tmp_dir / "road_crossings_ge_z11.pmtiles"
tilesets.append(pmtiles_filename)

manby.tile(
    df,
    pmtiles_filename,
    layer="road_crossings",
    minimum_zoom=11,
    maximum_zoom=MAX_ZOOM,
    base_zoom=11,
    **manby_kwargs,  # type:ignore
)
del df


print("Joining road crossing tilesets")
manby.run(
    "join",
    *manby_join_args,
    "-o",
    str(out_dir / "road_crossings.pmtiles"),
    *[str(f) for f in tilesets],
)
for filename in tilesets:
    filename.unlink()

print(f"Created road crossing tiles in {time() - start:,.2f}s")


###################################################################
## Create waterfalls tiles
###################################################################
print("\n\n-----------------Creating waterfalls tiles------------------------\n\n")
print("Creating waterfalls tiles")
df = gp.read_feather(
    results_dir / "waterfalls.feather",
    columns=["geometry", "id", "SARPID", "Name", "network_type", "upNetID", "TotDASqKm"],
)

# pivot network IDs into one column per network type for tiles, then join back to single record
network_ids = (
    df[["id", "network_type", "upNetID"]].pivot(columns=["network_type"], index="id").fillna(-1).astype("int64")
)
network_ids.columns = [f"{network}_{col}" for col, network in network_ids.columns]

df = (
    df.drop(columns=["network_type", "upNetID"])
    .groupby("id")
    .first()
    .join(network_ids)
    .reset_index()
    .sort_values(by=["TotDASqKm"], ascending=False)
    .drop(columns=["TotDASqKm"])
    .set_crs(df.crs)
    .to_crs(GEO_CRS)
    .reset_index(drop=True)
)
df = combine_sarpid_name(df)
fill_na_fields(df)
df = to_lowercase(df)

manby.tile(
    df,
    out_dir / "waterfalls.pmtiles",
    layer="waterfalls",
    minimum_zoom=9,
    maximum_zoom=MAX_ZOOM,
    base_zoom=10,
    **manby_kwargs,  # type:ignore
)
