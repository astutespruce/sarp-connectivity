import warnings
from pathlib import Path

import geopandas as gp
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import shapely
from pyogrio import read_dataframe, write_dataframe

from analysis.constants import CRS
from analysis.lib.geometry import dissolve
from analysis.lib.geometry.lines import merge_lines
from analysis.lib.graph.speedups import LinearDirectedGraph
from analysis.lib.io import read_arrow_tables

warnings.filterwarnings("ignore", message=".*more than 100 parts.*")

SELECTION_TOLERANCE = 100  # meters; used to select flowlines that are near critical habitat segments
ENDPOINT_TOLERANCE = 1  # meters; used to determine if endpoints are on critical habitat segments
MIN_LINE_LENGTH = 10  # meters
# required amount of overlap required beween flowline and buffer around critical habitat segments
MIN_OVERLAP_RATIO = 0.65  # proportion
MAX_LINE_DIFF = 1000  # meters
MAX_ENDPOINT_DIFF = 1000  # meters
MAX_FILL_TO_OCEAN = 10000  # meters


data_dir = Path("data")
nhd_dir = data_dir / "nhd/raw"
src_dir = data_dir / "species/source"
out_dir = data_dir / "species/derived"

flowline_cols = ["geometry", "NHDPlusID", "HUC4", "length", "loop", "FType", "FCode", "GNIS_Name"]


huc2_df = gp.read_feather(data_dir / "boundaries/huc2.feather", columns=["HUC2", "geometry"])
huc4_df = gp.read_feather(data_dir / "boundaries/huc4.feather", columns=["geometry", "HUC4", "HUC2"])


merged = None

################################################################################
### Prep NMFS salmonid / sturgeon lines by species
# NOTE: all are final critical habitat, threatened or endangered species, no need to filter listing units
################################################################################
lines = (
    read_dataframe(
        src_dir / "NMFS_ESA_Critical_Habitat_20230505.gdb",
        layer="All_critical_habitat_line_20220404",
        columns=["SCIENAME", "COMNAME", "HABTYPE"],
        where="HABTYPE='river or stream'",
        use_arrow=True,
    )
    .drop(columns=["HABTYPE"])
    .rename(columns={"SCIENAME": "SNAME", "COMNAME": "CNAME"})
).to_crs(CRS)

# reverse the names to match USFWS
rename = {
    "Salmon, Chinook": "Chinook salmon",
    "Salmon, chum": "Chum salmon",
    "Salmon, coho": "Coho salmon",
    "Salmon, sockeye": "Sockeye salmon",
    "Sturgeon, Atlantic": "Atlantic sturgeon",
    "Sturgeon, Gulf": "Gulf sturgeon",
    "Sturgeon, green": "Green sturgeon",
}
ix = lines.CNAME.isin(rename.keys())
lines.loc[ix, "CNAME"] = lines.loc[ix].CNAME.map(rename)


# DEBUG
write_dataframe(lines, "/tmp/nmfs_critical_habitat_lines.fgb")


