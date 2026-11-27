"""print templates, usb printers, and targeted settlement discounts

Revision ID: 013_print_templates_usb_discounts
Revises: 012_license_system_and_salon_role
Create Date: 2026-11-26 19:20:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "013_print_templates_usb_discounts"
down_revision = "012_license_system_and_salon_role"
branch_labels = None
depends_on = None


def _col_exists(inspector, table_name: str, col_name: str) -> bool:
    if table_name not in inspector.get_table_names():
        return False
    return any(c["name"] == col_name for c in inspector.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # 1. USB printer columns on kitchen_printers
    usb_cols = [
        ("usb_vendor_id", sa.Column("usb_vendor_id", sa.String(length=16), nullable=True)),
        ("usb_product_id", sa.Column("usb_product_id", sa.String(length=16), nullable=True)),
        ("usb_device_path", sa.Column("usb_device_path", sa.String(length=255), nullable=True)),
        ("usb_interface", sa.Column("usb_interface", sa.Integer(), nullable=False, server_default=sa.text("0"))),
        ("usb_in_endpoint", sa.Column("usb_in_endpoint", sa.String(length=16), nullable=True)),
        ("usb_out_endpoint", sa.Column("usb_out_endpoint", sa.String(length=16), nullable=True)),
    ]
    for col_name, col_def in usb_cols:
        if not _col_exists(inspector, "kitchen_printers", col_name):
            op.add_column("kitchen_printers", col_def)

    # 2. Targeted discount metadata on invoices
    inv_cols = [
        ("discount_target", sa.Column("discount_target", sa.String(length=30), nullable=True, server_default="invoice")),
        ("discount_type", sa.Column("discount_type", sa.String(length=20), nullable=True, server_default="fixed")),
        ("discount_value", sa.Column("discount_value", sa.Float(), nullable=False, server_default=sa.text("0"))),
        ("custom_discount_amount", sa.Column("custom_discount_amount", sa.Float(), nullable=False, server_default=sa.text("0"))),
        ("membership_discount_amount", sa.Column("membership_discount_amount", sa.Float(), nullable=False, server_default=sa.text("0"))),
        ("discount_breakdown_json", sa.Column("discount_breakdown_json", sa.Text(), nullable=True)),
    ]
    for col_name, col_def in inv_cols:
        if not _col_exists(inspector, "invoices", col_name):
            op.add_column("invoices", col_def)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for col_name in (
        "discount_breakdown_json",
        "membership_discount_amount",
        "custom_discount_amount",
        "discount_value",
        "discount_type",
        "discount_target",
    ):
        if _col_exists(inspector, "invoices", col_name):
            op.drop_column("invoices", col_name)

    for col_name in (
        "usb_out_endpoint",
        "usb_in_endpoint",
        "usb_interface",
        "usb_device_path",
        "usb_product_id",
        "usb_vendor_id",
    ):
        if _col_exists(inspector, "kitchen_printers", col_name):
            op.drop_column("kitchen_printers", col_name)
