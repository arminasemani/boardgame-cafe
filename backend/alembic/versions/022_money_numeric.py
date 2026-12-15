"""store money as exact NUMERIC(14,2) instead of floating point (L1)

Revision ID: 022_money_numeric
Revises: 021_kitchen_ticket_per_printer_snapshots
Create Date: 2026-12-15 00:30:00.000000

All monetary amounts (invoice totals, order/line prices, staff-account balances,
game-service prices, table rates) were stored as ``Float``, so repeated
discount/tax/points math accumulated representation error. This migration
converts those columns to ``Numeric(14, 2)`` on PostgreSQL. SQLite dev/test
databases are created from the ORM metadata (already NUMERIC) and use type
affinity, so they are left untouched.
"""
from alembic import op
import sqlalchemy as sa


revision = "022_money_numeric"
down_revision = "021_kitchen_ticket_per_printer_snapshots"
branch_labels = None
depends_on = None


# table -> money columns that were declared as Float before this revision.
MONEY_COLUMNS = {
    "invoices": [
        "subtotal",
        "game_service_fee",
        "orders_fee",
        "discount_amount",
        "discount_value",
        "custom_discount_amount",
        "membership_discount_amount",
        "final_amount",
        "taxable_base",
        "tax_amount",
    ],
    "invoice_items": ["unit_price", "price_at_time_of_invoice", "total_price"],
    "payments": ["amount"],
    "orders": ["total_price"],
    "order_items": ["unit_price", "price_at_time_of_invoice", "total_price"],
    "products": ["price"],
    "session_participants": ["applied_hourly_rate", "price_at_time_of_invoice", "total_charge"],
    "checkouts": ["game_fee", "orders_fee", "total_amount", "discount_amount", "final_amount"],
    "staff_account_transactions": [
        "amount",
        "old_balance",
        "new_balance",
        "difference",
        "balance_after",
    ],
    "employees": ["account_balance"],
    "customers": ["total_spending"],
    "membership_levels": ["min_spend"],
    "cafe_tables": ["custom_hourly_rate"],
    "game_service_items": ["price"],
    "session_game_services": ["unit_price", "total_price"],
}


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    for table, columns in MONEY_COLUMNS.items():
        if table not in tables:
            continue
        existing = {c["name"] for c in inspector.get_columns(table)}
        for column in columns:
            if column in existing:
                op.alter_column(
                    table,
                    column,
                    existing_type=sa.Float(),
                    type_=sa.Numeric(14, 2),
                    existing_nullable=True,
                    postgresql_using=f'"{column}"::numeric(14, 2)',
                )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    for table, columns in MONEY_COLUMNS.items():
        if table not in tables:
            continue
        existing = {c["name"] for c in inspector.get_columns(table)}
        for column in columns:
            if column in existing:
                op.alter_column(
                    table,
                    column,
                    existing_type=sa.Numeric(14, 2),
                    type_=sa.Float(),
                    existing_nullable=True,
                    postgresql_using=f'"{column}"::double precision',
                )
