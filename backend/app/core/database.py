from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

# Normalize PostgreSQL driver URL to prevent SQLAlchemy 2.0 ModuleNotFoundError: No module named 'psycopg'
db_url = settings.DATABASE_URL
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)
elif db_url.startswith("postgresql://") and not db_url.startswith("postgresql+"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)

connect_args = {}
if db_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False
elif "postgres" in db_url:
    connect_args["options"] = "-c timezone=UTC"

try:
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args=connect_args
    )
    if "postgres" in db_url and ("localhost" in db_url or "127.0.0.1" in db_url):
        # Quick test connection to local PostgreSQL
        with engine.connect() as _test_conn:
            pass
except Exception as _e:
    if "postgres" in db_url and ("localhost" in db_url or "127.0.0.1" in db_url):
        print(f"⚠️ پایگاه داده PostgreSQL محلی یافت نشد ({_e}). فعال‌سازی خودکار دیتابیس SQLite...")
        db_url = "sqlite:///./boardgame_cafe.db"
        connect_args = {"check_same_thread": False}
        engine = create_engine(
            db_url,
            pool_pre_ping=True,
        pool_recycle=300,
            connect_args=connect_args
        )
    else:
        raise

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
