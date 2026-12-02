"""Extract out species information

1. Read in USFWS ECOS listing of T & E species, Trout (obtained by SARP), Salmonid ESU / DPS (obtained by SARP)
2. Add in species names based on taxonomic synonyms
3. Read in aggregated species / HUC12 info
4. Fix species name issues for select species
5. Assign ECOS T & E in addition to those already present from states

Beware: Some species have incorrect spellings!  Some have many variants of common name!

"""

import os
from pathlib import Path
from time import time

import geopandas as gp
import numpy as np
import pandas as pd
import shapely
from dotenv import load_dotenv
from pyarrow.csv import ConvertOptions, read_csv
from pyogrio import write_dataframe

from analysis.constants import SARP_STATES
from analysis.lib.util import append

load_dotenv()

seed = os.getenv("RANDOM_SEED", None)
if seed is None:
    raise RuntimeError("RANDOM_SEED must be defined in .env file")

np.random.seed(int(seed))


start = time()
data_dir = Path("data")
bnd_dir = data_dir / "boundaries"
src_dir = data_dir / "species/source"
out_dir = data_dir / "species/derived"


states = gp.read_feather(bnd_dir / "states.feather")
huc12 = gp.read_feather(bnd_dir / "huc12.feather", columns=["HUC12", "geometry"]).set_index("HUC12")

secas_huc12 = huc12.take(
    np.unique(
        shapely.STRtree(huc12.geometry.values).query(
            states.loc[states.id.isin(SARP_STATES)].geometry.values, predicate="intersects"
        )[1]
    )
)


salmonid_huc12 = pd.read_feather(
    src_dir / "salmonid_esu.feather",
    columns=["HUC12", "salmonid_esu", "salmonid_esu_count"],
).set_index("HUC12")

################################################################################
### Extract USFWS official listing information
################################################################################

print("Reading T&E species list")
listed_df = pd.read_csv(
    src_dir / "ECOS_listed_species_05_03_2024.csv",
    usecols=["Scientific Name", "Federal Listing Status", "Where Listed"],
    engine="pyarrow",
).rename(columns={"Scientific Name": "SNAME", "Federal Listing Status": "status", "Where Listed": "location"})

# only keep T&E species that are listed across their entire range
listed_df = listed_df.loc[
    listed_df.status.isin(["Endangered", "Threatened"])
    & (
        # typo is in source data
        listed_df.location.isin(["Wherever found", "U.S. Only", "U.S.A., coterminous, (lower 48 states)"])
        # ignore exemptions for experimental populations
        | (
            listed_df.location.str.lower().str.contains("except")
            & listed_df.location.str.lower().str.contains("experimental")
        )
    )
]
listed_df["official_status"] = listed_df.status.map({"Endangered": "E", "Threatened": "T"})


# Manually add in species that have had a taxanomic change (that we tripped over, NOT comprehensive)
# Ignoring experimental population exemption here
# Some are listed at the subspecies level by USFWS but the taxonomy at that level is not yet accepted
missing_spps = pd.DataFrame(
    [
        ### Endangered species
        # Acipenser oxyrinchus is listed as endangered or threatened across multiple populations / subspecies but all are listed in some way
        ["Acipenser oxyrinchus", "E"],
        ["Acipenser oxyrinchus oxyrinchus", "E"],
        ["Arcidens wheeleri", "E"],
        ["Arcidens wheeleri", "E"],
        ["Epioblasma curtisii", "E"],
        ["Epioblasma torulosa", "E"],
        # listed as Gila seminuda (=robusta), but as Gila seminuda in occurrence data
        ["Gila seminuda", "E"],
        ["Hamiota subangulata", "E"],
        ["Margaritifera monodonta", "E"],
        ["Marstonia pachyta", "E"],
        # Rhinichthys cobitis is listed as Tiaroga cobitis
        ["Rhinichthys cobitis", "E"],
        # Pristis pectinata has multiple population listings but all are endangered
        ["Pristis pectinata", "E"],
        # Venustaconcha trabalis is listed as Villosa trabalis (ignoring experimental populations)
        ["Venustaconcha trabalis", "E"],
        ### Threatened species
        ["Acipenser oxyrinchus desotoi", "T"],
        ["Hamiota altilis", "T"],
        ["Hamiota perovalis", "T"],
        ["Quadrula cylindrica", "T"],
        ["Troglichthys rosae", "T"],
        # listed at subspecies level at least at threatened level
        ["Theliderma cylindrica", "T"],
    ],
    columns=["SNAME", "official_status"],
)

