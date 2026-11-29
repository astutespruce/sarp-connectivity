from pathlib import Path

import geopandas as gp
import numpy as np
import pandas as pd
import shapely
from pyogrio import read_dataframe

from analysis.constants import CRS
from analysis.lib.geometry.lines import merge_lines

SELECTION_TOLERANCE = 100  # meters; used to select high resolution flowlines that are near medium resolution flowlines
ENDPOINT_TOLERANCE = 5  # meters; used to determine if endpoints are on medium resolution flowlines
# required amount of overlap required beween flowline and buffer around medium resolution flowlines
MIN_OVERLAP_RATIO = 0.65  # proportion


data_dir = Path("data")
nhd_dir = data_dir / "nhd/raw"
src_dir = data_dir / "species/source"
out_dir = data_dir / "species/derived"


flowline_cols = ["geometry", "NHDPlusID", "HUC4", "length", "loop", "FType", "FCode", "GNIS_Name"]
metric_cols = [
    "total",
    "total_fish_richness",
    "migratory_fish_richness",
    "diadromous_fish_richness",
    "sgcn_fish_richness",
]


df = read_dataframe(
    src_dir / "fluvial_fish_richness_metrics.gpkg",
    layer="fluvial_fish_richness_metrics",
    columns=[
        "huc2",
        "comid",
        "total_fish_modeled",
        "all_modeled_species_richness",
        "migratory_any_migratory_richness",
        "migratory_diadromous_richness",
        "sgcn_richness",
    ],
    use_arrow=True,
).rename(
    columns={
        "huc2": "HUC2",
        "comid": "COMID",
        "total_fish_modeled": "total",
        "all_modeled_species_richness": "total_fish_richness",
        "migratory_any_migratory_richness": "migratory_fish_richness",
        "migratory_diadromous_richness": "diadromous_fish_richness",
        "sgcn_richness": "sgcn_fish_richness",
    }
)
df["geometry"] = shapely.force_2d(df.geometry.values)
df = df.to_crs(CRS)


# fill N/A columns (so we can use merge_lines below)
for col in metric_cols:
    df[col] = df[col].fillna(-1).astype("int16")

# dataset only includes CONUS
huc2s_present = sorted(df.HUC2.unique())

################################################################################
### Associate with NHD flowlines by proximity
################################################################################
merged = None

