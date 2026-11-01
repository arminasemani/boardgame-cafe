"""game_services_and_custom_table_rate

Revision ID: 005_game_services_and_custom_table_rate
Revises: 004_inventory_management
Create Date: 2026-10-10 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '005_game_services_and_custom_table_rate'
down_revision = '004_inventory_management'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Add custom_hourly_rate to cafe_tables if not exists
    if 'cafe_tables' in existing_tables:
        existing_cols = {col['name'] for col in inspector.get_columns('cafe_tables')}
        if 'custom_hourly_rate' not in existing_cols:
            op.add_column('cafe_tables', sa.Column('custom_hourly_rate', sa.Float(), nullable=True))

    # 2. Create game_service_items table
    if 'game_service_items' not in existing_tables:
        op.create_table(
            'game_service_items',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('category', sa.String(length=50), nullable=False, server_default='رویداد و ایونت'),
            sa.Column('description', sa.String(length=255), nullable=True),
            sa.Column('price', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('cafe_share_percent', sa.Float(), nullable=False, server_default='100.0'),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now())
        )
        op.create_index('ix_game_service_items_id', 'game_service_items', ['id'])
        op.create_index('ix_game_service_items_name', 'game_service_items', ['name'])

    # 3. Create session_game_services table
    if 'session_game_services' not in existing_tables:
        op.create_table(
            'session_game_services',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('session_id', sa.Integer(), sa.ForeignKey('game_sessions.id', ondelete='CASCADE'), nullable=False),
            sa.Column('table_id', sa.Integer(), sa.ForeignKey('cafe_tables.id', ondelete='CASCADE'), nullable=True),
            sa.Column('game_service_id', sa.Integer(), sa.ForeignKey('game_service_items.id', ondelete='RESTRICT'), nullable=False),
            sa.Column('participant_id', sa.Integer(), sa.ForeignKey('session_participants.id', ondelete='SET NULL'), nullable=True),
            sa.Column('quantity', sa.Integer(), nullable=False, server_default='1'),
            sa.Column('unit_price', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('total_price', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('is_paid', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('notes', sa.String(length=255), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.now())
        )
        op.create_index('ix_session_game_services_id', 'session_game_services', ['id'])
        op.create_index('ix_session_game_services_session_id', 'session_game_services', ['session_id'])
        op.create_index('ix_session_game_services_table_id', 'session_game_services', ['table_id'])
        op.create_index('ix_session_game_services_game_service_id', 'session_game_services', ['game_service_id'])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'session_game_services' in existing_tables:
        op.drop_table('session_game_services')
    if 'game_service_items' in existing_tables:
        op.drop_table('game_service_items')
    if 'cafe_tables' in existing_tables:
        existing_cols = {col['name'] for col in inspector.get_columns('cafe_tables')}
        if 'custom_hourly_rate' in existing_cols:
            op.drop_column('cafe_tables', 'custom_hourly_rate')
