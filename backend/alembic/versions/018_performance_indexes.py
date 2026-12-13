"""add indexes for hot table/order/session/reservation/report queries

Revision ID: 018_performance_indexes
Revises: 017_staff_accounts_multi_payment
Create Date: 2026-12-13 00:00:00.000000

Performance audit P1-1: these columns are filtered heavily by the dashboard,
tables and reports endpoints but were not indexed, forcing sequential scans.
"""
from alembic import op
import sqlalchemy as sa


revision = "018_performance_indexes"
down_revision = "017_staff_accounts_multi_payment"
branch_labels = None
depends_on = None


# (index name, table, columns)
_INDEXES = [
    ("ix_orders_session_id", "orders", ["session_id"]),
    ("ix_orders_table_id", "orders", ["table_id"]),
    ("ix_game_sessions_status", "game_sessions", ["status"]),
    ("ix_cafe_tables_status", "cafe_tables", ["status"]),
    ("ix_reservations_status", "reservations", ["status"]),
    ("ix_invoices_report", "invoices", ["created_at", "is_deleted", "is_voided", "payment_status"]),
]


def _existing_index_names(inspector, table_name):
    try:
        return {ix["name"] for ix in inspector.get_indexes(table_name)}
    except Exception:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    for name, table, columns in _INDEXES:
        if table not in tables:
            continue
        if name in _existing_index_names(inspector, table):
            continue
        op.create_index(name, table, columns)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    for name, table, _columns in reversed(_INDEXES):
        if table not in tables:
            continue
        if name not in _existing_index_names(inspector, table):
            continue
        op.drop_index(name, table_name=table)
