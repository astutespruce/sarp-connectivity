from io import BytesIO
from pathlib import Path
from time import time
from zipfile import ZIP_DEFLATED, ZipFile

import geopandas as gp
import numpy as np
import pandas as pd
from pyarrow.csv import write_csv
from pyarrow.dataset import dataset

from analysis.constants import NETWORK_TYPES, SEVERITY_TO_PASSABILITY, STATES
from analysis.lib.util import append, get_signed_dtype
from analysis.rank.lib.metrics import (
    classify_annual_flow,
    classify_cost,
    classify_migratory_species_richness,
    classify_sgcn_species_richness,
    classify_spps,
    classify_streamorder,
)
from analysis.rank.lib.networks import get_network_results, get_removed_network_results
from api.constants import (
    COMBINED_API_FIELDS,
    COMBINED_EXPORT_FIELDS,
    CUSTOM_TIER_FIELDS,
    DAM_API_FIELDS,
    DAM_EXPORT_FIELDS,
    GENERAL_API_FIELDS1,
    ROAD_CROSSING_API_FIELDS,
    ROAD_CROSSING_EXPORT_FIELDS,
    SB_API_FIELDS,
    SB_EXPORT_FIELDS,
    UNIT_FIELDS,
    WF_API_FIELDS,
    verify_domains,
)
from api.lib.domains import unpack_domains
from api.metadata import get_readme, get_terms
from api.settings import LOGO_PATH

# NOTE: these are included in the API outputs for use in export_barriers.py but are NOT included in the API response or download!
PRIORITY_FIELDS = ["ActiveList", "KeepOnActiveList"]

EXPORT_FIELDS = {
    "dams": DAM_EXPORT_FIELDS,
    "small_barriers": SB_EXPORT_FIELDS,
    "combined_barriers": COMBINED_EXPORT_FIELDS,
    "largefish_barriers": COMBINED_EXPORT_FIELDS,
    "smallfish_barriers": COMBINED_EXPORT_FIELDS,
    "road_crossings": ROAD_CROSSING_EXPORT_FIELDS,
}


# NOTE: no need to aggregate stats for full / dams-only networks
network_types = [t for t in NETWORK_TYPES if t not in {"full", "dams_only", "artificial_barriers"}]

start = time()

data_dir = Path("data")
barriers_dir = data_dir / "barriers/master"
results_dir = data_dir / "barriers/networks"
results_dir.mkdir(exist_ok=True, parents=True)
zip_dir = data_dir / "api/downloads"
zip_dir.mkdir(exist_ok=True, parents=True)
tmp_dir = Path("/tmp/sarp/api")
tmp_dir.mkdir(exist_ok=True)


# columns for removed dams API public endpoint
removed_dam_cols = (
    GENERAL_API_FIELDS1
    + [
        "NIDID",
        "YearCompleted",
        "YearRemoved",
        "Height",
        "Construction",
        "Purpose",
    ]
    + UNIT_FIELDS
    + ["duplicate"]
)

rename_cols = {
    "snapped": "Snapped",
    "excluded": "Excluded",
    "removed": "Removed",
    "planned_project": "PlannedProject",
    "is_estimated": "Estimated",
    "invasive": "Invasive",
    "unranked": "Unranked",
    "loop": "OnLoop",
    "sizeclass": "StreamSizeClass",
}


#######################################################################################
### Read dams and associated networks
print("Reading dams and networks")
dams = gp.read_feather(barriers_dir / "dams.feather").set_index("id").rename(columns=rename_cols)

# cast NHDPlusID to float64 to get around ArcGIS issue reading int64 CSV columns
dams["NHDPlusID"] = dams.NHDPlusID.astype("float64")

dams["in_network_type"] = dams.primary_network

# add stream order and species classes for filtering
dams["StreamOrderClass"] = classify_streamorder(dams.StreamOrder)
for col in ["TESpp", "StateSGCNSpp", "RegionalSGCNSpp"]:
    dams[f"{col}Class"] = classify_spps(dams[col])

