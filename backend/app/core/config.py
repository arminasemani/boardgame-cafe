import os
from typing import List

try:
    from pydantic_settings import BaseSettings
except ImportError:
    try:
        from pydantic.v1 import BaseSettings
    except ImportError:
        from pydantic import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "سامانه مدیریت کافه بردگیم (Boardgame Café System)"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    SECRET_KEY: str = os.getenv("SECRET_KEY", "boardgame_cafe_super_secret_jwt_key_2026_change_in_production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Directory where application-level JSON backups are written. When empty, the
    # backend resolves `<backend>/backups` relative to this file (CWD-independent).
    BACKUP_DIR: str = os.getenv("BACKUP_DIR", "")
    
    # Database - explicitly use postgresql+psycopg2 driver
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", 
        "postgresql+psycopg2://postgres:postgres@localhost:5432/boardgame_cafe"
    )

    # When the configured PostgreSQL database is unreachable at startup, allow the
    # app to fall back to a local SQLite file. Disabled by default so that a
    # misconfigured database surfaces as a clear error instead of silently
    # switching to a different (empty) database.
    ALLOW_SQLITE_FALLBACK: bool = os.getenv("ALLOW_SQLITE_FALLBACK", "false").lower() in ("1", "true", "yes")
    # SQLite busy timeout in milliseconds (how long a connection waits for a lock
    # before raising "database is locked"). Only used for SQLite databases.
    SQLITE_BUSY_TIMEOUT_MS: int = int(os.getenv("SQLITE_BUSY_TIMEOUT_MS", "5000"))
    
    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    # Business Defaults
    DEFAULT_HOURLY_RATE_PER_PERSON: float = 80000.0  # Tomans per hour per player
    POINTS_AWARD_RATE: float = 0.01  # 1% of total spend converted to points
    # Currency display unit for the UI only. The database always stores Toman.
    DEFAULT_CURRENCY_MODE: str = "toman"  # "toman" | "rial"

    # License Verification (Public Key ONLY — NEVER store private key in app)
    LICENSE_PRODUCT_ID: str = os.getenv("LICENSE_PRODUCT_ID", "boardgame-cafe-erp")
    LICENSE_PUBLIC_KEY: str = os.getenv("LICENSE_PUBLIC_KEY", "")
    LICENSE_PUBLIC_KEY_PATH: str = os.getenv("LICENSE_PUBLIC_KEY_PATH", "")
    LICENSE_CLOCK_STATE_PATH: str = os.getenv("LICENSE_CLOCK_STATE_PATH", "/tmp/.bgc_license_clock_state.json")
    LICENSE_CLOCK_TOLERANCE_SECONDS: int = int(os.getenv("LICENSE_CLOCK_TOLERANCE_SECONDS", "300"))
    LICENSE_ENFORCEMENT_ENABLED: bool = os.getenv("LICENSE_ENFORCEMENT_ENABLED", "true").lower() not in ("0", "false", "no")
    # In-process cache for a successful licence evaluation (seconds). Keeps read
    # requests free of DB reads/writes while still re-verifying periodically.
    LICENSE_CACHE_TTL_SECONDS: int = int(os.getenv("LICENSE_CACHE_TTL_SECONDS", "30"))
    # Minimum interval between persisted `last_seen_utc` watermark advances (seconds).
    LICENSE_WATERMARK_INTERVAL_SECONDS: int = int(os.getenv("LICENSE_WATERMARK_INTERVAL_SECONDS", "60"))

    # Short-lived in-process cache for the dashboard aggregate response (seconds).
    # Deduplicates simultaneous polls from multiple tablets. Set to 0 to disable.
    DASHBOARD_CACHE_TTL_SECONDS: float = float(os.getenv("DASHBOARD_CACHE_TTL_SECONDS", "5"))

    # Short-lived in-process cache for the assembled UI settings payload (seconds).
    # Invalidated on every settings write. Set to 0 to disable.
    SETTINGS_CACHE_TTL_SECONDS: float = float(os.getenv("SETTINGS_CACHE_TTL_SECONDS", "30"))

    # Gzip response compression. Large JSON payloads (e.g. /tables/visual is
    # ~69 KB and compresses to ~3 KB) shrink substantially; the minimum size
    # keeps tiny responses uncompressed to avoid overhead.
    GZIP_MINIMUM_SIZE: int = int(os.getenv("GZIP_MINIMUM_SIZE", "1000"))
    GZIP_COMPRESS_LEVEL: int = int(os.getenv("GZIP_COMPRESS_LEVEL", "6"))

    class Config:
        case_sensitive = True
        env_file = ".env"
        extra = "allow"

settings = Settings()
