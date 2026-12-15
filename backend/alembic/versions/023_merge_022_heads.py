"""merge the 022_cafe_tables_is_real and 022_money_numeric heads

Revision ID: 023_merge_022_heads
Revises: 022_cafe_tables_is_real, 022_money_numeric
Create Date: 2026-12-16 00:00:00.000000

Both 022 migrations branched from 021_kitchen_ticket_per_printer_snapshots,
leaving the script directory with two heads so ``alembic upgrade head`` failed
at startup. This merge revision reconnects them; it performs no schema changes.
"""
from alembic import op


revision = "023_merge_022_heads"
down_revision = ("022_cafe_tables_is_real", "022_money_numeric")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
