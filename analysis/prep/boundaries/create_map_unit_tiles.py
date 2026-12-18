import subprocess
from pathlib import Path

import geopandas as gp
import manby
import numpy as np
import pandas as pd
import shapely

from analysis.constants import GEO_CRS

MAX_ZOOM = "12"

manby_kwargs = {"no_tile_stats": True, "visvalingam": True, "no_simplification_of_shared_nodes": True}


src_dir = Path("data/boundaries")
out_dir = Path("data/tiles")
tmp_dir = Path("/tmp")


################################################################################
### Create tiles for full analysis area and regions
################################################################################
print("Creating region tiles")
regions = gp.read_feather(src_dir / "region_boundary.feather", columns=["geometry", "id"]).to_crs(GEO_CRS)
bnd = regions.loc[regions.id == "total"].geometry.values[0]

manby.tile(
    regions,
    tmp_dir / "region_boundary.pmtiles",
    layer="boundary",
    minimum_zoom=0,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)


################################################################################
### Create tiles for Fish Habitat Partnership boundaries
################################################################################
print("\nCreating fish habitat partnership tiles")
fhp = gp.read_feather(src_dir / "fhp_boundary.feather", columns=["geometry", "id", "name"]).to_crs(GEO_CRS)
manby.tile(
    fhp,
    tmp_dir / "fhp_boundary.pmtiles",
    layer="fhp_boundary",
    minimum_zoom=0,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)


################################################################################
### Create state tiles
################################################################################
print("\nCreating state tiles")
states = gp.read_feather(src_dir / "states.feather", columns=["geometry", "id"]).to_crs(GEO_CRS)
manby.tile(
    states,
    tmp_dir / "State.pmtiles",
    layer="State",
    minimum_zoom=0,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)


################################################################################
### Create tiles of masks outside regions, FHPs, and states
################################################################################
print("\nCreating mask tiles")
world = shapely.box(-180, -85, 180, 85)
mask = pd.concat([regions[["id", "geometry"]], fhp[["id", "geometry"]], states[["id", "geometry"]]], ignore_index=True)
del regions
del fhp
del states

mask["id"] = mask.id.values + "_mask"

# create a 5 degree grid then intersect with all masks; this defines the break between the coarse and fine mask
xmin, ymin = np.meshgrid(np.arange(-180, 180, 5), np.arange(-85, 85, 5))
xmax, ymax = np.meshgrid(np.arange(-175, 181, 5), np.arange(-80, 86, 5))
grid = gp.GeoDataFrame(geometry=shapely.box(xmin, ymin, xmax, ymax).flatten(), crs=GEO_CRS)


# find all cells within 5 degrees of each mask (to avoid seamlines close to their borders)
left, right = shapely.STRtree(grid.geometry.values).query(mask.geometry.values, predicate="dwithin", distance=5)
overlaps = pd.DataFrame(
    {
        "id": mask.id.values.take(left),
        "mask": mask.geometry.values.take(left),
        "cell_ix": right,
        "cell": grid.geometry.take(right),
    }
)

# find all cells not intersected for each mask
mask_lowres = []
for _, row in mask.iterrows():
    ix = sorted(overlaps.loc[overlaps.id == row.id].cell_ix.unique())
    mask_lowres.append(
        {"id": row.id, "geometry": shapely.coverage_union_all(grid.loc[~grid.index.isin(ix)].geometry.values)}
    )

mask_lowres = gp.GeoDataFrame(mask_lowres, geometry="geometry", crs=GEO_CRS)
manby.tile(
    mask_lowres,
    tmp_dir / "mask_lowres.pmtiles",
    layer="mask_lowres",
    minimum_zoom=0,
    maximum_zoom=6,
    **manby_kwargs,  # type: ignore
)
del mask_lowres

mask_highres = (
    overlaps.groupby(by="id").agg({"mask": "first", "cell": lambda g: shapely.coverage_union_all(g)}).reset_index()
)
mask_highres["geometry"] = shapely.difference(mask_highres.cell.values, mask_highres["mask"].values)
mask_highres = gp.GeoDataFrame(mask_highres[["id", "geometry"]], geometry="geometry", crs=GEO_CRS)
manby.tile(
    mask_highres,
    tmp_dir / "mask_highres.pmtiles",
    layer="mask_highres",
    minimum_zoom=0,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)
