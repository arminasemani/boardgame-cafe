"""stock_batches_and_inventory_discrepancies

Revision ID: 006_stock_batches_and_inventory_discrepancies
Revises: 005_game_services_and_custom_table_rate
Create Date: 2026-10-10 21:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '006_stock_batches_and_inventory_discrepancies'
down_revision = '005_game_services_and_custom_table_rate'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Add order_item_id to invoice_items if missing
    if 'invoice_items' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('invoice_items')}
        if 'order_item_id' not in cols:
            op.add_column('invoice_items', sa.Column('order_item_id', sa.Integer(), sa.ForeignKey('order_items.id', ondelete='SET NULL'), nullable=True))
            op.create_index('ix_invoice_items_order_item_id', 'invoice_items', ['order_item_id'])

    # 2. Add batch_id, invoice_item_id, order_item_id to inventory_transactions if missing
    if 'inventory_transactions' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('inventory_transactions')}
        if 'batch_id' not in cols:
            op.add_column('inventory_transactions', sa.Column('batch_id', sa.Integer(), nullable=True))
            op.create_index('ix_inventory_transactions_batch_id', 'inventory_transactions', ['batch_id'])
        if 'invoice_item_id' not in cols:
            op.add_column('inventory_transactions', sa.Column('invoice_item_id', sa.Integer(), nullable=True))
            op.create_index('ix_inventory_transactions_invoice_item_id', 'inventory_transactions', ['invoice_item_id'])
        if 'order_item_id' not in cols:
            op.add_column('inventory_transactions', sa.Column('order_item_id', sa.Integer(), nullable=True))
            op.create_index('ix_inventory_transactions_order_item_id', 'inventory_transactions', ['order_item_id'])

    # 3. Create inventory_batches table
    if 'inventory_batches' not in existing_tables:
        op.create_table(
            'inventory_batches',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('batch_number', sa.String(length=50), nullable=False, unique=True),
            sa.Column('item_id', sa.Integer(), sa.ForeignKey('inventory_items.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('receipt_line_id', sa.Integer(), sa.ForeignKey('stock_receipt_lines.id', ondelete='SET NULL'), nullable=True),
            sa.Column('receipt_id', sa.Integer(), sa.ForeignKey('stock_receipts.id', ondelete='SET NULL'), nullable=True),
            sa.Column('original_quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('remaining_quantity', sa.Numeric(precision=14, scale=3), nullable=False, server_default='0.000'),
            sa.Column('purchase_cost_per_unit', sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column('total_purchase_cost', sa.Numeric(precision=16, scale=2), nullable=False),
            sa.Column('receipt_date', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('expiry_date', sa.DateTime(), nullable=True),
            sa.Column('notes', sa.String(length=255), nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=True, server_default=sa.func.now()),
            sa.CheckConstraint('remaining_quantity >= 0', name='chk_batch_non_negative_remaining')
        )
        op.create_index('ix_inventory_batches_id', 'inventory_batches', ['id'])
        op.create_index('ix_inventory_batches_batch_number', 'inventory_batches', ['batch_number'])
        op.create_index('ix_inventory_batches_item_id', 'inventory_batches', ['item_id'])
        op.create_index('ix_inventory_batches_receipt_id', 'inventory_batches', ['receipt_id'])
        op.create_index('ix_inventory_batches_is_active', 'inventory_batches', ['is_active'])
        op.create_index('ix_inventory_batches_cheapest', 'inventory_batches', ['item_id', 'purchase_cost_per_unit', 'receipt_date', 'id'])

    # 4. Create inventory_batch_allocations table
    if 'inventory_batch_allocations' not in existing_tables:
        op.create_table(
            'inventory_batch_allocations',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('batch_id', sa.Integer(), sa.ForeignKey('inventory_batches.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('transaction_id', sa.Integer(), sa.ForeignKey('inventory_transactions.id', ondelete='CASCADE'), nullable=True),
            sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('invoices.id', ondelete='CASCADE'), nullable=False),
            sa.Column('invoice_item_id', sa.Integer(), sa.ForeignKey('invoice_items.id', ondelete='SET NULL'), nullable=True),
            sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', ondelete='SET NULL'), nullable=True),
            sa.Column('order_item_id', sa.Integer(), sa.ForeignKey('order_items.id', ondelete='SET NULL'), nullable=True),
            sa.Column('item_id', sa.Integer(), sa.ForeignKey('inventory_items.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id', ondelete='SET NULL'), nullable=True),
            sa.Column('recipe_id', sa.Integer(), sa.ForeignKey('recipes.id', ondelete='SET NULL'), nullable=True),
            sa.Column('recipe_ingredient_id', sa.Integer(), sa.ForeignKey('recipe_ingredients.id', ondelete='SET NULL'), nullable=True),
            sa.Column('quantity_consumed', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('unit_cost', sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column('total_cost', sa.Numeric(precision=16, scale=2), nullable=False),
            sa.Column('is_reversed', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('reversal_transaction_id', sa.Integer(), sa.ForeignKey('inventory_transactions.id', ondelete='SET NULL'), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
        op.create_index('ix_inventory_batch_allocations_id', 'inventory_batch_allocations', ['id'])
        op.create_index('ix_inventory_batch_allocations_batch_id', 'inventory_batch_allocations', ['batch_id'])
        op.create_index('ix_inventory_batch_allocations_invoice_id', 'inventory_batch_allocations', ['invoice_id'])
        op.create_index('ix_inventory_batch_allocations_item_id', 'inventory_batch_allocations', ['item_id'])
        op.create_index('ix_inventory_batch_allocations_is_reversed', 'inventory_batch_allocations', ['is_reversed'])

    # 5. Create inventory_discrepancies table
    if 'inventory_discrepancies' not in existing_tables:
        op.create_table(
            'inventory_discrepancies',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('invoices.id', ondelete='CASCADE'), nullable=False),
            sa.Column('invoice_item_id', sa.Integer(), sa.ForeignKey('invoice_items.id', ondelete='SET NULL'), nullable=True),
            sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', ondelete='SET NULL'), nullable=True),
            sa.Column('order_item_id', sa.Integer(), sa.ForeignKey('order_items.id', ondelete='SET NULL'), nullable=True),
            sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id', ondelete='SET NULL'), nullable=True),
            sa.Column('recipe_id', sa.Integer(), sa.ForeignKey('recipes.id', ondelete='SET NULL'), nullable=True),
            sa.Column('item_id', sa.Integer(), sa.ForeignKey('inventory_items.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('required_quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('available_quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('shortage_quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('unit', sa.String(length=20), nullable=False),
            sa.Column('reason', sa.String(length=255), nullable=True),
            sa.Column('status', sa.String(length=30), nullable=False, server_default='PENDING'),
            sa.Column('resolution_notes', sa.Text(), nullable=True),
            sa.Column('resolved_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('resolved_at', sa.DateTime(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=True, server_default=sa.func.now()),
        )
        op.create_index('ix_inventory_discrepancies_id', 'inventory_discrepancies', ['id'])
        op.create_index('ix_inventory_discrepancies_invoice_id', 'inventory_discrepancies', ['invoice_id'])
        op.create_index('ix_inventory_discrepancies_item_id', 'inventory_discrepancies', ['item_id'])
        op.create_index('ix_inventory_discrepancies_status', 'inventory_discrepancies', ['status'])
        op.create_index('ix_inventory_discrepancies_created_at', 'inventory_discrepancies', ['created_at'])

    # 6. Create invoice_inventory_processings table
    if 'invoice_inventory_processings' not in existing_tables:
        op.create_table(
            'invoice_inventory_processings',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('invoices.id', ondelete='CASCADE'), nullable=False),
            sa.Column('invoice_item_id', sa.Integer(), sa.ForeignKey('invoice_items.id', ondelete='SET NULL'), nullable=True),
            sa.Column('order_item_id', sa.Integer(), sa.ForeignKey('order_items.id', ondelete='SET NULL'), nullable=True),
            sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id', ondelete='SET NULL'), nullable=False),
            sa.Column('status', sa.String(length=30), nullable=False),
            sa.Column('recipe_id', sa.Integer(), nullable=True),
            sa.Column('recipe_version', sa.Integer(), nullable=True),
            sa.Column('recipe_snapshot', sa.Text(), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
        op.create_index('ix_invoice_inventory_processings_id', 'invoice_inventory_processings', ['id'])
        op.create_index('ix_invoice_inventory_processings_invoice_id', 'invoice_inventory_processings', ['invoice_id'])
        op.create_index('ix_inv_proc_item', 'invoice_inventory_processings', ['invoice_id', 'invoice_item_id'])

    # 7. Backward-compatible Data Migration: populate legacy batches for items with current_quantity > 0
    try:
        conn = op.get_bind()
        items = conn.execute(sa.text("SELECT id, current_quantity, average_unit_cost, created_at FROM inventory_items WHERE current_quantity > 0")).fetchall()
        for it in items:
            it_id, qty, cost, created_at = it[0], it[1], it[2], it[3]
            existing_b = conn.execute(sa.text("SELECT id FROM inventory_batches WHERE item_id = :item_id"), {"item_id": it_id}).first()
            if not existing_b:
                tot_cost = float(qty) * float(cost or 0.0)
                batch_num = f"BATCH-LEGACY-{it_id}"
                conn.execute(sa.text("""
                    INSERT INTO inventory_batches (
                        batch_number, item_id, original_quantity, remaining_quantity,
                        purchase_cost_per_unit, total_purchase_cost, receipt_date, notes, is_active, created_at
                    ) VALUES (
                        :batch_num, :item_id, :qty, :qty, :cost, :tot_cost, :dt, 'بچ انتقالی از موجودی اولیه قبل از فعال‌سازی سیستم چندبچی', true, :dt
                    )
                """), {"batch_num": batch_num, "item_id": it_id, "qty": qty, "cost": cost or 0.0, "tot_cost": tot_cost, "dt": created_at})
    except Exception as e:
        pass


def downgrade() -> None:
    op.drop_table('invoice_inventory_processings')
    op.drop_table('inventory_discrepancies')
    op.drop_table('inventory_batch_allocations')
    op.drop_table('inventory_batches')
