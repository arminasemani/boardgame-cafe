"""store reservation timestamps as naive UTC instead of Tehran wall-clock (M10)

Revision ID: 024_reservations_utc
Revises: 023_merge_022_heads
Create Date: 2026-12-16 00:30:00.000000

Reservations were stored as Tehran wall-clock (GMT+03:30) while every other
timestamp (sessions, invoices, orders, audit logs) is stored as naive UTC. This
migration shifts existing reservation rows back by 3h30m so the whole database
uses one time base. New rows are written as UTC by the API.
"""
from alembic import op
import sqlalchemy as sa


revision = "024_reservations_utc"
down_revision = "023_merge_022_heads"
branch_labels = None
depends_on = None


COLUMNS = ("start_time", "end_time", "created_at")


def _shift(conn, direction: str) -> None:
    dialect = conn.dialect.name
    for column in COLUMNS:
        if dialect == "sqlite":
            if direction == "utc":
                modifiers = "'-3 hours', '-30 minutes'"
            else:
                modifiers = "'+3 hours', '+30 minutes'"
            conn.execute(
                sa.text(
                    f'UPDATE reservations SET "{column}" = '
                    f'datetime("{column}", {modifiers}) '
                    f'WHERE "{column}" IS NOT NULL'
                )
            )
        else:
            sign = "-" if direction == "utc" else "+"
            conn.execute(
                sa.text(
                    f'UPDATE reservations SET "{column}" = '
                    f'"{column}" {sign} interval \'3 hours 30 minutes\' '
                    f'WHERE "{column}" IS NOT NULL'
                )
            )


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "reservations" not in set(inspector.get_table_names()):
        return
    _shift(conn, "utc")


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "reservations" not in set(inspector.get_table_names()):
        return
    _shift(conn, "tehran")
