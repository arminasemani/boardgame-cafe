from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.core.database import engine, Base
from app.api.v1 import api_router
import app.models  # ensure models are registered with Base.metadata

# Create tables on startup if not already created (useful for quick local dev / SQLite)
Base.metadata.create_all(bind=engine)
try:
    from sqlalchemy import text
    with engine.begin() as _conn:
        if engine.dialect.name == "postgresql":
            _conn.execute(text("ALTER TABLE invoice_items ALTER COLUMN notes TYPE TEXT"))
except Exception:
    pass

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS Middleware supporting both container and local origins
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=".*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)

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
