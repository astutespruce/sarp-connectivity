import os
import tempfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from time import time
from typing import Annotated
from zipfile import ZIP_DEFLATED, ZipFile

import arq
from arq.jobs import Job, JobStatus
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi import Path as PathParam
from fastapi.exceptions import RequestValidationError
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from pyarrow.csv import write_csv

from api.constants import Formats, FullySupportedBarrierTypes, Scenarios
from api.db import DuckDBConnection, get_db_background_task
from api.dependencies import get_filters, get_unit_ids
from api.lib.download import extract_for_download
from api.lib.progress import get_progress, set_progress
from api.logger import log, log_request
from api.metadata import get_readme, get_terms
from api.settings import (
    CUSTOM_DOWNLOAD_DIR,
    LOGO_PATH,
    MAX_IMMEDIATE_DOWNLOAD_RECORDS,
    PROVIDE_DOWNLOAD_ENDPOINTS,
    REDIS,
    REDIS_QUEUE,
)

router = APIRouter()

# on servers, these are served directly from /downloads folder; on dev these
# are provided by API
download_prefix = "/api/v1" if PROVIDE_DOWNLOAD_ENDPOINTS else ""


@router.post("/{barrier_type}/{format}")
async def download(
    db: DuckDBConnection,
    request: Request,
    barrier_type: Annotated[FullySupportedBarrierTypes, PathParam()],
    sql_filters: Annotated[tuple[list[str], list], Depends(get_filters)],
    format: Annotated[Formats, PathParam()],
    unit_ids: Annotated[dict, Depends(get_unit_ids)],
    custom_rank: bool = False,
    ranked_only: bool = False,
    sort: Scenarios = Scenarios.NCWC,
):
    """Download subset of barrier_type data.

    By default all barriers in the summary units are downloaded.

    Query parameters:
    * one more more ids (comma delimited) for each of the unit types, e.g., State=OR,WA (see get_unit_ids())
    * custom_rank: bool (default: False); set to true to perform custom ranking of subset defined here
    * ranked_only: bool (default: False); set to true to limit output to ranked barriers
    * sort: Scenarios
    * filters are defined using a lowercased version of column name and a comma-delimited list of values (see get_filters())
    """

    log_request(request)

    table_name = barrier_type.value

    filter_conditions, filter_params = sql_filters
    if len(filter_conditions) == 0:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ["query"],
                    "msg": "At least one summary unit layer must have ids present or at least one filter must be defined",
                    "input": None,
                }
            ]
        )

    if table_name != "road_crossings" and ranked_only:
        filter_conditions.append("Ranked=True")

    where = " AND ".join(filter_conditions)

    count_query = f"""
    SELECT count(*) as estimated_total FROM (SELECT 1 FROM {table_name} WHERE {where} LIMIT {MAX_IMMEDIATE_DOWNLOAD_RECORDS + 1})
    """

    count = db.sql(count_query, params=filter_params).fetchall()[0][0]
    count_message = f"{MAX_IMMEDIATE_DOWNLOAD_RECORDS}+" if count > MAX_IMMEDIATE_DOWNLOAD_RECORDS else f"{count:,}"

    download_message = f"selected {count_message} {table_name.replace('_', ' ')}"

    # TODO: update task to pass in where and params
    # always download road crossings in background task to avoid counting
    if count > MAX_IMMEDIATE_DOWNLOAD_RECORDS:
        log.info(f"{download_message} for download via background task")

        # create custom download task and do this in the background
        try:
            redis = await arq.create_pool(REDIS)
            job = await redis.enqueue_job(
                "custom_download_task",
                barrier_type=barrier_type,
                format=format,
                unit_ids=unit_ids,
                where=where,
                filter_params=filter_params,
                custom_rank=custom_rank,
                sort=sort,
                _queue_name=REDIS_QUEUE,
            )

            return JSONResponse(content={"job": job.job_id})

        except Exception as ex:
            log.error(f"Error creating background task, is Redis offline?  {ex}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Internal server error")

        finally:
            await redis.aclose()

    log.info(f"{download_message} for immediate download")

    warnings = None
    if table_name == "road_crossings":
        warnings = "this dataset includes road/stream crossings (potential barriers) derived\nfrom the USGS Road Crossings dataset (2022), USFS National Road / Stream crossings dataset (2024), and other data sources\nthat have not yet been surveyed for impacts to aquatic organisms.  Unsurveyed\ncrossings are limited to those that were snapped to the aquatic network and should\nnot be taken as a comprehensive survey of all possible road-related barriers."

    table = extract_for_download(db, barrier_type, where, filter_params, custom_rank=custom_rank, sort=sort)

    tmp_dir = Path(tempfile.mkdtemp(dir=CUSTOM_DOWNLOAD_DIR))
    # grant permissions to Caddy to read from this directory; the default is too restrictive
    os.chmod(tmp_dir, 0o755)

    extension = format.value
    filename = (
        f"road_stream_crossings.{extension}"
        if barrier_type.value == "road_crossings"
        else f"{barrier_type.value}.{extension}"
    )

    ### Get metadata
    readme = get_readme(
        filename=filename,
        barrier_type=barrier_type.value,
        fields=table.column_names,
        unit_ids=unit_ids,
        warnings=warnings,
    )
    terms = get_terms()

    # other types will be rejected above
    if format == Formats.csv:
        with (
            open(tmp_dir / f"{barrier_type.value}.zip", "wb") as out,
            ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=5) as zf,
        ):
            csv_stream = BytesIO()
            write_csv(table, csv_stream)

            # release memory
            del table

            zf.writestr(filename, csv_stream.getvalue())
            zf.writestr("README.txt", readme)
            zf.writestr("TERMS_OF_USE.txt", terms)
            zf.write(LOGO_PATH, LOGO_PATH.name)

        return JSONResponse(
            content={
                "status": "success",
                "path": f"{download_prefix}/downloads/custom/{tmp_dir.name}/{barrier_type.value}.zip",
            }
        )


