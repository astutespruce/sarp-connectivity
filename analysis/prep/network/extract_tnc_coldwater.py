import warnings
from pathlib import Path

import geopandas as gp
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import shapely
from pyarrow.dataset import dataset
from pyogrio import read_dataframe

from analysis.constants import CRS
from analysis.lib.geometry.lines import merge_lines

warnings.filterwarnings("ignore", message=f".*MultiLineString.*")

SELECTION_TOLERANCE = 50  # meters; used to select flowlines that are near coldwater segments
ENDPOINT_TOLERANCE = 1  # meters; used to determine if endpoints are on coldwater segments
MIN_LINE_LENGTH = 10  # meters
# required amount of overlap required beween flowline and buffer around coldwater segments
MIN_OVERLAP_RATIO = 0.65  # proportion
MAX_LINE_DIFF = 1000  # meters
MAX_ENDPOINT_DIFF = 1000  # meters


data_dir = Path("data")
nhd_dir = data_dir / "nhd/raw"
working_dir = data_dir / "tnc_coldwater"
out_dir = working_dir / "derived"
out_dir.mkdir(exist_ok=True)

huc2_df = gp.read_feather(data_dir / "boundaries/huc2.feather", columns=["HUC2", "geometry"])
huc2s = huc2_df.HUC2.sort_values().values
huc4_df = gp.read_feather(data_dir / "boundaries/huc4.feather", columns=["geometry", "HUC4", "HUC2"])

flowline_cols = [
    "geometry",
    "NHDPlusID",
    "ReachCode",
    "GNIS_Name",
    "HUC4",
    "length",
    "loop",
    "offnetwork",
    "FType",
    "FCode",
]


################################################################################
### Extract mean summer stream temperature attributed to NHD med res (StreamCat)
################################################################################
# extract Coldest and Cold categories
df = read_dataframe(
    working_dir / "NHD_flowlines_MSST2014.gdb",
    columns=["CLTP", "COMID", "REACHCODE"],
    where="CLTP in ('TP1', 'TP2')",
    use_arrow=True,
)
df["geometry"] = shapely.force_2d(df.geometry.values)
df = df.to_crs(CRS)

# merge up to reach code level
df = merge_lines(df.explode(ignore_index=True), by="REACHCODE").set_index("REACHCODE")
df["mr_length"] = shapely.length(df.geometry.values)

df["HUC2"] = df.index.str[:2]
huc2s_present = sorted(df.HUC2.unique())

################################################################################
### Load flowlines by HUC4 within each HUC2
# NOTE: this helps avoid reading too much data since the cold areas do not cover
# full HUC2
################################################################################
merged = None

