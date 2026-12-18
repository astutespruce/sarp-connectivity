import json
from pathlib import Path

import geopandas as gp
import numpy as np
import pandas as pd

from analysis.constants import REGION_STATES, STATES
from analysis.post.lib.removed_barriers import calc_year_removed_bin, pack_year_removed_stats
from api.constants import SUMMARY_UNIT_FIELDS

SUMMARY_UNITS = [
    "State",
    "COUNTYFIPS",
    "CongressionalDistrict",
    "TOWNFIPS",
    "HUC2",
    "HUC6",
    "HUC8",
    "HUC10",
    "HUC12",
    "StateWRA",
    # not shown thematically on map (units overlap)
    "FishHabitatPartnership",
]

INT_COLS = [
    "dams",
    "recon_dams",
    "ranked_dams",
    "removed_dams",
    "small_barriers",
    "total_small_barriers",
    "removed_small_barriers",
    "total_road_crossings",
    "unsurveyed_road_crossings",
    "ranked_small_barriers",
    "ranked_largefish_barriers_dams",
    "ranked_largefish_barriers_small_barriers",
    "ranked_smallfish_barriers_dams",
    "ranked_smallfish_barriers_small_barriers",
    "waterfalls",
]

data_dir = Path("data")
bnd_dir = data_dir / "boundaries"
src_dir = data_dir / "barriers/master"
results_dir = data_dir / "barriers/networks"
ui_data_dir = Path("ui/data")
tmp_dir = Path("/tmp/sarp/api")
tmp_dir.mkdir(exist_ok=True)


### Read dams
dams = pd.read_feather(
    results_dir / "dams.feather",
    columns=[
        "id",
        "HasNetwork",
        "Ranked",
        "Recon",
        "Removed",
        "YearRemoved",
        "Estimated",
        "LowheadDam",
        "Purpose",
        "FERCRegulated",
        "Condition",
        "Hazard",
        "Fatality",
        "TESpp",
        "DiadromousHabitat",
        "TotalUpstreamMiles",
        "TotalDownstreamWaterfalls",
        "TotalDownstreamDams",
        "TotalDownstreamSmallBarriers",
    ]
    + SUMMARY_UNITS,
).set_index("id", drop=False)
dams["Recon"] = dams.Recon > 0

# get stats for removed dams
removed_dam_networks = (
    pd.read_feather(
        data_dir / "networks/clean/removed/removed_dams_networks.feather",
        columns=["id", "EffectiveGainMiles", "EffectiveTotalUpstreamMiles", "FreeDownstreamMiles"],
    )
    .set_index("id")
    .rename(
        columns={
            "EffectiveGainMiles": "RemovedGainMiles",
            "EffectiveTotalUpstreamMiles": "RemovedUpstreamMiles",
            "FreeDownstreamMiles": "RemovedDownstreamMiles",
        }
    )
)
dams = dams.join(removed_dam_networks)
for col in ["RemovedGainMiles", "RemovedUpstreamMiles", "RemovedDownstreamMiles"]:
    dams[col] = dams[col].fillna(0)

# fix YearRemoved and bin
dams.loc[~dams.Removed, "YearRemoved"] = np.nan
dams.loc[(dams.YearRemoved > 0) & (dams.YearRemoved < 1900), "YearRemoved"] = np.uint16(0)
dams.loc[(dams.YearRemoved > 0) & (dams.YearRemoved < 2000), "YearRemoved"] = 1
dams["YearRemoved"] = calc_year_removed_bin(dams.YearRemoved)


