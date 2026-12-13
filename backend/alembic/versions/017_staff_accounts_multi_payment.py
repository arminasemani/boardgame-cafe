"""add staff accounts ledger, employee account_balance, and payment allocations support

Revision ID: 017_staff_accounts_multi_payment
Revises: 016_grouped_orders_and_partial_settlement
Create Date: 2026-12-02 15:30:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "017_staff_accounts_multi_payment"
down_revision = "016_grouped_orders_and_partial_settlement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "employees" in tables:
        emp_cols = {c["name"] for c in inspector.get_columns("employees")}
        if "account_balance" not in emp_cols:
            op.add_column(
                "employees",
                sa.Column("account_balance", sa.Float(), nullable=False, server_default="0"),
            )

    if "payments" in tables:
        pay_cols = {c["name"] for c in inspector.get_columns("payments")}
        if "notes" not in pay_cols:
            op.add_column(
                "payments",
                sa.Column("notes", sa.String(255), nullable=True),
            )

    if "staff_account_transactions" not in tables:
        op.create_table(
            "staff_account_transactions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("amount", sa.Float(), nullable=False),
            sa.Column("old_balance", sa.Float(), nullable=False, server_default="0"),
            sa.Column("new_balance", sa.Float(), nullable=False, server_default="0"),
            sa.Column("difference", sa.Float(), nullable=False, server_default="0"),
            sa.Column("balance_after", sa.Float(), nullable=False, server_default="0"),
            sa.Column("transaction_type", sa.String(40), nullable=False, server_default="settlement_charge"),
            sa.Column("source", sa.String(60), nullable=False, server_default="table_settlement"),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("actor_username", sa.String(100), nullable=False, server_default="system"),
            sa.Column("idempotency_key", sa.String(120), nullable=True, unique=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "staff_account_transactions" in tables:
        op.drop_table("staff_account_transactions")
    if "payments" in tables:
        pay_cols = {c["name"] for c in inspector.get_columns("payments")}
        if "notes" in pay_cols:
            op.drop_column("payments", "notes")
    if "employees" in tables:
        emp_cols = {c["name"] for c in inspector.get_columns("employees")}
        if "account_balance" in emp_cols:
            op.drop_column("employees", "account_balance")