del mask_highres


################################################################################
### Counties
################################################################################
print("\nCreating county tiles")
df = gp.read_feather(src_dir / "counties.feather", columns=["geometry", "id", "name"]).to_crs(GEO_CRS)
manby.tile(
    df,
    tmp_dir / "County.pmtiles",
    layer="County",
    minimum_zoom=3,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)


################################################################################
### Congressional districts
################################################################################
print("\nCreating congressional district tiles")
df = gp.read_feather(src_dir / "congressional_districts.feather", columns=["geometry", "id", "name"]).to_crs(GEO_CRS)
manby.tile(
    df,
    tmp_dir / "CongressionalDistrict.pmtiles",
    layer="CongressionalDistrict",
    minimum_zoom=1,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)


################################################################################
### Northeast townships
################################################################################
print("\nCreating Northeast township tiles")
df = gp.read_feather(src_dir / "northeast_townships.feather", columns=["geometry", "id", "name"])
manby.tile(
    df,
    tmp_dir / "Township.pmtiles",
    layer="Township",
    minimum_zoom=1,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)
del df


################################################################################
### State water resource areas
################################################################################
print("\nCreating state water resource area tiles")
df = gp.read_feather(src_dir / "state_water_resource_areas.feather", columns=["geometry", "id", "name"]).to_crs(GEO_CRS)
manby.tile(
    df,
    tmp_dir / "StateWRA.pmtiles",
    layer="StateWRA",
    minimum_zoom=1,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)
del df

################################################################################
## HUC2
###############################################################;#################
print("\nCreating HUC2 tiles")
df = (
    gp.read_feather(src_dir / "HUC2.feather", columns=["geometry", "HUC2", "name"])
    .rename(columns={"HUC2": "id"})
    .to_crs(GEO_CRS)
)
manby.tile(
    df,
    tmp_dir / "HUC2.pmtiles",
    layer="HUC2",
    minimum_zoom=1,
    maximum_zoom=MAX_ZOOM,
    **manby_kwargs,  # type: ignore
)

################################################################################
### HUC6 - HUC12
################################################################################
# have to render all to zoom 14 or boundaries mismatch
huc_zoom_levels = {"HUC6": ["0", MAX_ZOOM], "HUC8": ["0", MAX_ZOOM], "HUC10": ["6", MAX_ZOOM], "HUC12": ["8", MAX_ZOOM]}

for huc, (minzoom, maxzoom) in huc_zoom_levels.items():
    print(f"\nCreating {huc} tiles")
    df = (
        gp.read_feather(src_dir / f"{huc}.feather", columns=["geometry", huc, "name"])
        .rename(columns={huc: "id"})
        .to_crs(GEO_CRS)
    )

    # only keep units that actually overlap the region at each level
    tree = shapely.STRtree(df.geometry.values)
    ix = tree.query(bnd, predicate="intersects")
    df = df.loc[ix].reset_index(drop=True)

    manby.tile(
        df,
        tmp_dir / f"{huc}.pmtiles",
        layer=huc,
        minimum_zoom=minzoom,
        maximum_zoom=maxzoom,
        **manby_kwargs,  # type: ignore
    )
    del df


################################################################################
### Combine all unit tiles into a single tileset
################################################################################
print("\nMerging all summary unit tiles")

layers = [
    "region_boundary",
    "mask_lowres",
    "mask_highres",
    "State",
    "County",
    "CongressionalDistrict",
    "Township",
    "HUC2",
    "HUC6",
    "HUC8",
    "HUC10",
    "HUC12",
    "StateWRA",
    "fhp_boundary",
]

manby.run(
    "join",
    "-f",
    "--no-tile-stats",
    "--no-tile-size-limit",
    "-o",
    f"{out_dir}/map_units.pmtiles",
    *[f"{tmp_dir}/{layer}.pmtiles" for layer in layers],
)


for layer in layers:
    (tmp_dir / f"{layer}.pmtiles").unlink()


print("All done!")