### Read road-related barriers
small_barriers = pd.read_feather(
    results_dir / "small_barriers.feather",
    columns=[
        "id",
        "HasNetwork",
        "Ranked",
        "Removed",
        "YearRemoved",
        "TotalUpstreamMiles",
        "TotalDownstreamWaterfalls",
        "TotalDownstreamDams",
        "TotalDownstreamSmallBarriers",
    ]
    + SUMMARY_UNITS,
).set_index("id", drop=False)
small_barriers_master = pd.read_feather(
    "data/barriers/master/small_barriers.feather", columns=["id", "dropped", "excluded"]
).set_index("id")
small_barriers = small_barriers.join(small_barriers_master)
# barriers that were not excluded are likely to have impacts
# (dropped / duplicates are already removed from above)
small_barriers["Included"] = ~small_barriers.excluded

removed_small_barrier_networks = (
    pd.read_feather(
        data_dir / "networks/clean/removed/removed_combined_barriers_networks.feather",
        columns=["id", "EffectiveGainMiles", "EffectiveTotalUpstreamMiles", "FreeDownstreamMiles"],
    )
    .set_index("id")
    .rename(
        columns={
            "EffectiveGainMiles": "RemovedGainMiles",
            "EffectiveTotalUpstreamMiles": "RemovedUpstreamMiles",
            "FreeDownstreamMiles": "RemovedDownstreamMiles",
        }
    )
)
small_barriers = small_barriers.join(removed_small_barrier_networks)
for col in ["RemovedGainMiles", "RemovedUpstreamMiles", "RemovedDownstreamMiles"]:
    small_barriers[col] = small_barriers[col].fillna(0)

small_barriers.loc[~small_barriers.Removed, "YearRemoved"] = np.nan
small_barriers.loc[(small_barriers.YearRemoved > 0) & (small_barriers.YearRemoved < 1900), "YearRemoved"] = np.uint16(0)
small_barriers.loc[(small_barriers.YearRemoved > 0) & (small_barriers.YearRemoved < 2000), "YearRemoved"] = 1
small_barriers["YearRemoved"] = calc_year_removed_bin(small_barriers.YearRemoved)


largefish_barriers = pd.read_feather(
    results_dir / "largefish_barriers.feather",
    columns=["id", "BarrierType", "Ranked"] + SUMMARY_UNITS,
)

smallfish_barriers = pd.read_feather(
    results_dir / "smallfish_barriers.feather",
    columns=["id", "BarrierType", "Ranked"] + SUMMARY_UNITS,
)


### Read road / stream crossings
crossings = pd.read_feather(
    src_dir / "road_crossings.feather",
    columns=["id", "Surveyed", "TESpp", "DiadromousHabitat"] + SUMMARY_UNITS,
)


### Waterfalls
waterfalls = pd.read_feather(
    src_dir / "waterfalls.feather",
    columns=[
        "id",
        "primary_network",
        "Passability",
        "TESpp",
        "DiadromousHabitat",
    ]
    + SUMMARY_UNITS,
)
waterfalls = waterfalls.loc[waterfalls.primary_network].copy()


################################################################################
### Calculate summary stats for entire analysis area
################################################################################
# NOTE: this is limited to the states fully within the analysis region and excludes
# HUC4s that cross their borders
bounds = (
    pd.read_feather(data_dir / "boundaries/region_boundary.feather", columns=["id", "xmin", "ymin", "xmax", "ymax"])
    .set_index("id")
    .round(2)
)
total_bounds = bounds.loc[bounds.index == "total"].iloc[0].tolist()


analysis_states = STATES.keys()
analysis_dams = dams.loc[dams.State.isin(analysis_states)]
analysis_barriers = small_barriers.loc[small_barriers.State.isin(analysis_states)]
analysis_crossings = crossings.loc[crossings.State.isin(analysis_states)]
analysis_waterfalls = waterfalls.loc[waterfalls.State.isin(analysis_states)]