dams["MigratoryFishRichnessClass"] = classify_migratory_species_richness(dams.MigratoryFishRichness.fillna(-1))
dams["SGCNFishRichnessClass"] = classify_sgcn_species_richness(dams.SGCNFishRichness.fillna(-1))

dams["CostClass"] = classify_cost(dams.CostMean.fillna(-1))
dams["AnnualFlowClass"] = classify_annual_flow(dams.AnnualFlow)
dams["FatalityClass"] = (dams.Fatality > 0).fillna(0).astype("uint8")

dams["CriticalHabitatClass"] = np.uint8(0)
dams.loc[dams.CriticalHabitat.notnull(), "CriticalHabitatClass"] = np.uint8(1)
dams["CriticalHabitat"] = dams.CriticalHabitat.fillna("")

# export removed dams for separate API endpoint
# NOTE: these don't have network stats for removed dams
removed_dams = pd.DataFrame(dams.loc[dams.Removed, removed_dam_cols].reset_index())
for col in [
    "StreamSizeClass",
    "HUC2",
    "HUC6",
    "HUC8",
    "HUC10",
    "State",
    "County",
    "CongressionalDistrict",
    "Township",
    "StateWRA",
]:
    removed_dams[col] = removed_dams[col].astype("category")
removed_dams.to_feather(tmp_dir / "removed_dams.feather")

# Drop all dropped / duplicate dams from API / tiles
# NOTE: excluded ones are retained but don't have networks; ones on loops are
# retained but also don't have networks
dams = dams.loc[~(dams.dropped | dams.duplicate)].copy()

nonremoved_dam_networks = get_network_results(dams.loc[~dams.Removed], "dams", state_ranks=True, huc8_ranks=True)

# cast so that this gets correctly split out as -1/0/1 values
nonremoved_dam_networks["InvasiveNetwork"] = nonremoved_dam_networks.InvasiveNetwork.fillna(-1).astype("int8")

# NOTE: removed dam networks do not have all fields present or set
removed_dam_networks = get_removed_network_results(dams.loc[dams.Removed], "dams")

dam_networks = pd.concat(
    [nonremoved_dam_networks.reset_index(), removed_dam_networks.reset_index()],
    ignore_index=True,
).set_index("id")

dams = dams.join(dam_networks)

for col in ["HasNetwork", "Ranked"]:
    dams[col] = dams[col].fillna(0).astype("bool")

# backfill missing values with 0 for classes and -1 for other network metrics
for col in nonremoved_dam_networks.columns:
    if dams[col].dtype == bool:
        continue

    orig_dtype = nonremoved_dam_networks[col].dtype
    if col.endswith("Class"):
        dams[col] = dams[col].fillna(0).astype(orig_dtype)
    elif orig_dtype.name == "category":
        # blank must already exist as a category in series
        dams[col] = dams[col].fillna("")
    elif orig_dtype == "str":
        dams[col] = dams[col].fillna("")
    else:
        dams[col] = dams[col].fillna(-1).astype(get_signed_dtype(orig_dtype))

# convert some fields back to smaller types
dams["UpstreamHeadwaters"] = dams.UpstreamHeadwaters.astype("int32")


# Convert bool fields to uint8; none of the fields used for filtering can be
# bool because fails on frontend
for col in ["CoastalHUC8", "Wilderness"]:
    dams[col] = dams[col].astype("uint8")


print("Saving dams for tiles and API")
# Save full results for tiles, etc
dams.reset_index().to_feather(results_dir / "dams.feather")

# save for API (no private barriers)
tmp = dams.loc[~dams.Private, DAM_API_FIELDS + PRIORITY_FIELDS].reset_index()

