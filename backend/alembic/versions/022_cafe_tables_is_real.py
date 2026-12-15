"""add cafe_tables.is_real for physical-table statistics

Revision ID: 022_cafe_tables_is_real
Revises: 021_kitchen_ticket_per_printer_snapshots
Create Date: 2026-12-15 00:00:00.000000

Logical table entries (personnel, events, bookkeeping) must remain usable in
operations but be excluded from physical-table statistics. Existing rows are
backfilled as real so no statistic changes until a user explicitly tags a table.
"""
from alembic import op
import sqlalchemy as sa


revision = "022_cafe_tables_is_real"
down_revision = "021_kitchen_ticket_per_printer_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "cafe_tables" not in set(inspector.get_table_names()):
        return

    existing = {c["name"] for c in inspector.get_columns("cafe_tables")}
    if "is_real" not in existing:
        is_postgres = bind.dialect.name == "postgresql"
        op.add_column(
            "cafe_tables",
            sa.Column(
                "is_real",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("true" if is_postgres else "1"),
            ),
        )

    true_lit = "TRUE" if bind.dialect.name == "postgresql" else "1"
    op.execute(sa.text(f"UPDATE cafe_tables SET is_real = {true_lit} WHERE is_real IS NULL"))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "cafe_tables" not in set(inspector.get_table_names()):
        return
    existing = {c["name"] for c in inspector.get_columns("cafe_tables")}
    if "is_real" in existing:
        op.drop_column("cafe_tables", "is_real")