summary_stats = {
    "bounds": total_bounds,
    # dam stats
    "dams": len(analysis_dams),
    "ranked_dams": int(analysis_dams.Ranked.sum()),
    "recon_dams": int((analysis_dams.Recon > 0).sum()),
    "ranked_largefish_barriers_dams": int(
        (largefish_barriers.loc[largefish_barriers.BarrierType == "dams"].Ranked).sum()
    ),
    "ranked_smallfish_barriers_dams": int(
        (smallfish_barriers.loc[largefish_barriers.BarrierType == "dams"].Ranked).sum()
    ),
    "removed_dams": int(analysis_dams.Removed.sum()),
    "removed_dams_gain_miles": round(analysis_dams.RemovedGainMiles.sum().item(), 1),
    "removed_dams_by_year": pack_year_removed_stats(analysis_dams),
    # special-purpose dam stats
    # true and likely lowhead dams
    "lowhead_dams": int(analysis_dams.LowheadDam.isin([1, 2]).sum()),
    "fatality_dams": int((analysis_dams.Fatality > 0).sum()),
    # hydropower dams
    "hydro_dams": int(((analysis_dams.Purpose == 6) | (dams.FERCRegulated.isin([1, 2, 3, 4]))).sum()),
    # high and significant hazard dams
    "high_hazard_dams": int(analysis_dams.Hazard.isin([1, 2]).sum()),
    "poor_condition_dams": int(analysis_dams.Condition.isin([3, 4]).sum()),
    "te_spp_dams": int((analysis_dams.TESpp > 0).sum()),
    "diadromous_habitat_dams": int((analysis_dams.DiadromousHabitat == 1).sum()),
    "no_downstream_barrier_dams": int(
        (
            (analysis_dams.TotalDownstreamDams == 0)
            & (analysis_dams.TotalDownstreamWaterfalls == 0)
            & (analysis_dams.TotalDownstreamSmallBarriers == 0)
        ).sum()
    ),
    "total_dam_upstream_miles": round(analysis_dams.TotalUpstreamMiles.sum().item(), 1),
    "estimated_dams": int(analysis_dams.Estimated.sum()),
    # surveyed road crossing stats
    "total_small_barriers": len(analysis_barriers),
    "small_barriers": int(analysis_barriers.Included.sum()),
    "ranked_small_barriers": int(analysis_barriers.Ranked.sum()),
    "ranked_largefish_barriers_small_barriers": int(
        (largefish_barriers.loc[largefish_barriers.BarrierType == "small_barriers"].Ranked).sum()
    ),
    "ranked_smallfish_barriers_small_barriers": int(
        (smallfish_barriers.loc[largefish_barriers.BarrierType == "small_barriers"].Ranked).sum()
    ),
    "removed_small_barriers": int(analysis_barriers.Removed.sum()),
    "removed_small_barriers_gain_miles": round(analysis_barriers.RemovedGainMiles.sum().item(), 1),
    "removed_small_barriers_by_year": pack_year_removed_stats(analysis_barriers),
    "total_small_barrier_upstream_miles": round(analysis_barriers.TotalUpstreamMiles.sum().item(), 1),
    "no_downstream_barrier_small_barriers": int(
        (
            (analysis_barriers.TotalDownstreamDams == 0)
            & (analysis_barriers.TotalDownstreamWaterfalls == 0)
            & (analysis_barriers.TotalDownstreamSmallBarriers == 0)
        ).sum()
    ),
    # road crossing stats
    "total_road_crossings": len(analysis_crossings),
    "unsurveyed_road_crossings": int((crossings.Surveyed == 0).sum()),
    "te_spp_road_crossings": int((analysis_crossings.TESpp > 0).sum()),
    "diadromous_habitat_road_crossings": int((analysis_crossings.DiadromousHabitat == 1).sum()),
    # waterfall stats
    "waterfalls": len(waterfalls),
    "passability_waterfalls": int((waterfalls.Passability > 0).sum()),
    "passable_waterfalls": int((waterfalls.Passability >= 2).sum()),
    "te_spp_waterfalls": int((waterfalls.TESpp > 0).sum()),
    "diadromous_habitat_waterfalls": int((waterfalls.DiadromousHabitat == 1).sum()),
}