# use categoricals to save space
for col in [
    "Source",
    "StreamSizeClass",
    "FedRegulatoryAgency",
    "Trout",
    "NativeTerritories",
    "MainstemImpairment",
    "MainstemUpstreamImpairment",
    "MainstemDownstreamImpairment",
    "UpstreamBarrier",
    "DownstreamBarrier",
    "FishHabitatPartnership",
    "DisadvantagedCommunity",
    "SalmonidESU",
    "COUNTYFIPS",
    "Basin",
    "Subbasin",
    "HUC2",
    "HUC6",
    "HUC8",
    "HUC10",
    "State",
    "County",
    "CongressionalDistrict",
    "StateWRA",
    "CriticalHabitat",
    "MainstemUpstreamCriticalHabitat",
    "MainstemDownstreamCriticalHabitat",
]:
    tmp[col] = tmp[col].astype("category")

verify_domains(tmp)
# downcast id to uint32 or it breaks in UI
tmp["id"] = tmp.id.astype("uint32")

# add report URL
tmp["URL"] = "https://tool.aquaticbarriers.org/report/dams/" + tmp.SARPID

# NOTE: we have to drop duplicate SARPIDs because of unique key requirement in DuckDB
tmp.sort_values("SARPID").drop_duplicates(subset="SARPID").reset_index(drop=True).to_feather(tmp_dir / "dams.feather")


#########################################################################################
###
### Read small barriers and associated networks
print("Reading small barriers and networks")
small_barriers = gp.read_feather(barriers_dir / "small_barriers.feather").set_index("id").rename(columns=rename_cols)

small_barriers["NHDPlusID"] = small_barriers.NHDPlusID.astype("float64")

small_barriers["in_network_type"] = small_barriers.primary_network
small_barriers = small_barriers.loc[~(small_barriers.dropped | small_barriers.duplicate)].copy()

# add stream order and species classes for filtering
small_barriers["StreamOrderClass"] = classify_streamorder(small_barriers.StreamOrder)
for col in ["TESpp", "StateSGCNSpp", "RegionalSGCNSpp"]:
    small_barriers[f"{col}Class"] = classify_spps(small_barriers[col])

small_barriers["MigratoryFishRichnessClass"] = classify_migratory_species_richness(
    small_barriers.MigratoryFishRichness.fillna(-1)
)
small_barriers["SGCNFishRichnessClass"] = classify_sgcn_species_richness(small_barriers.SGCNFishRichness.fillna(-1))

small_barriers["AnnualFlowClass"] = classify_annual_flow(small_barriers.AnnualFlow)

small_barriers["CriticalHabitatClass"] = np.uint8(0)
small_barriers.loc[small_barriers.CriticalHabitat.notnull(), "CriticalHabitatClass"] = np.uint8(1)
small_barriers["CriticalHabitat"] = small_barriers.CriticalHabitat.fillna("")

# NOTE: not calculating state ranks, per guidance from SARP
# (not enough barriers to have appropriate ranks)
nonremoved_small_barrier_networks = get_network_results(
    small_barriers.loc[~small_barriers.Removed], "combined_barriers", state_ranks=False, huc8_ranks=True
)
# cast so that this gets correctly split out as -1/0/1 values
nonremoved_small_barrier_networks["InvasiveNetwork"] = nonremoved_small_barrier_networks.InvasiveNetwork.fillna(
    -1
).astype("int8")

removed_small_barrier_networks = get_removed_network_results(
    small_barriers.loc[small_barriers.Removed], "combined_barriers"
)

small_barrier_networks = pd.concat(
    [
        nonremoved_small_barrier_networks.reset_index(),
        removed_small_barrier_networks.reset_index(),
    ],
    ignore_index=True,
).set_index("id")


small_barriers = small_barriers.join(small_barrier_networks)
for col in ["HasNetwork", "Ranked"]:
    small_barriers[col] = small_barriers[col].fillna(0).astype("bool")