async def custom_download_task(
    ctx,
    barrier_type: FullySupportedBarrierTypes,
    unit_ids: dict,
    where: str,
    filter_params: list,
    format: Formats,
    custom_rank: bool,
    sort: Scenarios,
):
    await set_progress(ctx["redis"], ctx["job_id"], "0", "Extracting data")

    with get_db_background_task() as db:
        table = extract_for_download(
            db,
            barrier_type,
            where=where,
            filter_params=filter_params,
            custom_rank=custom_rank,
            sort=sort,
        )

    await set_progress(ctx["redis"], ctx["job_id"], "50", "Creating zip file")

    tmp_dir = Path(tempfile.mkdtemp(dir=CUSTOM_DOWNLOAD_DIR))
    # grant permissions to Caddy to read from this directory; the default is too restrictive
    os.chmod(tmp_dir, 0o755)

    extension = format.value
    filename = (
        f"road_stream_crossings.{extension}"
        if barrier_type.value == "road_crossings"
        else f"{barrier_type.value}.{extension}"
    )

    ### Get metadata
    warnings = None
    if barrier_type.value == "road_crossings":
        warnings = "this dataset includes road/stream crossings (potential barriers) derived\nfrom the USGS Road Crossings dataset (2022), USFS National Road / Stream crossings dataset (2024), and other data sources\nthat have not yet been surveyed for impacts to aquatic organisms.  Unsurveyed\ncrossings are limited to those that were snapped to the aquatic network and should\nnot be taken as a comprehensive survey of all possible road-related barriers."

    readme = get_readme(
        filename=filename,
        barrier_type=barrier_type.value,
        fields=table.column_names,
        unit_ids=unit_ids,
        warnings=warnings,
    )
    terms = get_terms()

    # other types will be rejected before calling into this
    if format == "csv":
        with (
            open(tmp_dir / f"{barrier_type.value}.zip", "wb") as out,
            ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=5) as zf,
        ):
            csv_stream = BytesIO()
            write_csv(table, csv_stream)
            del table

            zf.writestr(filename, csv_stream.getvalue())
            zf.writestr("README.txt", readme)
            zf.writestr("TERMS_OF_USE.txt", terms)
            zf.write(LOGO_PATH, LOGO_PATH.name)

    await set_progress(ctx["redis"], ctx["job_id"], "100", "All done")

    return f"{tmp_dir.name}/{barrier_type.value}.zip"


@router.get("/downloads/status/{job_id}")
async def get_download_job_status(job_id: str):
    """Return the status of a download job.

    Job status values derived from JobStatus enum at:
    https://github.com/samuelcolvin/arq/blob/master/arq/jobs.py
    ['deferred', 'queued', 'in_progress', 'complete', 'not_found']

    We add ['success', 'failed'] status values here.

    Parameters
    ----------
    job_id : str

    Returns
    -------
    JSON
        {"status": "...", "progress": 0-100, "result": "...only if complete...", "detail": "...only if failed..."}
    """

    # loop until return or hit number of retries in case of redis timeout
    retry = 0
    while retry <= 5:
        redis = None

        try:
            redis = await arq.create_pool(REDIS)

            job = Job(job_id, redis=redis, _queue_name=REDIS_QUEUE)
            job_status = await job.status()

            if job_status == JobStatus.not_found:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Job not found; it may have been cancelled, timed out, or the server restarted.  Please try again.",
                )

            # TODO: proof by turning off redis
            if job_status == JobStatus.queued:
                job_info = await job.info()
                elapsed_time = datetime.now(tz=job_info.enqueue_time.tzinfo) - job_info.enqueue_time

                queued = [
                    j[0]
                    for j in sorted(
                        [(job.job_id, job.enqueue_time) for job in await redis.queued_jobs(queue_name=REDIS_QUEUE)],
                        key=lambda x: x[1],
                    )
                ]

                return JSONResponse(
                    content={
                        "status": job_status,
                        "progress": 0,
                        "queue_position": queued.index(job_id),
                        "elapsed_time": elapsed_time.seconds,
                    }
                )

            if job_status != JobStatus.complete:
                progress, message = await get_progress(redis, job_id)

                return JSONResponse(
                    content={
                        "status": job_status,
                        "progress": progress,
                        "message": message,
                    }
                )

            info = await job.result_info()

            try:
                # this re-raises the underlying exception raised in the worker
                zip_filename = await job.result()

                if info.success:
                    return JSONResponse(
                        content={
                            "status": "success",
                            "path": f"{download_prefix}/downloads/custom/{zip_filename}",
                        }
                    )

            # raise timeout to outer retry loop
            except TimeoutError:
                raise

            except Exception as ex:
                log.error(ex)
                message = "Internal server error"
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Internal server error",
                )

            return JSONResponse(content={"status": "failed", "detail": message})

        # in case we hit a Redis timeout while polling job status, make sure we don't break until connection cannot be re-established
        except TimeoutError:
            retry += 1
            log.error(f"Redis connection timeout, retry {retry}")
            time.sleep(1)

            if retry >= 5:
                raise

        finally:
            if redis is not None:
                await redis.aclose()
