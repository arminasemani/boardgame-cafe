"""kitchen_printers_table_groups_tiers_payment_methods

Revision ID: 007_printers_tables_tiers_payments
Revises: 006_stock_batches_and_inventory_discrepancies
Create Date: 2026-10-13 18:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '007_printers_tables_tiers_payments'
down_revision = '006_stock_batches_and_inventory_discrepancies'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Create kitchen_printers table if missing
    if 'kitchen_printers' not in existing_tables:
        op.create_table(
            'kitchen_printers',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('ip_address', sa.String(length=100), nullable=True),
            sa.Column('port', sa.Integer(), nullable=False, server_default='9100'),
            sa.Column('connection_type', sa.String(length=30), nullable=False, server_default='network'),
            sa.Column('paper_width', sa.String(length=20), nullable=False, server_default='80mm'),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default='1'),
            sa.Column('is_kitchen_selected', sa.Boolean(), nullable=False, server_default='1'),
            sa.Column('is_invoice_selected', sa.Boolean(), nullable=False, server_default='0'),
            sa.Column('notes', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now())
        )
        op.create_index('ix_kitchen_printers_id', 'kitchen_printers', ['id'])
    else:
        cols = {c['name'] for c in inspector.get_columns('kitchen_printers')}
        if 'is_invoice_selected' not in cols:
            op.add_column('kitchen_printers', sa.Column('is_invoice_selected', sa.Boolean(), nullable=False, server_default=sa.text('false')))

    # 2. Create kitchen_tickets table if missing
    if 'kitchen_tickets' not in existing_tables:
        op.create_table(
            'kitchen_tickets',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('ticket_number', sa.String(length=50), nullable=False),
            sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('invoices.id', ondelete='SET NULL'), nullable=True),
            sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', ondelete='SET NULL'), nullable=True),
            sa.Column('table_id', sa.Integer(), sa.ForeignKey('cafe_tables.id', ondelete='SET NULL'), nullable=True),
            sa.Column('table_name', sa.String(length=100), nullable=True),
            sa.Column('ticket_type', sa.String(length=30), nullable=False, server_default='change'),
            sa.Column('raw_content', sa.Text(), nullable=False),
            sa.Column('items_json', sa.Text(), nullable=False),
            sa.Column('status', sa.String(length=30), nullable=False, server_default='submitted'),
            sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('dispatched_at', sa.DateTime(), nullable=True)
        )
        op.create_index('ix_kitchen_tickets_id', 'kitchen_tickets', ['id'])
        op.create_index('ix_kitchen_tickets_ticket_number', 'kitchen_tickets', ['ticket_number'], unique=True)
        op.create_index('ix_kitchen_tickets_invoice_id', 'kitchen_tickets', ['invoice_id'])
        op.create_index('ix_kitchen_tickets_order_id', 'kitchen_tickets', ['order_id'])

    # 3. Create kitchen_ticket_dispatches table if missing
    if 'kitchen_ticket_dispatches' not in existing_tables:
        op.create_table(
            'kitchen_ticket_dispatches',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('ticket_id', sa.Integer(), sa.ForeignKey('kitchen_tickets.id', ondelete='CASCADE'), nullable=False),
            sa.Column('printer_id', sa.Integer(), sa.ForeignKey('kitchen_printers.id', ondelete='SET NULL'), nullable=True),
            sa.Column('printer_name', sa.String(length=100), nullable=False),
            sa.Column('status', sa.String(length=30), nullable=False, server_default='submitted'),
            sa.Column('error_message', sa.Text(), nullable=True),
            sa.Column('attempt_count', sa.Integer(), nullable=False, server_default='1'),
            sa.Column('dispatched_at', sa.DateTime(), nullable=False, server_default=sa.func.now())
        )
        op.create_index('ix_kitchen_ticket_dispatches_id', 'kitchen_ticket_dispatches', ['id'])
        op.create_index('ix_kitchen_ticket_dispatches_ticket_id', 'kitchen_ticket_dispatches', ['ticket_id'])

    # 4. Create table_groups table if missing
    if 'table_groups' not in existing_tables:
        op.create_table(
            'table_groups',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('display_order', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now())
        )
        op.create_index('ix_table_groups_id', 'table_groups', ['id'])
        op.create_index('ix_table_groups_name', 'table_groups', ['name'], unique=True)

    # 5. Add name and group_id to cafe_tables if missing
    if 'cafe_tables' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('cafe_tables')}
        if 'name' not in cols:
            op.add_column('cafe_tables', sa.Column('name', sa.String(length=100), nullable=True))
        if 'group_id' not in cols:
            op.add_column('cafe_tables', sa.Column('group_id', sa.Integer(), sa.ForeignKey('table_groups.id', ondelete='SET NULL'), nullable=True))
            op.create_index('ix_cafe_tables_group_id', 'cafe_tables', ['group_id'])

    # 6. Add configurable fields to membership_levels if missing
    if 'membership_levels' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('membership_levels')}
        if 'tier_type' not in cols:
            op.add_column('membership_levels', sa.Column('tier_type', sa.String(length=30), nullable=False, server_default='points'))
        if 'min_spend' not in cols:
            op.add_column('membership_levels', sa.Column('min_spend', sa.Float(), nullable=False, server_default='0.0'))
        if 'description' not in cols:
            op.add_column('membership_levels', sa.Column('description', sa.Text(), nullable=True))
        if 'benefits' not in cols:
            op.add_column('membership_levels', sa.Column('benefits', sa.Text(), nullable=True))
        if 'display_order' not in cols:
            op.add_column('membership_levels', sa.Column('display_order', sa.Integer(), nullable=False, server_default='0'))

    # 7. Create payment_methods table if missing
    if 'payment_methods' not in existing_tables:
        op.create_table(
            'payment_methods',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('code', sa.String(length=50), nullable=False),
            sa.Column('description', sa.String(length=255), nullable=True),
            sa.Column('pos_port', sa.String(length=100), nullable=True),
            sa.Column('display_order', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default='1'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now())
        )
        op.create_index('ix_payment_methods_id', 'payment_methods', ['id'])
        op.create_index('ix_payment_methods_code', 'payment_methods', ['code'], unique=True)
    else:
        cols = {c['name'] for c in inspector.get_columns('payment_methods')}
        if 'pos_port' not in cols:
            op.add_column('payment_methods', sa.Column('pos_port', sa.String(length=100), nullable=True))

    # 8. Add last_dispatched_kitchen_items to invoices and orders
    if 'invoices' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('invoices')}
        if 'last_dispatched_kitchen_items' not in cols:
            op.add_column('invoices', sa.Column('last_dispatched_kitchen_items', sa.Text(), nullable=True))

    if 'orders' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('orders')}
        if 'last_dispatched_kitchen_items' not in cols:
            op.add_column('orders', sa.Column('last_dispatched_kitchen_items', sa.Text(), nullable=True))


def downgrade() -> None:
    pass
