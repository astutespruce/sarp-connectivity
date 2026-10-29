from pathlib import Path

import geopandas as gp
import pandas as pd
from pyogrio import write_dataframe

from analysis.lib.geometry.lines import merge_lines
from analysis.lib.io import read_feathers

src_dir = Path("data/networks")
out_dir = Path("/tmp/sarp")
out_dir.mkdir(exist_ok=True)

scenario = "combined_barriers"  # "dams", "combined_barriers", "largefish_barriers", "smallfish_barriers", "artificial_barriers"
suffix = ""
ext = "gdb"
driver = "OpenFileGDB"
layer_options = {"TARGET_ARCGIS_VERSION": "ARCGIS_PRO_3_2_OR_LATER"} if driver == "OpenFileGDB" else None

out_huc2s = ["07", "08", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19"]


groups_df = pd.read_feather(src_dir / "connected_huc2s.feather")

# to filter for groups that contain particular HUC2s:
# groups_df = groups_df.loc[groups_df.group.isin(groups_df.loc[groups_df.HUC2.isin(out_huc2s)].group)]
# to filter just for those HUC2s
groups_df = groups_df.loc[groups_df.HUC2.isin(out_huc2s)]

huc2_groups = groups_df.groupby("group").HUC2.unique().apply(sorted).to_dict().values()


floodplains = (
    pd.read_feather(
        "data/floodplains/floodplain_stats.feather",
        columns=["NHDPlusID", "nat_floodplain_km2", "floodplain_km2"],
    )
    .set_index("NHDPlusID")
    .rename(columns={"nat_floodplain_km2": "natfldkm2", "floodplain_km2": "fldkm2"})
)
floodplains["natfldpln"] = (100 * floodplains.natfldkm2 / floodplains.fldkm2).astype("float32")

for group in huc2_groups:
    segments = (
        read_feathers(
            [src_dir / "clean" / huc2 / "network_segments.feather" for huc2 in group],
            columns=["lineID", scenario],
        )
        .rename(columns={scenario: "networkID"})
        .set_index("lineID")
    )

    stats = read_feathers(
        [src_dir / "clean" / huc2 / f"{scenario}_network_stats.feather" for huc2 in group],
        columns=[
            "networkID",
            "fn_total_miles",
            "fn_perennial_miles",
            "fn_intermittent_miles",
            "fn_altered_miles",
            "fn_unaltered_miles",
            "fn_perennial_unaltered_miles",
            "fn_resilient_miles",
            # "fn_cold_miles",  TEMP: to be updated with new data source
            "fn_free_miles",
            "fn_free_perennial_miles",
            "fn_free_intermittent_miles",
            "fn_free_altered_miles",
            "fn_free_unaltered_miles",
            "fn_free_perennial_unaltered_miles",
            "fn_free_resilient_miles",
            # "fn_free_cold_miles",  TEMP: to be updated with new data source
            "fn_pct_unaltered",
            "fn_pct_perennial_unaltered",
            "fn_pct_resilient",
            # "pct_cold",  TEMP: to be updated with new data source
            "fn_natfldpln",
            "fn_sizeclasses",
            "barrier",
            "flows_to_ocean",
            "flows_to_great_lakes",
            "miles_to_outlet",
        ],
    ).set_index("networkID")

    # use smaller data types for smaller output files
    length_cols = [c for c in stats.columns if c.endswith("_miles")]
    for col in length_cols:
        stats[col] = stats[col].round(5).astype("float32")

    for col in [c for c in stats.columns if c.startswith("pct_")]:
        stats[col] = stats[col].fillna(0).astype("int8")

    # natural floodplain is missing for several catchments; fill with -1
    for col in ["fn_natfldpln", "fn_sizeclasses"]:
        stats[col] = stats[col].fillna(-1).astype("int8")

    # create output files by HUC2 based on where the segments occur
    for huc2 in group:
        print(f"Processing {huc2}")

        flowlines = gp.read_feather(
            src_dir / "raw" / huc2 / "flowlines.feather",
            columns=[
                "lineID",
                "geometry",
                "length",
                "intermittent",
                "altered",
                "waterbody",
                "sizeclass",
                "StreamOrder",
                "NHDPlusID",
                "FCode",
                "FType",
                "TotDASqKm",
            ],
        ).set_index("lineID")

        # otherwise doesn't encode properly to FGDB
        for col in ["StreamOrder", "FCode", "FType", "intermittent", "altered"]:
            flowlines[col] = flowlines[col].astype("int32")

        flowlines = (
            flowlines.join(segments)
            .join(floodplains, on="NHDPlusID")
            .join(stats[["fn_sizeclasses", "flows_to_ocean", "flows_to_great_lakes"]], on="networkID")
        )

        flowlines["km"] = flowlines["length"] / 1000.0
        flowlines["miles"] = flowlines["length"] * 0.000621371

        flowlines = flowlines.drop(columns=["length"])

        for col in ["natfldpln", "fldkm2", "natfldkm2"]:
            flowlines[col] = flowlines[col].fillna(-1)

        # serialize raw segments
        print("Serializing undissolved networks...")
        write_dataframe(
            flowlines.reset_index(),
            out_dir / f"region{huc2}_{scenario}_segments.{ext}",
            driver=driver,
            layer_options=layer_options,
        )

        # # aggregate to multilinestrings by combinations of networkID
        # print("Dissolving networks...")
        networks = (
            merge_lines(flowlines[["networkID", "geometry"]], by=["networkID"])
            .set_index("networkID")
            .join(stats, how="inner")
            .reset_index()
        )

        print("Serializing dissolved networks...")
        write_dataframe(
            networks,
            out_dir / f"region{huc2}_{scenario}_networks.{ext}",
            driver=driver,
            layer_options=layer_options,
        )


################################################################################
### Field descriptions
################################################################################


# ### Network segments: region<region>_combined_barriers_segments.gdb
# networkID: network unique ID; it may be present in multiple NHD regions; joins to upNetID in dams to get functional upstream, or downNetID to get the functional network below that barrier
# NHDPlusID: identifier from NHD High Resolution
# FCode: NHD High Resolution FCode
# FType: NHD High Resolution FType
# TotDASqKm: NHD High Resolution Total Drainage Area (km2)
# intermittent: true (1) if identified by NHD has intermittent or ephemeral
# altered: true (1) if identified by NHD or NWI as an altered type
# waterbody: true (1) if within a waterbody
# sizeclass: TNC size class assigned based on drainage area (see classes at https://tool.aquaticbarriers.org/methods/complexity/)
# StreamOrder: NHD modified Strahler stream order
# natfldkm2: total area of natural landcover types in the floodplain in km2
# fldkm2: area of the natural floodplain in km2
# natfldpln: percent of the floodplain in natural landcover
# flows_to_ocean: true (1) if the network ultimately flows to the ocean, including via downstream networks.  NOTE: this is incomplete for networks that flow into Canada!
# flows_to_great_lakes: true (1) if network ultimately flows into the great lakes
# has_downstream_invasive_barrier: true (1) if there is a barrier in the downstream network(s) that is identified as an invasive barrier
# km: length of the segment in kilometers
# miles: length of the segment in miles


# ### Dissolved networks: region<region>_combined_barriers_networks.gdb
# networkID: network unique ID; it may be present in multiple NHD regions; joins to upNetID in dams to get functional upstream, or downNetID to get the functional network below that barrier
# fn_total_miles: functional network total miles
# fn_perennial_miles: functional network perennial miles according to NHD
# fn_intermittent_miles: functional network intermittent miles according to NHD
# fn_altered_miles: functional network altered miles according to NHD and NWI
# fn_unaltered_miles: functional network unaltered miles according to NHD and NWI
# fn_perennial_unaltered_miles: functional network perennial unaltered miles according to NHD and NWI
# fn_resilient_miles: functional network miles within watersheds identified by The Nature Conservancy with slightly above average or greater freshwater resilience (v0.44)
# fn_free_miles: functional network free-flowing miles, which is total miles minus any that are within altered waterbodies and impoundments
# fn_free_perennial_miles: functional network free-flowing perennial miles
# fn_free_intermittent_miles: functional network free-flowing intermittent miles
# fn_free_altered_miles: functional network free-flowing altered miles
# fn_free_unaltered_miles: functional network free-flowing unaltered miles
# fn_free_perennial_unaltered_miles: functional network free-flowing perennial unaltered miles
# fn_free_resilient_miles: functional network free-flowing miles within watersheds identified by The Nature Conservancy with slightly above average or greater freshwater resilience (v0.44)
# fn_pct_unaltered: percent of functional network that is unaltered
# fn_pct_perennial_unaltered: percent of perennial miles in functional network that are unaltered
# fn_pct_resilient: percent of functional network within watersheds identified by The Nature Conservancy with slightly above average or greater freshwater resilience (v0.44)
# fn_natfldpln: percent of functional network floodplain that is within natural landcover classes
# fn_sizeclasses: number of unique size classes present in functional network
# barrier: type of barrier at the root of the network; will be dam, waterfall, or blank if no barrier associated with root of the network
# flows_to_ocean: true if the network ultimately flows to the ocean, including via downstream networks.  NOTE: this is incomplete for networks that flow into Canada!
# flows_to_great_lakes: true if network ultimately flows into the Great Lakes
# miles_to_outlet: miles downstream from the network to the ocean, Great Lakes, or downstream-most termination of the network