for huc2 in huc2s_present:
    print(f"\nLoading flowlines and joins for {huc2}")

    flowlines = gp.read_feather(nhd_dir / huc2 / "flowlines.feather", columns=flowline_cols + ["offnetwork"])
    # drop off network flowlines and pipelines / underground connectors
    flowlines = (
        flowlines.loc[~flowlines.offnetwork & ~flowlines.FType.isin([420, 428])]
        .drop(columns=["offnetwork"])
        .set_index("NHDPlusID")
    )
    # mark canals; these require higher confidence of overlap since they may spatially interact with medium resolution lines but may not be ideal matches
    flowlines["canal"] = (flowlines.FType == 336) | (flowlines.GNIS_Name.fillna("").str.lower().str.contains(" canal"))

    joins = pd.read_feather(
        nhd_dir / huc2 / "flowline_joins.feather",
        columns=["upstream", "downstream", "loop", "marine"],
    )
    joins = joins.loc[
        joins.upstream.isin(flowlines.index.values) | joins.downstream.isin(flowlines.index.values)
    ].reset_index(drop=True)

    # re-aggregate to contiguous segments
    subset = merge_lines(df.loc[df.HUC2 == huc2].explode(), by=metric_cols).explode(ignore_index=True)
    subset["mr_length"] = subset.length

    # try to aggregate by the attributes we care about here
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
                "mr_index": subset.index.values.take(left),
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
            subset[["geometry", "mr_length", "buf"]].rename(columns={"geometry": "mr_line", "buf": "mr_buf"}),
            on="mr_index",
        )
    )

    # keep any NHD flowlines where both endpoints are on the same medium resolution line
    pairs["has_upstream"] = shapely.dwithin(pairs.hr_upstream_pt, pairs.mr_line.values, ENDPOINT_TOLERANCE)
    pairs["has_downstream"] = shapely.dwithin(pairs.hr_downstream_pt, pairs.mr_line.values, ENDPOINT_TOLERANCE)

    # any HR line that overlapped multiple needs to be evaluated below
    # also exclude any loops and canals from this because they need to be evaluated for overlap
    tmp = pairs.groupby("NHDPlusID").size()
    tmp = tmp[tmp > 1]
    keep = pairs.loc[
        pairs.has_upstream
        & pairs.has_downstream
        & ~(pairs.NHDPlusID.isin(tmp.index.values) | pairs.canal | pairs.loop),
        ["NHDPlusID", "mr_index"],
    ].copy()
    pairs = pairs.loc[~pairs.NHDPlusID.isin(keep.NHDPlusID)].copy()

    # keep any flowlines that are sufficiently covered by buffer of medium resolution line
    pairs["overlap"] = shapely.length(shapely.intersection(pairs.hr_line.values, pairs.mr_buf.values))
    pairs["overlap_ratio"] = (pairs.overlap / pairs["hr_length"]).clip(0, 1)
    pairs["dist"] = shapely.distance(pairs.hr_line.values, pairs.mr_line.values)

    # calculate total amount of overlap with buffers
    # NOTE: this will double-count some of the overlapping length where the buffers overlap, but this is just an
    # approximation anyway, so it is OK
    total_overlap = pairs.groupby("NHDPlusID").agg({"hr_length": "first", "overlap": "sum"})
    total_overlap["total_overlap_ratio"] = (total_overlap.overlap / total_overlap.hr_length).clip(0, 1)

    pairs = pairs.join(total_overlap.total_overlap_ratio, on="NHDPlusID")

    # find those with most overlap and least distance
    # NOTE: some will have overlaps with multiple medium resolution lines due to buffer
    pairs = (
        pairs.join(pairs.groupby("NHDPlusID").size().rename("count_mr"), on="NHDPlusID")
        .sort_values(["overlap_ratio", "overlap", "dist"], ascending=[False, False, True])
        .groupby("NHDPlusID")
        .first()
        .reset_index()
    )

    shapely.prepare(pairs.mr_buf)
    pairs["has_upstream"] = shapely.contains_properly(pairs.mr_buf, pairs.hr_upstream_pt)
    pairs["has_downstream"] = shapely.contains_properly(pairs.mr_buf, pairs.hr_downstream_pt)

    keep_ix = (  # keep those with higher overlap
        (pairs.overlap_ratio >= MIN_OVERLAP_RATIO)
        | (pairs.total_overlap_ratio >= MIN_OVERLAP_RATIO)
        # keep those with >=50% overlap if both endpoints are also also in the buffer
        | (pairs.has_upstream & pairs.has_downstream & (pairs.overlap_ratio >= 0.5))
        # keep those with >=40% overlap and >= 500m overlap
        | ((pairs.overlap_ratio >= 0.4) & (pairs.overlap >= 500))
    )

    next_keep = pairs.loc[keep_ix, ["NHDPlusID", "mr_index"]]

    # filter out short segments with upstreams that are not in keep_ids; these
    # are short root points of incoming tribs that are not themselves included
    potential_fragments = pd.Series(
        pairs.loc[
            keep_ix
            & (pairs.overlap <= 150)
            & (pairs.hr_length <= 150)
            # the connector fragments are most ofen 558
            & pairs.NHDPlusID.isin(flowlines.loc[flowlines.FType == 558].index)
        ].NHDPlusID.values
    )

    # do this iteratively in case we leave fragments after removing ones upstream of them
    # this gets small enough after 10 iterations
    keep_ids = next_keep.NHDPlusID
    for i in range(10):
        potential_keep = np.unique(np.concatenate([keep.NHDPlusID, keep_ids]))
        keep_fragments = joins.loc[
            joins.downstream.isin(potential_fragments.values)
            & (joins.upstream.isin(potential_keep) | (joins.upstream == 0))
        ].downstream.unique()
        drop_fragments = potential_fragments.loc[~potential_fragments.isin(keep_fragments)].values

        if len(drop_fragments) == 0:
            break

        keep_ids = np.setdiff1d(keep_ids, drop_fragments)
        potential_fragments = pd.Series(np.setdiff1d(potential_fragments, drop_fragments))

    next_keep = next_keep.loc[next_keep.NHDPlusID.isin(np.unique(keep_ids))]
    keep = pd.concat([keep, next_keep], ignore_index=True)

    out = keep.join(subset[metric_cols], on="mr_index")
    # only keep those that had species modeled
    out = out.loc[out.total >= 0].drop(columns=["mr_index"]).reset_index(drop=True)
    out["HUC2"] = huc2
    if merged is None:
        merged = out
    else:
        merged = pd.concat([merged, out], ignore_index=True)

    total_mr = subset.loc[subset.total >= 0].mr_length.sum() / 1000
    total_hr = flowlines.loc[flowlines.index.isin(out.NHDPlusID.values), "length"].sum() / 1000

    print(
        f"Extracted {total_hr:,.0f} km of high resolution compared to {total_mr:,.0f} km of medium resolution (limited to areas that had species modeled)"
    )

merged.to_feather(out_dir / "usgs_fish_species_richness_flowlines.feather")


out = out.rename(
    columns={
        "total": "total_fish_richness",
        "migratory": "migratory_fish_richness",
        "diadromous": "diadromous_fish_richness",
        "sgcn": "sgcn_fish_richness",
    }
)