for spp in lines.SNAME.unique():
    print(f"\nProcessing {spp}")

    subset = merge_lines(lines.loc[lines.SNAME == spp].explode(ignore_index=True), by=["SNAME", "CNAME"]).explode()
    subset["ch_length"] = subset.length
    left, right = shapely.STRtree(subset.geometry.values).query(huc4_df.geometry.values, predicate="intersects")
    subset = subset.take(np.unique(right)).reset_index(drop=True)
    huc4s = huc4_df.HUC4.values.take(np.unique(left))
    huc2s = np.unique(huc4_df.HUC2.values.take(np.unique(left)))

    flowlines = read_arrow_tables(
        [nhd_dir / huc2 / "flowlines.feather" for huc2 in huc2s],
        filter=pc.is_in(pc.field("HUC4"), pa.array(huc4s)),
        columns=flowline_cols + ["offnetwork"],
    ).filter(pc.field("offnetwork") == False)
    flowlines = gp.GeoDataFrame(
        flowlines.select([c for c in flowlines.column_names if c not in {"geometry", "offnetwork"}]).to_pandas(),
        geometry=shapely.from_wkb(flowlines.column("geometry")),
        crs=CRS,
    ).set_index("NHDPlusID")

    # mark canals; these require higher confidence of overlap since they may spatially
    # interact with coldwater flowlines but may not be coldwater themselves
    # include those with canal in the name since many are not marked via FType
    flowlines["canal"] = (flowlines.FType == 336) | (flowlines.GNIS_Name.fillna("").str.lower().str.contains(" canal"))

    joins = read_arrow_tables(
        [nhd_dir / huc2 / "flowline_joins.feather" for huc2 in huc2s],
        columns=["upstream", "downstream", "loop", "marine"],
    ).to_pandas()
    joins = joins.loc[
        joins.upstream.isin(flowlines.index.values) | joins.downstream.isin(flowlines.index.values)
    ].reset_index(drop=True)

    # create a linear graph facing downstream
    # NOTE: this can't handle loops
    tmp = joins.loc[(joins.upstream != 0) & (joins.downstream != 0) & (~joins.loop)].copy()
    downstream_graph = LinearDirectedGraph(tmp.upstream.values.astype("int64"), tmp.downstream.values.astype("int64"))

    ############################################################################
    ### Associate with NHD flowlines by proximity
    ############################################################################
    subset["buf"] = shapely.buffer(subset.geometry.values, SELECTION_TOLERANCE, cap_style="flat")

    # add upstream / downstream points
    flowlines["hr_upstream_pt"] = shapely.get_point(flowlines.geometry.values, 0)
    flowlines["hr_downstream_pt"] = shapely.get_point(flowlines.geometry.values, -1)

    # WARNING: this will include many flowlines that we should not keep
    left, right = shapely.STRtree(flowlines.geometry.values).query(subset.buf.values, predicate="intersects")
    pairs = (
        pd.DataFrame(
            {
                "NHDPlusID": flowlines.index.values.take(right),
                "ch_index": subset.index.values.take(left),
            }
        )
        .join(
            flowlines[
                [
                    "geometry",
                    "length",
                    "canal",
                    "loop",
                    "hr_upstream_pt",
                    "hr_downstream_pt",
                ]
            ].rename(columns={"geometry": "hr_line", "length": "hr_length"}),
            on="NHDPlusID",
        )
        .join(
            subset[["geometry", "ch_length", "buf"]].rename(columns={"geometry": "ch_line", "buf": "ch_buf"}),
            on="ch_index",
        )
    )

    # keep any NHD flowlines where both endpoints are on the same medium resolution line
    pairs["has_upstream"] = shapely.dwithin(pairs.hr_upstream_pt, pairs.ch_line.values, ENDPOINT_TOLERANCE)
    pairs["has_downstream"] = shapely.dwithin(pairs.hr_downstream_pt, pairs.ch_line.values, ENDPOINT_TOLERANCE)

    tmp = pairs.groupby("NHDPlusID").agg(
        {
            "has_upstream": "max",
            "has_downstream": "max",
            "canal": "first",
            "loop": "first",
        }
    )
    # exclude canals here because we need to analyze their overlap below
    # exclude any flowlines that are loops; if there is much overlap they will be picked up below
    keep_line_ids = tmp.loc[tmp.has_upstream & tmp.has_downstream & (~tmp.canal) & (~tmp.loop)].index.unique()
    pairs = pairs.loc[~pairs.NHDPlusID.isin(keep_line_ids)].copy()
    print(f"keeping {len(keep_line_ids):,} NHD lines with endpoints that completely overlap critical habitat")

    pairs["overlap"] = shapely.length(shapely.intersection(pairs.hr_line.values, pairs.ch_buf.values))
    pairs["overlap_ratio"] = pairs.overlap / pairs["hr_length"]
    total_overlap = pairs.groupby("NHDPlusID").agg({"overlap": "sum", "hr_length": "first", "canal": "first"})
    total_overlap["overlap_ratio"] = total_overlap.overlap / total_overlap.hr_length

    # identify flowlines with a large amount of overlap and a small total difference
    keep_ids = total_overlap.loc[
        (total_overlap.overlap_ratio >= MIN_OVERLAP_RATIO) & (total_overlap.overlap >= MIN_LINE_LENGTH)
    ].index.unique()

    # filter out short segments with upstreams that are not in keep_ids; these
    # are short root points of incoming tribs that are not themselves included
    potential_fragments = pd.Series(
        total_overlap.loc[
            (total_overlap.overlap_ratio >= MIN_OVERLAP_RATIO)
            & (total_overlap.hr_length < 100)
            & total_overlap.index.isin(flowlines.loc[flowlines.FType == 558].index.values)
        ].index.unique()
    )

    # do this iteratively in case we leave fragments after removing ones upstream of them
    # this gets small enough after 10 iterations
    for i in range(10):
        potential_keep = np.unique(np.concatenate([keep_line_ids, keep_ids]))
        keep_fragments = joins.loc[
            joins.downstream.isin(potential_fragments.values)
            & (joins.upstream.isin(potential_keep) | (joins.upstream == 0))
        ].downstream.unique()
        drop_fragments = potential_fragments.loc[~potential_fragments.isin(keep_fragments)].values

        if len(drop_fragments) == 0:
            break

        keep_ids = np.setdiff1d(keep_ids, drop_fragments)
        potential_fragments = pd.Series(np.setdiff1d(potential_fragments, drop_fragments))

    keep_line_ids = np.unique(np.concatenate([keep_line_ids, keep_ids]))
    pairs = pairs.loc[~(pairs.NHDPlusID.isin(keep_line_ids))].reset_index()
    print(f"keeping {len(keep_ids):,} NHD lines that mostly overlap critical habitat")

    ### Trace downstream to ocean to fill gaps (all species are diadromous and critical habitat includes a route to the ocean)
    # find line IDs that are at the downstream ends of their subnetworks
    tmp = joins.copy()
    tmp["has_upstream"] = tmp.upstream.isin(keep_line_ids)
    tmp["has_downstream"] = tmp.downstream.isin(keep_line_ids)

    # select all joins where upstream in in keep_line_ids but none of the dowstreams are present in keep_line_ids
    has_downstreams = (
        tmp.loc[tmp.upstream.isin(tmp.loc[~tmp.has_downstream & tmp.has_upstream].upstream.unique())]
        .groupby("upstream")
        .has_downstream.any()
    )
    start_ids = has_downstreams[~has_downstreams].index.values.astype("int64")

    # on the downstream side, we can select any that have a downstream but don't have an upstream
    # and any that are marine
    marine_ids = joins.loc[joins.marine].upstream.unique()
    stop_ids = np.unique(
        np.concatenate([marine_ids, tmp.loc[tmp.has_downstream & ~tmp.has_upstream].downstream.unique()])
    ).astype("int64")

    # NOTE: some flowlines will be in multiple paths
    paths = downstream_graph.extract_paths(start_ids, stop_ids, max_depth=100)
    paths = pd.DataFrame({"path": range(len(paths)), "NHDPlusID": paths})
    paths = paths.loc[paths.NHDPlusID.apply(len) > 0].explode(column="NHDPlusID")
    paths = paths.join(flowlines[["geometry", "length"]], on="NHDPlusID")

    # only keep the paths with some overall overlap; major gaps are from critical habitat gaps
    # NOTE: we use a larger selection buffer to better select paths in active river channels
    tmp = gp.GeoDataFrame(
        paths.join(pairs.set_index("NHDPlusID").ch_index, on="NHDPlusID", how="inner")
        .groupby(by=["path", "ch_index"])[[]]
        .first()
        .reset_index()
        .join(subset.geometry, on="ch_index"),
        crs=CRS,
    )
    tmp = dissolve(tmp, by="path")
    tmp["geometry"] = shapely.buffer(tmp.geometry.values, SELECTION_TOLERANCE * 2, cap_style="flat")
    tmp2 = dissolve(gp.GeoDataFrame(paths, crs=CRS), "path")
    tmp = tmp.rename(columns={"geometry": "ch_buf"}).join(tmp2.set_index("path"), on="path")
    tmp["overlap"] = shapely.length(shapely.intersection(tmp.geometry.values, tmp.ch_buf.values))
    tmp["overlap_ratio"] = tmp.overlap / tmp.length

    keep_ids = paths.loc[paths.path.isin(tmp.loc[tmp.overlap_ratio >= 0.5].path)].NHDPlusID.unique()
    print(f"keeping {len(keep_ids):,} NHD lines that fill gaps in critical habitat based on network toplogy")
    keep_line_ids = np.unique(np.concatenate([keep_line_ids, keep_ids]))

    tmp = flowlines.loc[flowlines.index.isin(keep_line_ids)].reset_index()
    tmp["HUC2"] = tmp.HUC4.str[:2]
    tmp["SNAME"] = spp
    tmp["CNAME"] = subset.CNAME.values[0]

    print(f"critical habitat: {subset.ch_length.sum() / 1000:,.0f} km")
    print(f"extracted {tmp['length'].values.sum() / 1000:,.0f} km")

    # DEBUG
    write_dataframe(tmp, f"/tmp/nmfs_critical_habitat_{spp.replace(' ', '_')}.fgb")

    tmp = tmp[["HUC2", "NHDPlusID", "SNAME", "CNAME"]]

    if merged is None:
        merged = tmp
    else:
        merged = pd.concat([merged, tmp], ignore_index=True)


