import inspect

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.api.v1 import api_router
from app.api.v1 import pos_html
from app.core.security_middleware import SecurityMiddleware
import app.models  # ensure models are registered with Base.metadata

# NOTE: This module intentionally performs no DDL at import time. Schema creation
# and upgrades are owned by Alembic (Docker/Render) and by the explicit
# ``init_db.py`` bootstrap (local dev and the packaged Windows build). Keeping the
# import side-effect free avoids ~36 ALTER statements and a ``create_all``
# reflection on every process start (performance audit P1-4).

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Start background periodic worker (Cron job) for Two-Way Google Sheets Sync
try:
    from app.services.google_sheets_service import start_google_sheets_background_worker
    start_google_sheets_background_worker()
except Exception:
    pass

# Combined licence + Normal Cafe Mode enforcement (single shared DB session,
# cached licence evaluation). Added before CORSMiddleware so CORS headers are
# always attached.
app.add_middleware(SecurityMiddleware)

# CORS Middleware supporting both container and local origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Gzip compression for large JSON payloads. Registered last so it wraps every
# response, including CORS and licence-error responses. Already-compressed
# payloads (xlsx exports, zip/gzip, images, fonts, SSE) are skipped to avoid
# double compression. ``compresslevel``/``exclude_content_types`` are applied
# only when the installed Starlette supports them.
_gzip_params = inspect.signature(GZipMiddleware.__init__).parameters
_gzip_kwargs = {"minimum_size": settings.GZIP_MINIMUM_SIZE}
if "compresslevel" in _gzip_params:
    _gzip_kwargs["compresslevel"] = settings.GZIP_COMPRESS_LEVEL
if "exclude_content_types" in _gzip_params:
    _gzip_kwargs["exclude_content_types"] = tuple(
        _gzip_params["exclude_content_types"].default
    ) + ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",)
app.add_middleware(GZipMiddleware, **_gzip_kwargs)

app.include_router(api_router, prefix=settings.API_V1_STR)
app.include_router(pos_html.router, prefix="/pos", tags=["POS Basic HTML"])

@app.get("/")
def root():
    return {
        "message": "به سامانه جامع مدیریت کافه بردگیم خوش آمدید",
        "system": "Boardgame Café Management System",
        "docs_url": "/docs",
        "api_v1": settings.API_V1_STR
    }

@app.get("/health")
def healthcheck():
    return {"status": "ok", "version": settings.VERSION}
