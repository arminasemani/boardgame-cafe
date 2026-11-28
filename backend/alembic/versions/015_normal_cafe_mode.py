"""seed normal_cafe_mode default false in app_settings

Revision ID: 015_normal_cafe_mode
Revises: 014_item_notes_os_printers_receipt_snapshots
Create Date: 2026-11-27 19:25:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "015_normal_cafe_mode"
down_revision = "014_item_notes_os_printers_receipt_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "app_settings" in inspector.get_table_names():
        res = bind.execute(
            sa.text("SELECT COUNT(*) FROM app_settings WHERE key = 'normal_cafe_mode'")
        ).scalar()
        if not res:
            bind.execute(
                sa.text(
                    "INSERT INTO app_settings (key, value, description) "
                    "VALUES ('normal_cafe_mode', 'false', 'حالت کافه نرمال (غیرفعال‌سازی نمایش و قابلیت‌های بردگیم بدون حذف داده‌ها)')"
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "app_settings" in inspector.get_table_names():
        bind.execute(sa.text("DELETE FROM app_settings WHERE key = 'normal_cafe_mode'"))
