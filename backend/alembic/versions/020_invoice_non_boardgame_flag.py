"""add canonical invoices.is_non_boardgame flag and backfill it

Revision ID: 020_invoice_non_boardgame_flag
Revises: 019_columns_previously_patched_at_import
Create Date: 2026-12-13 00:00:00.000000

The boardgame team share used to classify invoices from ``session_id`` and a
free-text note marker, while the edit endpoint never reconciled that state.
This migration adds a single persisted flag so café sales and game sales are
both filtered by the same source of truth.
"""
from alembic import op
import sqlalchemy as sa


revision = "020_invoice_non_boardgame_flag"
down_revision = "019_columns_previously_patched_at_import"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "invoices" not in tables:
        return

    existing = {c["name"] for c in inspector.get_columns("invoices")}
    if "is_non_boardgame" not in existing:
        is_postgres = bind.dialect.name == "postgresql"
        op.add_column(
            "invoices",
            sa.Column(
                "is_non_boardgame",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false" if is_postgres else "0"),
            ),
        )
    op.execute(sa.text(
        "CREATE INDEX IF NOT EXISTS ix_invoices_is_non_boardgame "
        "ON invoices (is_non_boardgame)"
    ))

    is_postgres = bind.dialect.name == "postgresql"
    true_lit = "TRUE" if is_postgres else "1"
    false_lit = "FALSE" if is_postgres else "0"
    op.execute(sa.text(f"""
        UPDATE invoices
        SET is_non_boardgame = CASE
            WHEN notes LIKE '%غیر بردگیم%' OR notes LIKE '%non_boardgame%' THEN {true_lit}
            WHEN session_id IS NULL AND COALESCE(game_service_fee, 0) <= 0 THEN {true_lit}
            WHEN COALESCE(game_service_fee, 0) <= 0 AND NOT EXISTS (
                SELECT 1 FROM invoice_items
                WHERE invoice_items.invoice_id = invoices.id
                  AND invoice_items.item_type = 'game_service'
            ) THEN {true_lit}
            ELSE {false_lit}
        END
    """))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "invoices" not in set(inspector.get_table_names()):
        return
    existing = {c["name"] for c in inspector.get_columns("invoices")}
    if "is_non_boardgame" in existing:
        op.execute(sa.text("DROP INDEX IF EXISTS ix_invoices_is_non_boardgame"))
        op.drop_column("invoices", "is_non_boardgame")
