"""club_tiers_staff_trash_item_printers

Revision ID: 010_club_tiers_staff_trash_item_printers
Revises: 009_pos_port_and_invoice_printer
Create Date: 2026-11-22 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "010_club_tiers_staff_trash_item_printers"
down_revision = "009_pos_port_and_invoice_printer"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    try:
        bind.execute(sa.text("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128);"))
    except Exception:
        pass

    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Membership levels: attendance-based tier fields
    if "membership_levels" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("membership_levels")}
        if "min_visits" not in cols:
            op.add_column(
                "membership_levels",
                sa.Column("min_visits", sa.Integer(), nullable=False, server_default=sa.text("0")),
            )
        if "visit_period" not in cols:
            op.add_column(
                "membership_levels",
                sa.Column("visit_period", sa.String(length=20), nullable=True, server_default=sa.text("'month'")),
            )

    # 2. Customers: optional paid membership expiry timestamp
    if "customers" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("customers")}
        if "paid_membership_expires_at" not in cols:
            op.add_column(
                "customers",
                sa.Column("paid_membership_expires_at", sa.DateTime(), nullable=True),
            )

    # 3. Employees: soft-delete & recycle bin metadata
    if "employees" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("employees")}
        if "is_deleted" not in cols:
            op.add_column(
                "employees",
                sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            )
            try:
                op.create_index("ix_employees_is_deleted", "employees", ["is_deleted"], unique=False)
            except Exception:
                pass
        if "deleted_at" not in cols:
            op.add_column("employees", sa.Column("deleted_at", sa.DateTime(), nullable=True))
        if "deleted_by_id" not in cols:
            op.add_column("employees", sa.Column("deleted_by_id", sa.Integer(), nullable=True))

    # 4. Products: per-menu-item printer routing
    if "products" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("products")}
        if "has_custom_printers" not in cols:
            op.add_column(
                "products",
                sa.Column("has_custom_printers", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            )

    if "product_printers" not in existing_tables:
        op.create_table(
            "product_printers",
            sa.Column("id", sa.Integer(), primary_key=True, index=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("printer_id", sa.Integer(), sa.ForeignKey("kitchen_printers.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("product_id", "printer_id", name="uq_product_printer"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "product_printers" in existing_tables:
        op.drop_table("product_printers")
