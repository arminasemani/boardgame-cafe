from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

try:  # `event` is unavailable in the lightweight test compatibility shim.
    from sqlalchemy import event as _sa_event
except ImportError:  # pragma: no cover - only hit under the compat runtime
    _sa_event = None


def _normalize_url(url: str) -> str:
    """Force the explicit psycopg2 driver so SQLAlchemy never looks for `psycopg`."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    if url.startswith("postgresql://") and not url.startswith("postgresql+"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def _enable_sqlite_pragmas(engine) -> None:
    """Apply per-connection SQLite pragmas that reduce lock contention.

    WAL lets readers and a writer proceed concurrently, and `busy_timeout`
    makes writers wait for a lock instead of immediately raising
    "database is locked".
    """
    if _sa_event is None:
        return

    @_sa_event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute(f"PRAGMA busy_timeout={int(settings.SQLITE_BUSY_TIMEOUT_MS)}")
        finally:
            cursor.close()


def _build_engine(url: str):
    sqlite = _is_sqlite(url)
    if sqlite:
        connect_args = {"check_same_thread": False}
        # A local file DB needs no connection health checks or recycling.
        engine = create_engine(url, connect_args=connect_args)
        _enable_sqlite_pragmas(engine)
        return engine

    connect_args = {"options": "-c timezone=UTC"} if "postgres" in url else {}
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args=connect_args,
    )


db_url = _normalize_url(settings.DATABASE_URL)
engine = _build_engine(db_url)

if "postgres" in db_url and ("localhost" in db_url or "127.0.0.1" in db_url):
    try:
        # Quick test connection to local PostgreSQL so a missing server is detected
        # at startup rather than on the first request.
        with engine.connect():
            pass
    except Exception as exc:
        if settings.ALLOW_SQLITE_FALLBACK:
            print(
                f"⚠️ پایگاه داده PostgreSQL محلی یافت نشد ({exc}). "
                "به دلیل فعال بودن ALLOW_SQLITE_FALLBACK، از دیتابیس SQLite استفاده می‌شود..."
            )
            db_url = "sqlite:///./boardgame_cafe.db"
            engine = _build_engine(db_url)
        else:
            raise RuntimeError(
                "اتصال به پایگاه داده PostgreSQL برقرار نشد و ALLOW_SQLITE_FALLBACK غیرفعال است. "
                "برای جلوگیری از جابه‌جایی خودکار دیتابیس، اتصال PostgreSQL را بررسی کنید "
                "یا برای توسعه محلی ALLOW_SQLITE_FALLBACK=true را تنظیم کنید. "
                f"(جزئیات خطا: {exc})"
            ) from exc

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