################################################################################
### Extract from NMFS salmonid / sturgeon polygons by species
################################################################################

poly = (
    (
        read_dataframe(
            src_dir / "NMFS_ESA_Critical_Habitat_20230505.gdb",
            layer="All_critical_habitat_poly_20230724",
            columns=["SCIENAME", "COMNAME", "HABTYPE"],
            where="HABTYPE in ('river or stream', 'river and estuary', 'estuary','lake', 'bypass', 'marsh', 'marine and estuary')",
            use_arrow=True,
        )
        .drop(columns=["HABTYPE"])
        .rename(columns={"SCIENAME": "SNAME", "COMNAME": "CNAME"})
    )
    .explode(ignore_index=True)
    .to_crs(CRS)
)
poly = dissolve(poly, by=["SNAME", "CNAME"])

rename = {
    "Sturgeon, green": "Green sturgeon",
    "Salmon, sockeye": "Sockeye salmon",
    "Salmon, Chinook": "Chinook salmon",
    "Salmon, Atlantic": "Atlantic salmon",
}
ix = poly.CNAME.isin(rename.keys())
poly.loc[ix, "CNAME"] = poly.loc[ix].CNAME.map(rename)


# DEBUG
write_dataframe(poly, "/tmp/nmfs_critical_habitat_poly.fgb")


