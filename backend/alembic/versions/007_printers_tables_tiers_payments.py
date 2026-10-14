"""printers_tables_tiers_payments

Revision ID: 007_printers_tables_tiers_payments
Revises: 006_stock_batches_and_inventory_discrepancies
Create Date: 2026-10-12 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
import datetime

revision = '007_printers_tables_tiers_payments'
down_revision = '006_stock_batches_and_inventory_discrepancies'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. table_groups
    if 'table_groups' not in existing_tables:
        op.create_table(
            'table_groups',
            sa.Column('id', sa.Integer(), primary_key=True, index=True),
            sa.Column('name', sa.String(100), unique=True, nullable=False, index=True),
            sa.Column('display_order', sa.Integer(), default=0, nullable=False),
            sa.Column('created_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=False),
            sa.Column('updated_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=True),
        )

    # 2. Add group_id to cafe_tables if missing
    if 'cafe_tables' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('cafe_tables')}
        if 'group_id' not in cols:
            op.add_column('cafe_tables', sa.Column('group_id', sa.Integer(), sa.ForeignKey('table_groups.id', ondelete='SET NULL'), nullable=True))
            op.create_index('ix_cafe_tables_group_id', 'cafe_tables', ['group_id'])
        if 'name' not in cols:
            op.add_column('cafe_tables', sa.Column('name', sa.String(100), nullable=True))

    # 3. kitchen_printers
    if 'kitchen_printers' not in existing_tables:
        op.create_table(
            'kitchen_printers',
            sa.Column('id', sa.Integer(), primary_key=True, index=True),
            sa.Column('name', sa.String(100), nullable=False),
            sa.Column('ip_address', sa.String(100), nullable=True),
            sa.Column('port', sa.Integer(), default=9100, nullable=False),
            sa.Column('connection_type', sa.String(30), default="network", nullable=False),
            sa.Column('paper_width', sa.String(20), default="80mm", nullable=False),
            sa.Column('is_active', sa.Boolean(), default=True, nullable=False),
            sa.Column('is_kitchen_selected', sa.Boolean(), default=True, nullable=False),
            sa.Column('notes', sa.String(255), nullable=True),
            sa.Column('created_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=False),
            sa.Column('updated_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=True),
        )

    # 4. kitchen_tickets
    if 'kitchen_tickets' not in existing_tables:
        op.create_table(
            'kitchen_tickets',
            sa.Column('id', sa.Integer(), primary_key=True, index=True),
            sa.Column('ticket_number', sa.String(50), unique=True, index=True, nullable=False),
            sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('invoices.id', ondelete='SET NULL'), nullable=True, index=True),
            sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', ondelete='SET NULL'), nullable=True, index=True),
            sa.Column('table_id', sa.Integer(), sa.ForeignKey('cafe_tables.id', ondelete='SET NULL'), nullable=True),
            sa.Column('table_name', sa.String(100), nullable=True),
            sa.Column('ticket_type', sa.String(30), default="change", nullable=False),
            sa.Column('raw_content', sa.Text(), nullable=False),
            sa.Column('items_json', sa.Text(), nullable=False),
            sa.Column('status', sa.String(30), default="submitted", nullable=False),
            sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('created_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=False, index=True),
            sa.Column('dispatched_at', sa.DateTime(), nullable=True),
        )

    # 5. kitchen_ticket_dispatches
    if 'kitchen_ticket_dispatches' not in existing_tables:
        op.create_table(
            'kitchen_ticket_dispatches',
            sa.Column('id', sa.Integer(), primary_key=True, index=True),
            sa.Column('ticket_id', sa.Integer(), sa.ForeignKey('kitchen_tickets.id', ondelete='CASCADE'), nullable=False, index=True),
            sa.Column('printer_id', sa.Integer(), sa.ForeignKey('kitchen_printers.id', ondelete='SET NULL'), nullable=True),
            sa.Column('printer_name', sa.String(100), nullable=False),
            sa.Column('status', sa.String(30), nullable=False),
            sa.Column('error_message', sa.Text(), nullable=True),
            sa.Column('attempt_count', sa.Integer(), default=1, nullable=False),
            sa.Column('dispatched_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=False),
        )

    # 6. payment_methods
    if 'payment_methods' not in existing_tables:
        op.create_table(
            'payment_methods',
            sa.Column('id', sa.Integer(), primary_key=True, index=True),
            sa.Column('name', sa.String(100), nullable=False),
            sa.Column('code', sa.String(50), unique=True, index=True, nullable=False),
            sa.Column('description', sa.String(255), nullable=True),
            sa.Column('display_order', sa.Integer(), default=0, nullable=False),
            sa.Column('is_active', sa.Boolean(), default=True, nullable=False),
            sa.Column('created_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=False),
            sa.Column('updated_at', sa.DateTime(), default=datetime.datetime.utcnow, nullable=True),
        )

def downgrade() -> None:
    pass
