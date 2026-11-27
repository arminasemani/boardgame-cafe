"""item notes, os printer support, and immutable kitchen receipt snapshots

Revision ID: 014_item_notes_os_printers_receipt_snapshots
Revises: 013_print_templates_usb_discounts
Create Date: 2026-11-27 18:30:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "014_item_notes_os_printers_receipt_snapshots"
down_revision = "013_print_templates_usb_discounts"
branch_labels = None
depends_on = None


def _col_exists(inspector, table_name: str, col_name: str) -> bool:
    if table_name not in inspector.get_table_names():
        return False
    return any(c["name"] == col_name for c in inspector.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not _col_exists(inspector, "order_items", "notes"):
        op.add_column("order_items", sa.Column("notes", sa.String(length=300), nullable=True))

    if not _col_exists(inspector, "kitchen_printers", "os_printer_name"):
        op.add_column("kitchen_printers", sa.Column("os_printer_name", sa.String(length=255), nullable=True))

    kt_cols = [
        ("short_receipt_number", sa.Column("short_receipt_number", sa.String(length=24), nullable=True)),
        ("recipient_name", sa.Column("recipient_name", sa.String(length=120), nullable=True)),
        ("snapshot_json", sa.Column("snapshot_json", sa.Text(), nullable=True)),
        ("rendered_html", sa.Column("rendered_html", sa.Text(), nullable=True)),
        ("resend_count", sa.Column("resend_count", sa.Integer(), nullable=False, server_default=sa.text("0"))),
    ]
    for col_name, col_def in kt_cols:
        if not _col_exists(inspector, "kitchen_tickets", col_name):
            op.add_column("kitchen_tickets", col_def)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for col_name in ("resend_count", "rendered_html", "snapshot_json", "recipient_name", "short_receipt_number"):
        if _col_exists(inspector, "kitchen_tickets", col_name):
            op.drop_column("kitchen_tickets", col_name)
    if _col_exists(inspector, "kitchen_printers", "os_printer_name"):
        op.drop_column("kitchen_printers", "os_printer_name")
    if _col_exists(inspector, "order_items", "notes"):
        op.drop_column("order_items", "notes")