listed_df = pd.concat([listed_df[["SNAME", "official_status"]], missing_spps], ignore_index=True)

# Species with a T & E listing from states that are not updated
# because they are not listed by ECOS or NatureServe Explorer as being T & E:
# Crystallaria asprella, Etheostoma olmstedi, Fundulus jenkinsi, Notropis melanostomus, Pteronotropis welaka

# Others are under review and not listed yet according to USFWS:
# Pleurobema rubellum

federal_spp = listed_df.loc[listed_df.official_status.isin(["E", "T"])].SNAME.unique()


################################################################################
### Process trout data at species level for filtering
# NOTE: these are not necessarily T/E/SGCN
################################################################################
print("Reading trout data")

### TEMPORARY: use trout habitat lines to backfill missing HUC12s
trout_cols = [
    "apache_trout_habitat",
    "bonneville_cutthroat_trout_habitat",
    "bull_trout_habitat",
    "coastal_cutthroat_trout_habitat",
    "colorado_river_cutthroat_trout_habitat",
    "eastern_brook_trout_habitat",
    "gila_trout_habitat",
    "greenback_cutthroat_trout_habitat",
    "lahontan_cutthroat_trout_habitat",
    # leave rainbow out for now
    # "rainbow_trout_habitat",
    "redband_trout_habitat",
    "rio_grande_cutthroat_trout_habitat",
    "westslope_cutthroat_trout_habitat",
    "yellowstone_cutthroat_trout_habitat",
]
trout_habitat = gp.read_feather(
    out_dir / "combined_species_habitat_flowlines.feather", columns=["geometry", "NHDPlusID"] + trout_cols
)
trout_habitat = trout_habitat.loc[trout_habitat[trout_cols].any(axis=1)].reset_index(drop=True)

# pivot to one record per species
tmp = trout_habitat.melt(id_vars=["NHDPlusID"], value_vars=trout_cols, var_name="SNAME", value_name="present")
trout_habitat = tmp.loc[tmp.present].join(trout_habitat.set_index("NHDPlusID").geometry, on="NHDPlusID")
habitat_species = {
    "apache_trout_habitat": "Oncorhynchus apache",
    "bonneville_cutthroat_trout_habitat": "Oncorhynchus clarkii utah",
    "bull_trout_habitat": "Salvelinus confluentus",
    "coastal_cutthroat_trout_habitat": "Oncorhynchus clarkii clarkii",
    "colorado_river_cutthroat_trout_habitat": "Oncorhynchus virginalis pleuriticus",
    "eastern_brook_trout_habitat": "Salvelinus fontinalis",
    "gila_trout_habitat": "Oncorhynchus gilae",
    "greenback_cutthroat_trout_habitat": "Oncorhynchus clarkii stomias",
    "lahontan_cutthroat_trout_habitat": "Oncorhynchus henshawi henshawi",
    # "rainbow_trout_habitat": "Oncorhynchus mykiss",
    # the majority of redband trout in Streamnet are Columbia River redband (gairdneri)
    # with some along the CA border that are probably McCloud River redband (stonei)
    "redband_trout_habitat": "Oncorhynchus mykiss gairdneri",
    "rio_grande_cutthroat_trout_habitat": "Oncorhynchus clarkii virginalis",
    "westslope_cutthroat_trout_habitat": "Oncorhynchus lewisi",
    "yellowstone_cutthroat_trout_habitat": "Oncorhynchus virginalis bouvieri",
}
trout_habitat["SNAME"] = trout_habitat.SNAME.map(habitat_species)

left, right = shapely.STRtree(trout_habitat.geometry.values).query(huc12.geometry.values, predicate="intersects")
pairs = pd.DataFrame(
    {
        "HUC12": huc12.index.values.take(left),
        "HUC12_geom": huc12.geometry.values.take(left),
        "geometry": trout_habitat.geometry.values.take(right),
        "SNAME": trout_habitat.SNAME.values.take(right),
    }
)

# exclude great lakes (also HUC12 fringe)
pairs = pairs.loc[
    ~pairs.HUC12.isin(
        [
            "041800000200",
            "042800020200",
            "042600000200",
            "042400020200",
            "041900000200",
            "041800000102",
            "042400020102",
            "042800020102",
            "042600000102",
        ]
    )
].copy()

