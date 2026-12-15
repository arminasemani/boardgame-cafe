"""
Safe Database Initializer (Clean Slate: Admin User Only, No Mock Games or Items)
این اسکریپت ساختار جداول دیتابیس، کاربر ادمین اصلی (admin/admin123)، تنظیمات مالی، سطوح باشگاه مشتریان
و ۱۰ میز کافه را آماده می‌کند.
طبق درخواست کاربر:
- هیچ بردگیم پیش‌فرض یا قلم منوی تستی وارد دیتابیس نمی‌شود تا کاربر خودش منو و بازی‌ها را مدیریت کند.
- هیچ داده‌ای پاک نمی‌شود (بدون TRUNCATE یا DELETE) و اطلاعات مشتریان و فاکتورها حفظ می‌گردد.
"""
import sys
import os

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sqlalchemy as sa
from sqlalchemy import text
from app.core.database import SessionLocal, engine, Base
from app.core.config import DEFAULT_POINTS_AWARD_RATE
from app.core.security import get_password_hash
from app.models.user import User
from app.models.customer import MembershipLevel
from app.models.shelf import Shelf
from app.models.table import CafeTable
from app.models.setting import AppSetting
import app.models  # ensure all models are registered with Base.metadata


# Columns added to existing tables after their original CREATE TABLE. These used
# to be patched from ``app.main`` on every import; they now run only from this
# explicit bootstrap (local dev / packaged Windows build). Alembic-managed
# databases get the same columns from migration 019.
#
# (table, column, postgres DDL fragment, sqlite DDL fragment)
_ADDED_COLUMNS = [
    ("invoices", "is_manual", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
    ("invoices", "is_historical", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
    ("invoices", "is_non_boardgame", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
    ("invoices", "checkout_time", "TIMESTAMP WITHOUT TIME ZONE", "DATETIME"),
    ("invoice_items", "price_at_time_of_invoice", "DOUBLE PRECISION", "FLOAT"),
    ("order_items", "price_at_time_of_invoice", "DOUBLE PRECISION", "FLOAT"),
    ("session_participants", "price_at_time_of_invoice", "DOUBLE PRECISION", "FLOAT"),
    ("checkouts", "checkout_time", "TIMESTAMP WITHOUT TIME ZONE", "DATETIME"),
    ("checkouts", "is_manual", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
    ("checkouts", "is_historical", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
    ("boardgames", "owner_name", "VARCHAR(100) NOT NULL DEFAULT 'کافه'", "VARCHAR(100) NOT NULL DEFAULT 'کافه'"),
    ("boardgames", "ownership_type", "VARCHAR(30) NOT NULL DEFAULT 'cafe'", "VARCHAR(30) NOT NULL DEFAULT 'cafe'"),
    ("boardgames", "is_original", "BOOLEAN NOT NULL DEFAULT TRUE", "BOOLEAN NOT NULL DEFAULT 1"),
    ("boardgames", "custom_position_text", "VARCHAR(100)", "VARCHAR(100)"),
    ("boardgames", "personnel_json", "TEXT", "TEXT"),
    ("payment_methods", "pos_port", "VARCHAR(100)", "VARCHAR(100)"),
    ("kitchen_printers", "is_invoice_selected", "BOOLEAN NOT NULL DEFAULT FALSE", "BOOLEAN NOT NULL DEFAULT 0"),
    ("cafe_tables", "non_boardgame_customer_id", "INTEGER", "INTEGER"),
    ("cafe_tables", "is_real", "BOOLEAN NOT NULL DEFAULT TRUE", "BOOLEAN NOT NULL DEFAULT 1"),
    ("kitchen_printers", "usb_vendor_id", "VARCHAR(16)", "VARCHAR(16)"),
    ("kitchen_printers", "usb_product_id", "VARCHAR(16)", "VARCHAR(16)"),
    ("kitchen_printers", "usb_device_path", "VARCHAR(255)", "VARCHAR(255)"),
    ("kitchen_printers", "usb_interface", "INTEGER NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
    ("kitchen_printers", "usb_in_endpoint", "VARCHAR(16)", "VARCHAR(16)"),
    ("kitchen_printers", "usb_out_endpoint", "VARCHAR(16)", "VARCHAR(16)"),
    ("invoices", "discount_target", "VARCHAR(30) DEFAULT 'invoice'", "VARCHAR(30) DEFAULT 'invoice'"),
    ("invoices", "discount_type", "VARCHAR(20) DEFAULT 'fixed'", "VARCHAR(20) DEFAULT 'fixed'"),
    ("invoices", "discount_value", "DOUBLE PRECISION NOT NULL DEFAULT 0", "FLOAT NOT NULL DEFAULT 0"),
    ("invoices", "custom_discount_amount", "DOUBLE PRECISION NOT NULL DEFAULT 0", "FLOAT NOT NULL DEFAULT 0"),
    ("invoices", "membership_discount_amount", "DOUBLE PRECISION NOT NULL DEFAULT 0", "FLOAT NOT NULL DEFAULT 0"),
    ("invoices", "discount_breakdown_json", "TEXT", "TEXT"),
    ("order_items", "notes", "VARCHAR(300)", "VARCHAR(300)"),
    ("order_items", "version", "INTEGER NOT NULL DEFAULT 1", "INTEGER NOT NULL DEFAULT 1"),
    ("employees", "account_balance", "FLOAT NOT NULL DEFAULT 0", "FLOAT NOT NULL DEFAULT 0"),
    ("payments", "notes", "VARCHAR(255)", "VARCHAR(255)"),
    ("kitchen_printers", "os_printer_name", "VARCHAR(255)", "VARCHAR(255)"),
    ("kitchen_tickets", "short_receipt_number", "VARCHAR(24)", "VARCHAR(24)"),
    ("kitchen_tickets", "recipient_name", "VARCHAR(120)", "VARCHAR(120)"),
    ("kitchen_tickets", "snapshot_json", "TEXT", "TEXT"),
    ("kitchen_tickets", "per_printer_snapshots_json", "TEXT", "TEXT"),
    ("kitchen_tickets", "rendered_html", "TEXT", "TEXT"),
    ("kitchen_tickets", "resend_count", "INTEGER NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
]


def ensure_schema_columns(inspector=None):
    """Add any post-baseline columns that are still missing.

    Uses the SQLAlchemy inspector so only genuinely missing columns trigger an
    ``ALTER TABLE``; a fully up-to-date database costs a handful of metadata
    reads and zero DDL. Returns the list of columns that were added.
    """
    added = []
    try:
        inspector = inspector or sa.inspect(engine)
        existing_tables = set(inspector.get_table_names())
        is_postgres = engine.dialect.name == "postgresql"

        # Read metadata first (outside the write transaction) so SQLite does not
        # need a second connection while the ALTER transaction is open.
        columns_by_table = {}
        for table, _column, _pg_ddl, _sqlite_ddl in _ADDED_COLUMNS:
            if table in existing_tables and table not in columns_by_table:
                columns_by_table[table] = {
                    c["name"] for c in inspector.get_columns(table)
                }
        invoice_item_notes_type = None
        if is_postgres and "invoice_items" in existing_tables:
            notes_col = next(
                (c for c in inspector.get_columns("invoice_items") if c["name"] == "notes"),
                None,
            )
            invoice_item_notes_type = notes_col["type"] if notes_col else None

        with engine.begin() as conn:
            for table, column, pg_ddl, sqlite_ddl in _ADDED_COLUMNS:
                if table not in columns_by_table:
                    continue
                if column in columns_by_table.get(table, set()):
                    continue
                ddl = pg_ddl if is_postgres else sqlite_ddl
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
                columns_by_table[table].add(column)
                added.append(f"{table}.{column}")

            # invoice_items.notes was originally VARCHAR; widen it on Postgres so
            # long item notes are not truncated.
            if invoice_item_notes_type is not None and not isinstance(invoice_item_notes_type, sa.Text):
                conn.execute(text("ALTER TABLE invoice_items ALTER COLUMN notes TYPE TEXT"))
                added.append("invoice_items.notes:type")
    except Exception as exc:  # never block startup on a best-effort column patch
        print(f"⚠️ بررسی ستون‌های دیتابیس ناقص ماند: {exc}")
    return added


def backfill_invoice_non_boardgame() -> None:
    """Derive the canonical café-only flag for invoices created before it existed.

    An invoice is café-only when it carries the legacy note marker, or when it has
    no game-service item at all (covers both session-less café settlements and
    invoices whose players were deleted through the legacy update fields).
    """
    is_postgres = engine.dialect.name == "postgresql"
    true_lit = "TRUE" if is_postgres else "1"
    false_lit = "FALSE" if is_postgres else "0"
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_invoices_is_non_boardgame "
                "ON invoices (is_non_boardgame)"
            ))
            conn.execute(text(f"""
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
    except Exception as exc:  # never block startup on a best-effort backfill
        print(f"⚠️ پرکردن وضعیت غیربردگیم فاکتورها ناقص ماند: {exc}")


def _seed_data_present(db) -> bool:
    """Cheap check: has the baseline seed already been applied?"""
    from app.models.payment_method import PaymentMethod

    required_settings = (
        "game_service_hourly_price_per_person",
        "billing_interval_minutes",
        "hourly_rate_per_person",
        "rounding_minutes",
        "points_award_rate",
    )
    try:
        admin_user = db.query(User).filter(User.username == "admin").first()
        # A deactivated/demoted admin must still be repaired by the full path.
        if not admin_user or not admin_user.is_active or admin_user.role != "admin":
            return False
        if db.query(CafeTable).count() == 0:
            return False
        if db.query(PaymentMethod).count() == 0:
            return False
        if db.query(Shelf).count() == 0:
            return False
        present_settings = {
            row[0]
            for row in db.query(AppSetting.key)
            .filter(AppSetting.key.in_(required_settings))
            .all()
        }
        if present_settings != set(required_settings):
            return False
        return True
    except Exception:
        return False


def init_db():
    print("🔍 در حال آماده‌سازی و راه‌اندازی پایگاه داده (کاربر ادمین و تنظیمات پایه)...")
    # 1. Create only the tables that are missing, then patch missing columns.
    inspector = sa.inspect(engine)
    existing_tables = set(inspector.get_table_names())
    missing_tables = sorted(set(Base.metadata.tables) - existing_tables)
    if missing_tables:
        Base.metadata.create_all(bind=engine)
        # Refresh the inspector so the column check sees the new tables.
        inspector = sa.inspect(engine)
    added_columns = ensure_schema_columns(inspector)
    if "invoices.is_non_boardgame" in added_columns:
        backfill_invoice_non_boardgame()
    db = SessionLocal()

    try:
        # Fast path: an already-migrated, already-seeded database needs no
        # further work. This keeps repeat starts (docker restart, ./local.sh,
        # packaged app relaunch) from re-running the seed checks every time.
        if not missing_tables and not added_columns and _seed_data_present(db):
            print("✅ پایگاه داده از قبل آماده است؛ نیازی به راه‌اندازی مجدد نیست.")
            return

        # 2. Ensure Default Admin User
        admin_user = db.query(User).filter(User.username == "admin").first()
        if not admin_user:
            admin_user = User(
                username="admin",
                email="admin@boardgamecafe.local",
                full_name="مدیر ارشد سیستم",
                role="admin",
                is_active=True,
                hashed_password=get_password_hash("admin123")
            )
            db.add(admin_user)
            db.flush()
            print("👤 کاربر مدیر سیستم (admin / admin123) با موفقیت ایجاد شد.")
        else:
            admin_user.is_active = True
            admin_user.role = "admin"
            db.flush()
            print("👤 کاربر مدیر سیستم (admin) از قبل موجود است.")

        # 3. Ensure Default App Settings if missing
        defaults = [
            ("game_service_hourly_price_per_person", "80000.0", "نرخ ساعتی خدمات بردگیم برای هر نفر"),
            ("billing_interval_minutes", "30", "بازه رند شدن زمان بازی (دقیقه به سمت بالا)"),
            ("hourly_rate_per_person", "80000.0", "هزینه ساعتی بازی بردگیم به ازای هر نفر"),
            ("rounding_minutes", "30", "بازه رند شدن زمان به سمت بالا"),
            ("points_award_rate", str(DEFAULT_POINTS_AWARD_RATE), "نرخ تبدیل خرید به امتیاز باشگاه")
        ]
        for k, v, d in defaults:
            if not db.query(AppSetting).filter(AppSetting.key == k).first():
                db.add(AppSetting(key=k, value=v, description=d))
        db.flush()

        # 4. Note: No default membership tiers are created per requirement.
        # Membership tiers must be fully configured by the user through Settings.

        # 5. Ensure Cafe Tables if none exist
        if db.query(CafeTable).count() == 0:
            for t_num in range(1, 11):
                cap = 4 if t_num <= 6 else (6 if t_num <= 9 else 8)
                table = CafeTable(
                    table_number=t_num,
                    capacity=cap,
                    status="Available",
                    notes=f"میز شماره {t_num} (ظرفیت {cap} نفره)"
                )
                db.add(table)
            db.flush()
            print("🪑 ۱۰ میز پیش‌فرض کافه ایجاد شدند.")

        # 6. Ensure Default Payment Methods if none exist
        from app.models.payment_method import PaymentMethod
        if db.query(PaymentMethod).count() == 0:
            default_methods = [
                ("کارت‌خوان", "card", "پرداخت از طریق کارت‌خوان بانکی (POS)", 1, True),
                ("وجه نقد", "cash", "پرداخت نقدی", 2, True),
                ("امتیاز باشگاه", "points", "کسر از امتیازات باشگاه مشتریان", 3, True),
            ]
            for name, code, desc, order, active in default_methods:
                db.add(PaymentMethod(
                    name=name,
                    code=code,
                    description=desc,
                    display_order=order,
                    is_active=active
                ))
            db.flush()
            print("💳 ۳ روش پرداخت پیش‌فرض (کارت‌خوان، وجه نقد، امتیاز) با موفقیت ایجاد شدند.")

        # 7. Ensure Base Shelves if none exist (for organizing future boardgames)
        if db.query(Shelf).count() == 0:
            shelf_l = Shelf(name="قفسه چپ (L)", description="قفسه سمت چپ سالن")
            shelf_r = Shelf(name="قفسه راست (R)", description="قفسه سمت راست سالن")
            shelf_storage = Shelf(name="قفسه انبار و عمومی", description="بخش نگهداری بردگیم‌ها")
            db.add_all([shelf_l, shelf_r, shelf_storage])
            db.flush()
            print("📦 قفسه‌های پیش‌فرض ایجاد شدند.")

        # Note: Default boardgames and menu items are completely skipped per user request!
        # Users manage their own real boardgames and menu items through the web dashboard.
        print("🎲 ثبت بردگیم‌ها و آیتم‌های منوی پیش‌فرض نادیده گرفته شد (مدیریت توسط کاربر).")

        db.commit()
        print("🎉 پایگاه داده با موفقیت راه‌اندازی شد (فقط کاربر ادمین و زیرساخت پایه بدون داده‌های دمو).")

    except Exception as e:
        db.rollback()
        print(f"❌ خطا در راه‌اندازی پایگاه داده: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
