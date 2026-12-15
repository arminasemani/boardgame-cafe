"""Verify the cafe_tables.is_real migration, model column, and bootstrap patch.

The full Alembic chain is Postgres-only: migration 006 issues an ALTER that the
SQLite dialect rejects, so ``alembic upgrade head`` cannot be used as a portable
gate. This script checks the pieces that make migration 022 correct and the
column behaviour that the app actually depends on:

* migration 022 exists with the expected revision id and parent;
* the model column is non-nullable with a truthy server default;
* the non-Alembic bootstrap patch (``init_db._ADDED_COLUMNS``) is present;
* a freshly created SQLite table keeps the truthy default at the DB level.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import sqlalchemy as sa  # noqa: E402

from app.models.table import CafeTable  # noqa: E402
from init_db import _ADDED_COLUMNS  # noqa: E402

MIGRATION_FILE = BACKEND_DIR / "alembic" / "versions" / "022_cafe_tables_is_real.py"


def fail(message: str) -> None:
    raise SystemExit(f"MIGRATION_FAIL: {message}")


def check_model_column() -> None:
    column = CafeTable.__table__.columns.get("is_real")
    if column is None:
        fail("CafeTable.is_real column is missing")
    if column.nullable:
        fail("CafeTable.is_real must be NOT NULL")
    if column.server_default is None:
        fail("CafeTable.is_real must declare a server_default")
    if not isinstance(column.type, sa.Boolean):
        fail("CafeTable.is_real must be a Boolean column")


def check_bootstrap_patch() -> None:
    entry = [row for row in _ADDED_COLUMNS if row[:2] == ("cafe_tables", "is_real")]
    if not entry:
        fail("init_db._ADDED_COLUMNS is missing the cafe_tables/is_real patch")
    postgres_ddl, sqlite_ddl = entry[0][2], entry[0][3]
    if "NOT NULL" not in postgres_ddl.upper() or "TRUE" not in postgres_ddl.upper():
        fail("Postgres bootstrap DDL must be NOT NULL DEFAULT TRUE")
    if "NOT NULL" not in sqlite_ddl.upper() or "1" not in sqlite_ddl:
        fail("SQLite bootstrap DDL must be NOT NULL DEFAULT 1")


def check_migration_file() -> None:
    if not MIGRATION_FILE.exists():
        fail("migration 022_cafe_tables_is_real.py is missing")
    source = MIGRATION_FILE.read_text(encoding="utf-8")
    if '"022_cafe_tables_is_real"' not in source:
        fail("migration revision id is not 022_cafe_tables_is_real")
    down = re.search(r'down_revision\s*=\s*"([^"]+)"', source)
    if not down or down.group(1) != "021_kitchen_ticket_per_printer_snapshots":
        fail("migration down_revision is not 021_kitchen_ticket_per_printer_snapshots")
    if "add_column" not in source or "is_real" not in source:
        fail("migration upgrade does not add the is_real column")
    if "drop_column" not in source:
        fail("migration downgrade does not drop the is_real column")
    # The 022 upgrade must be self-contained: it should not depend on 006's
    # SQLite-incompatible constraint ALTER.
    if "drop_column" in source.split("def upgrade", 1)[1].split("def downgrade", 1)[0]:
        fail("migration upgrade should not drop columns")


def check_db_default() -> None:
    db_path = Path("/tmp/_verify_real_table_migration.db")
    if db_path.exists():
        db_path.unlink()
    check_engine = sa.create_engine(f"sqlite:///{db_path}")
    try:
        CafeTable.__table__.create(bind=check_engine)
        with check_engine.connect() as conn:
            info = conn.exec_driver_sql(
                "SELECT dflt_value, \"notnull\" FROM pragma_table_info('cafe_tables') "
                "WHERE name='is_real'"
            ).fetchone()
        if info is None:
            fail("cafe_tables.is_real was not created")
        default, not_null = info
        if default not in ("1", "true", "TRUE"):
            fail(f"cafe_tables.is_real default is not truthy (got {default!r})")
        if not int(not_null):
            fail("cafe_tables.is_real is not NOT NULL at the DB level")
        with check_engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO cafe_tables (table_number, capacity, status, created_at) "
                "VALUES (99, 4, 'Available', CURRENT_TIMESTAMP)"
            )
            stored = conn.exec_driver_sql(
                "SELECT is_real FROM cafe_tables WHERE table_number = 99"
            ).fetchone()[0]
        if int(stored) != 1:
            fail("inserted row did not default is_real to truthy")
    finally:
        check_engine.dispose()
        db_path.unlink(missing_ok=True)


def main() -> None:
    check_model_column()
    check_bootstrap_patch()
    check_migration_file()
    check_db_default()
    print("MIGRATION_022_OK")


if __name__ == "__main__":
    main()