# only keep HUC12s with at least 250m (arbitrary) of overlap
shapely.prepare(pairs.HUC12_geom.values)
contains = shapely.contains_properly(pairs.HUC12_geom.values, pairs.geometry.values)
pairs.loc[~contains, "geometry"] = shapely.intersection(
    pairs.loc[~contains].HUC12_geom.values, pairs.loc[~contains].geometry.values
)
pairs["length"] = shapely.length(pairs.geometry.values)

pairs = pairs.groupby(["HUC12", "SNAME"])["length"].sum().reset_index()
pairs = pairs.loc[pairs["length"] >= 250].copy()

trout_df = pairs[["HUC12", "SNAME"]]


################################################################################
### Extract occurrence table from SARP
################################################################################

status_cols = ["federal", "sgcn", "regional"]

merged = None
for filename in (src_dir / "Species HUC12 csvs").glob("*.csv"):
    print(f"Reading {filename}")
    df = (
        read_csv(filename, convert_options=ConvertOptions(column_types={"HUC12_Code": "str"}))
        .to_pandas()
        .rename(
            columns={
                "HUC12_Code": "HUC12",
                "Species_Name": "SNAME",
                "Common_Name": "CNAME",
                "Federal_Status": "federal",
                "SGCN_Listing": "sgcn",
                "Regional_SGCN": "regional",
                "Historical": "historical",
                "Trout": "is_trout",
            }
        )
    )

    df["source"] = filename.stem

    if "CNAME" not in df.columns:
        df["CNAME"] = ""

    df = df[["HUC12", "SNAME", "CNAME", "historical", "federal", "sgcn", "regional", "is_trout", "source"]]

    # fix data issues (have to do before merge or it has issues with blank columns)
    for col in df.columns:
        df[col] = df[col].fillna("").str.strip().str.replace("<Null>", "").str.replace("Unknown", "")

    # fix values in federal that are not official status
    # TODO: confirm with Kat
    df["federal"] = df.federal.replace("Proposed Threatened", "").replace("PT", "").replace("PE", "").replace("AR", "")

    missing_ix = df.HUC12.isnull() | (df.HUC12 == "")
    if missing_ix.any():
        print(f"WARNING: found {missing_ix.sum():,} records with missing HUC12 values")

    df = df.loc[(df.HUC12 != "") & (df.SNAME != "")].copy()

    # TEMPORARY: prefx huc12 codes that are not 0 prefixed to 12 chars
    ix = df.HUC12.apply(len) < 12
    df.loc[ix, "HUC12"] = df.loc[ix].HUC12.str.pad(12, side="left", fillchar="0")

    if "Aquatic" in df.columns:
        df = df.loc[df.Aquatic != "No"].copy()

    # Convert status cols to bool
    df["historical"] = df.historical == "Yes"
    for col in status_cols:
        df[col] = ~df[col].isin(["No", ""])

    df["is_trout"] = ~df.is_trout.isin(["No", ""])
    # fix trout-perch (not a trout)
    df.loc[(df.SNAME == "Percopsis omiscomaycus") | (df.CNAME == "Trout-perch"), "is_trout"] = False

    merged = append(merged, df)

df = merged

trout_df = pd.concat([trout_df, df.loc[df.is_trout]]).groupby(["HUC12", "SNAME"])[[]].first().reset_index()

# drop duplicates, keeping the highest status per species per HUC12
# NOTE: species status will vary by HUC12 based on which state and region it overlaps with, or for distinct populations
# in the case of T&E spps
df = (
    df.sort_values(by=["HUC12", "SNAME", "CNAME"], ascending=[True, True, False])
    .groupby(["HUC12", "SNAME"])
    .agg({"CNAME": "first", "historical": "min", **{c: "max" for c in status_cols}})
    .reset_index()
)

# drop frog species identified by Kat via email 11/30/2026
drop_spps = ["Rana draytonii", "Rana aurora", "Rana sierrae", "Rana muscosa"]
df = df.loc[~df.SNAME.isin(drop_spps)].reset_index(drop=True)


# DEBUG: use this to show the species that have mixed listing status and we don't (yet) override
# for entry in sorted(
#     df.loc[df.SNAME.isin(df.loc[df.federal].SNAME.unique()) & ~df.federal & ~df.SNAME.isin(federal_spp)].SNAME.unique()
# ):
#     print(entry)

# Update federal status based on T&E list above (helps get past some taxonomic issues)
df.loc[~df.federal & df.SNAME.isin(federal_spp), "federal"] = True

### Crosscheck against RSGCN list
rsgcn = pd.read_excel(src_dir / "RSGCN Merged List 07152019.xlsx", engine="calamine").rename(
    columns={"Scientific Name": "SNAME", "Common Name": "CNAME"}
)
fixes = [
    "Acipenser oxyrinchus desotoi",
    "Acipenser oxyrinchus oxyrinchus",
    "Cyprogenia aberti",
    "Obovaria arkansasensis",
]
unexpected = np.setdiff1d(
    df.loc[df.regional].SNAME.unique(),
    # some species are specified as groups in the list
    rsgcn.SNAME.unique().tolist() + fixes,
)

print(
    f"WARNING: found species marked as RSGCN but not in regional master list: {', '.join(unexpected)}; these were unmarked"
)
df.loc[df.SNAME.isin(unexpected), "regional"] = False

### Export species presence per HUC12 - Kat @ SARP often needs this
spp_presence = df.loc[df.federal | df.sgcn | df.regional].copy()

cols = ["historical", "federal", "sgcn", "regional"]
spp_presence[cols] = spp_presence[cols].astype("uint8")
write_dataframe(
    spp_presence, out_dir / "spp_HUC12_presence.gdb", layer="presence", driver="OpenFileGDB", use_arrow=True
)

########################################################################################################################
### Extract counts for SECAS: exclude any entries that are historical
########################################################################################################################

# assign random species ID
rng = np.random.default_rng()
spps = sorted(df.SNAME.unique())
spp_ids = pd.Series(rng.permutation(len(spps)).astype("uint16"), name="id", index=spps)
df["spp_id"] = df.SNAME.map(spp_ids)

# save anonymized list of spp_ids per HUC12 where regional (rsgcn) = True and historical = False
secas_huc12_rsgcn_spp = df.loc[~df.historical & df.regional].groupby("HUC12").agg({"spp_id": ["unique", "nunique"]})
secas_huc12_rsgcn_spp.columns = ["species_ids", "count"]
secas_huc12_rsgcn_spp["species_ids"] = secas_huc12_rsgcn_spp.species_ids.apply(lambda x: ",".join([str(v) for v in x]))
secas_huc12_rsgcn_spp = secas_huc12[["geometry"]].join(secas_huc12_rsgcn_spp)
# max count is ~30
secas_huc12_rsgcn_spp["count"] = secas_huc12_rsgcn_spp["count"].fillna(0).astype("uint8")
secas_huc12_rsgcn_spp["species_ids"] = secas_huc12_rsgcn_spp.species_ids.fillna("")
write_dataframe(secas_huc12_rsgcn_spp.reset_index(), out_dir / "SECAS_anon_rsgcn_spp_HUC12.gdb", driver="OpenFileGDB")

# Extract southeast-wide unique species list
tmp = (
    secas_huc12[[]]
    .join(
        df.loc[~df.historical, ["HUC12", "SNAME", "CNAME"] + status_cols].set_index("HUC12"),
        how="inner",
    )
    .reset_index(drop=True)
    # ignore variation in common name
    .drop_duplicates(subset=["SNAME", "federal", "sgcn", "regional"])
    # take highest value for each species across the region
    .groupby(["SNAME"])
    .agg({"CNAME": "first", **{c: "max" for c in status_cols}})
    .reset_index()
    .sort_values("SNAME")
)
for col in ["federal", "sgcn", "regional"]:
    tmp[col] = tmp[col].map({False: "n", True: "y"})

tmp.to_csv(out_dir / "SECAS_spp_list.csv", index=False)

########################################################################################################################

### Extract summaries by HUC12 including salmonid ESUs
df = huc12[[]].join(df.groupby("HUC12")[status_cols].sum()).fillna(0).astype("uint8")