# backfill missing values with 0 for classes and -1 for other network metrics
for col in nonremoved_small_barrier_networks.columns:
    if small_barriers[col].dtype == bool:
        continue

    orig_dtype = nonremoved_small_barrier_networks[col].dtype
    if col.endswith("Class"):
        small_barriers[col] = small_barriers[col].fillna(0).astype(orig_dtype)
    elif orig_dtype.name == "category" or orig_dtype == "str":
        small_barriers[col] = small_barriers[col].fillna("")
    else:
        small_barriers[col] = small_barriers[col].fillna(-1).astype(get_signed_dtype(orig_dtype))

for col in ["CoastalHUC8", "Wilderness"]:
    small_barriers[col] = small_barriers[col].astype("uint8")

print("Saving small barriers for tiles and API")
# Save full results for tiles, etc
small_barriers.reset_index().to_feather(results_dir / "small_barriers.feather")

# save for API (no private barriers)
tmp = small_barriers.loc[~small_barriers.Private, SB_API_FIELDS + PRIORITY_FIELDS].reset_index()

# use categoricals to save space
for col in [
    "Source",
    "PotentialProject",
    "ProtocolUsed",
    "StreamSizeClass",
    "Trout",
    "NativeTerritories",
    "MainstemUpstreamImpairment",
    "MainstemDownstreamImpairment",
    "UpstreamBarrier",
    "DownstreamBarrier",
    "FishHabitatPartnership",
    "DisadvantagedCommunity",
    "SalmonidESU",
    "COUNTYFIPS",
    "Basin",
    "Subbasin",
    "HUC2",
    "HUC6",
    "HUC8",
    "HUC10",
    "State",
    "County",
    "CongressionalDistrict",
    "StateWRA",
    "CriticalHabitat",
    "MainstemUpstreamCriticalHabitat",
    "MainstemDownstreamCriticalHabitat",
]:
    tmp[col] = tmp[col].astype("category")

verify_domains(tmp)
tmp["id"] = tmp.id.astype("uint32")

# add report URL
tmp["URL"] = "https://tool.aquaticbarriers.org/report/combined_barriers/" + tmp.SARPID

tmp.sort_values("SARPID").drop_duplicates(subset="SARPID").reset_index(drop=True).to_feather(
    tmp_dir / "small_barriers.feather"
)

#########################################################################################
###
### Get combined networks
tier_columns = [c for c in dam_networks.columns if c.endswith("_tier")]
dams = dams.drop(columns=dam_networks.columns.tolist() + tier_columns, errors="ignore")
dams["BarrierType"] = "dams"

small_barriers = small_barriers.drop(
    columns=small_barrier_networks.columns.tolist() + tier_columns,
    errors="ignore",
)
small_barriers["BarrierType"] = "small_barriers"

# convert small barriers BarrierSeverity to Passability before merge
small_barriers["Passability"] = small_barriers.BarrierSeverity.map(SEVERITY_TO_PASSABILITY).astype("uint8")


combined = pd.concat(
    [dams.reset_index(), small_barriers.reset_index()],
    ignore_index=True,
    sort=False,
).set_index("id")

# fill string columns
dt = combined.dtypes
bool_columns = set(c for c in dams.columns if dams.dtypes[c] == "bool").union(
    set(c for c in small_barriers.columns if small_barriers.dtypes[c] == "bool")
)
for col in bool_columns:
    combined[col] = combined[col].fillna(0).astype("bool")

str_columns = [c for c in dt[dt == object].index if c not in bool_columns]
for col in str_columns:
    combined[col] = combined[col].fillna("")

