"""persist per-printer kitchen snapshots so resend keeps station routing

Revision ID: 021_kitchen_ticket_per_printer_snapshots
Revises: 020_invoice_non_boardgame_flag
Create Date: 2026-12-15 00:00:00.000000

Kitchen tickets store one master snapshot (union of all items) plus the list of
target printers. Resending used that master snapshot for every printer, so
per-item routing was lost and each station received the full ticket. This adds a
column holding ``{printer_id: snapshot}`` captured at dispatch time.
"""
from alembic import op
import sqlalchemy as sa


revision = "021_kitchen_ticket_per_printer_snapshots"
down_revision = "020_invoice_non_boardgame_flag"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "kitchen_tickets" not in set(inspector.get_table_names()):
        return
    existing = {c["name"] for c in inspector.get_columns("kitchen_tickets")}
    if "per_printer_snapshots_json" not in existing:
        op.add_column(
            "kitchen_tickets",
            sa.Column("per_printer_snapshots_json", sa.Text(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "kitchen_tickets" not in set(inspector.get_table_names()):
        return
    existing = {c["name"] for c in inspector.get_columns("kitchen_tickets")}
    if "per_printer_snapshots_json" in existing:
        op.drop_column("kitchen_tickets", "per_printer_snapshots_json")
