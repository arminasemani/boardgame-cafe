"""club license tables and salon role support

Revision ID: 012_license_system_and_salon_role
Revises: 011_non_boardgame_customer
Create Date: 2026-11-22 18:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "012_license_system_and_salon_role"
down_revision = "011_non_boardgame_customer"
branch_labels = None
depends_on = None


def _table_exists(inspector, table_name: str) -> bool:
    return table_name in inspector.get_table_names()


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not _table_exists(inspector, "license_state"):
        op.create_table(
            "license_state",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("installation_id", sa.String(length=64), nullable=False),
            sa.Column("license_token", sa.Text(), nullable=True),
            sa.Column("license_id", sa.String(length=64), nullable=True),
            sa.Column("product_id", sa.String(length=100), nullable=True),
            sa.Column("customer_id", sa.String(length=100), nullable=True),
            sa.Column("customer_name", sa.String(length=200), nullable=True),
            sa.Column("issued_at", sa.DateTime(), nullable=True),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("last_seen_utc", sa.DateTime(), nullable=True),
            sa.Column("watermark_mac", sa.String(length=128), nullable=True),
            sa.Column("clock_tampered", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("tamper_detected_at", sa.DateTime(), nullable=True),
            sa.Column("tamper_reason", sa.String(length=500), nullable=True),
            sa.Column("activated_at", sa.DateTime(), nullable=True),
            sa.Column("activated_by", sa.String(length=100), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        )
        op.create_index("ix_license_state_id", "license_state", ["id"], unique=False)
        op.create_index("ix_license_state_installation_id", "license_state", ["installation_id"], unique=True)
        op.create_index("ix_license_state_license_id", "license_state", ["license_id"], unique=False)

    if not _table_exists(inspector, "license_audit_logs"):
        op.create_table(
            "license_audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("event_type", sa.String(length=60), nullable=False),
            sa.Column("status", sa.String(length=40), nullable=False),
            sa.Column("license_id", sa.String(length=64), nullable=True),
            sa.Column("actor_username", sa.String(length=100), nullable=True),
            sa.Column("client_ip", sa.String(length=64), nullable=True),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        )
        op.create_index("ix_license_audit_logs_id", "license_audit_logs", ["id"], unique=False)
        op.create_index("ix_license_audit_logs_event_type", "license_audit_logs", ["event_type"], unique=False)
        op.create_index("ix_license_audit_logs_created_at", "license_audit_logs", ["created_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _table_exists(inspector, "license_audit_logs"):
        op.drop_table("license_audit_logs")
    if _table_exists(inspector, "license_state"):
        op.drop_table("license_state")
