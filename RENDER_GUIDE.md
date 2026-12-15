# راهنمای حل مشکل ریست شدن دیتابیس در Render.com

## ۱. علت ریشه‌ای مشکل (Root Cause Analysis)

دو عامل همزمان باعث ریست شدن دیتابیس شما در Render می‌شدند:

### عامل اول: دستور شروع نامناسب (python seed.py)
- در پلن رایگان (Free Tier) سرویس Render، سرورها پس از ۱۵ دقیقه عدم دریافت درخواست (Inactivity) به حالت خواب (Spin Down / Sleep) می‌روند.
- با ورود اولین درخواست از طرف کاربر، سرور مجدداً بیدار شده (Spin Up) و دستور Start Command را از اول اجرا می‌کند.
- چون در تنظیمات Render دستور استارت روی python seed.py تنظیم شده بود، اسکریپت seed.py با دستور TRUNCATE TABLE دیتابیس را پاک کرده و داده‌های اولیه را دوباره از نو می‌ساخت!

### عامل دوم: ذخیره‌سازی موقت (Ephemeral Storage)
- دیسک محلی سرورهای وب در Render پایدار نیست (Ephemeral). سیستم **به‌صورت خودکار** به SQLite سوئیچ نمی‌کند: سوئیچ به SQLite فقط وقتی رخ می‌دهد که `ALLOW_SQLITE_FALLBACK=true` تنظیم شده باشد و `DATABASE_URL` به `localhost` اشاره کند (پیش‌فرض `false` است و در غیر این صورت برنامه با خطا متوقف می‌شود). در هر حال فایل SQLite روی دیسک موقت Render با هر بار ریستارت سرور پاک می‌شود؛ پس باید `DATABASE_URL` به یک دیتابیس پایدار (مثل Supabase یا Render PostgreSQL) متصل باشد.

---

## ۲. اقدامات اصلاحی اعمال‌شده در سورس کد (Code Fixes)

۱. ایمن‌سازی کامل seed.py:
   - محافظت خودکار (Safety Guard) اضافه شد. اسکریپت seed.py ابتدا بررسی می‌کند که آیا دیتابیس حاوی داده است یا خیر.
   - در صورت وجود اطلاعات، عملیات پاک‌سازی (TRUNCATE) به طور کامل لغو شده و بدون تغییر داده‌ها، راه‌اندازی ایمن انجام می‌شود.
   - ریست کامل منحصراً با فلگ صریح --force-reset یا متغیر ALLOW_DB_RESET=true امکان‌پذیر خواهد بود.

۲. استفاده از init_db.py جهت اجرای بدون پاک‌سازی:
   - اسکریپت init_db.py جداول را در صورت عدم وجود ایجاد کرده و صرفاً کاربر مدیر (admin) را در صورت نیاز می‌سازد و هیچ داده‌ای را حذف نمی‌کند.

۳. پایداری اتصال در database.py:
   - تنظیم pool_recycle=300 به موتور SQLAlchemy اضافه شد تا از قطع ارتباط با سرور دیتابیس ابری جلوگیری شود.

---

## ۳. تنظیمات الزامی در پنل Render.com

در داشبورد Render وارد سرویس بک‌اند خود شوید و در بخش Settings:

الف) دستور شروع (Start Command)
مقدار Start Command را به دستور زیر تغییر دهید:
python scripts/ensure_migrations.py && python init_db.py && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}

ب) دستور بیلد (Build Command)
بدون تغییر باقی بماند:
pip install -r requirements.txt

ج) متغیرهای محیطی (Environment Variables)
در تب Environment مطمئن شوید متغیر DATABASE_URL به دیتابیس پایدار شما متصل است:
DATABASE_URL=postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres
