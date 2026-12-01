# National Aquatic Barrier Inventory & Prioritization Tool Data Processing - Species Data Preparation

Data on T&E species are obtained by SARP from regional and state partners. These
are summarized to the HUC12 level. Where possible, additional names of T&E species
are used to help find listed species in the data where they have been subject
to taxonomic change.

Data on trout species are obtained by SARP and joined at the HUC12 level.

## Listed Federal Threatened & Endangered species

The authoritative list of species was downloaded from USFWS on 5/3/2024 from
https://ecos.fws.gov/ecp0/reports/ad-hoc-species-report?kingdom=V&kingdom=I&status=E&status=T&status=EmE&status=EmT&status=EXPE&status=EXPN&status=SAE&status=SAT&mapstatus=3&fcrithab=on&fstatus=on&fspecrule=on&finvpop=on&fgroup=on&header=Listed+Animals

## Salmonid ESU / DPS

Data on Salmon Evolutionarily Significant Units (ESUs) and Steelhead Trout
Discrete Population Segments (DPSs) are obtained by SARP from NOAA. These are
spatially joined to HUC12s.

These are prepared using `analysis/prep/species/prep_salmonid_esu.py`.

## Species summaries

Data are processed using `analysis/prep/species/calculate_spp_stats.py`.

## Species habitat data

IMPORTANT: species habitat data are assigned to "raw" NHD flowlines.

### Eastern Brook Trout

Eastern Brook Trout potential distribution data were compiled by Trout Unlimited
and provided to SARP on 8/30/2023 (`NHFlowline_within_BKT_patches_TU.gdb`).

Kat provided updated data for the Northeast (but not Midwest) on 4/22/2026
(`EBTJV2025_NHDFlowlines.gdb`).

These are based on NHD medium resolution flowlines.

These data are prepared and associated with NHD high resolution
flowlines using `analysis/prep/species/prep_eastern_brook_trout.py`.

### StreamNet salmonid species

Habitat linework for several salmonid species in the Pacific Northwest were
downloaded on 9/7/2023 from https://www.streamnet.org/home/data-maps/gis-data-sets/.
These data represent current habitat and account for impassable barriers.

StreamNet data are prepared and associated with NHD flowlines using
`analysis/prep/species/prep_streamnet.py`.
This selects species of interest, fills small gaps between endpoints, and merges
the habitat linework. It then tries to find closely related NHD flowlines that
have sufficient overlap with the habitat linework.

NOTE: this merges lines that overlap; this means that canals / ditches that may
be functionaly separate from regular flowlines but spatially overlap are merged
together into a contiuous set of linework.

NOTE: StreamNet data combine linework from multiple sources and levels of detail.
Some areas may have very low resolution linework and not line up well with NHD HR.

### California Baseline Fish Habitat

California Baseline Fish Habitat data were downloaded 9/15/2023 from
https://psmfc.sharefile.com/d-s03b563353ec340faba23d1f14b073f3c. These data
represent potential habitat for anadromous species and resident rainbow trout
in southern California.

Metadata available at: https://psmfc.maps.arcgis.com/home/item.html?id=a8117ce44a16493ca2aa0571769e5654

These data are prepared and associated with NHD flowlines using
`analysis/prep/species/prep_ca_baseline_habitat.py`.

### Chesapeake Bay Diadromous Species Habitat

Data were provided by Erik Martin (TNC) on 11/15/2022. We extracted current
and potential habitat, but not historic habitat.

These data were prepared and associated with NHD flowlines using
`analysis/prep/species/prep_chesapeake_species_habitat.py`.

### Apache trout

Habitat lines for Apache trout were provided by Kat Hoenke on 4/29/2025 via email.
These data came from Dan Dauwalter, Trout Unlimited and Zachary Jackson, USFWS.

These data were prepared and associated with NHD flowlines using
`analysis/prep/species/prep_apache_trout.py`.

### Gila trout

