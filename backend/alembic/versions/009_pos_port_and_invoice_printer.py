"""pos_port_and_invoice_printer

Revision ID: 009_pos_port_and_invoice_printer
Revises: 008_tax_and_grace_period
Create Date: 2026-10-25 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '009_pos_port_and_invoice_printer'
down_revision = '008_tax_and_grace_period'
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
