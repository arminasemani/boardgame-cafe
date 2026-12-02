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

from sqlalchemy import text
from app.core.database import SessionLocal, engine, Base
from app.core.security import get_password_hash
from app.models.user import User
from app.models.customer import MembershipLevel
from app.models.shelf import Shelf
from app.models.table import CafeTable
from app.models.setting import AppSetting
import app.models  # ensure all models are registered with Base.metadata


def ensure_schema_columns():
    """Ensure all newly added columns exist in existing tables before any ORM queries run."""
    try:
        with engine.begin() as conn:
            if engine.dialect.name == "postgresql":
                conn.execute(text("ALTER TABLE payment_methods ADD COLUMN IF NOT EXISTS pos_port VARCHAR(100)"))
                conn.execute(text("ALTER TABLE kitchen_printers ADD COLUMN IF NOT EXISTS is_invoice_selected BOOLEAN NOT NULL DEFAULT FALSE"))
                conn.execute(text("ALTER TABLE order_items ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1"))
                conn.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS account_balance FLOAT NOT NULL DEFAULT 0"))
                conn.execute(text("ALTER TABLE payments ADD COLUMN IF NOT EXISTS notes VARCHAR(255)"))
            elif engine.dialect.name == "sqlite":
                for stmt in [
                    "ALTER TABLE payment_methods ADD COLUMN pos_port VARCHAR(100)",
                    "ALTER TABLE kitchen_printers ADD COLUMN is_invoice_selected BOOLEAN NOT NULL DEFAULT 0",
                    "ALTER TABLE order_items ADD COLUMN version INTEGER NOT NULL DEFAULT 1",
                    "ALTER TABLE employees ADD COLUMN account_balance FLOAT NOT NULL DEFAULT 0",
                    "ALTER TABLE payments ADD COLUMN notes VARCHAR(255)",
                ]:
                    try:
                        conn.execute(text(stmt))
                    except Exception:
                        pass
    except Exception:
        pass


def init_db():
    print("🔍 در حال آماده‌سازی و راه‌اندازی پایگاه داده (کاربر ادمین و تنظیمات پایه)...")
    # 1. Create tables if not exists and apply safe column migrations
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns()
    db = SessionLocal()

    try:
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
            ("points_award_rate", "1.0", "نرخ تبدیل خرید به امتیاز باشگاه")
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
