"""non_boardgame_customer

Revision ID: 011_non_boardgame_customer
Revises: 010_club_tiers_staff_trash_item_printers
Create Date: 2026-11-22 12:35:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = "011_non_boardgame_customer"
down_revision = "010_club_tiers_staff_trash_item_printers"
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

    if "cafe_tables" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("cafe_tables")}
        if "non_boardgame_customer_id" not in cols:
            op.add_column(
                "cafe_tables",
                sa.Column("non_boardgame_customer_id", sa.Integer(), nullable=True),
            )


def downgrade() -> None:
    pass
