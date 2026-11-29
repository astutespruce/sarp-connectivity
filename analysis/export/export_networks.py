from pathlib import Path

import geopandas as gp
import pandas as pd
from pyogrio import write_dataframe

from analysis.lib.geometry.lines import merge_lines
from analysis.lib.io import read_feathers

src_dir = Path("data/networks")
out_dir = Path("/tmp/sarp")
out_dir.mkdir(exist_ok=True, parents=True)


# full network scenarios are: "dams", "combined_barriers", "largefish_barriers", "smallfish_barriers", "road_crossings"
scenario = "combined_barriers"

mainstem = False
# ext = "fgb"
# driver = "FlatGeobuf"
ext = "gdb"
driver = "OpenFileGDB"


layer_options = {"TARGET_ARCGIS_VERSION": "ARCGIS_PRO_3_2_OR_LATER"} if driver == "OpenFileGDB" else None

scenario_suffix = "_mainstem" if mainstem else ""

groups_df = pd.read_feather(src_dir / "connected_huc2s.feather")

export_hucs = {
    # "01",
    # "02",
    #     "03",
    # "04",
    #     "05",
    #     "06",
    "07",
    "08",
    #     # "09",
    "10",
    "11",
    "12",
    "13",
    "14",
    "15",
    "16",
    "17",
    "18",
    "19",
    #     "21",
}

# # FIXME: remove
groups_df = groups_df.loc[groups_df.HUC2.isin(export_hucs)]


floodplains = (
    pd.read_feather(
        "data/floodplains/floodplain_stats.feather",
        columns=["NHDPlusID", "nat_floodplain_km2", "floodplain_km2"],
    )
    .set_index("NHDPlusID")
    .rename(columns={"nat_floodplain_km2": "natfldkm2", "floodplain_km2": "fldkm2"})
)
floodplains["natfldpln"] = (100 * floodplains.natfldkm2 / floodplains.fldkm2).astype("float32")

