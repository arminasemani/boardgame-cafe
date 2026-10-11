"""club_member_inventory_and_partial_billing

Revision ID: 003_partial_billing
Revises: 002_per_person_billing
Create Date: 2026-10-06 20:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '003_partial_billing'
down_revision = '002_per_person_billing'
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()

    # Widen alembic_version.version_num column if needed
    try:
        bind.execute(sa.text("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128);"))
    except Exception:
        pass

    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    def get_columns(table_name):
        if table_name not in existing_tables:
            return set()
        return {c['name'] for c in inspector.get_columns(table_name)}

    def get_fk_names(table_name):
        if table_name not in existing_tables:
            return set()
        return {fk['name'] for fk in inspector.get_foreign_keys(table_name) if fk.get('name')}

    def get_index_names(table_name):
        if table_name not in existing_tables:
            return set()
        return {ix['name'] for ix in inspector.get_indexes(table_name) if ix.get('name')}

    # 1. customers: add is_club_member and make phone nullable
    if 'customers' in existing_tables:
        cust_cols = get_columns('customers')
        if 'is_club_member' not in cust_cols:
            op.add_column('customers', sa.Column('is_club_member', sa.Boolean(), nullable=False, server_default='true'))
        if 'phone' in cust_cols:
            try:
                op.alter_column('customers', 'phone', existing_type=sa.String(length=20), nullable=True)
            except Exception:
                pass

    # 2. boardgames: add total_copies
    if 'boardgames' in existing_tables:
        bg_cols = get_columns('boardgames')
        if 'total_copies' not in bg_cols:
            op.add_column('boardgames', sa.Column('total_copies', sa.Integer(), nullable=False, server_default='1'))

    # 3. order_items: add participant_id, is_shared, is_paid
    if 'order_items' in existing_tables:
        oi_cols = get_columns('order_items')
        if 'participant_id' not in oi_cols:
            op.add_column('order_items', sa.Column('participant_id', sa.Integer(), nullable=True))
        if 'is_shared' not in oi_cols:
            op.add_column('order_items', sa.Column('is_shared', sa.Boolean(), nullable=False, server_default='false'))
        if 'is_paid' not in oi_cols:
            op.add_column('order_items', sa.Column('is_paid', sa.Boolean(), nullable=False, server_default='false'))

        oi_fks = get_fk_names('order_items')
        if 'fk_order_items_participant_id' not in oi_fks and 'session_participants' in existing_tables:
            try:
                op.create_foreign_key(
                    'fk_order_items_participant_id',
                    'order_items',
                    'session_participants',
                    ['participant_id'],
                    ['id'],
                    ondelete='SET NULL'
                )
            except Exception:
                pass

        oi_indexes = get_index_names('order_items')
        if 'ix_order_items_participant_id' not in oi_indexes:
            try:
                op.create_index(op.f('ix_order_items_participant_id'), 'order_items', ['participant_id'], unique=False)
            except Exception:
                pass

    # 4. invoices: add status and participant_id
    if 'invoices' in existing_tables:
        inv_cols = get_columns('invoices')
        if 'status' not in inv_cols:
            op.add_column('invoices', sa.Column('status', sa.String(length=30), nullable=False, server_default='OPEN'))
        if 'participant_id' not in inv_cols:
            op.add_column('invoices', sa.Column('participant_id', sa.Integer(), nullable=True))

        inv_fks = get_fk_names('invoices')
        if 'fk_invoices_participant_id' not in inv_fks and 'session_participants' in existing_tables:
            try:
                op.create_foreign_key(
                    'fk_invoices_participant_id',
                    'invoices',
                    'session_participants',
                    ['participant_id'],
                    ['id'],
                    ondelete='SET NULL'
                )
            except Exception:
                pass

        inv_indexes = get_index_names('invoices')
        if 'ix_invoices_status' not in inv_indexes:
            try:
                op.create_index(op.f('ix_invoices_status'), 'invoices', ['status'], unique=False)
            except Exception:
                pass
        if 'ix_invoices_participant_id' not in inv_indexes:
            try:
                op.create_index(op.f('ix_invoices_participant_id'), 'invoices', ['participant_id'], unique=False)
            except Exception:
                pass

        # Update existing invoices status to match payment_status
        try:
            bind.execute(sa.text("""
                UPDATE invoices
                SET status = CASE
                    WHEN is_voided = true THEN 'VOID'
                    WHEN payment_status = 'paid' THEN 'PAID'
                    WHEN payment_status = 'unpaid' THEN 'OPEN'
                    ELSE 'OPEN'
                END;
            """))
        except Exception:
            pass


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    def get_columns(table_name):
        if table_name not in existing_tables:
            return set()
        return {c['name'] for c in inspector.get_columns(table_name)}

    def get_fk_names(table_name):
        if table_name not in existing_tables:
            return set()
        return {fk['name'] for fk in inspector.get_foreign_keys(table_name) if fk.get('name')}

    if 'invoices' in existing_tables:
        if 'fk_invoices_participant_id' in get_fk_names('invoices'):
            try:
                op.drop_constraint('fk_invoices_participant_id', 'invoices', type_='foreignkey')
            except Exception:
                pass
        inv_cols = get_columns('invoices')
        if 'participant_id' in inv_cols:
            op.drop_column('invoices', 'participant_id')
        if 'status' in inv_cols:
            op.drop_column('invoices', 'status')

    if 'order_items' in existing_tables:
        if 'fk_order_items_participant_id' in get_fk_names('order_items'):
            try:
                op.drop_constraint('fk_order_items_participant_id', 'order_items', type_='foreignkey')
            except Exception:
                pass
        oi_cols = get_columns('order_items')
        if 'is_paid' in oi_cols:
            op.drop_column('order_items', 'is_paid')
        if 'is_shared' in oi_cols:
            op.drop_column('order_items', 'is_shared')
        if 'participant_id' in oi_cols:
            op.drop_column('order_items', 'participant_id')

    if 'boardgames' in existing_tables and 'total_copies' in get_columns('boardgames'):
        op.drop_column('boardgames', 'total_copies')

    if 'customers' in existing_tables:
        cust_cols = get_columns('customers')
        if 'phone' in cust_cols:
            try:
                op.alter_column('customers', 'phone', existing_type=sa.String(length=20), nullable=False)
            except Exception:
                pass
        if 'is_club_member' in cust_cols:
            op.drop_column('customers', 'is_club_member')
