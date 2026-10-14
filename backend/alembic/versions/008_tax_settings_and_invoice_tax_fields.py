"""tax_settings_invoice_tax_fields_and_inventory_transaction_deletion

Revision ID: 008_tax_and_grace_period
Revises: 007_printers_tables_tiers_payments
Create Date: 2026-10-14 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '008_tax_and_grace_period'
down_revision = '007_printers_tables_tiers_payments'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Add tax fields to invoices if missing
    if 'invoices' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('invoices')}
        if 'tax_enabled' not in cols:
            op.add_column('invoices', sa.Column('tax_enabled', sa.Boolean(), nullable=False, server_default='0'))
        if 'tax_rate' not in cols:
            op.add_column('invoices', sa.Column('tax_rate', sa.Float(), nullable=False, server_default='0.0'))
        if 'taxable_base' not in cols:
            op.add_column('invoices', sa.Column('taxable_base', sa.Float(), nullable=False, server_default='0.0'))
        if 'tax_amount' not in cols:
            op.add_column('invoices', sa.Column('tax_amount', sa.Float(), nullable=False, server_default='0.0'))
        if 'tax_label' not in cols:
            op.add_column('invoices', sa.Column('tax_label', sa.String(length=50), nullable=True))

    # 2. Add soft-deletion and auditing fields to inventory_transactions if missing
    if 'inventory_transactions' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('inventory_transactions')}
        if 'is_deleted' not in cols:
            op.add_column('inventory_transactions', sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='0'))
            op.create_index('ix_inventory_transactions_is_deleted', 'inventory_transactions', ['is_deleted'])
        if 'deleted_at' not in cols:
            op.add_column('inventory_transactions', sa.Column('deleted_at', sa.DateTime(), nullable=True))
        if 'deleted_by_id' not in cols:
            op.add_column('inventory_transactions', sa.Column('deleted_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))
        if 'deletion_reason' not in cols:
            op.add_column('inventory_transactions', sa.Column('deletion_reason', sa.String(length=255), nullable=True))


def downgrade() -> None:
    pass