Habitat lines for Gila trout were provided by Kat Hoenke on 4/29/2025 via email.
These data came from Dan Dauwalter, Trout Unlimited.

These data were prepared and associated with NHD flowlines using
`analysis/prep/species/prep_gila_trout.py`.

### Coastal cutthroat trout

Habitat lines for coastal cutthroat trout were by Kat Hoenke on 4/29/2025 via email.
These data came from the Pacific States Marine Fisheries Commission.

Because these largely duplicate coastal cutthroat data from StreamNet, these
were only integrated in NHD region 18 where StreamNet data were unavailable.

These data were prepared and associated with NHD flowlines using
`analysis/prep/species/prep_ca_coastal_cutthroat_trout.py`.

### Lahontan cutthroat trout

Habitat lines for coastal cutthroat trout were by provided by Kat Hoenke on 4/29/2025 via email.
These data came from Trout Unlimited.

These data were prepared and associated with NHD flowlines using
`analysis/prep/species/prep_lahontan_cutthroat_trout.py`.

### Colorado River cutthroat trout

Habitat lines for Colorado River cutthroat trout were provided by Kat Hoenke on 5/19/2025 via email.
These data came from the Colorado River Cutthroat Trout Working Group.

These data were prepared and associated with NHD flowlines using
`analysis/prep/species/prep_colorado_river_cutthroat_trout.py`.

### Greenback cutthroat trout

Habitat lines for Greenback cutthroat trout were provided by Kat Hoenke on 5/21/2025 via email.
These data came from the Greenback Recovery Team.

These data were prepared and associated with NHD flowlines using
`analysis/prep/species/prep_greenback_cutthroat_trout.py`.

### Rio Grande cutthroat trout

Habitat lines for Rio Grand cutthroat trout were provided by Kat Hoenke on 6/26/2025 bia email.
These data came from the Rio Grande cutthroat trout working group.

These data were prepared and associated with nHD flowlines using
`analysis/prep/species/prep_rio_grande_cutthroat_trout.py`.

### Combined Species Habitat

The datasets above are combined together using
`analysis/prep/species/aggregate_species_habitat.py`. This merges eastern
brook trout to include the brook trout data from the Chesapeake dataset, and
contains a boolean column per species and group (e.g., anadromous species from
streamnet).

## USGS Species Richness