for spp in poly.SNAME.unique():
    print(f"\nProcessing {spp} (poly)")

    subset = poly.loc[poly.SNAME == spp].reset_index(drop=True)
    left, right = shapely.STRtree(subset.geometry.values).query(huc4_df.geometry.values, predicate="intersects")
    subset = subset.take(np.unique(right)).reset_index(drop=True)
    huc4s = huc4_df.HUC4.values.take(np.unique(left))
    huc2s = np.unique(huc4_df.HUC2.values.take(np.unique(left)))

    flowlines = read_arrow_tables(
        [nhd_dir / huc2 / "flowlines.feather" for huc2 in huc2s],
        filter=pc.is_in(pc.field("HUC4"), pa.array(huc4s)),
        columns=flowline_cols + ["offnetwork"],
    ).filter(pc.field("offnetwork") == False)
    flowlines = gp.GeoDataFrame(
        flowlines.select([c for c in flowlines.column_names if c not in {"geometry", "offnetwork"}]).to_pandas(),
        geometry=shapely.from_wkb(flowlines.column("geometry")),
        crs=CRS,
    ).set_index("NHDPlusID")

    # select flowlines that intersect these
    left, right = shapely.STRtree(flowlines.geometry.values).query(subset.geometry.values, predicate="intersects")
    pairs = (
        pd.DataFrame(
            {
                "NHDPlusID": flowlines.index.values.take(right),
                "ch_index": subset.index.values.take(left),
            }
        )
        .join(
            flowlines[["geometry", "length"]].rename(columns={"geometry": "hr_line", "length": "hr_length"}),
            on="NHDPlusID",
        )
        .join(
            subset.geometry.rename("ch_poly"),
            on="ch_index",
        )
    )

    shapely.prepare(pairs.ch_poly)
    pairs["contained"] = shapely.contains_properly(pairs.ch_poly.values, pairs.hr_line.values)
    pairs["overlap_ratio"] = 1.0
    tmp = pairs.loc[~pairs.contained]
    pairs.loc[~pairs.contained, "overlap_ratio"] = (
        shapely.length(shapely.intersection(tmp.hr_line.values, tmp.ch_poly.values)) / tmp.hr_length
    )
    keep_line_ids = pairs.loc[pairs.overlap_ratio >= MIN_OVERLAP_RATIO].NHDPlusID.unique()

    tmp = flowlines.loc[flowlines.index.isin(keep_line_ids)].reset_index()
    tmp["HUC2"] = tmp.HUC4.str[:2]
    tmp["SNAME"] = spp
    tmp["CNAME"] = subset.CNAME.values[0]

    print(f"extracted {tmp['length'].values.sum() / 1000:,.0f} km")

    # DEBUG
    write_dataframe(tmp, f"/tmp/nmfs_critical_habitat_{spp.replace(' ', '_')}_from_poly.fgb")

    tmp = tmp[["HUC2", "NHDPlusID", "SNAME", "CNAME"]]

    if merged is None:
        merged = tmp
    else:
        merged = pd.concat([merged, tmp], ignore_index=True)


