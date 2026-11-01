"""per_person_billing_and_segments

Revision ID: 002_per_person_billing
Revises: 001_initial_schema
Create Date: 2026-10-06 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '002_per_person_billing'
down_revision = '001_initial_schema'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()

    # Widen alembic_version.version_num column if needed to prevent StringDataRightTruncation
    try:
        bind.execute(sa.text("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128);"))
    except Exception:
        pass

    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. settings table
    if 'settings' not in existing_tables:
        op.create_table(
            'settings',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('key', sa.String(length=100), nullable=False),
            sa.Column('value', sa.String(length=255), nullable=False),
            sa.Column('description', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_settings_id'), 'settings', ['id'], unique=False)
        op.create_index(op.f('ix_settings_key'), 'settings', ['key'], unique=True)

    # Seed initial default settings if table has no rows
    try:
        count = bind.execute(sa.text("SELECT COUNT(*) FROM settings")).scalar()
    except Exception:
        count = 0

    if count == 0:
        settings_table = sa.table(
            'settings',
            sa.Column('key', sa.String),
            sa.Column('value', sa.String),
            sa.Column('description', sa.String),
        )
        op.bulk_insert(
            settings_table,
            [
                {
                    'key': 'game_service_hourly_price_per_person',
                    'value': '80000',
                    'description': 'هزینه هر ساعت استفاده از خدمات بردگیم به ازای هر نفر (تومان)'
                },
                {
                    'key': 'billing_interval_minutes',
                    'value': '30',
                    'description': 'بازه گرد کردن صورتحساب به دقیقه (پیش‌فرض ۳۰ دقیقه)'
                },
                {
                    'key': 'hourly_game_rate',
                    'value': '80000',
                    'description': 'نام مستعار برای سازگاری با تنظیمات قبلی'
                }
            ]
        )

    # 2. game_session_segments table
    if 'game_session_segments' not in existing_tables:
        op.create_table(
            'game_session_segments',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('session_id', sa.Integer(), nullable=False),
            sa.Column('boardgame_id', sa.Integer(), nullable=False),
            sa.Column('start_time', sa.DateTime(), nullable=False),
            sa.Column('end_time', sa.DateTime(), nullable=True),
            sa.Column('notes', sa.String(length=255), nullable=True),
            sa.Column('created_by_id', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['boardgame_id'], ['boardgames.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['session_id'], ['game_sessions.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_game_session_segments_id'), 'game_session_segments', ['id'], unique=False)
        op.create_index(op.f('ix_game_session_segments_session_id'), 'game_session_segments', ['session_id'], unique=False)
        op.create_index(op.f('ix_game_session_segments_boardgame_id'), 'game_session_segments', ['boardgame_id'], unique=False)

    # 3. session_participants table
    if 'session_participants' not in existing_tables:
        op.create_table(
            'session_participants',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('session_id', sa.Integer(), nullable=False),
            sa.Column('customer_id', sa.Integer(), nullable=True),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('phone', sa.String(length=20), nullable=True),
            sa.Column('join_time', sa.DateTime(), nullable=False),
            sa.Column('leave_time', sa.DateTime(), nullable=True),
            sa.Column('status', sa.String(length=20), nullable=False, server_default='active'),
            sa.Column('actual_minutes', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('billable_minutes', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('applied_hourly_rate', sa.Float(), nullable=False, server_default='80000.0'),
            sa.Column('total_charge', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('points_earned', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('notes', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['session_id'], ['game_sessions.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_session_participants_id'), 'session_participants', ['id'], unique=False)
        op.create_index(op.f('ix_session_participants_session_id'), 'session_participants', ['session_id'], unique=False)
        op.create_index(op.f('ix_session_participants_customer_id'), 'session_participants', ['customer_id'], unique=False)

    # 4. invoices table
    if 'invoices' not in existing_tables:
        op.create_table(
            'invoices',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('invoice_number', sa.String(length=50), nullable=False),
            sa.Column('session_id', sa.Integer(), nullable=True),
            sa.Column('table_id', sa.Integer(), nullable=True),
            sa.Column('customer_id', sa.Integer(), nullable=True),
            sa.Column('created_by_id', sa.Integer(), nullable=True),
            sa.Column('subtotal', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('game_service_fee', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('orders_fee', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('discount_amount', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('final_amount', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('points_earned', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('payment_status', sa.String(length=30), nullable=False, server_default='paid'),
            sa.Column('payment_method', sa.String(length=50), nullable=False, server_default='card'),
            sa.Column('is_voided', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('voided_by_id', sa.Integer(), nullable=True),
            sa.Column('voided_at', sa.DateTime(), nullable=True),
            sa.Column('void_reason', sa.String(length=255), nullable=True),
            sa.Column('is_deleted', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('deleted_at', sa.DateTime(), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['session_id'], ['game_sessions.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['table_id'], ['cafe_tables.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['voided_by_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_invoices_id'), 'invoices', ['id'], unique=False)
        op.create_index(op.f('ix_invoices_invoice_number'), 'invoices', ['invoice_number'], unique=True)
        op.create_index(op.f('ix_invoices_session_id'), 'invoices', ['session_id'], unique=False)
        op.create_index(op.f('ix_invoices_table_id'), 'invoices', ['table_id'], unique=False)
        op.create_index(op.f('ix_invoices_customer_id'), 'invoices', ['customer_id'], unique=False)
        op.create_index(op.f('ix_invoices_payment_status'), 'invoices', ['payment_status'], unique=False)
        op.create_index(op.f('ix_invoices_is_voided'), 'invoices', ['is_voided'], unique=False)
        op.create_index(op.f('ix_invoices_created_at'), 'invoices', ['created_at'], unique=False)

    # 5. invoice_items table
    if 'invoice_items' not in existing_tables:
        op.create_table(
            'invoice_items',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('invoice_id', sa.Integer(), nullable=False),
            sa.Column('item_type', sa.String(length=30), nullable=False, server_default='game_service'),
            sa.Column('participant_id', sa.Integer(), nullable=True),
            sa.Column('product_id', sa.Integer(), nullable=True),
            sa.Column('title', sa.String(length=150), nullable=False),
            sa.Column('quantity', sa.Float(), nullable=False, server_default='1.0'),
            sa.Column('unit_price', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('total_price', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('actual_minutes', sa.Float(), nullable=True),
            sa.Column('billable_minutes', sa.Float(), nullable=True),
            sa.Column('notes', sa.String(length=255), nullable=True),
            sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['participant_id'], ['session_participants.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_invoice_items_id'), 'invoice_items', ['id'], unique=False)
        op.create_index(op.f('ix_invoice_items_invoice_id'), 'invoice_items', ['invoice_id'], unique=False)

    # 6. payments table
    if 'payments' not in existing_tables:
        op.create_table(
            'payments',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('invoice_id', sa.Integer(), nullable=False),
            sa.Column('amount', sa.Float(), nullable=False),
            sa.Column('payment_method', sa.String(length=50), nullable=False, server_default='card'),
            sa.Column('status', sa.String(length=30), nullable=False, server_default='success'),
            sa.Column('reference_code', sa.String(length=100), nullable=True),
            sa.Column('staff_user_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(['invoice_id'], ['invoices.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['staff_user_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_payments_id'), 'payments', ['id'], unique=False)
        op.create_index(op.f('ix_payments_invoice_id'), 'payments', ['invoice_id'], unique=False)

    # 7. Data migration: populate initial segments from existing game_sessions
    try:
        seg_count = bind.execute(sa.text("SELECT COUNT(*) FROM game_session_segments")).scalar()
    except Exception:
        seg_count = 0

    if seg_count == 0 and 'game_sessions' in existing_tables:
        try:
            bind.execute(sa.text("""
                INSERT INTO game_session_segments (session_id, boardgame_id, start_time, end_time, notes, created_by_id)
                SELECT id, boardgame_id, start_time, end_time, 'بخش اولیه ایجاد شده از نشست تاریخی', staff_user_id
                FROM game_sessions
                WHERE boardgame_id IS NOT NULL;
            """))
        except Exception:
            pass


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    for tbl in ['payments', 'invoice_items', 'invoices', 'session_participants', 'game_session_segments', 'settings']:
        if tbl in existing_tables:
            op.drop_table(tbl)