Species richness data were downloaded from [ScienceBase](https://www.sciencebase.gov/catalog/item/687a5eccd4be020457c7b092)
(published 2/9/2026) on 11/25/2026 to `data/species/source/fluvial_fish_richness_metrics.gpkg`.

These data were processed using `analysis/prep/species/prep_usgs_fish_species_richness.py`.

These data were mapped from NHD medium resolution to high resolution roughly as follows:

- fish species richness data were dissolved to contiguous lines of the same richness metrics (total richness, migratory richness, diadromous richness, SGCN richness)
- all intersecting pairs of a 100m buffer around richness lines and NHD high resolution flowlines ("raw") were calculated
- any pairs where both the upstream and downstream-most point of the NHD high resolution flowlines was within 5 meters of the species richness line and where there was only one matching species richness line, and where the flowline type was not a loop or canal (based on FType and GNIS_Name), were retained as matches
- calculated the overlapping length and % of that length that overlaps between the NHD high resolution flowline and the buffer around each of its associated richness lines
- calculated the total overlap between the NHD high resolution flowline and the buffer of all associated richness lines
- retained only the pairs with the highest amount of overlap, so that there is only one associated species richness line per NHD high resolution flowline
- retained matches where any of the following are true:
  - the amount of overlap was >= 65%
  - the amount of overlap was >= 50% and either the upstream or downstream-most points of the NHD high resolution flowline were within 100 meters of the species richness line
  - the amount of total overlap across all buffers around species richness lines was >= 65%
  - the amount of overlap was >= 40% and the overlap length was >= 500 meters

Results were visually inspected in sample HUC2s.

## Critical habitat

Aquatic species critical habitat was downloaded on 11/28/2026 from [NMFS](https://noaa.maps.arcgis.com/home/item.html?id=f66c1e33f91d480db7d1b1c1336223c3#overview) (publish date 8/1/2025)
to `data/species/source/NMFS_ESA_Critical_Habitat_20230505.gdb`
and [USFWS](https://ecos.fws.gov/ecp/report/table/critical-habitat.html) (publish date 8/31/2026)
to `data/species/source/crithab_all_layers/CRITHAB_POLY.shp`. The USFWS species
list from the same page was saved to `ECOSphere USFWS Threatened  Endangered Species Active Critical Habitat Report.csv`.

These data were processed using `analysis/prep/species/prep_critical_habitat.py`.

### NMFS critical habitat lines

Lines for diadromous species managed by NMFS (Acipenser medirostris, Acipenser oxyrinchus desotoi, Acipenser oxyrinchus oxyrinchus, Oncorhynchus keta, Oncorhynchus kisutch, Oncorhynchus mykiss, Oncorhynchus nerka, Oncorhynchus tshawytscha, Thaleichthys pacificus)
were extracted from the NMFS dataset. These data were mapped to NHD high resolution flowlines as follows, for each species individually:

- calculated all intersecting pairs of 100 meter buffers around critical habitat lines of a given species and NHD HR flowlines.
- any NHD HR flowlines with a start and endpoint within 1 meter of critical habitat lines were retained as habitat.
- calculated the length of overlap between NHD HR flowlines and the 100 meter buffers.
- any flowlines with less than 10 meters of overlap were dropped.
- any flowlines with >= 65% of their length in the buffer and at least 10 meters of overlap were considered for retention, subject to the following:
- any artificial paths (FType 558) with >= 65% of their length in the buffer and shorter than 100 meters were marked as potential fragments (likely stubs from incoming tributaries that don't overlap). Iteratively identified any that did not connect to a tributary that would otherwise be included in the dataset. Any not dropped as fragments by this process were retained as habitat.
- created downstream facing networks that bridged the gaps between flowlines extracted above because each species is diadromous and there needs to exist a route to the ocean. However, the critical habitat dataset includes intentional gaps due to differing land jurisdiction (e.g., DoD lands). To control for this, calculated the total amount of overlap between all lines within the paths in these gaps and a 200 meter buffer around critical habitat. Any flowlines associated with these paths where at least 50% of the total length of the path overlapped with the buffer were retained as habitat. This appears to have correctly excluded the intentional gaps while allowing extraction of flowlines in active river channels that are different between older hydrographies and NHD HR.

### NMFS critical habitat polygons

Polygons for diadromous species managed by NMFS (Acipenser medirostris, Oncorhynchus nerka, Oncorhynchus tshawytscha, Salmo salar) were extracted from the NMFS dataset. These data were mapped to NHD high resolution flowlines as follows, for each species individually:

- calculated all intersecting pairs of critical habitat polygons of a given species and NHD HR flowlines.
- any flowline with >= 65% overlap with the critical habitat polygons were retained as habitat

### USFWS critical habitat polygons

Polygons for species managed by USFWS were extracted from the USFWS dataset. Species
names were edited to remove alias to older taxonomies.

NOTE: Acipenser oxyrinchus desotoi is present in both NMFS and USFWS datasets, but is
represented as linework by NMFS and polygons by USFWS. It was extracted from both
and any flowlines that met criteria for extraction in either dataset were retained.

NOTE: Salmo salar is present in both datasets, but has the same polgon boundary and
thus no difference in flowlines extracted from either dataset.

All fish and clams, and specific moving freshwater obligate reptiles, amphibians, snails, crustaceans, and insects were extracted. These data were mapped to NHD high resolution flowlines as follows, for each species individually:

- calculated all intersecting pairs of critical habitat polygons of a given species and NHD HR flowlines.
- any flowline with >= 65% overlap with the critical habitat polygons were retained as habitat