for group in groups_df.groupby("group").HUC2.apply(set).values:
    group = sorted(group)

    networkID_col = f"{scenario}{scenario_suffix}"
    segments = (
        read_feathers(
            [src_dir / "clean" / huc2 / "network_segments.feather" for huc2 in group],
            columns=["lineID", networkID_col],
        )
        .rename(columns={networkID_col: "networkID"})
        .set_index("lineID")
    )
    if mainstem:
        segments = segments.loc[segments.networkID != -1]

    stats = read_feathers(
        [src_dir / "clean" / huc2 / f"{scenario}_network_stats.feather" for huc2 in group],
        columns=[
            "networkID",
            # full functional network miles
            "fn_total_miles",
            "fn_perennial_miles",
            "fn_intermittent_miles",
            "fn_altered_miles",
            "fn_unaltered_miles",
            "fn_perennial_unaltered_miles",
            "fn_free_miles",
            "fn_free_perennial_miles",
            "fn_free_intermittent_miles",
            "fn_free_altered_miles",
            "fn_free_unaltered_miles",
            "fn_free_perennial_unaltered_miles",
            "fn_pct_unaltered",
            "fn_pct_perennial_unaltered",
            "fn_resilient_miles",
            "fn_pct_resilient",
            # "fn_pct_cold",  TEMP: to be updated with new data source
            "fn_natfldpln",
            "fn_sizeclasses",
            "barrier",
            "upstream_barrier_id",
            "upstream_barrier",
            "upstream_barrier_miles",
            "downstream_barrier_id",
            "downstream_barrier",
            "downstream_barrier_miles",
            "has_downstream_invasive_barrier",  # true if upstream of an invasive barrier
            "fn_has_ej_tract",
            "fn_has_ej_tribal",
            # upstream mainstem
            "um_total_miles",
            "um_perennial_miles",
            "um_intermittent_miles",
            "um_altered_miles",
            "um_unaltered_miles",
            "um_perennial_unaltered_miles",
            "um_pct_unaltered",
            "um_max_migratory_fish_richness",
            "um_max_diadromous_fish_richness",
            "um_max_sgcn_fish_richness",
            "um_has_algal_growth",
            "um_has_cause_unknown_impaired_biota",
            "um_has_cause_unknown_fish_kills",
            "um_has_habitat_alterations",
            "um_has_oxygen_depletion",
            "um_has_temperature",
            "um_has_hydrologic_alteration",
            "um_sizeclasses",
            # downstream mainstem
            "dm_total_miles",
            "dm_free_miles",
            "dm_free_perennial_miles",
            "dm_free_intermittent_miles",
            "dm_free_altered_miles",
            "dm_free_unaltered_miles",
            "dm_max_migratory_fish_richness",
            "dm_max_diadromous_fish_richness",
            "dm_max_sgcn_fish_richness",
            "dm_has_algal_growth",
            "dm_has_cause_unknown_impaired_biota",
            "dm_has_cause_unknown_fish_kills",
            "dm_has_habitat_alterations",
            "dm_has_oxygen_depletion",
            "dm_has_temperature",
            "dm_has_hydrologic_alteration",
            # downstream linear network miles (downstream to next barrier / outlet)
            "dl_total_miles",
            "dl_free_miles",
            "dl_free_perennial_miles",
            "dl_free_intermittent_miles",
            "dl_free_altered_miles",
            "dl_free_unaltered_miles",
            "dl_has_ej_tract",
            "dl_has_ej_tribal",
            # downstream linear network to outlet
            "miles_to_outlet",
            "flows_to_ocean",
            "flows_to_great_lakes",
        ],
    ).set_index("networkID")

    # use smaller data types for smaller output files
    length_cols = [c for c in stats.columns if c.endswith("_miles")]
    for col in length_cols:
        stats[col] = stats[col].round(5).astype("float32")

    for col in [c for c in stats.columns if c.startswith("pct_")]:
        stats[col] = stats[col].fillna(0).astype("int8")

    for kind in ["waterfalls", "dams", "small_barriers", "road_crossings"]:
        for count_type in ["fn", "tot", "totd", "cat"]:
            col = f"{count_type}_{kind}"
            if col in stats.columns:
                stats[col] = stats[col].fillna(0).astype("uint32")

    for col in [
        "flows_to_ocean",
        "flows_to_great_lakes",
        "has_downstream_invasive_barrier",
        "dl_has_ej_tract",
        "dl_has_ej_tribal",
    ]:
        if col in stats.columns:
            stats[col] = stats[col].astype("uint8")

    # natural floodplain is missing for several catchments; fill with -1
    for col in ["fn_natfldpln", "fn_sizeclasses", "um_sizeclasses"]:
        stats[col] = stats[col].fillna(-1).astype("int8")

    # create output files by HUC2 based on where the segments occur
    for huc2 in group:
        # FIXME:
        # if huc2 not in export_hucs:
        #     continue

        print(f"Dissolving networks in {huc2}...")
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

        # temporary, not useful
        # other = pd.read_feather(
        #     Path("data/nhd/clean") / huc2 / "flowlines.feather",
        #     columns=[
        #         "lineID",
        #         "Slope",
        #         "MinElev",
        #         "MaxElev",
        #     ],
        # ).set_index("lineID")
        # flowlines = flowlines.join(other)

        flowlines = (
            flowlines.join(segments, how="inner")
            .join(floodplains, on="NHDPlusID")
            .join(stats[["flows_to_ocean", "flows_to_great_lakes", "has_downstream_invasive_barrier"]], on="networkID")
        )

        flowlines["km"] = flowlines["length"] / 1000.0
        flowlines["miles"] = flowlines["length"] * 0.000621371

        flowlines = flowlines.drop(columns=["length"])

        for col in ["natfldpln", "fldkm2", "natfldkm2"]:
            flowlines[col] = flowlines[col].fillna(-1)

        if ext == "gdb":
            # otherwise doesn't encode properly to FGDB
            for col in ["StreamOrder", "FCode", "FType", "intermittent", "altered"]:
                flowlines[col] = flowlines[col].astype("int32")

        ### To export larger flowlines only
        # flowlines = flowlines.loc[
        #     flowlines.sizeclass.isin(["1b", "2", "3a", "3b", "4", "5"])
        # ]
        # flowlines = flowlines.loc[flowlines.sizeclass.isin(["2", "3a", "3b", "4", "5"])]

        ### To export flowline segments
        print(f"Serializing {len(flowlines):,} network segments...")
        write_dataframe(
            flowlines,
            out_dir / f"region{huc2}_{scenario}{scenario_suffix}_network_segments.{ext}",
            driver=driver,
            layer_options=layer_options,
        )

        ### To export dissolved networks
        networks = (
            merge_lines(flowlines[["networkID", "geometry"]], by=["networkID"])
            .set_index("networkID")
            .join(stats, how="inner")
            .reset_index()
            .sort_values(by="networkID")
        )

        # ### To export by plotting symbol
        # networks = (
        #     merge_lines(flowlines, by=["networkID", "altered", "intermittent"])
        #     .set_index("networkID")
        #     .join(stats, how="inner")
        #     .reset_index()
        #     .sort_values(by="networkID")
        # )

        # # Set plotting symbol
        # networks["symbol"] = "normal"
        # networks.loc[networks.altered, "symbol"] = "altered"
        # # currently overrides altered since both come from NHD (mutually exclusive in source data)
        # networks.loc[networks.intermittent, "symbol"] = "intermittent"
        # networks.loc[
        #     networks.intermittent & networks.altered, "symbol"
        # ] = "altered_intermittent"

        # NOTE: this breaks when networks have a very large number of segments dissolved together into a multilinestring
        # (in the millions) and simply won't be displayed in QGIS

        print(f"Serializing {len(networks):,} dissolved networks...")
        write_dataframe(
            networks,
            out_dir / f"region{huc2}_{scenario}{scenario_suffix}_networks.{ext}",
            driver=driver,
            layer_options=layer_options,
        )