# fill most domain columns with -1 (not applicable)
fill_columns = [
    # dam columns
    "FERCRegulated",
    "StateRegulated",
    "NRCSDam",
    "FedRegulatoryAgencyGroup",
    "WaterRight",
    "Hazard",
    "Construction",
    "Diversion",
    "Feasibility",
    "FeasibilityClass",
    "FishScreen",
    "Height",
    "HeightClass",
    "YearCompletedClass",
    "Length",
    "LowheadDam",
    "Purpose",
    "ScreenType",
    "WaterbodyAcres",
    "WaterbodySizeClass",
    "Width",
    "YearCompleted",
    "Fatality",
    "FatalityClass",
    "LicenseExpirationClass",
    "EmergencyActionPlan",
    "CostClass",  # limited to dams for now
    # small barrier columns
    "Constriction",
    "CrossingType",
    "RoadType",
    "NACC_Score",
    "SE_AOP",
    "BarrierSeverity",
    "Resurveyed",
    "NACCProtocol",
]

dtypes = (
    pd.concat(
        [dams.dtypes.rename("type").reset_index(), small_barriers.dtypes.rename("type").reset_index()],
        ignore_index=True,
    )
    .drop_duplicates("index")
    .set_index("index")["type"]
)
for col in fill_columns:
    orig_dtype = dtypes[col]
    if col.endswith("Class") or col in {"Resurveyed"}:
        combined[col] = combined[col].fillna(0).astype(orig_dtype)
    else:
        combined[col] = combined[col].fillna(-1).astype(get_signed_dtype(orig_dtype))

for col in ["CoastalHUC8", "Wilderness"]:
    combined[col] = combined[col].astype("uint8")


for network_type in ["combined_barriers", "largefish_barriers", "smallfish_barriers"]:
    nonremoved_networks = get_network_results(
        combined.loc[~combined.Removed], network_type=network_type, state_ranks=False, huc8_ranks=True
    )
    # cast so that this gets correctly split out as -1/0/1 values
    nonremoved_networks["InvasiveNetwork"] = nonremoved_networks.InvasiveNetwork.fillna(-1).astype("int8")

    removed_networks = get_removed_network_results(combined.loc[combined.Removed], network_type=network_type)
    networks = pd.concat(
        [nonremoved_networks.reset_index(), removed_networks.reset_index()],
        ignore_index=True,
    ).set_index("id")

    scenario_results = combined.join(networks)
    scenario_results["in_network_type"] = (
        scenario_results.primary_network
        if network_type == "combined_barriers"
        else scenario_results[f"{network_type.split('_')[0]}_network"]
    )

    for col in nonremoved_networks.columns:
        orig_dtype = nonremoved_networks[col].dtype

        if orig_dtype.name == "category" or orig_dtype == "str":
            scenario_results[col] = scenario_results[col].fillna("")

        elif orig_dtype == bool or col.endswith("Class"):
            scenario_results[col] = scenario_results[col].fillna(0).astype(orig_dtype)

        else:
            scenario_results[col] = scenario_results[col].fillna(-1).astype(get_signed_dtype(orig_dtype))

    print(f"Saving {network_type} networks for tiles and API")
    # Save full results for tiles, etc
    scenario_results.reset_index().to_feather(results_dir / f"{network_type}.feather")

    # save for API (no private barriers)
    tmp = scenario_results.loc[~scenario_results.Private, COMBINED_API_FIELDS + PRIORITY_FIELDS].reset_index()
    # use categoricals to save space
    for col in [
        "BarrierType",
        "Source",
        "StreamSizeClass",
        "FedRegulatoryAgency",
        "Trout",
        "NativeTerritories",
        "MainstemUpstreamImpairment",
        "MainstemDownstreamImpairment",
        "UpstreamBarrier",
        "DownstreamBarrier",
        "FishHabitatPartnership",
        "DisadvantagedCommunity",
        "SalmonidESU",
        "COUNTYFIPS",
        "Basin",
        "Subbasin",
        "HUC2",
        "HUC6",
        "HUC8",
        "HUC10",
        "State",
        "County",
        "CongressionalDistrict",
        "StateWRA",
        "CriticalHabitat",
        "MainstemUpstreamCriticalHabitat",
        "MainstemDownstreamCriticalHabitat",
    ]:
        tmp[col] = tmp[col].astype("category")

    verify_domains(tmp)
    tmp["id"] = tmp.id.astype("uint32")

    # add report URL
    tmp["URL"] = f"https://tool.aquaticbarriers.org/report/{network_type}/" + tmp.SARPID

    tmp.sort_values("SARPID").drop_duplicates(subset="SARPID").reset_index(drop=True).to_feather(
        tmp_dir / f"{network_type}.feather"
    )


