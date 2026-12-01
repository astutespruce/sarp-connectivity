from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
from pyarrow.dataset import dataset

data_dir = Path("data")


def join_flowline_attributes(df):
    """Attach flowline-related attributes and return.

    Parameters
    ----------
    df : GeoDataFrame

    Returns
    -------
    GeoDataFrame
    """

    flowline_ids = pa.array(df.loc[df.NHDPlusID != -1].NHDPlusID.unique())

    ### join in cold water flowline status
    cold = (
        dataset(data_dir / "tnc_coldwater/derived/tnc_coldwater_flowlines.feather", format="feather")
        .to_table(filter=pc.is_in(pc.field("NHDPlusID"), flowline_ids), columns=["NHDPlusID"])  # ty: ignore[missing-attribute]
        .to_pandas()
        .set_index("NHDPlusID")
    )
    cold["Cold"] = 1
    df = df.join(cold, on="NHDPlusID")
    df.loc[df.Cold.isnull() & (df.NHDPlusID != -1), "Cold"] = 0
    df["Cold"] = df.Cold.fillna(-1).astype("int8")

    ### join in species richness flowline status
    richness_cols = {
        "migratory_fish_richness": "MigratoryFishRichness",
        "diadromous_fish_richness": "DiadromousFishRichness",
        "sgcn_fish_richness": "SGCNFishRichness",
    }
    richness = (
        dataset(data_dir / "species/derived/usgs_fish_species_richness_flowlines.feather", format="feather")
        .to_table(
            filter=pc.is_in(pc.field("NHDPlusID"), flowline_ids),  # ty: ignore[missing-attribute]
            columns=["NHDPlusID"] + list(richness_cols.keys()),
        )
        .to_pandas()
        .rename(columns=richness_cols)
        .set_index("NHDPlusID")
    )
    df = df.join(richness, on="NHDPlusID")
    for col in richness_cols.values():
        df[col] = df[col].fillna(-1).astype("int8")

    ### join in cricial habitat
    critical_habitat = (
        dataset(data_dir / "species/derived/critical_habitat_flowlines.feather", format="feather")
        .to_table(filter=pc.is_in(pc.field("NHDPlusID"), flowline_ids), columns=["NHDPlusID", "name"])  # ty: ignore[missing-attribute]
        .to_pandas()
        .sort_values(by=["NHDPlusID", "name"])
        .rename(columns={"name": "CriticalHabitat"})
    )
    critical_habitat = critical_habitat.groupby("NHDPlusID").CriticalHabitat.unique().apply(sorted).apply(", ".join)
    df = df.join(critical_habitat, on="NHDPlusID")

    return df
