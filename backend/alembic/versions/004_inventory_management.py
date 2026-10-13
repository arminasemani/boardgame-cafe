"""inventory_management_module

Revision ID: 004_inventory_management
Revises: 003_partial_billing
Create Date: 2026-10-10 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '004_inventory_management'
down_revision = '003_partial_billing'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. inventory_items
    if 'inventory_items' not in existing_tables:
        op.create_table(
            'inventory_items',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('sku', sa.String(length=50), nullable=True),
            sa.Column('description', sa.String(length=255), nullable=True),
            sa.Column('category', sa.String(length=50), nullable=False, server_default='عمومی'),
            sa.Column('unit', sa.String(length=20), nullable=False, server_default='g'),
            sa.Column('measurement_type', sa.String(length=20), nullable=False, server_default='weight'),
            sa.Column('current_quantity', sa.Numeric(precision=14, scale=3), nullable=False, server_default='0.000'),
            sa.Column('average_unit_cost', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
            sa.Column('total_inventory_value', sa.Numeric(precision=16, scale=2), nullable=False, server_default='0.00'),
            sa.Column('critical_threshold', sa.Numeric(precision=14, scale=3), nullable=False, server_default='0.000'),
            sa.Column('target_stock', sa.Numeric(precision=14, scale=3), nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=True, server_default=sa.func.now()),
            sa.CheckConstraint('current_quantity >= 0', name='chk_inventory_non_negative_stock')
        )
        op.create_index('ix_inventory_items_id', 'inventory_items', ['id'])
        op.create_index('ix_inventory_items_name', 'inventory_items', ['name'])
        op.create_index('ix_inventory_items_sku', 'inventory_items', ['sku'])
        op.create_index('ix_inventory_items_category', 'inventory_items', ['category'])
        op.create_index('ix_inventory_items_is_active', 'inventory_items', ['is_active'])

    # 2. stock_receipts
    if 'stock_receipts' not in existing_tables:
        op.create_table(
            'stock_receipts',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('receipt_number', sa.String(length=50), nullable=False, unique=True),
            sa.Column('supplier', sa.String(length=100), nullable=True),
            sa.Column('invoice_number', sa.String(length=100), nullable=True),
            sa.Column('purchase_date', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('total_cost', sa.Numeric(precision=16, scale=2), nullable=False, server_default='0.00'),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('is_finalized', sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=True, server_default=sa.func.now()),
        )
        op.create_index('ix_stock_receipts_id', 'stock_receipts', ['id'])
        op.create_index('ix_stock_receipts_receipt_number', 'stock_receipts', ['receipt_number'])
        op.create_index('ix_stock_receipts_supplier', 'stock_receipts', ['supplier'])

    # 3. stock_receipt_lines
    if 'stock_receipt_lines' not in existing_tables:
        op.create_table(
            'stock_receipt_lines',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('receipt_id', sa.Integer(), sa.ForeignKey('stock_receipts.id', ondelete='CASCADE'), nullable=False),
            sa.Column('item_id', sa.Integer(), sa.ForeignKey('inventory_items.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('purchase_unit', sa.String(length=20), nullable=False),
            sa.Column('unit_conversion_factor', sa.Numeric(precision=10, scale=3), nullable=False, server_default='1.000'),
            sa.Column('base_quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('total_cost', sa.Numeric(precision=16, scale=2), nullable=False),
            sa.Column('effective_unit_cost', sa.Numeric(precision=14, scale=2), nullable=False),
            sa.Column('notes', sa.String(length=255), nullable=True),
        )
        op.create_index('ix_stock_receipt_lines_id', 'stock_receipt_lines', ['id'])
        op.create_index('ix_stock_receipt_lines_receipt_id', 'stock_receipt_lines', ['receipt_id'])
        op.create_index('ix_stock_receipt_lines_item_id', 'stock_receipt_lines', ['item_id'])

    # 4. inventory_transactions
    if 'inventory_transactions' not in existing_tables:
        op.create_table(
            'inventory_transactions',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('transaction_number', sa.String(length=50), nullable=False, unique=True),
            sa.Column('item_id', sa.Integer(), sa.ForeignKey('inventory_items.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('transaction_type', sa.String(length=30), nullable=False),
            sa.Column('quantity_change', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('quantity_before', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('quantity_after', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('unit_cost_snapshot', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
            sa.Column('total_value_snapshot', sa.Numeric(precision=16, scale=2), nullable=False, server_default='0.00'),
            sa.Column('receipt_id', sa.Integer(), sa.ForeignKey('stock_receipts.id', ondelete='SET NULL'), nullable=True),
            sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('invoices.id', ondelete='SET NULL'), nullable=True),
            sa.Column('order_id', sa.Integer(), sa.ForeignKey('orders.id', ondelete='SET NULL'), nullable=True),
            sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id', ondelete='SET NULL'), nullable=True),
            sa.Column('recipe_id', sa.Integer(), nullable=True),
            sa.Column('original_transaction_id', sa.Integer(), sa.ForeignKey('inventory_transactions.id', ondelete='SET NULL'), nullable=True),
            sa.Column('idempotency_key', sa.String(length=100), unique=True, nullable=True),
            sa.Column('reason', sa.String(length=255), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )
        op.create_index('ix_inventory_transactions_id', 'inventory_transactions', ['id'])
        op.create_index('ix_inventory_transactions_transaction_number', 'inventory_transactions', ['transaction_number'])
        op.create_index('ix_inventory_transactions_item_id', 'inventory_transactions', ['item_id'])
        op.create_index('ix_inventory_transactions_transaction_type', 'inventory_transactions', ['transaction_type'])
        op.create_index('ix_inventory_transactions_idempotency_key', 'inventory_transactions', ['idempotency_key'])
        op.create_index('ix_inventory_transactions_invoice_id', 'inventory_transactions', ['invoice_id'])
        op.create_index('ix_inventory_transactions_created_at', 'inventory_transactions', ['created_at'])

    # 5. recipes
    if 'recipes' not in existing_tables:
        op.create_table(
            'recipes',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id', ondelete='CASCADE'), nullable=False, unique=True),
            sa.Column('name', sa.String(length=100), nullable=True),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('yield_servings', sa.Integer(), nullable=False, server_default='1'),
            sa.Column('preparation_notes', sa.Text(), nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=True, server_default=sa.func.now()),
        )
        op.create_index('ix_recipes_id', 'recipes', ['id'])
        op.create_index('ix_recipes_product_id', 'recipes', ['product_id'])

    # 6. recipe_ingredients
    if 'recipe_ingredients' not in existing_tables:
        op.create_table(
            'recipe_ingredients',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('recipe_id', sa.Integer(), sa.ForeignKey('recipes.id', ondelete='CASCADE'), nullable=False),
            sa.Column('item_id', sa.Integer(), sa.ForeignKey('inventory_items.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('unit', sa.String(length=20), nullable=False),
            sa.Column('waste_factor', sa.Numeric(precision=5, scale=2), nullable=False, server_default='0.00'),
            sa.Column('notes', sa.String(length=255), nullable=True),
        )
        op.create_index('ix_recipe_ingredients_id', 'recipe_ingredients', ['id'])
        op.create_index('ix_recipe_ingredients_recipe_id', 'recipe_ingredients', ['recipe_id'])
        op.create_index('ix_recipe_ingredients_item_id', 'recipe_ingredients', ['item_id'])

    # 7. shopping_list_entries
    if 'shopping_list_entries' not in existing_tables:
        op.create_table(
            'shopping_list_entries',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('item_id', sa.Integer(), sa.ForeignKey('inventory_items.id', ondelete='CASCADE'), nullable=False),
            sa.Column('is_auto_generated', sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('suggested_quantity', sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column('unit', sa.String(length=20), nullable=False),
            sa.Column('estimated_cost', sa.Numeric(precision=16, scale=2), nullable=True),
            sa.Column('notes', sa.String(length=255), nullable=True),
            sa.Column('is_purchased', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=True, server_default=sa.func.now()),
        )
        op.create_index('ix_shopping_list_entries_id', 'shopping_list_entries', ['id'])
        op.create_index('ix_shopping_list_entries_item_id', 'shopping_list_entries', ['item_id'])
        op.create_index('ix_shopping_list_entries_is_purchased', 'shopping_list_entries', ['is_purchased'])


def downgrade() -> None:
    op.drop_table('shopping_list_entries')
    op.drop_table('recipe_ingredients')
    op.drop_table('recipes')
    op.drop_table('inventory_transactions')
    op.drop_table('stock_receipt_lines')
    op.drop_table('stock_receipts')
    op.drop_table('inventory_items')