########################################################################################
##
## Read waterfalls and associated networks
# NOTE: this creates one record per network type in a single file

print("Reading waterfalls and networks")
waterfalls = gp.read_feather(barriers_dir / "waterfalls.feather").set_index("id").rename(columns=rename_cols)

waterfalls["NHDPlusID"] = waterfalls.NHDPlusID.astype("float64")

waterfalls = waterfalls.loc[~(waterfalls.dropped | waterfalls.duplicate)].copy()

waterfalls["CriticalHabitat"] = waterfalls.CriticalHabitat.fillna("")


# backfill Unranked for compatibility (this is needed when getting networks)
waterfalls["Unranked"] = False

# for compatibility with other types
for col in ["Wilderness"]:
    waterfalls[col] = waterfalls[col].astype("uint8")

merged = None
for network_type in network_types:
    networks = get_network_results(waterfalls, network_type=network_type, state_ranks=False, huc8_ranks=False)

    # cast so that this gets correctly split out as -1/0/1 values
    networks["InvasiveNetwork"] = networks.InvasiveNetwork.astype("int8")

    scenario_results = waterfalls.join(networks)
    for col in networks.columns:
        orig_dtype = networks[col].dtype

        if orig_dtype.name == "category" or orig_dtype == "str":
            scenario_results[col] = scenario_results[col].fillna("")

        elif orig_dtype == bool or col.endswith("Class"):
            scenario_results[col] = scenario_results[col].fillna(0).astype(orig_dtype)

        else:
            scenario_results[col] = scenario_results[col].fillna(-1).astype(get_signed_dtype(orig_dtype))

    # copy to defragment DataFrame
    scenario_results = scenario_results.copy()

    scenario_results["network_type"] = network_type
    scenario_results["in_network_type"] = (
        scenario_results[f"{network_type.split('_')[0]}_network"]
        if network_type in {"largefish_barriers", "smallfish_barriers"}
        else scenario_results.primary_network
    )

    merged = append(merged, scenario_results.reset_index()).copy()

waterfalls = merged

print("Saving waterfalls networks for tiles and API")

waterfalls.to_feather(results_dir / "waterfalls.feather")

# save for API (no private barriers)
tmp = waterfalls.loc[~waterfalls.Private, ["id"] + WF_API_FIELDS].reset_index(drop=True)


for col in [
    "Source",
    "StreamSizeClass",
    "Trout",
    "NativeTerritories",
    "MainstemUpstreamImpairment",
    "MainstemDownstreamImpairment",
    "UpstreamBarrier",
    "DownstreamBarrier",
    "FishHabitatPartnership",
    # "DisadvantagedCommunity", # not used for waterfalls
    "SalmonidESU",
    # "COUNTYFIPS", not used for waterfalls
    "Basin",
    "Subbasin",
    "HUC2",
    "HUC6",
    "HUC8",
    "HUC10",
    "State",
    "County",
    "CongressionalDistrict",
    "StateWRA",
    "CriticalHabitat",
    "MainstemUpstreamCriticalHabitat",
    "MainstemDownstreamCriticalHabitat",
]:
    tmp[col] = tmp[col].astype("category")


verify_domains(tmp)
tmp["id"] = tmp.id.astype("uint32")


tmp.sort_values(by=["SARPID", "network_type"]).reset_index(drop=True).to_feather(tmp_dir / "waterfalls.feather")