# Outputs are written to the UI directory so they can be imported at build time
# into the UI code
with open(ui_data_dir / "summary_stats.json", "w") as outfile:
    _ = outfile.write(json.dumps(summary_stats))


################################################################################
### Calculate unit-level stats
################################################################################
### Setup region mapping
# have to aggregate from state to region
# NOTE: some states are in multiple regions, so we split out associated records
state_regions = {}
for region, region_states in REGION_STATES.items():
    for state in region_states:
        if state in state_regions:
            state_regions[state].append(region)
        else:
            state_regions[state] = [region]


for df in [dams, small_barriers, largefish_barriers, smallfish_barriers, waterfalls, crossings]:
    df["FishHabitatPartnership"] = df.FishHabitatPartnership.str.split(",")
    df["Region"] = df.State.map(state_regions)


stats = None
for unit in SUMMARY_UNITS + ["Region"]:
    print(f"processing {unit}")

    dams_by_unit = dams.copy()
    small_barriers_by_unit = small_barriers.copy()
    largefish_barriers_by_unit = largefish_barriers.copy()
    smallfishbarriers_by_unit = smallfish_barriers.copy()
    crossings_by_unit = crossings.copy()
    waterfalls_by_unit = waterfalls.copy()

    if unit == "State":
        units = pd.read_feather(bnd_dir / "states.feather", columns=["id"]).set_index("id")
    elif unit == "COUNTYFIPS":
        units = pd.read_feather(bnd_dir / "counties.feather", columns=["id"]).set_index("id")
    elif unit == "CongressionalDistrict":
        units = pd.read_feather(bnd_dir / "congressional_districts.feather", columns=["id"]).set_index("id")
    elif unit == "TOWNFIPS":
        units = pd.read_feather(bnd_dir / "northeast_townships.feather", columns=["id"]).set_index("id")
    elif unit == "StateWRA":
        units = pd.read_feather(bnd_dir / "state_water_resource_areas.feather", columns=["id"]).set_index("id")
    elif unit == "FishHabitatPartnership":
        units = pd.read_feather(bnd_dir / "fhp_boundary.feather", columns=["id"]).set_index("id")
    elif unit == "Region":
        units = pd.read_feather(bnd_dir / "region_boundary.feather", columns=["id"]).set_index("id")
        # ignore total; that is handled via JSON
        units = units.loc[units.index != "total"].copy()
    else:
        units = pd.read_feather(bnd_dir / f"{unit}.feather", columns=[unit]).set_index(unit)

    if unit in {"FishHabitatPartnership", "Region"}:
        # have to split unit list values into individual records
        dams_by_unit = dams_by_unit.explode(unit)
        small_barriers_by_unit = small_barriers_by_unit.explode(unit)
        largefish_barriers_by_unit = largefish_barriers_by_unit.explode(unit)
        smallfishbarriers_by_unit = smallfishbarriers_by_unit.explode(unit)
        crossings_by_unit = crossings_by_unit.explode(unit)
        waterfalls_by_unit = waterfalls_by_unit.explode(unit)

    dam_stats = (
        dams_by_unit[[unit, "id", "Ranked", "Recon", "Removed", "RemovedGainMiles"]]
        .groupby(unit)
        .agg(
            {
                "id": "count",
                "Ranked": "sum",
                "Recon": "sum",
                "Removed": "sum",
                "RemovedGainMiles": "sum",
            }
        )
        .rename(
            columns={
                "id": "dams",
                "Ranked": "ranked_dams",
                "Recon": "recon_dams",
                "Removed": "removed_dams",
                "RemovedGainMiles": "removed_dams_gain_miles",
            }
        )
        .join(
            pack_year_removed_stats(
                dams_by_unit[[unit, "HasNetwork", "YearRemoved", "RemovedUpstreamMiles", "RemovedDownstreamMiles"]],
                unit=unit,
            ).rename("removed_dams_by_year")
        )
    )
    dam_stats["removed_dams_by_year"] = dam_stats.removed_dams_by_year.fillna("")

    small_barrier_stats = (
        small_barriers_by_unit[[unit, "id", "Included", "Ranked", "Removed", "RemovedGainMiles"]]
        .groupby(unit)
        .agg(
            {
                "id": "count",
                "Included": "sum",
                "Ranked": "sum",
                "Removed": "sum",
                "RemovedGainMiles": "sum",
            }
        )
        .rename(
            columns={
                "id": "total_small_barriers",
                "Included": "small_barriers",
                "Ranked": "ranked_small_barriers",
                "Removed": "removed_small_barriers",
                "RemovedGainMiles": "removed_small_barriers_gain_miles",
            }
        )
        .join(
            pack_year_removed_stats(
                small_barriers_by_unit[
                    [unit, "HasNetwork", "YearRemoved", "RemovedUpstreamMiles", "RemovedDownstreamMiles"]
                ],
                unit=unit,
            ).rename("removed_small_barriers_by_year")
        )
    )
    small_barrier_stats["removed_small_barriers_by_year"] = small_barrier_stats.removed_small_barriers_by_year.fillna(
        ""
    )

    # have to split out stats by barrier type because this is how it is handled in UI
    largefish_stats = (
        largefish_barriers_by_unit.loc[largefish_barriers_by_unit.Ranked]
        .groupby([unit, "BarrierType"])
        .size()
        .rename("count")
        .reset_index()
        .pivot(columns=["BarrierType"], index=unit)
        .fillna(0)
    )
    largefish_stats.columns = [f"ranked_largefish_barriers_{c}" for _, c in largefish_stats.columns]

    smallfish_stats = (
        smallfishbarriers_by_unit.loc[smallfishbarriers_by_unit.Ranked]
        .groupby([unit, "BarrierType"])
        .size()
        .rename("count")
        .reset_index()
        .pivot(columns=["BarrierType"], index=unit)
        .fillna(0)
    )
    smallfish_stats.columns = [f"ranked_smallfish_barriers_{c}" for _, c in smallfish_stats.columns]

    total_crossing_stats = crossings_by_unit[[unit, "id"]].groupby(unit).size().rename("total_road_crossings")
    unsurveyed_crossing_stats = (
        crossings_by_unit.loc[crossings_by_unit.Surveyed == 0][[unit, "id"]]
        .groupby(unit)
        .size()
        .rename("unsurveyed_road_crossings")
    )

    waterfalls_stats = waterfalls_by_unit[[unit, "id"]].groupby(unit).size().rename("waterfalls")

    merged = (
        units.join(dam_stats, how="left")
        .join(small_barrier_stats, how="left")
        .join(largefish_stats, how="left")
        .join(smallfish_stats, how="left")
        .join(total_crossing_stats, how="left")
        .join(unsurveyed_crossing_stats, how="left")
        .join(waterfalls_stats, how="left")
    )
    merged[INT_COLS] = merged[INT_COLS].fillna(0).astype("uint32")

    for col in ["removed_dams_by_year", "removed_small_barriers_by_year"]:
        merged[col] = merged[col].fillna("")

    merged = merged.fillna(0)

    if unit == "COUNTYFIPS":
        unit = "County"
    elif unit == "TOWNFIPS":
        unit = "Township"

    merged.index.name = "id"
    merged["layer"] = unit
    merged = merged.reset_index()

    if stats is None:
        stats = merged
    else:
        stats = pd.concat([stats, merged], ignore_index=True)

### output unit stats with bounds for API
units = pd.read_feather(bnd_dir / "map_units.feather").set_index(["layer", "id", "xmin", "ymin", "xmax", "ymax"])
out = units.join(stats.set_index(["layer", "id"])).reset_index()

out["layer"] = out.layer.astype("category")
out["state"] = out.state.astype("category")
out[SUMMARY_UNIT_FIELDS].to_feather(tmp_dir / "map_units_summary.feather")
