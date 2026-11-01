"""tax_and_grace_period

Revision ID: 008_tax_and_grace_period
Revises: 007_printers_tables_tiers_payments
Create Date: 2026-10-13 18:00:00.000000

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

    # 1. Invoice Tax fields
    if 'invoices' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('invoices')}
        if 'tax_enabled' not in cols:
            op.add_column('invoices', sa.Column('tax_enabled', sa.Boolean(), default=False, nullable=False, server_default=sa.text('false')))
        if 'tax_rate' not in cols:
            op.add_column('invoices', sa.Column('tax_rate', sa.Float(), default=0.0, nullable=False, server_default=sa.text('0.0')))
        if 'taxable_base' not in cols:
            op.add_column('invoices', sa.Column('taxable_base', sa.Float(), default=0.0, nullable=False, server_default=sa.text('0.0')))
        if 'tax_amount' not in cols:
            op.add_column('invoices', sa.Column('tax_amount', sa.Float(), default=0.0, nullable=False, server_default=sa.text('0.0')))
        if 'tax_label' not in cols:
            op.add_column('invoices', sa.Column('tax_label', sa.String(50), nullable=True))

    # 2. Inventory Transaction Deletion fields
    if 'inventory_transactions' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('inventory_transactions')}
        if 'is_deleted' not in cols:
            op.add_column('inventory_transactions', sa.Column('is_deleted', sa.Boolean(), default=False, nullable=False, server_default=sa.text('false')))
            op.create_index('ix_inventory_transactions_is_deleted', 'inventory_transactions', ['is_deleted'])
        if 'deleted_at' not in cols:
            op.add_column('inventory_transactions', sa.Column('deleted_at', sa.DateTime(), nullable=True))
        if 'deleted_by_id' not in cols:
            op.add_column('inventory_transactions', sa.Column('deleted_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True))
        if 'deletion_reason' not in cols:
            op.add_column('inventory_transactions', sa.Column('deletion_reason', sa.String(255), nullable=True))

    # 3. POS port and Invoice thermal printer selection fields
    if 'payment_methods' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('payment_methods')}
        if 'pos_port' not in cols:
            op.add_column('payment_methods', sa.Column('pos_port', sa.String(length=100), nullable=True))

    if 'kitchen_printers' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('kitchen_printers')}
        if 'is_invoice_selected' not in cols:
            op.add_column('kitchen_printers', sa.Column('is_invoice_selected', sa.Boolean(), nullable=False, server_default=sa.text('false')))

def downgrade() -> None:
    pass
