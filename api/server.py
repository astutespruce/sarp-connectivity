import logging
import traceback
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request
from fastapi.responses import Response
from sentry_sdk.integrations.asgi import SentryAsgiMiddleware

from api.db import close_db, open_db
from api.dev.downloads import router as dev_downloads_router
from api.internal import router as internal_router
from api.logger import log
from api.public import router as public_router
from api.settings import ALLOWED_ORIGINS, API_ROOT_PATH, PROVIDE_DOWNLOAD_ENDPOINTS, SENTRY_DSN

### Setup Sentry
if SENTRY_DSN:
    log.info("setting up sentry")
    sentry_sdk.init(dsn=SENTRY_DSN)


### Create the main API app


# setup logger
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = log
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s:\t%(message)s"))
    logger.addHandler(handler)

    open_db()

    yield

    close_db()


app = FastAPI(version="1.0", docs_url=None, redoc_url=None, lifespan=lifespan)


### Setup middleware
@app.middleware("http")
async def catch_exceptions_middleware(request: Request, call_next):
    """Middleware that wraps HTTP requests and catches exceptions.

    These need to be caught here in order to ensure that the
    CORS middleware is used for the response, otherwise the client
    gets CORS related errors instead of the actual error.

    Parameters
    ----------
    request : Request
    call_next : func
        next func in the chain to call
    """
    try:
        return await call_next(request)

    except Exception as ex:
        # log innermost 3 levels of exception
        message = "".join(traceback.format_exception(ex, limit=-3))
        logging.error("Error processing request:\n%s", message)
        return Response("Internal server error", status_code=500)


app.add_middleware(SentryAsgiMiddleware)

### Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


### Add the routes to the main app
router = APIRouter(prefix=API_ROOT_PATH)
app.include_router(router)

router.include_router(internal_router, prefix="/internal", include_in_schema=False)
router.include_router(public_router, prefix="/public")


# Add endpoints for downloading zip files in local development
# NOTE: these do not have url path prefixes
if PROVIDE_DOWNLOAD_ENDPOINTS:
    router.include_router(dev_downloads_router, prefix="/downloads", include_in_schema=False)