################################################################################
### Field descriptions
################################################################################


# ### Dissolved networks: region<region>_combined_barriers_networks.gdb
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


# ### Network segments: region<region>_combined_barriers_network_segments.gdb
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
# upstream_barrier_id: nearest upstream barrier ID (internal ID, not SARPID), if any
# upstream_barrier: nearest upstream barrier type, if any
# upstream_barrier_miles: distance to nearest upstream barrier, if any
# downstream_barrier_id: downstream barrier ID (internal ID, not SARPID), if any
# downstream_barrier: downstream barrier type, if any
# downstream_barrier_miles: distance to downstream barrier, if any
# has_downstream_invasive_barrier: true (1) if there is a barrier in the downstream network(s) that is identified as an invasive barrier
# fn_has_ej_tract: true (1) if the upstream functional network overlaps with an environmental justice tract
# fn_has_ej_tribal: true (1) if the upstream functional network overlaps with an environmental justice tribal area
# um_total_miles: total upstream mainstem network miles
# um_perennial_miles: total upstream network perennial miles
# um_intermittent_miles: total upstream network intermittent miles
# um_altered_miles: total upstream altered miles
# um_unaltered_miles: total upstream unaltered miles
# um_perennial_unaltered_miles: total upstream unaltered perennial miles
# um_pct_unaltered: percent of upstream miles that are unaltered
# um_has_algal_growth: true (1) if
# um_has_cause_unknown_impaired_biota:
# um_has_cause_unknown_fish_kills:
# um_has_habitat_alterations:
# um_has_oxygen_depletion:
# um_has_temperature:
# um_has_hydrologic_alteration:
# um_sizeclasses:
# dm_total_miles:
# dm_free_miles:
# dm_free_perennial_miles:
# dm_free_intermittent_miles:
# dm_free_altered_miles:
# dm_free_unaltered_miles:
# dm_has_algal_growth:
# dm_has_cause_unknown_impaired_biota:
# dm_has_cause_unknown_fish_kills:
# dm_has_habitat_alterations:
# dm_has_oxygen_depletion:
# dm_has_temperature:
# dm_has_hydrologic_alteration:
# dl_total_miles:
# dl_free_miles:
# dl_free_perennial_miles:
# dl_free_intermittent_miles:
# dl_free_altered_miles:
# dl_free_unaltered_miles:
# dl_has_ej_tract:
# dl_has_ej_tribal:
# flows_to_ocean: true if the network ultimately flows to the ocean, including via downstream networks.  NOTE: this is incomplete for networks that flow into Canada!
# flows_to_great_lakes: true if network ultimately flows into the great lakes
