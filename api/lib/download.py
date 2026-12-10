import duckdb
import pyarrow as pa
import pyarrow.compute as pc

from api.constants import (
    COMBINED_EXPORT_FIELDS,
    CUSTOM_TIER_FIELDS,
    DAM_EXPORT_FIELDS,
    ROAD_CROSSING_EXPORT_FIELDS,
    SB_EXPORT_FIELDS,
    SPECIES_HABITAT_FIELDS,
    FullySupportedBarrierTypes,
    Scenarios,
)
from api.lib.domains import unpack_domains
from api.lib.tiers import calculate_tiers

# list of columns that can be dropped if entirely empty
OPTIONAL_STRING_COLS = ["StateWRA"]
OPTIONAL_NUMERIC_COLS = ["FlowsToOcean", "FlowsToGreatLakes", "BrookTroutPortfolio"] + SPECIES_HABITAT_FIELDS


EXPORT_FIELDS = {
    "dams": DAM_EXPORT_FIELDS,
    "small_barriers": SB_EXPORT_FIELDS,
    "combined_barriers": COMBINED_EXPORT_FIELDS,
    "largefish_barriers": COMBINED_EXPORT_FIELDS,
    "smallfish_barriers": COMBINED_EXPORT_FIELDS,
    "road_crossings": ROAD_CROSSING_EXPORT_FIELDS,
}


def extract_for_download(
    db: duckdb.DuckDBPyConnection,
    barrier_type: FullySupportedBarrierTypes,
    where: str,
    filter_params: list,
    custom_rank: bool,
    sort: Scenarios,
):
    table_name = barrier_type.value
    # NOTE: add id here so it can be used as join for tiers but drop before final return
    col_expr = ", ".join([c for c in ["id"] + EXPORT_FIELDS[table_name] if c not in CUSTOM_TIER_FIELDS])

    query = f"SELECT {col_expr} FROM {table_name} WHERE {where}"

    table = db.sql(query, params=filter_params).to_arrow_table().combine_chunks()

    if len(table) == 0:
        return table

    # drop columns that have no useful data
    drop_cols = set()
    for col in set(table.column_names).intersection(OPTIONAL_STRING_COLS):
        if pc.all(pc.equal(table[col], "")):
            drop_cols.add(col)

    for col in set(table.column_names).intersection(OPTIONAL_NUMERIC_COLS):
        if pc.all(pc.less_equal(table[col], 0)):
            drop_cols.add(col)

    if len(drop_cols) > 0:
        table = table.drop(drop_cols)

    if table_name != "road_crossings":
        # calculate custom ranks
        # NOTE: can only calculate ranks for those that have networks and are not excluded from ranking
        if custom_rank:
            to_rank = table.filter(pc.equal(table["Ranked"], True))
            tiers = calculate_tiers(to_rank)
            # cast to int8 to allow setting -1 null values
            tiers = tiers.cast(pa.schema([pa.field(c, "int8") for c in tiers.column_names])).add_column(
                0, to_rank.schema.field("id"), to_rank["id"]
            )

            # join back to full data frame
            table = table.join(tiers, "id")

            if len(to_rank) < len(table):
                # fill missing values
                table = pa.Table.from_pydict(
                    {
                        **{col: table[col] for col in table.column_names if col not in CUSTOM_TIER_FIELDS},
                        **{col: table[col].fill_null(-1) for col in table.column_names if col in CUSTOM_TIER_FIELDS},
                    }
                )

            # Sort by HasNetwork, tier
            table = table.sort_by([("HasNetwork", "descending"), (f"{sort.value}_tier", "ascending")])

        else:
            # sort only HasNetwork
            table = table.sort_by([("HasNetwork", "descending")])

    table = unpack_domains(table.drop(["id"]))

    return table