for huc2 in huc2s_present:
    print(f"\nLoading flowlines and joins for {huc2}")

    subset = df.loc[df.HUC2 == huc2].copy()
    tmp = huc4_df.loc[huc4_df.HUC2 == huc2].reset_index()
    ix = shapely.STRtree(subset.geometry.values).query(tmp.geometry.values, predicate="intersects")[0]
    huc4s = sorted(tmp.HUC4.take(ix).unique())

    filter = pc.is_in(pc.field("HUC4"), pa.array(huc4s)) if len(huc4s) < len(tmp) else None

    flowlines = (
        dataset(nhd_dir / huc2 / "flowlines.feather", format="feather")
        .to_table(filter=filter, columns=flowline_cols)
        .filter(pc.field("offnetwork") == False)
    )
    flowlines = gp.GeoDataFrame(
        flowlines.select([c for c in flowlines.column_names if c not in {"geometry", "offnetwork"}]).to_pandas(),
        geometry=shapely.from_wkb(flowlines.column("geometry")),
        crs=CRS,
    ).set_index("NHDPlusID")

    # mark intermittent flowlines
    flowlines["intermittent"] = flowlines.FCode.isin([46003, 46007])

    # mark canals; these require higher confidence of overlap since they may spatially
    # interact with coldwater flowlines but may not be coldwater themselves
    # include those with canal in the name since many are not marked via FType
    flowlines["canal"] = (flowlines.FType == 336) | (flowlines.GNIS_Name.fillna("").str.lower().str.contains(" canal"))
    canal_ids = flowlines.loc[flowlines.canal].index.values

    joins = pd.read_feather(
        nhd_dir / huc2 / "flowline_joins.feather",
        columns=["upstream", "downstream", "loop", "marine"],
    )
    joins = joins.loc[
        joins.upstream.isin(flowlines.index.values) | joins.downstream.isin(flowlines.index.values)
    ].reset_index(drop=True)

    ################################################################################
    ### Select NHD HR flowlines by NHD medium resolution reach code
    ################################################################################
    # NOTE: only some parts of a reach were considered coldwater, so we compare
    # lengths after joining
    reaches = flowlines.loc[flowlines.ReachCode.isin(subset.index.unique())]
    by_reach = (
        merge_lines(reaches, by="ReachCode")
        .join(
            df[["geometry", "mr_length"]].rename(columns={"geometry": "mr_line"}),
            on="ReachCode",
        )
        .explode(ignore_index=True)
    )
    by_reach["hr_length"] = shapely.length(by_reach.geometry.values)

    # # DEBUG:
    # write_dataframe(by_reach.drop(columns=['geometry']).set_geometry('mr_line'), "/tmp/mr_reaches.fgb")
    # write_dataframe(by_reach.drop(columns=['mr_line']), "/tmp/hr_reaches.fgb")

    by_reach["endpoint_dist"] = shapely.distance(
        shapely.get_point(by_reach.geometry.values, 0), by_reach.mr_line.values
    )
    by_reach["length_diff"] = np.abs(by_reach.hr_length.values - by_reach.mr_length.values) / by_reach[
        ["mr_length", "hr_length"]
    ].max(axis=1)

    # keep them if their lengths are 75% similar and endpoint is within MAX_LINE_DIFF
    ix = (by_reach.length_diff < 0.75) & (by_reach.endpoint_dist < MAX_LINE_DIFF)

    keep_reaches = reaches.loc[reaches.ReachCode.isin(by_reach.loc[ix].ReachCode.unique()) & (~reaches.canal)].join(
        by_reach.set_index("ReachCode").mr_line, on="ReachCode"
    )
    keep_reaches["upstream_endpoint_dist"] = shapely.distance(
        shapely.get_point(keep_reaches.geometry.values, 0),
        keep_reaches.mr_line.values,
    )
    keep_reaches["downstream_endpoint_dist"] = shapely.distance(
        shapely.get_point(keep_reaches.geometry.values, -1),
        keep_reaches.mr_line.values,
    )

    # drop any of these segments if upstream point is not near coldwater; this helps limit overshoots
    keep_line_ids = (
        keep_reaches.loc[
            (keep_reaches.downstream_endpoint_dist < MAX_ENDPOINT_DIFF)
            & (keep_reaches.upstream_endpoint_dist < MAX_ENDPOINT_DIFF)
            & (
                ~(
                    keep_reaches.intermittent
                    & ((keep_reaches.downstream_endpoint_dist > 250) | (keep_reaches.upstream_endpoint_dist > 250))
                )
            )
        ]
        .index.unique()
        .values
    )

    print(f"selected {len(keep_line_ids):,} NHD flowlines that line up with coldwater linework by NHD ReachCode")

    remaining_flowlines = flowlines.loc[~flowlines.index.isin(keep_line_ids)].copy()

    ################################################################################
    ### Associate with NHD flowlines by proximity
    ################################################################################
    subset["buf"] = shapely.buffer(subset.geometry.values, SELECTION_TOLERANCE, cap_style="flat")

    # add upstream / downstream points
    remaining_flowlines["nhd_upstream_pt"] = shapely.get_point(remaining_flowlines.geometry.values, 0)
    remaining_flowlines["nhd_downstream_pt"] = shapely.get_point(remaining_flowlines.geometry.values, -1)

    # extract flowlines within SELECTION_TOLERANCE of coldwater lines
    # WARNING: this will include many flowlines that we should not keep
    left, right = shapely.STRtree(remaining_flowlines.geometry.values).query(subset.buf.values, predicate="intersects")
    pairs = (
        pd.DataFrame(
            {
                "NHDPlusID": remaining_flowlines.index.values.take(right),
                "ReachCode": subset.index.values.take(left),
            }
        )
        .join(
            remaining_flowlines[
                [
                    "geometry",
                    "length",
                    "canal",
                    "loop",
                    "nhd_upstream_pt",
                    "nhd_downstream_pt",
                ]
            ].rename(columns={"geometry": "nhd_line"}),
            on="NHDPlusID",
        )
        .join(
            subset[["geometry", "buf"]].rename(columns={"geometry": "coldwater_line", "buf": "coldwater_buf"}),
            on="ReachCode",
        )
    )

    # keep any NHD flowlines where both endpoints are in habitat and discard from
    # further processing
    pairs["has_upstream"] = shapely.dwithin(pairs.nhd_upstream_pt, pairs.coldwater_line.values, ENDPOINT_TOLERANCE)
    pairs["has_downstream"] = shapely.dwithin(pairs.nhd_downstream_pt, pairs.coldwater_line.values, ENDPOINT_TOLERANCE)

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
    keep_ids = tmp.loc[tmp.has_upstream & tmp.has_downstream & (~tmp.canal) & (~tmp.loop)].index.unique()

    keep_line_ids = np.unique(np.concatenate([keep_line_ids, keep_ids]))
    pairs = pairs.loc[~pairs.NHDPlusID.isin(keep_line_ids)].copy()
    print(f"keeping {len(keep_ids):,} NHD lines with endpoints that completely overlap coldwater")

    # keep any flowlines that are sufficiently covered by buffer of habitat line and drop
    # them from further analysis and drop any where the overlap is too short
    pairs["overlap"] = shapely.length(shapely.intersection(pairs.nhd_line.values, pairs.coldwater_buf.values))
    pairs["overlap_ratio"] = pairs.overlap / pairs["length"]

    # keep any where there is a high degree of overlap across all coldwater lines
    total_overlap = pairs.groupby("NHDPlusID").agg({"overlap": "sum", "length": "first", "canal": "first"})
    total_overlap["overlap_ratio"] = total_overlap.overlap / total_overlap.length

    drop_ids = total_overlap.loc[total_overlap.overlap < MIN_LINE_LENGTH].index.unique().values
    print(f"dropping {len(drop_ids):,} NHD lines that barely overlap coldwater")

    # identify flowlines with a large amount of overlap and a small total difference
    keep_ids = np.setdiff1d(
        total_overlap.loc[
            ((total_overlap.overlap_ratio >= MIN_OVERLAP_RATIO) & (total_overlap.length - total_overlap.overlap < 500))
        ].index.unique(),
        drop_ids,
    )

    # filter out short segments with upstreams that are not in keep_ids; these
    # are short root points of incoming tribs that are not themselves included
    potential_fragments = pd.Series(
        total_overlap.loc[
            (total_overlap.overlap_ratio >= MIN_OVERLAP_RATIO) & (total_overlap.length < 3 * SELECTION_TOLERANCE)
        ].index.unique()
    )

    # do this iteratively in case we leave fragments after removing ones upstream of them
    # this gets small enough after 10 iterations
    for i in range(10):
        potential_keep = np.unique(np.concatenate([keep_line_ids, keep_ids]))
        keep_fragments = joins.loc[
            joins.downstream.isin(potential_fragments.values) & joins.upstream.isin(potential_keep)
        ].downstream.unique()
        drop_fragments = potential_fragments.loc[~potential_fragments.isin(keep_fragments)].values

        if len(drop_fragments) == 0:
            break

        keep_ids = np.setdiff1d(keep_ids, drop_fragments)
        potential_fragments = pd.Series(np.setdiff1d(potential_fragments, drop_fragments))

    keep_line_ids = np.unique(np.concatenate([keep_line_ids, keep_ids]))
    pairs = pairs.loc[~(pairs.NHDPlusID.isin(np.unique(np.concatenate([keep_line_ids, drop_ids]))))].reset_index()
    print(f"keeping {len(keep_ids):,} NHD lines that mostly overlap habitat")

    print(
        f"coldwater (medium resolution): {shapely.length(subset.geometry.values).sum() / 1000:,.1f} km; "
        f"extracted {flowlines.loc[flowlines.index.isin(keep_line_ids), ['length']].values.sum() / 1000:,.1f} km from NHD"
    )

    # DEBUG:
    # write_dataframe(
    #     flowlines.loc[flowlines.index.isin(keep_line_ids)]
    #     .join(total_overlap[["overlap", "overlap_ratio"]])
    #     .reset_index(),
    #     f"/tmp/region_{huc2}_coldwater_high_overlap_keep_lines.fgb",
    # )

    tmp = pd.DataFrame({"NHDPlusID": keep_line_ids})
    tmp["HUC2"] = huc2
    if merged is None:
        merged = tmp
    else:
        merged = pd.concat([merged, tmp], ignore_index=True)

out = merged.drop_duplicates().reset_index(drop=True)
print(f"Extracted {len(out):,} coldwater lines")


out.to_feather(out_dir / "tnc_coldwater_flowlines.feather")
