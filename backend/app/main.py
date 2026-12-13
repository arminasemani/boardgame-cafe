import inspect

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.core.database import engine, Base
from app.api.v1 import api_router
from app.api.v1 import pos_html
from app.core.security_middleware import SecurityMiddleware
import app.models  # ensure models are registered with Base.metadata

# Create tables on startup if not already created (useful for quick local dev / SQLite)
Base.metadata.create_all(bind=engine)
try:
    from sqlalchemy import text
    with engine.begin() as _conn:
        if engine.dialect.name == "postgresql":
            _conn.execute(text("ALTER TABLE invoice_items ALTER COLUMN notes TYPE TEXT"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS is_manual BOOLEAN NOT NULL DEFAULT FALSE"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS is_historical BOOLEAN NOT NULL DEFAULT FALSE"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS checkout_time TIMESTAMP WITHOUT TIME ZONE"))
            _conn.execute(text("ALTER TABLE invoice_items ADD COLUMN IF NOT EXISTS price_at_time_of_invoice DOUBLE PRECISION"))
            _conn.execute(text("ALTER TABLE order_items ADD COLUMN IF NOT EXISTS price_at_time_of_invoice DOUBLE PRECISION"))
            _conn.execute(text("ALTER TABLE session_participants ADD COLUMN IF NOT EXISTS price_at_time_of_invoice DOUBLE PRECISION"))
            _conn.execute(text("ALTER TABLE checkouts ADD COLUMN IF NOT EXISTS checkout_time TIMESTAMP WITHOUT TIME ZONE"))
            _conn.execute(text("ALTER TABLE checkouts ADD COLUMN IF NOT EXISTS is_manual BOOLEAN NOT NULL DEFAULT FALSE"))
            _conn.execute(text("ALTER TABLE checkouts ADD COLUMN IF NOT EXISTS is_historical BOOLEAN NOT NULL DEFAULT FALSE"))
            # Boardgame Ownership, Personnel Snapshot & Google Sheets Sync Columns
            _conn.execute(text("ALTER TABLE boardgames ADD COLUMN IF NOT EXISTS owner_name VARCHAR(100) NOT NULL DEFAULT 'کافه'"))
            _conn.execute(text("ALTER TABLE boardgames ADD COLUMN IF NOT EXISTS ownership_type VARCHAR(30) NOT NULL DEFAULT 'cafe'"))
            _conn.execute(text("ALTER TABLE boardgames ADD COLUMN IF NOT EXISTS is_original BOOLEAN NOT NULL DEFAULT TRUE"))
            _conn.execute(text("ALTER TABLE boardgames ADD COLUMN IF NOT EXISTS custom_position_text VARCHAR(100)"))
            _conn.execute(text("ALTER TABLE boardgames ADD COLUMN IF NOT EXISTS personnel_json TEXT"))
            # POS port & Invoice thermal printer flag
            _conn.execute(text("ALTER TABLE payment_methods ADD COLUMN IF NOT EXISTS pos_port VARCHAR(100)"))
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS is_invoice_selected BOOLEAN NOT NULL DEFAULT FALSE"))
            _conn.execute(text("ALTER TABLE cafe_tables ADD COLUMN IF NOT EXISTS non_boardgame_customer_id INTEGER"))
            # USB printer & targeted discount columns (Migration 013)
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS usb_vendor_id VARCHAR(16)"))
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS usb_product_id VARCHAR(16)"))
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS usb_device_path VARCHAR(255)"))
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS usb_interface INTEGER NOT NULL DEFAULT 0"))
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS usb_in_endpoint VARCHAR(16)"))
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS usb_out_endpoint VARCHAR(16)"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS discount_target VARCHAR(30) DEFAULT 'invoice'"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS discount_type VARCHAR(20) DEFAULT 'fixed'"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS discount_value DOUBLE PRECISION NOT NULL DEFAULT 0"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS custom_discount_amount DOUBLE PRECISION NOT NULL DEFAULT 0"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS membership_discount_amount DOUBLE PRECISION NOT NULL DEFAULT 0"))
            _conn.execute(text("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS discount_breakdown_json TEXT"))
            # Migration 014: item notes, OS printers, immutable kitchen snapshots
            _conn.execute(text("ALTER TABLE order_items ADD COLUMN IF NOT EXISTS notes VARCHAR(300)"))
            _conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS os_printer_name VARCHAR(255)"))
            _conn.execute(text("ALTER TABLE kitchen_tickets ADD COLUMN IF NOT EXISTS short_receipt_number VARCHAR(24)"))
            _conn.execute(text("ALTER TABLE kitchen_tickets ADD COLUMN IF NOT EXISTS recipient_name VARCHAR(120)"))
            _conn.execute(text("ALTER TABLE kitchen_tickets ADD COLUMN IF NOT EXISTS snapshot_json TEXT"))
            _conn.execute(text("ALTER TABLE kitchen_tickets ADD COLUMN IF NOT EXISTS rendered_html TEXT"))
            _conn.execute(text("ALTER TABLE kitchen_tickets ADD COLUMN IF NOT EXISTS resend_count INTEGER NOT NULL DEFAULT 0"))
        elif engine.dialect.name == "sqlite":
            for stmt in [
                "ALTER TABLE invoices ADD COLUMN is_manual BOOLEAN NOT NULL DEFAULT 0",
                "ALTER TABLE invoices ADD COLUMN is_historical BOOLEAN NOT NULL DEFAULT 0",
                "ALTER TABLE invoices ADD COLUMN checkout_time DATETIME",
                "ALTER TABLE invoice_items ADD COLUMN price_at_time_of_invoice FLOAT",
                "ALTER TABLE order_items ADD COLUMN price_at_time_of_invoice FLOAT",
                "ALTER TABLE session_participants ADD COLUMN price_at_time_of_invoice FLOAT",
                "ALTER TABLE checkouts ADD COLUMN checkout_time DATETIME",
                "ALTER TABLE checkouts ADD COLUMN is_manual BOOLEAN NOT NULL DEFAULT 0",
                "ALTER TABLE checkouts ADD COLUMN is_historical BOOLEAN NOT NULL DEFAULT 0",
                "ALTER TABLE boardgames ADD COLUMN owner_name VARCHAR(100) NOT NULL DEFAULT 'کافه'",
                "ALTER TABLE boardgames ADD COLUMN ownership_type VARCHAR(30) NOT NULL DEFAULT 'cafe'",
                "ALTER TABLE boardgames ADD COLUMN is_original BOOLEAN NOT NULL DEFAULT 1",
                "ALTER TABLE boardgames ADD COLUMN custom_position_text VARCHAR(100)",
                "ALTER TABLE boardgames ADD COLUMN personnel_json TEXT",
                "ALTER TABLE payment_methods ADD COLUMN pos_port VARCHAR(100)",
                "ALTER TABLE kitchen_printers ADD COLUMN is_invoice_selected BOOLEAN NOT NULL DEFAULT 0",
                "ALTER TABLE cafe_tables ADD COLUMN non_boardgame_customer_id INTEGER",
                "ALTER TABLE kitchen_printers ADD COLUMN usb_vendor_id VARCHAR(16)",
                "ALTER TABLE kitchen_printers ADD COLUMN usb_product_id VARCHAR(16)",
                "ALTER TABLE kitchen_printers ADD COLUMN usb_device_path VARCHAR(255)",
                "ALTER TABLE kitchen_printers ADD COLUMN usb_interface INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE kitchen_printers ADD COLUMN usb_in_endpoint VARCHAR(16)",
                "ALTER TABLE kitchen_printers ADD COLUMN usb_out_endpoint VARCHAR(16)",
                "ALTER TABLE invoices ADD COLUMN discount_target VARCHAR(30) DEFAULT 'invoice'",
                "ALTER TABLE invoices ADD COLUMN discount_type VARCHAR(20) DEFAULT 'fixed'",
                "ALTER TABLE invoices ADD COLUMN discount_value FLOAT NOT NULL DEFAULT 0",
                "ALTER TABLE invoices ADD COLUMN custom_discount_amount FLOAT NOT NULL DEFAULT 0",
                "ALTER TABLE invoices ADD COLUMN membership_discount_amount FLOAT NOT NULL DEFAULT 0",
                "ALTER TABLE invoices ADD COLUMN discount_breakdown_json TEXT",
                "ALTER TABLE order_items ADD COLUMN notes VARCHAR(300)",
                "ALTER TABLE kitchen_printers ADD COLUMN os_printer_name VARCHAR(255)",
                "ALTER TABLE kitchen_tickets ADD COLUMN short_receipt_number VARCHAR(24)",
                "ALTER TABLE kitchen_tickets ADD COLUMN recipient_name VARCHAR(120)",
                "ALTER TABLE kitchen_tickets ADD COLUMN snapshot_json TEXT",
                "ALTER TABLE kitchen_tickets ADD COLUMN rendered_html TEXT",
                "ALTER TABLE kitchen_tickets ADD COLUMN resend_count INTEGER NOT NULL DEFAULT 0",
            ]:
                try:
                    _conn.execute(text(stmt))
                except Exception:
                    pass
except Exception:
    pass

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
    allow_origin_regex=".*",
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