### assign trout species codes
# cleanup names to latest taxonomy
trout_df["SNAME"] = (
    trout_df.SNAME
    # westslope cutthroat
    .replace("Oncorhynchus clarkii lewisi", "Oncorhynchus lewisi")
    # Yellowstone cutthroat
    .replace("Oncorhynchus clarkii bouvieri", "Oncorhynchus virginalis bouvieri")
    # Colorado River cutthroat
    .replace("Oncorhynchus clarkii pleuriticus", "Oncorhynchus virginalis pleuriticus")
    # Lahontan cutthroat
    .replace("Oncorhynchus clarkii henshawi", "Oncorhynchus henshawi henshawi")
    # Paiute cutthroat trout
    .replace("Oncorhynchus clarkii seleniris", "Oncorhynchus henshawi seleniris")
    # Snake River Finespotted cutthroat trout
    .replace("Oncorhynchus clarkii behnkei", "Oncorhynchus virginalis behnkei")
)

# standardize bull trout
ix = trout_df.SNAME.str.startswith("Salvelinus confluentus")
trout_df.loc[ix, "SNAME"] = "Salvelinus confluentus"

# standardize populations / unidentified subspecies
trout_df["SNAME"] = (
    trout_df.SNAME
    # location in Sacramento basin suggests McCloud redband
    .replace("Oncorhynchus mykiss, ssp.", "Oncorhynchus mykiss stonei")
    # Great Basin redband (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.105406/Oncorhynchus_mykiss_pop_18)
    .replace("Oncorhynchus mykiss pop. 18", "Oncorhynchus mykiss newberrii")
    # coastal cutthroat (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.104543/Oncorhynchus_clarkii_pop_2)
    .replace("Oncorhynchus clarkii pop. 2", "Oncorhynchus clarkii clarkii")
    # Malheur Lakes redband trout (lump with Great Basin redband) (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.885796/Oncorhynchus_mykiss_pop_43)
    .replace("Oncorhynchus mykiss pop. 43", "Oncorhynchus mykiss newberrii")
    # Fort Rock redband trout (lump with Great Basin) (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.885795/Oncorhynchus_mykiss_pop_42)
    .replace("Oncorhynchus mykiss pop. 42", "Oncorhynchus mykiss newberrii")
    # Redband trout (lump with Great Basin) (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.885799/Oncorhynchus_mykiss_pop_44)
    .replace("Oncorhynchus mykiss pop. 44", "Oncorhynchus mykiss newberrii")
    # Redband trout (lump with Great Basin) (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.103374/Oncorhynchus_mykiss_pop_4)
    .replace("Oncorhynchus mykiss pop. 4", "Oncorhynchus mykiss newberrii")
    # Redband trout (lump with Great Basin) (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.102507/Oncorhynchus_mykiss_pop_3)
    .replace("Oncorhynchus mykiss pop. 3", "Oncorhynchus mykiss newberrii")
    # Redband trout (lump with Great Basin) (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.105764/Oncorhynchus_mykiss_pop_19)
    .replace("Oncorhynchus mykiss pop. 19", "Oncorhynchus mykiss newberrii")
    # Redband trout (lump with Great Basin) (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.104279/Oncorhynchus_mykiss_pop_6)
    .replace("Oncorhynchus mykiss pop. 6", "Oncorhynchus mykiss newberrii")
    # McCloud redband trout (https://explorer.natureserve.org/Taxon/ELEMENT_GLOBAL.2.101071/Oncorhynchus_mykiss_pop_7)
    .replace("Oncorhynchus mykiss pop. 7", "Oncorhynchus mykiss stonei")
    # Eagle Lake rainbow trout
    .replace("Oncorhynchus mykiss pop. 5", "Oncorhynchus mykiss aquilarum")
)


known = set(habitat_species.values()).union(
    {
        # lake trout
        "Salvelinus namaycush",
        # cutthroat trout (unspecified)
        "Oncorhynchus clarkii",
        # McCloud River redband trout
        "Oncorhynchus mykiss stonei",
        # Great Basin redband trout
        "Oncorhynchus mykiss newberrii",
        # Kern River rainbow trout / Kern golden trout
        "Oncorhynchus mykiss gilberti",
        # California golden trout
        "Oncorhynchus mykiss aguabonita",
        # Little Kern golden trout
        "Oncorhynchus mykiss whitei",
        # Eagle Lake rainbow trout
        "Oncorhynchus mykiss aquilarum",
        # Westslope cutthroat trout
        "Oncorhynchus lewisi",
        # Yellowstone cutthroat trout
        "Oncorhynchus virginalis bouvieri",
        # Colorado River cutthroat
        "Oncorhynchus virginalis pleuriticus",
        # Lahontan cutthroat
        "Oncorhynchus henshawi henshawi",
        # Paiute cutthroat trout
        "Oncorhynchus henshawi seleniris",
        # Snake River Finespotted cutthroat trout
        "Oncorhynchus virginalis behnkei",
    }
)

