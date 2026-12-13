"""add columns that were previously patched from app.main at import time

Revision ID: 019_columns_previously_patched_at_import
Revises: 018_performance_indexes
Create Date: 2026-12-13 00:00:00.000000

Performance audit P1-4: ``app.main`` used to run ``create_all`` plus ~36
``ALTER TABLE`` statements on every import. The DDL moved to ``init_db.py``
(local dev / packaged Windows build); this migration brings Alembic-managed
databases to the same schema so the import can stay side-effect free.

Every step is guarded by an inspector check, so databases that already received
these columns from the old import-time patch are left untouched.
"""
from alembic import op
import sqlalchemy as sa


revision = "019_columns_previously_patched_at_import"
down_revision = "018_performance_indexes"
branch_labels = None
depends_on = None


def _bool_default(bind) -> str:
    return "false" if bind.dialect.name == "postgresql" else "0"


def _add_missing_columns(inspector, table, columns):
    if table not in set(inspector.get_table_names()):
        return
    existing = {c["name"] for c in inspector.get_columns(table)}
    for column in columns:
        if column.name in existing:
            continue
        op.add_column(table, column)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    bool_default = _bool_default(bind)
    tables = set(inspector.get_table_names())

    # Tables that only ever existed via ``create_all`` at import time.
    if "boardgame_personnel" not in tables and "boardgames" in tables and "users" in tables:
        op.create_table(
            "boardgame_personnel",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("boardgame_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("employee_id", sa.Integer(), nullable=True),
            sa.Column("personnel_name", sa.String(length=100), nullable=True),
            sa.Column("role_note", sa.String(length=100), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["boardgame_id"], ["boardgames.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("boardgame_id", "user_id", name="uq_boardgame_user_personnel"),
        )
        op.create_index("ix_boardgame_personnel_id", "boardgame_personnel", ["id"])
        op.create_index("ix_boardgame_personnel_boardgame_id", "boardgame_personnel", ["boardgame_id"])
        op.create_index("ix_boardgame_personnel_user_id", "boardgame_personnel", ["user_id"])
        op.create_index("ix_boardgame_personnel_employee_id", "boardgame_personnel", ["employee_id"])

    if "google_sheets_sync_queue" not in tables and "boardgames" in tables:
        op.create_table(
            "google_sheets_sync_queue",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("boardgame_id", sa.Integer(), nullable=True),
            sa.Column("operation", sa.String(length=30), nullable=False, server_default="UPSERT_ROW"),
            sa.Column("payload_json", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("next_retry_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["boardgame_id"], ["boardgames.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_google_sheets_sync_queue_id", "google_sheets_sync_queue", ["id"])
        op.create_index("ix_google_sheets_sync_queue_boardgame_id", "google_sheets_sync_queue", ["boardgame_id"])
        op.create_index("ix_google_sheets_sync_queue_status", "google_sheets_sync_queue", ["status"])

    _add_missing_columns(
        inspector,
        "invoices",
        [
            sa.Column("is_manual", sa.Boolean(), nullable=False, server_default=sa.text(bool_default)),
            sa.Column("is_historical", sa.Boolean(), nullable=False, server_default=sa.text(bool_default)),
            sa.Column("checkout_time", sa.DateTime(), nullable=True),
        ],
    )

    _add_missing_columns(
        inspector,
        "checkouts",
        [
            sa.Column("checkout_time", sa.DateTime(), nullable=True),
            sa.Column("is_manual", sa.Boolean(), nullable=False, server_default=sa.text(bool_default)),
            sa.Column("is_historical", sa.Boolean(), nullable=False, server_default=sa.text(bool_default)),
        ],
    )

    _add_missing_columns(
        inspector,
        "boardgames",
        [
            sa.Column("owner_name", sa.String(length=100), nullable=False, server_default="کافه"),
            sa.Column("ownership_type", sa.String(length=30), nullable=False, server_default="cafe"),
            sa.Column("is_original", sa.Boolean(), nullable=False, server_default=sa.text("true" if bind.dialect.name == "postgresql" else "1")),
            sa.Column("custom_position_text", sa.String(length=100), nullable=True),
            sa.Column("personnel_json", sa.Text(), nullable=True),
        ],
    )

    _add_missing_columns(
        inspector,
        "payments",
        [sa.Column("notes", sa.String(length=255), nullable=True)],
    )

    # Price snapshots used by billing; previously only created via create_all.
    for table in ("invoice_items", "order_items", "session_participants"):
        _add_missing_columns(
            inspector,
            table,
            [sa.Column("price_at_time_of_invoice", sa.Float(), nullable=True)],
        )

    # invoice_items.notes was VARCHAR in the original schema; the model uses Text.
    if bind.dialect.name == "postgresql" and "invoice_items" in set(inspector.get_table_names()):
        notes_col = next(
            (c for c in inspector.get_columns("invoice_items") if c["name"] == "notes"),
            None,
        )
        notes_type = notes_col["type"] if notes_col else None
        if notes_type is not None and not isinstance(notes_type, sa.Text):
            op.alter_column(
                "invoice_items",
                "notes",
                existing_type=notes_type,
                type_=sa.Text(),
                existing_nullable=True,
            )


def downgrade() -> None:
    # Columns are intentionally kept: they may predate this revision and dropping
    # them would lose data. Downgrading is a no-op.
    pass