################################################################################
### Extract from USFWS polygons
################################################################################

spp_group = (
    pd.read_csv(
        src_dir
        / "crithab_all_layers/ECOSphere USFWS Threatened  Endangered Species Active Critical Habitat Report.csv",
        engine="pyarrow",
    )
    .rename(
        columns={"Entity ID": "entity_id", "Common Name": "CNAME", "Scientific Name": "SNAME", "Species Group": "group"}
    )
    .groupby("entity_id")
    .group.first()
)

df = (
    read_dataframe(src_dir / "crithab_all_layers/CRITHAB_POLY.shp", use_arrow=True)
    .rename(columns={"comname": "CNAME", "sciname": "SNAME", "listing_st": "list_status"})
    .join(spp_group, on="entity_id")
)

# freshwater aquatic obligate species, generally excluding semi-aquatic amphibians, insects, and cave obligates
# NOTE: keep all fish and clams in addition to these species
keep_species = [
    # snails
    "Rough hornsnail",
    "Tumbling Creek cavesnail",
    "Interrupted (=Georgia) Rocksnail",
    "Magnificent ramshorn",
    "Quitobaquito tryonia",
    "Pecos assiminea snail",
    "Chupadera springsnail",
    "Gonzales tryonia",
    "Koster's springsnail",
    "Roswell springsnail",
    "Three Forks Springsnail",
    "San Bernardino springsnail",
    "Diamond Tryonia",
    "Newcomb's snail",
    "Phantom Tryonia",
    "Phantom Springsnail",
    # reptiles
    "Plymouth Redbelly Turtle = Plymouth Redbelly Cooter",
    # ampbibians but excluding frog species listed by Kat 11/30/2026
    "Foothill yellow-legged frog",
    "Black warrior (=Sipsey Fork) Waterdog",
    "Neuse River waterdog",
    "Jollyville Plateau Salamander",
    "San Marcos salamander",
    "Salado Salamander",
    "Georgetown Salamander",
    # crustaceans
    "Slenderclaw crayfish",
    "Black Creek crayfish",
    "Panama City crayfish",
    "Brawleys Fork crayfish",
    "Big Creek Crayfish",
    "St. Francis River Crayfish",
    "Big Sandy crayfish",
    "Guyandotte River crayfish",
    "Noel's Amphipod",
    "Pecos amphipod",
    "Diminutive Amphipod",
    # insects
    "Ash Meadows naucorid",
    "Comal Springs dryopid beetle",
    "Comal Springs riffle beetle",
]

df = (
    df.loc[
        df.status.isin(["Final"])
        & df.list_status.isin(["Endangered", "Threatened"])
        & (df.group.isin(["Fishes", "Clams"]) | df.CNAME.isin(keep_species))
    ]
    .reset_index(drop=True)
    .to_crs(CRS)
)

# cleanup names to match NMFS
# NOTE: Acipenser oxyrinchus desotoi is mapped by both NMFS and USFWS but their data don't match
# because USFWS is poly and includes nearshore areas
df.loc[df.SNAME == "Acipenser oxyrinchus (=oxyrhynchus) desotoi", "SNAME"] = "Acipenser oxyrinchus desotoi"