unknown = [spp for spp in trout_df.SNAME.unique() if spp not in known]
if unknown:
    raise ValueError(f"Unhandled trout species: {', '.join(unknown)}")

sname_to_cname = {
    "Oncorhynchus apache": "Apache trout",
    "Oncorhynchus clarkii": "cutthroat trout",
    "Oncorhynchus clarkii clarkii": "coastal cutthroat trout",
    "Oncorhynchus clarkii stomias": "greenback cutthroat trout",
    "Oncorhynchus clarkii utah": "Bonneville cutthroat trout",
    "Oncorhynchus clarkii virginalis": "Rio Grande cutthroat trout",
    "Oncorhynchus gilae": "Gila trout",
    "Oncorhynchus henshawi henshawi": "Lahontan cutthroat trout",
    "Oncorhynchus henshawi seleniris": "Paiue cutthroat trout",
    "Oncorhynchus lewisi": "westslope cutthroat trout",
    "Oncorhynchus mykiss aguabonita": "California golden trout",
    "Oncorhynchus mykiss aquilarum": "Eagle lake rainbow trout",
    "Oncorhynchus mykiss gairdneri": "Columbia River redband trout",
    "Oncorhynchus mykiss gilberti": "Kern River golden trout",
    "Oncorhynchus mykiss newberrii": "Great Basin redband trout",
    "Oncorhynchus mykiss stonei": "McCloud redband trout",
    "Oncorhynchus mykiss whitei": "Little Kern golden trout",
    "Oncorhynchus virginalis behnkei": "Snake River finespotted cutthroat trout",
    "Oncorhynchus virginalis bouvieri": "Yellowstone cutthroat trout",
    "Oncorhynchus virginalis pleuriticus": "Colorado River cutthroat trout",
    "Salvelinus confluentus": "bull trout",
    "Salvelinus fontinalis": "eastern brook trout",
    "Salvelinus namaycush": "lake trout",
}


# assign 0-padded codes
name_to_code = {spp: f"{i + 1:02d}" for i, spp in enumerate(sorted(trout_df.SNAME.unique()))}
code_to_name = {v: k for k, v in name_to_code.items()}
code_to_common_name = {v: sname_to_cname[k] for k, v in name_to_code.items()}
print("------------------------------------------------------------------------")
print("update ui/src/lib/config/constants.ts::TROUT variable with the following entries:")
print(code_to_common_name)
print("------------------------------------------------------------------------")


trout_df["trout"] = trout_df.SNAME.map(name_to_code)
trout_df = pd.DataFrame(trout_df.groupby("HUC12").trout.unique())
trout_df["trout_spp_count"] = trout_df.trout.apply(len)
trout_df["trout_spp"] = trout_df.trout.apply(lambda x: ", ".join(sorted(code_to_name[v] for v in x)))
trout_df["trout"] = trout_df.trout.apply(lambda x: ",".join(sorted(x)))

# emit a message to manually update the hard-coded domain used for download
tmp = trout_df.groupby("trout").trout_spp.first().to_dict()
tmp.update({"": "not recorded"})

print("------------------------------------------------------------------------")
print("update api/constants.py::TROUT_DOMAIN with the following entries:")
print(tmp)
print("------------------------------------------------------------------------")


df = df.join(trout_df)
df["trout"] = df.trout.fillna("")
df["trout_spp_count"] = df.trout_spp_count.fillna(0).astype("uint8")

df = df.join(salmonid_huc12)
df["salmonid_esu_count"] = df.salmonid_esu_count.fillna(0).astype("uint8")
df["salmonid_esu"] = df.salmonid_esu.fillna("")

# drop any huc12s that don't have useful data
df = df.loc[df[status_cols + ["trout_spp_count", "salmonid_esu_count"]].max(axis=1) > 0].reset_index()

df.to_feather(out_dir / "spp_HUC12.feather")

write_dataframe(df, out_dir / "spp_HUC12_count.gdb", layer="count", use_arrow=True, driver="OpenFileGDB")


print(f"All done in {time() - start:.2f}s")