#########################################################################################
###
### Read road crossings and create files for API / tiles
# NOTE: these don't currently have network data, but share logic with above
print("Processing road crossings")
crossings = gp.read_feather(barriers_dir / "road_crossings.feather").set_index("id").rename(columns=rename_cols)

crossings["NHDPlusID"] = crossings.NHDPlusID.astype("float64")

crossings["OnNetwork"] = ~(crossings.OnLoop | crossings.offnetwork_flowline)


crossings["StreamOrderClass"] = classify_streamorder(crossings.StreamOrder)
for col in ["TESpp", "StateSGCNSpp", "RegionalSGCNSpp"]:
    crossings[f"{col}Class"] = classify_spps(crossings[col])

crossings["AnnualFlowClass"] = classify_annual_flow(crossings.AnnualFlow)

# NOTE: crossings do not have all the same filter fields; see api/constants.py::ROAD_CROSSING_FILTER_FIELDS

for col in ["Wilderness"]:
    crossings[col] = crossings[col].astype("uint8")

crossings["CriticalHabitat"] = crossings.CriticalHabitat.fillna("")


print("Saving crossings for tiles and API")
# Save full results for tiles, etc
crossings[ROAD_CROSSING_API_FIELDS + ["geometry", "symbol"]].reset_index().to_feather(
    results_dir / "road_crossings.feather"
)

tmp = crossings[ROAD_CROSSING_API_FIELDS].reset_index()

for col in [
    "Source",
    "StreamSizeClass",
    "Trout",
    "NativeTerritories",
    "FishHabitatPartnership",
    "DisadvantagedCommunity",
    "SalmonidESU",
    "COUNTYFIPS",
    "Basin",
    "Subbasin",
    "Subwatershed",
] + UNIT_FIELDS:
    tmp[col] = tmp[col].astype("category")

verify_domains(tmp)

# downcast id to uint32 or it breaks in UI
tmp["id"] = tmp.id.astype("uint32")
tmp.sort_values("SARPID").drop_duplicates(subset="SARPID").reset_index(drop=True).to_feather(
    tmp_dir / "road_crossings.feather"
)


################################################################################
### Pre-create zip files for national downloads
################################################################################
filename = "aquatic_barrier_ranks.csv"
unit_ids = {"State": np.array(sorted(STATES.keys()))}

for barrier_type in ["dams", "small_barriers", "combined_barriers", "road_crossings"]:
    print(f"Creating {zip_dir}/{barrier_type}.zip...")

    columns = [c for c in EXPORT_FIELDS[barrier_type] if c not in CUSTOM_TIER_FIELDS]

    df = dataset(tmp_dir / f"{barrier_type}.feather", format="feather").to_table(columns=columns).combine_chunks()
    if barrier_type != "road_crossings":
        df = df.sort_by([("HasNetwork", "descending")])

    df = unpack_domains(df)

    ### Get metadata
    warnings = None
    if barrier_type == "road_crossings":
        warnings = "this dataset includes road/stream crossings (potential barriers) derived from the USGS Road Crossings dataset (2022) or USFS National Road / Stream crossings dataset (2024) that have not yet been surveyed for impacts to aquatic organisms.  These only include those that were snapped to the aquatic network and should not be taken as a comprehensive survey of all possible road-related barriers."

    readme = get_readme(
        filename=filename,
        barrier_type=barrier_type,
        fields=df.column_names,
        unit_ids=unit_ids,
        warnings=warnings,
    )
    terms = get_terms()

    with ZipFile(zip_dir / f"{barrier_type}.zip", "w", compression=ZIP_DEFLATED, compresslevel=9) as out:
        csv_stream = BytesIO()
        write_csv(df, csv_stream)
        out.writestr(filename, csv_stream.getvalue())

        out.writestr("README.txt", readme)
        out.writestr("TERMS_OF_USE.txt", terms)
        out.write(LOGO_PATH, LOGO_PATH.name)
