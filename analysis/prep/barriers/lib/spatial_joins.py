from pathlib import Path

import geopandas as gp
import numpy as np
import pandas as pd
from shapely import STRtree

from analysis.lib.geometry import sjoin_points_to_poly

data_dir = Path("data")
boundaries_dir = data_dir / "boundaries"


def get_huc2(df):
    """Find the HUC2 that contains each point

    Parameters
    ----------
    df : GeoDataFrame

    Returns
    -------
    pandas.Series
        indexed on index of df
    """

    huc2 = gp.read_feather(boundaries_dir / "huc2.feather", columns=["HUC2", "geometry"]).explode(ignore_index=True)
    tree = STRtree(df.geometry.values)
    left, right = tree.query(huc2.geometry.values, predicate="intersects")
    huc2 = (
        pd.DataFrame({"HUC2": huc2.HUC2.values.take(left)}, index=df.index.values.take(right))
        .groupby(level=0)
        .HUC2.first()
    )

    return huc2


def add_spatial_joins(df):
    """Add spatial joins needed for network analysis.

    Parameters
    ----------
    df : GeoDataFrame

    Returns
    -------
    GeoDataFrame
        has fields added by spatial joins to other datasets
    """

    print("Joining to HUC12")
    huc12 = gp.read_feather(boundaries_dir / "HUC12.feather", columns=["geometry", "HUC12", "name"]).rename(
        columns={"name": "Subwatershed"}
    )
    df = sjoin_points_to_poly(df, huc12)
    del huc12

    # Expected: not all barriers fall cleanly within the states dataset
    if df.HUC12.isnull().sum():
        print(f"{df.HUC12.isnull().sum():,} barriers were not assigned HUC12")

    # Calculate HUC codes for other levels from HUC12
    df["HUC2"] = df["HUC12"].str.slice(0, 2)  # region
    df["HUC4"] = df["HUC12"].str.slice(0, 4)  # subregion
    df["HUC6"] = df["HUC12"].str.slice(0, 6)  # basin
    df["HUC8"] = df["HUC12"].str.slice(0, 8)  # subbasin
    df["HUC10"] = df["HUC12"].str.slice(0, 10)  # watershed

    # Read in HUC6...HUC12 and join in names
    huc6 = (
        pd.read_feather(boundaries_dir / "HUC6.feather", columns=["HUC6", "name"])
        .rename(columns={"name": "Basin"})
        .set_index("HUC6")
    )
    huc8 = (
        pd.read_feather(boundaries_dir / "HUC8.feather", columns=["HUC8", "name", "coastal"])
        .rename(columns={"name": "Subbasin", "coastal": "CoastalHUC8"})
        .set_index("HUC8")
    )

    df = df.join(huc6, on="HUC6").join(huc8, on="HUC8")
    del huc6
    del huc8

    print("Joining to counties")
    # NOTE: this joins in states too
    counties = gp.read_feather(
        boundaries_dir / "counties.feather",
        columns=[
            "geometry",
            "state",
            "name",
            "COUNTYFIPS",
        ],
    ).rename(columns={"state": "State", "name": "County"})
    df = sjoin_points_to_poly(df, counties)
    del counties

    # Expected: not all barriers fall cleanly within the states dataset
    if df.State.isnull().sum():
        print(f"{df.State.isnull().sum():,} barriers were not assigned states")

    ### Congressional districts
    print("Joining to congressional districts")
    districts = gp.read_feather(boundaries_dir / "congressional_districts.feather", columns=["geometry", "id"]).rename(
        columns={"id": "CongressionalDistrict"}
    )
    df = sjoin_points_to_poly(df, districts)
    del districts

    df["CongressionalDistrict"] = df.CongressionalDistrict.fillna("")

    ### Northeast townships
    print("Joining to Northeast townships")
    towns = gp.read_feather(boundaries_dir / "northeast_townships.feather", columns=["geometry", "id", "name"]).rename(
        columns={"id": "TOWNFIPS", "name": "Township"}
    )
    df = sjoin_points_to_poly(df, towns)
    del towns

    df["TOWNFIPS"] = df.TOWNFIPS.fillna("")
    df["Township"] = df.Township.fillna("")

    ### State water resource areas
    print("Joining to state water resource areas")
    wra = gp.read_feather(boundaries_dir / "state_water_resource_areas.feather", columns=["geometry", "id"]).rename(
        columns={"id": "StateWRA"}
    )
    df = sjoin_points_to_poly(df, wra)
    del wra

    df["StateWRA"] = df.StateWRA.fillna("")

    ### Protected lands
    print("Joining to protected areas")
    protected = gp.read_feather(boundaries_dir / "protected_areas.feather")
    df = sjoin_points_to_poly(df, protected)
    del protected

    df.OwnerType = df.OwnerType.fillna(0).astype("uint8")
    df.ProtectedLand = df.ProtectedLand.fillna(0).astype("bool")

    ### Environmental justice layers
    print("Joining to environmental justice disadvantaged communities")
    tracts = gp.read_feather(boundaries_dir / "environmental_justice_tracts.feather")
    tracts["EJTract"] = True
    df = sjoin_points_to_poly(df, tracts)
    del tracts

    df["EJTract"] = df.EJTract.fillna(0).astype("bool")

    tribal_lands = gp.read_feather(boundaries_dir / "tribal_lands.feather")
    tribal_lands["EJTribal"] = True
    df = sjoin_points_to_poly(df, tribal_lands)
    del tribal_lands

    df["EJTribal"] = df.EJTribal.fillna(0).astype("bool")

    # combine into single column for filtering
    labels = np.array(["tract", "tribal"])
    df["DisadvantagedCommunity"] = df[["EJTract", "EJTribal"]].apply(
        lambda row: ",".join(labels[row.values == True]),
        axis=1,
    )

    ### Native territories (convert all intersecting territories into comma-delimited list)
    print("Joining to native territories")
    territories = gp.read_feather(boundaries_dir / "native_territories.feather")
    left, right = STRtree(df.geometry.values).query(territories.geometry.values, predicate="intersects")
    territories = (
        pd.DataFrame({"name": territories.name.values.take(left)}, index=df.index.values.take(right))
        .groupby(level=0)
        .name.unique()
        .apply(sorted)
        .apply(", ".join)
        .rename("NativeTerritories")
    )
    df = df.join(territories)
    del territories

    df["NativeTerritories"] = df.NativeTerritories.fillna("")

    ### Fish Habitat Partnership boundaries
    # NOTE: these include overlapping areas
    fhp = gp.read_feather(boundaries_dir / "fhp_boundary.feather")
    left, right = STRtree(df.geometry.values).query(fhp.geometry.values, predicate="intersects")
    fhp = (
        pd.DataFrame({"id": fhp.id.values.take(left)}, index=df.index.values.take(right))
        .groupby(level=0)
        .id.unique()
        .apply(sorted)
        .apply(",".join)
        .rename("FishHabitatPartnership")
    )
    df = df.join(fhp)
    del fhp

    df["FishHabitatPartnership"] = df.FishHabitatPartnership.fillna("")

    ### TNC Resilience
    tnc_res = gp.read_feather(
        data_dir / "tnc_resilience/derived/tnc_resilient_watersheds.feather", columns=["geometry", "resilience"]
    ).rename(columns={"resilience": "Resilience"})
    df = sjoin_points_to_poly(df, tnc_res)
    del tnc_res

    df["Resilience"] = df.Resilience.fillna(0).astype("uint8")

    ### Brook trout portfolio
    brook_trout_portfolio = gp.read_feather(
        boundaries_dir / "brook_trout_portfolio.feather", columns=["geometry", "category"]
    ).rename(columns={"category": "BrookTroutPortfolio"})
    df = sjoin_points_to_poly(df, brook_trout_portfolio)
    del brook_trout_portfolio

    df["BrookTroutPortfolio"] = df.BrookTroutPortfolio.fillna(0).astype("uint8")

    ### Wild & Scenic rivers
    print("Joining to wild & scenic rivers")
    wsr = gp.read_feather(boundaries_dir / "wild_scenic_rivers.feather", columns=["geometry", "wsr"])
    left, right = STRtree(df.geometry.values).query(wsr.geometry.values, predicate="intersects")
    wsr = pd.DataFrame({"WildScenicRiver": wsr.wsr.values.take(left)}, index=df.index.values.take(right))
    df = df.join(wsr)
    del wsr

    df["WildScenicRiver"] = df.WildScenicRiver.fillna(0).astype("uint8")

    ### Wilderness
    wilderness = gp.read_feather(boundaries_dir / "wilderness.feather")
    right = STRtree(df.geometry.values).query(wilderness.geometry.values, predicate="intersects")[1]
    df["Wilderness"] = df.index.isin(np.unique(df.index.values.take(right)))
    del wilderness

    ### Join in species stats
    spp_df = (
        pd.read_feather(
            data_dir / "species/derived/spp_HUC12.feather",
            columns=[
                "HUC12",
                "federal",
                "sgcn",
                "regional",
                "trout",
                "salmonid_esu",
                "salmonid_esu_count",
            ],
        )
        .rename(
            columns={
                "federal": "TESpp",
                "sgcn": "StateSGCNSpp",
                "regional": "RegionalSGCNSpp",
                "trout": "Trout",
                "salmonid_esu": "SalmonidESU",
                "salmonid_esu_count": "SalmonidESUCount",
            }
        )
        .set_index("HUC12")
    )
    df = df.join(spp_df, on="HUC12")
    del spp_df

    for col in [
        "TESpp",
        "StateSGCNSpp",
        "RegionalSGCNSpp",
        "SalmonidESUCount",
    ]:
        df[col] = df[col].fillna(0).astype("uint8")

    for col in ["Trout", "SalmonidESU"]:
        df[col] = df[col].fillna("")

    return df
