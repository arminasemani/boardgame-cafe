"""
Safe Database Initializer (Preserves Existing Data)
این اسکریپت ساختار جداول دیتابیس را بررسی و در صورت نیاز، داده‌های پایه اولیه (کاربر ادمین، تنظیمات، سطوح عضویت، منو و بردگیم‌ها) را اضافه می‌کند.
بر خلاف seed.py، این اسکریپت هیچ داده‌ای را پاک نمی‌کند (بدون TRUNCATE / DELETE) و کلیه مشتریان، فاکتورها، سفارشات و نشست‌های ثبت‌شده را حفظ می‌نماید.
"""
import sys
import os

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import SessionLocal, engine, Base
from app.core.security import get_password_hash
from app.models.user import User
from app.models.customer import MembershipLevel
from app.models.shelf import Shelf, ShelfPosition
from app.models.boardgame import Boardgame
from app.models.table import CafeTable
from app.models.order import Product
from app.models.setting import AppSetting
import app.models  # ensure all models are registered with Base.metadata


def init_db():
    print("🔍 در حال بررسی و راه‌اندازی پایگاه داده (حفظ ۱۰۰٪ داده‌های موجود)...")
    # 1. Create tables if not exists
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 2. Ensure Admin User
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
            print("👤 کاربر مدیر سیستم (admin) ایجاد شد.")
        else:
            admin_user.is_active = True
            admin_user.role = "admin"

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

        # 4. Ensure Membership Levels if none exist
        if db.query(MembershipLevel).count() == 0:
            levels = [
                MembershipLevel(name="Bronze", persian_name="برنزی", min_points=0, discount_percent=0.0, perk_description="عضویت اولیه و خوش‌آمدگویی"),
                MembershipLevel(name="Silver", persian_name="نقره‌ای", min_points=500, discount_percent=5.0, perk_description="۵٪ تخفیف روی کل فاکتور و رزرو رایگان"),
                MembershipLevel(name="Gold", persian_name="طلایی", min_points=0, discount_percent=10.0, perk_description="۱۰٪ تخفیف و یک نوشیدنی رایگان در ماه (اشتراک خریدنی)"),
                MembershipLevel(name="Platinum", persian_name="پلاتینیومی", min_points=0, discount_percent=15.0, perk_description="۱۵٪ تخفیف ویژه و اولویت در رویدادها (اشتراک خریدنی)")
            ]
            db.add_all(levels)
            print("⭐ سطوح عضویت پیش‌فرض باشگاه مشتریان ایجاد شدند.")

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
            print("🪑 ۱۰ میز پیش‌فرض کافه ایجاد شدند.")

        # 6. Ensure Shelves and Positions if none exist
        shelf_count = db.query(Shelf).count()
        if shelf_count == 0:
            print("📦 ایجاد قفسه‌ها و جایگاه‌های نگهداری بازی‌ها...")
            shelf_l = Shelf(name="قفسه چپ (L)", description="قفسه دیواری سمت چپ سالن شامل طبقات L0 تا L4 و رزرو L7")
            shelf_r = Shelf(name="قفسه راست (R)", description="قفسه دیواری سمت راست سالن شامل طبقات R0 تا R4")
            shelf_storage = Shelf(name="قفسه انبار و عمومی", description="بخش نگهداری بردگیم‌های عمومی و بازی‌های انبار")
            db.add_all([shelf_l, shelf_r, shelf_storage])
            db.flush()
        else:
            shelf_l = db.query(Shelf).filter(Shelf.name.like("%چپ%")).first() or db.query(Shelf).first()
            shelf_r = db.query(Shelf).filter(Shelf.name.like("%راست%")).first() or db.query(Shelf).first()
            shelf_storage = db.query(Shelf).filter(Shelf.name.like("%انبار%")).first() or db.query(Shelf).first()

        position_counters = {}
        for pos in db.query(ShelfPosition).all():
            key = (pos.shelf_id, pos.level)
            position_counters[key] = max(position_counters.get(key, 0), pos.position)

        def get_or_create_position(loc_str: str):
            loc_clean = (loc_str or "").strip()
            if loc_clean.startswith("L") and len(loc_clean) >= 2 and loc_clean[1:].isdigit():
                target_shelf = shelf_l
                lvl = int(loc_clean[1:])
                shelf_code = f"L{lvl}"
            elif loc_clean.startswith("R") and len(loc_clean) >= 2 and loc_clean[1:].isdigit():
                target_shelf = shelf_r
                lvl = int(loc_clean[1:])
                shelf_code = f"R{lvl}"
            else:
                target_shelf = shelf_storage
                lvl = 1
                shelf_code = "انبار"

            key = (target_shelf.id, lvl)
            next_pos = position_counters.get(key, 0) + 1
            position_counters[key] = next_pos

            label = f"{target_shelf.name} ← طبقه {lvl} ({shelf_code}) ← جایگاه {next_pos}"
            pos_obj = ShelfPosition(
                shelf_id=target_shelf.id,
                level=lvl,
                position=next_pos,
                label=label,
                is_occupied=True
            )
            db.add(pos_obj)
            db.flush()
            return pos_obj

        # 7. Ensure Boardgames (import missing games without deleting existing games)
        existing_bg_names = {bg.name.lower() for bg in db.query(Boardgame.name).all()}
        from seed import BOARDGAMES_DATA, MENU_DATA

        new_games = []
        for idx, g in enumerate(BOARDGAMES_DATA, start=1):
            if g["name"].lower() not in existing_bg_names:
                pos_obj = get_or_create_position(g.get("location_code"))
                game = Boardgame(
                    name=g["name"],
                    persian_name=g["persian_name"],
                    english_name=g["english_name"],
                    description=g["description"],
                    min_players=g["min_players"],
                    max_players=g["max_players"],
                    estimated_play_time=g["estimated_play_time"],
                    category=g["category"],
                    difficulty=g["difficulty"],
                    shelf_position_id=pos_obj.id,
                    status="Available",
                    notes=g.get("notes"),
                    image_url=g.get("image_url"),
                    qr_code_identifier=f"BG-{idx:04d}",
                    times_played=0,
                    total_play_minutes=0.0
                )
                new_games.append(game)
                existing_bg_names.add(g["name"].lower())

        if new_games:
            db.add_all(new_games)
            db.flush()
            print(f"🎲 {len(new_games)} بردگیم اولیه به پایگاه داده اضافه شد.")

        # 8. Ensure Menu Products (import missing products without deleting existing products)
        existing_prod_names = {p.name.lower() for p in db.query(Product.name).all()}
        new_prods = []
        for m in MENU_DATA:
            if m["name"].lower() not in existing_prod_names:
                prod = Product(
                    name=m["name"],
                    persian_name=m["persian_name"],
                    category=m["category"],
                    price=m["price"],
                    is_available=True,
                    description=m.get("description"),
                    image_url=m.get("image_url")
                )
                new_prods.append(prod)
                existing_prod_names.add(m["name"].lower())

        if new_prods:
            db.add_all(new_prods)
            db.flush()
            print(f"🍽️ {len(new_prods)} آیتم منوی اولیه به پایگاه داده اضافه شد.")

        db.commit()
        print("✅ راه‌اندازی ایمن پایگاه داده با موفقیت انجام شد (تمام اطلاعات و مشتریان قبلی حفظ شدند).")

    except Exception as e:
        db.rollback()
        print(f"❌ خطا در مقداردهی پایگاه داده: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    init_db()
