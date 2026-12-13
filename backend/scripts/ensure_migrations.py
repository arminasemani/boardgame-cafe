"""Run Alembic migrations only when the database is not already at head.

Historically the backend container executed ``alembic upgrade head`` on every
start, which costs ~3.6 s even when nothing needs to change. This helper:

* compares the database's ``alembic_version`` with the latest revision and
  exits immediately when they match;
* runs ``alembic upgrade head`` when the database is behind;
* stamps ``head`` for legacy databases that were created by ``create_all``
  (local dev / packaged builds) and therefore have tables but no version row.

Usage (from the backend directory or the container's /app):

    python scripts/ensure_migrations.py [--force]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import sqlalchemy as sa  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402

from app.core.database import engine  # noqa: E402


def _alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return cfg


def _head_revision(cfg: Config) -> str | None:
    return ScriptDirectory.from_config(cfg).get_current_head()


def _current_revision() -> tuple[str | None, bool, list[str]]:
    """Return (version, has_version_table, application_tables)."""
    with engine.connect() as conn:
        inspector = sa.inspect(conn)
        tables = inspector.get_table_names()
        if "alembic_version" not in tables:
            return None, False, [t for t in tables]
        row = conn.execute(sa.text("SELECT version_num FROM alembic_version")).fetchone()
        return (row[0] if row else None), True, [t for t in tables if t != "alembic_version"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Run `alembic upgrade head` even when the database already reports head.",
    )
    args = parser.parse_args(argv)

    cfg = _alembic_config()
    head = _head_revision(cfg)
    current, has_version_table, app_tables = _current_revision()

    if current and current == head and not args.force:
        print(f"✅ Database schema is at head ({head}); skipping migrations.")
        return 0

    if not has_version_table and app_tables:
        # Tables exist but Alembic never tracked them (created by init_db.py /
        # create_all). The schema is current because init_db.py patches missing
        # columns, so record the head revision without replaying migrations.
        print(
            f"ℹ️  Existing schema without alembic_version; stamping {head} "
            f"({len(app_tables)} tables)."
        )
        command.stamp(cfg, "head")
        return 0

    print(f"🔄 Running migrations: {current or 'empty'} -> {head}")
    command.upgrade(cfg, "head")
    print("✅ Migrations complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