# cleanup other names to latest taxonomy
df.loc[df.SNAME == "Tryonia circumstriata (=stocktonensis)", "SNAME"] = "Tryonia circumstriata"
df.loc[df.SNAME == "Gila seminuda (=robusta)", "SNAME"] = "Gila seminuda"
df.loc[df.SNAME == "Notropis topeka (=tristis)", "SNAME"] = "Notropis topeka"
df.loc[df.CNAME == "Interrupted (=Georgia) Rocksnail", "CNAME"] = "Interrupted Rocksnail"
df.loc[df.CNAME == "Black warrior (=Sipsey Fork) Waterdog", "CNAME"] = "Black warrior Waterdog"
df.loc[df.CNAME == "Plymouth Redbelly Turtle = Plymouth Redbelly Cooter", "CNAME"] = "Plymouth Redbelly Turtle"

df["CNAME"] = df.CNAME.str.replace(" (mussel)", "", regex=False)


write_dataframe(df, "/tmp/usfws_critical_habitat_poly.fgb")

for spp in df.SNAME.unique():
    print(f"\nProcessing {spp} (poly)")

    subset = df.loc[df.SNAME == spp].reset_index(drop=True)

    left, right = shapely.STRtree(subset.geometry.values).query(huc4_df.geometry.values, predicate="intersects")
    subset = subset.take(np.unique(right)).reset_index(drop=True)
    huc4s = huc4_df.HUC4.values.take(np.unique(left))
    huc2s = np.unique(huc4_df.HUC2.values.take(np.unique(left)))

    if len(huc4s) == 0:
        print("no overlap with analysis area, skipping")
        continue

    flowlines = read_arrow_tables(
        [nhd_dir / huc2 / "flowlines.feather" for huc2 in huc2s],
        filter=pc.is_in(pc.field("HUC4"), pa.array(huc4s)),
        columns=flowline_cols + ["offnetwork"],
    ).filter(pc.field("offnetwork") == False)
    flowlines = gp.GeoDataFrame(
        flowlines.select([c for c in flowlines.column_names if c not in {"geometry", "offnetwork"}]).to_pandas(),
        geometry=shapely.from_wkb(flowlines.column("geometry")),
        crs=CRS,
    ).set_index("NHDPlusID")

    # select flowlines that intersect these
    left, right = shapely.STRtree(flowlines.geometry.values).query(subset.geometry.values, predicate="intersects")
    if len(left) == 0:
        print("no overlap with flowlines, skipping")
        continue

    pairs = (
        pd.DataFrame(
            {
                "NHDPlusID": flowlines.index.values.take(right),
                "ch_index": subset.index.values.take(left),
            }
        )
        .join(
            flowlines[["geometry", "length"]].rename(columns={"geometry": "hr_line", "length": "hr_length"}),
            on="NHDPlusID",
        )
        .join(
            subset.geometry.rename("ch_poly"),
            on="ch_index",
        )
    )

    shapely.prepare(pairs.ch_poly)
    pairs["contained"] = shapely.contains_properly(pairs.ch_poly.values, pairs.hr_line.values)
    pairs["overlap_ratio"] = 1.0
    tmp = pairs.loc[~pairs.contained]
    pairs.loc[~pairs.contained, "overlap_ratio"] = (
        shapely.length(shapely.intersection(tmp.hr_line.values, tmp.ch_poly.values)) / tmp.hr_length
    )
    keep_line_ids = pairs.loc[pairs.overlap_ratio >= MIN_OVERLAP_RATIO].NHDPlusID.unique()

    tmp = flowlines.loc[flowlines.index.isin(keep_line_ids)].reset_index()
    tmp["HUC2"] = tmp.HUC4.str[:2]
    tmp["SNAME"] = spp
    tmp["CNAME"] = subset.CNAME.values[0]

    print(f"extracted {tmp['length'].values.sum() / 1000:,.0f} km")

    # DEBUG
    write_dataframe(tmp, f"/tmp/usfws_critical_habitat_{spp.replace(' ', '_')}_from_poly.fgb")

    tmp = tmp[["HUC2", "NHDPlusID", "SNAME", "CNAME"]]

    if merged is None:
        merged = tmp
    else:
        merged = pd.concat([merged, tmp], ignore_index=True)

out = merged.drop_duplicates().reset_index(drop=True)
out["name"] = out.CNAME + " (" + out.SNAME + ")"

# force pandas to use regular not large strings
for col in ["SNAME", "CNAME", "name"]:
    out[col] = out[col].astype(pd.ArrowDtype(pa.string()))

out.to_feather(out_dir / "critical_habitat_flowlines.feather")
