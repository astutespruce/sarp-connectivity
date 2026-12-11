from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path
from fastapi.requests import Request

from api.constants import (
    DAM_FIELD_DEFINITIONS,
    DAM_PUBLIC_EXPORT_FIELDS,
    SB_FIELD_DEFINITIONS,
    SB_PUBLIC_EXPORT_FIELDS,
    PublicAPIBarrierTypes,
)
from api.db import DuckDBConnection
from api.metadata import description, terms_of_use
from api.settings import DATA_DATE, DATA_VERSION

router = APIRouter()


FIELD_DEFINITIONS = {
    "dams": {k: v for k, v in DAM_FIELD_DEFINITIONS.items() if k in DAM_PUBLIC_EXPORT_FIELDS},
    "small_barriers": {k: v for k, v in SB_FIELD_DEFINITIONS.items() if k in SB_PUBLIC_EXPORT_FIELDS},
}


def get_core_metadata(url):
    return {
        "url": str(url),
        "data_version": DATA_VERSION,
        "data_publish_date": DATA_DATE,
        "contact_person": "Kat Hoenke (Coordinator, National Aquatic Connectivity Collaborative)",
        "contact_email": "kat@southeastaquatics.net",
        "citation": f"National Aquatic Connectivity Collaborative (NACC). {date.today().year}. National Aquatic Barrier Inventory v{DATA_VERSION} ({DATA_DATE}). Compiled by the Southeast Aquatic Resources Partnership (https://southeastaquatics.net) and the National Fish Habitat Partnership (https://www.fishhabitat.org/).  [Downloaded {date.today().strftime('%m/%d/%Y')} from {url}].",
        "description": description,
        "terms_of_use": terms_of_use,
    }


@router.get("/{barrier_type}/metadata")
async def get_metadata(
    db: DuckDBConnection,
    request: Request,
    barrier_type: Annotated[PublicAPIBarrierTypes, Path()],
):
    """Return basic metadata describing the dams and barriers data."""

    table_name = barrier_type.value.replace("barriers", "small_barriers")
    count, states = db.sql(f"SELECT count(*) as total, list(distinct(State)) as states FROM {table_name}").fetchall()[0]

    metadata = {
        "count": count,
        "available_states": states,
        "fields": FIELD_DEFINITIONS[table_name],
    }

    metadata.update(get_core_metadata(request.base_url))

    return metadata
