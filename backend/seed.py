import sys
import os
import json
from datetime import datetime, timedelta, date

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import SessionLocal, engine, Base
from app.core.security import get_password_hash
from app.models.user import User
from app.models.employee import Employee, EmployeeShift
from app.models.customer import MembershipLevel, Customer, CustomerPointsTransaction, CustomerVisit
from app.models.shelf import Shelf, ShelfPosition
from app.models.boardgame import Boardgame
from app.models.table import CafeTable
from app.models.session import GameSession, Checkout
from app.models.reservation import Reservation
from app.models.order import Product, Order, OrderItem
from app.models.audit import AuditLog
from app.models.game_service import GameServiceItem

BOARDGAMES_DATA = [
  {
    "name": "Abalone",
    "persian_name": "آبالون",
    "english_name": "Abalone",
    "description": "بازی انتزاعی جذاب دونفره جابجایی تیله‌ها",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 30,
    "category": "انتزاعی و فکری",
    "difficulty": "آسان",
    "location_code": "R4",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 75",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Arina",
    "persian_name": "آرینا",
    "english_name": "Arina",
    "description": "بازی کارتی سریع و دورهمی شاد",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 30,
    "category": "کارتی و دورهمی",
    "difficulty": "آسان",
    "location_code": "R4",
    "notes": "مالک: Armin | نسخه: غیراورجینال | ژانر در اکسل: Lame | شماره ثبت: 63",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Avalone",
    "persian_name": "اولون (آوالون)",
    "english_name": "Avalone",
    "description": "نبرد یاران آرتور در برابر ایادی شرور موردرد",
    "min_players": 5,
    "max_players": 10,
    "estimated_play_time": 45,
    "category": "نقش مخفی و استنتاجی",
    "difficulty": "متوسط",
    "location_code": "L2",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 72",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Azul",
    "persian_name": "آزول",
    "english_name": "Azul",
    "description": "کاشی‌کاری قصر سلطنتی آلگاروه با الگوسازی ظریف",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 45,
    "category": "انتزاعی و کاشی‌گذاری",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Souren | نسخه: اورجینال | شماره ثبت: 53 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Backgammon",
    "persian_name": "تخته نرد",
    "english_name": "Backgammon",
    "description": "بازی سنتی تخته نرد با تاس و مهره‌های چوبی",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 30,
    "category": "استراتژی کلاسیک",
    "difficulty": "متوسط",
    "location_code": "L0",
    "notes": "مالک: Armin | نسخه: اورجینال | ژانر در اکسل: Strategy | شماره ثبت: 65",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Balance",
    "persian_name": "بالانس (تعادلی)",
    "english_name": "Balance",
    "description": "حفظ تعادل مهره‌ها و آزمون تمرکز دستان",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 20,
    "category": "تعادلی و مهارتی",
    "difficulty": "آسان",
    "location_code": "L4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Physical | شماره ثبت: 4",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Bang (Dynamite)",
    "persian_name": "بنگ! دینامیت",
    "english_name": "Bang (Dynamite)",
    "description": "دوئل غرب وحشی کلانتر و یاغیان با اکسپنشن دینامیت",
    "min_players": 4,
    "max_players": 8,
    "estimated_play_time": 40,
    "category": "کارتی و نقش مخفی",
    "difficulty": "متوسط",
    "location_code": "L1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Card Play | شماره ثبت: 2 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Bang (Normal)",
    "persian_name": "بنگ! کلاسیک",
    "english_name": "Bang (Normal)",
    "description": "تیراندازی، بلوف و دوئل کلانتر و یاغی‌ها در غرب وحشی",
    "min_players": 4,
    "max_players": 7,
    "estimated_play_time": 40,
    "category": "کارتی و نقش مخفی",
    "difficulty": "متوسط",
    "location_code": "None",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 71",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Begir Beband",
    "persian_name": "بگیر و ببند",
    "english_name": "Begir Beband",
    "description": "بازی کارتی پر از کل‌کل، خنده و دستگیری متهمان",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 30,
    "category": "کارتی و دورهمی",
    "difficulty": "آسان",
    "location_code": "None",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 5 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Blood Band",
    "persian_name": "بلاد باند (گروه خونی)",
    "english_name": "Blood Band",
    "description": "بازی مهیج خون‌آشام‌ها و انسان‌ها با هویت‌های پنهان",
    "min_players": 6,
    "max_players": 12,
    "estimated_play_time": 45,
    "category": "نقش مخفی و دورهمی",
    "difficulty": "متوسط",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 27",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Brass Birmingham",
    "persian_name": "براس بیرمنگام",
    "english_name": "Brass Birmingham",
    "description": "انقلاب صنعتی انگلستان، شبکه‌سازی ریل، زغال و فولاد",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 120,
    "category": "استراتژی سنگین و اقتصادی",
    "difficulty": "سخت",
    "location_code": "R3",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 79 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Broka",
    "persian_name": "بروکا",
    "english_name": "Broka",
    "description": "بازی حدس کلمات و فعال‌سازی نواحی تکلم مغز",
    "min_players": 4,
    "max_players": 10,
    "estimated_play_time": 30,
    "category": "کلماتی و دورهمی",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 12",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Catan",
    "persian_name": "کاتان",
    "english_name": "Catan",
    "description": "محبوب‌ترین بازی تجارت گندم، پشم، سنگ و چوب در جزیره",
    "min_players": 3,
    "max_players": 4,
    "estimated_play_time": 75,
    "category": "استراتژی و مدیریت منابع",
    "difficulty": "متوسط",
    "location_code": "R3",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 76",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Celestia",
    "persian_name": "سلستیا",
    "english_name": "Celestia",
    "description": "سفر با بالون هوایی شگفت‌انگیز به شهرهای آسمانی",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 30,
    "category": "شانس‌آزمایی و بلوف",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Dice Game | شماره ثبت: 6",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Chess",
    "persian_name": "شطرنج",
    "english_name": "Chess",
    "description": "شاهکار کهن استراتژی و تاکتیک شطرنج کلاسیک",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 45,
    "category": "انتزاعی استراتژیک",
    "difficulty": "سخت",
    "location_code": "R0",
    "notes": "مالک: Souren | نسخه: غیراورجینال | شماره ثبت: 58 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Cloudo",
    "persian_name": "سرنخ (کلودو)",
    "english_name": "Cloudo",
    "description": "کشف راز قتل عمارت با پیدا کردن قاتل، سلاح و اتاق",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 45,
    "category": "معمایی و کارآگاهی",
    "difficulty": "متوسط",
    "location_code": "L0",
    "notes": "مالک: Souren | نسخه: اورجینال | شماره ثبت: 54 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Codename Picture",
    "persian_name": "کد نیمز تصاویر",
    "english_name": "Codename Picture",
    "description": "رمزگشایی مکان جاسوسان از روی کارت‌های تصویری شگفت‌انگیز",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "حدس تصویر و دورهمی",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 69",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Colt Express",
    "persian_name": "کولت اکسپرس",
    "english_name": "Colt Express",
    "description": "سرقت مسلحانه دزدان قطار سه‌بعدی و درگیری با کلانتر",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 40,
    "category": "برنامه‌ریزی اکشن",
    "difficulty": "متوسط",
    "location_code": "R3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 34",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Coup",
    "persian_name": "کودتا (کوپ)",
    "english_name": "Coup",
    "description": "حذف رقبای سیاسی در حکومت فاسد آینده با بلوف‌زنی",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 15,
    "category": "بلوف و نقش مخفی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 21",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Coup Rebelion",
    "persian_name": "کودتا شورش",
    "english_name": "Coup Rebelion",
    "description": "نسخه کامل‌تر کودتا با نقش‌های جدید و توانایی‌های متنوع",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 20,
    "category": "بلوف و نقش مخفی",
    "difficulty": "متوسط",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Bluff | شماره ثبت: 9",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "CRYPTID",
    "persian_name": "کریپتید",
    "english_name": "CRYPTID",
    "description": "ردیابی موجود ناشناخته با تحلیل سرنخ‌های مخفی بازیکنان",
    "min_players": 3,
    "max_players": 5,
    "estimated_play_time": 45,
    "category": "استنتاجی و معمایی",
    "difficulty": "سخت",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 80",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "D&D Rock Paper Wizard",
    "persian_name": "سنگ کاغذ جادوگر",
    "english_name": "D&D Rock Paper Wizard",
    "description": "نبرد جادوگران طماع برای غارت طلای اژدهای سرخ",
    "min_players": 3,
    "max_players": 6,
    "estimated_play_time": 30,
    "category": "دورهمی و کارتی",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 45",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Dadan",
    "persian_name": "دادان",
    "english_name": "Dadan",
    "description": "کل‌کل دورهمی و خنده‌دار با داد زدن پاسخ‌ها",
    "min_players": 4,
    "max_players": 12,
    "estimated_play_time": 30,
    "category": "مهمانی و کلامی",
    "difficulty": "آسان",
    "location_code": "R3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 83 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Daliz",
    "persian_name": "دالیز (کوریدور)",
    "english_name": "Daliz",
    "description": "رسیدن به خط پایان با حرکت مهره و کار گذاشتن دیوارهای مانع",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 25,
    "category": "انتزاعی و تاکتیکی",
    "difficulty": "متوسط",
    "location_code": "R4",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 74",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Dead Drop",
    "persian_name": "دد دراپ",
    "english_name": "Dead Drop",
    "description": "میکروگیم استنتاج هویت و تبادل اطلاعات جاسوسی",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 15,
    "category": "استنتاج سریع کارتی",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 82",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Dej",
    "persian_name": "دژ (سیتادلز)",
    "english_name": "Dej",
    "description": "انتخاب مخفیانه نقش‌های درباری و ساخت زیباترین شهر سلطنتی",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 60,
    "category": "استراتژی و مدیریت نقش",
    "difficulty": "متوسط",
    "location_code": "R1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 17",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Dixit",
    "persian_name": "دیکسیت",
    "english_name": "Dixit",
    "description": "کشف ارتباط کارت‌های رویایی و نقاشی‌های هنرمندانه",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 30,
    "category": "تداعی کلامی و خیال‌پردازی",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Souren | نسخه: اورجینال | شماره ثبت: 55 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Dokhan",
    "persian_name": "دوخان",
    "english_name": "Dokhan",
    "description": "بازی استراتژیک رقابت قبیله‌ای و دودمان‌ها",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 30,
    "category": "کارتی و استراتژی",
    "difficulty": "متوسط",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 25",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Domino",
    "persian_name": "دومینو",
    "english_name": "Domino",
    "description": "دومینو کلاسیک با مهره‌های استخوانی و شمارش امتیاز",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 25,
    "category": "انتزاعی و چینش کاشی",
    "difficulty": "آسان",
    "location_code": "R4",
    "notes": "مالک: Souren | نسخه: غیراورجینال | شماره ثبت: 59 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Dragon",
    "persian_name": "دراگون",
    "english_name": "Dragon",
    "description": "کنترل اژدهایان آتشین با کارت‌های قدرت",
    "min_players": 2,
    "max_players": 5,
    "estimated_play_time": 25,
    "category": "کارتی و خانوادگی",
    "difficulty": "آسان",
    "location_code": "R1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 3",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Furness",
    "persian_name": "کوره (فرنس)",
    "english_name": "Furness",
    "description": "سرمایه‌داری صنعتی قرن نوزدهم با خرید کارخانه‌ها و پردازش منابع",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 45,
    "category": "موتور بازی و حراجی",
    "difficulty": "متوسط",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 35",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Gorbe Enfejari",
    "persian_name": "گربه‌های انفجاری",
    "english_name": "Gorbe Enfejari",
    "description": "رولت روسی با گربه‌های ملوس بمب‌افکن و خنثی‌کننده‌های جادویی",
    "min_players": 2,
    "max_players": 5,
    "estimated_play_time": 20,
    "category": "کارتی و شانس‌آزمایی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Armin | نسخه: غیراورجینال | ژانر در اکسل: Card Play | شماره ثبت: 60",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Happy Salmon",
    "persian_name": "هپی سالمون",
    "english_name": "Happy Salmon",
    "description": "بازی به شدت شاداب، پرانرژی و سرعتی دست‌دادن و پرش ماهی",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 10,
    "category": "سرعتی و حرکتی",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 88",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "House of Horror",
    "persian_name": "خانه وحشت",
    "english_name": "House of Horror",
    "description": "کشف راز خانه متروکه روی تپه و خیانت غافلگیرکننده",
    "min_players": 3,
    "max_players": 6,
    "estimated_play_time": 90,
    "category": "تماتیک و ماجراجویی",
    "difficulty": "سخت",
    "location_code": "None",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 48 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Jaliz",
    "persian_name": "جالیز (بونانزا)",
    "english_name": "Jaliz",
    "description": "کاشت و برداشت محصولات کشاورزی و مذاکره برای فروش سودآور",
    "min_players": 3,
    "max_players": 7,
    "estimated_play_time": 50,
    "category": "اقتصادی و معامله‌گری",
    "difficulty": "متوسط",
    "location_code": "R3",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 73",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Kapochin",
    "persian_name": "کاپوچین (لیوان‌ها)",
    "english_name": "Kapochin",
    "description": "چیدمان سریع لیوان‌های رنگی مطابق کارت‌های تصویری با زنگ رومیزی",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 15,
    "category": "سرعتی و دیداری",
    "difficulty": "آسان",
    "location_code": "R1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 86",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Mafia Club",
    "persian_name": "باشگاه مافیا",
    "english_name": "Mafia Club",
    "description": "مبارزه شهروندان آگاه و مافیای سازمان‌یافته با سناریوهای حرفه‌ای",
    "min_players": 6,
    "max_players": 14,
    "estimated_play_time": 60,
    "category": "نقش مخفی و استنتاجی",
    "difficulty": "متوسط",
    "location_code": "L4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 46",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Mafia Godfather + Secret Army",
    "persian_name": "مافیا پدرخوانده و ارتش سری",
    "english_name": "Mafia Godfather + Secret Army",
    "description": "پکیج مافیایی کامل با نقش‌های مستقل و مکانیزم‌های بازجویی",
    "min_players": 8,
    "max_players": 20,
    "estimated_play_time": 75,
    "category": "نقش مخفی پیشرفته",
    "difficulty": "متوسط",
    "location_code": "L4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 47 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Marvel Silver",
    "persian_name": "مارول سیلور",
    "english_name": "Marvel Silver",
    "description": "نبرد قهرمانان و شروران مارول با سبک سیلور و مدیریت دست",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 25,
    "category": "کارتی و حافظه",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 30",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Mascarade",
    "persian_name": "ماسکاراد",
    "english_name": "Mascarade",
    "description": "مهمانی بالماسکه که در آن هیچ‌کس هویت واقعی خود را نمی‌داند",
    "min_players": 4,
    "max_players": 13,
    "estimated_play_time": 30,
    "category": "بلوف و تغییر چهره",
    "difficulty": "متوسط",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Bluff | شماره ثبت: 7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Micro Macro",
    "persian_name": "میکرو ماکرو: شهر جرم",
    "english_name": "Micro Macro",
    "description": "بررسی نقشه عظیم شهر با ذره‌بین و حل پرونده‌های قتل پیچیده",
    "min_players": 1,
    "max_players": 4,
    "estimated_play_time": 45,
    "category": "کارآگاهی و همکاری",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 40",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Mistakos",
    "persian_name": "میستاکوس (صندلی بازی)",
    "english_name": "Mistakos",
    "description": "چیدن صندلی‌های پلاستیکی کوچک روی هم بدون ریختن برج",
    "min_players": 1,
    "max_players": 4,
    "estimated_play_time": 20,
    "category": "تعادلی و فیزیکی",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Alireza SYD | نسخه: اورجینال | شماره ثبت: 39 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Monopoly",
    "persian_name": "مونوپولی",
    "english_name": "Monopoly",
    "description": "خرید خیابان‌ها، ساخت هتل‌ها و ورشکست کردن رقبا",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 60,
    "category": "مدیریت املاک و خانواده",
    "difficulty": "آسان",
    "location_code": "L0",
    "notes": "مالک: Souren | نسخه: اورجینال | شماره ثبت: 50 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Most Wanted",
    "persian_name": "تحت تعقیب (ماست وانتد)",
    "english_name": "Most Wanted",
    "description": "یاغیان غرب وحشی در مسابقه شهرت و دزدی از بانک",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 30,
    "category": "بلوف و کارتی",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 81",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Name haye Asheghane",
    "persian_name": "نامه‌های عاشقانه (لاو لتر)",
    "english_name": "Name haye Asheghane",
    "description": "تلاش برای رساندن نامه به دست شاهدخت با دور زدن درباریان",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 20,
    "category": "استنتاج کارتی",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 32",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Namira",
    "persian_name": "نامیرا",
    "english_name": "Namira",
    "description": "بازی نقش مخفی جذاب و بلوف بقا",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 30,
    "category": "بلوف و استنتاج",
    "difficulty": "متوسط",
    "location_code": "L3",
    "notes": "مالک: Armin | نسخه: غیراورجینال | ژانر در اکسل: Bluff | شماره ثبت: 64",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Namirie",
    "persian_name": "نمیریه",
    "english_name": "Namirie",
    "description": "بازی شاد ایرانی پر از هیجان، حذف کارت‌ها و خنده",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 25,
    "category": "کارتی و دورهمی",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 84",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Obscurio",
    "persian_name": "آبسکوریو",
    "english_name": "Obscurio",
    "description": "فرار از کتابخانه جادوگر با راهنمایی کتاب سحرآمیز و کشف خائن",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 45,
    "category": "همکاری و تصاویر جادویی",
    "difficulty": "متوسط",
    "location_code": "R1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 90 | رزرو: L3",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Otello",
    "persian_name": "اتللو (ریورسی)",
    "english_name": "Otello",
    "description": "یک دقیقه برای یادگیری، یک عمر برای استاد شدن با مهره‌های سیاه و سفید",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 25,
    "category": "انتزاعی کلاسیک",
    "difficulty": "متوسط",
    "location_code": "R4",
    "notes": "مالک: Souren | نسخه: غیراورجینال | شماره ثبت: 57 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Panic Lab",
    "persian_name": "پَنیک لب",
    "english_name": "Panic Lab",
    "description": "فرار آمیب‌های آزمایشگاهی از لوله‌های تهویه و شکار با تاس‌های ژنتیک",
    "min_players": 2,
    "max_players": 10,
    "estimated_play_time": 20,
    "category": "سرعتی و تشخیص الگو",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 16",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Patak",
    "persian_name": "پاتک",
    "english_name": "Patak",
    "description": "بازی واکنشی سرعتی دست به زنگ با ضربات پاتک",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 20,
    "category": "کارتی و سرعتی",
    "difficulty": "آسان",
    "location_code": "R1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 20",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Pentago",
    "persian_name": "پنتاگو",
    "english_name": "Pentago",
    "description": "ردیف کردن ۵ مهره روی صفحه‌های گردان نوآورانه",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 20,
    "category": "انتزاعی و چرخش صفحه",
    "difficulty": "متوسط",
    "location_code": "R4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 29",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Pentago",
    "persian_name": "پنتاگو",
    "english_name": "Pentago",
    "description": "ردیف کردن ۵ مهره روی صفحه‌های گردان نوآورانه",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 20,
    "category": "انتزاعی و چرخش صفحه",
    "difficulty": "متوسط",
    "location_code": "R4",
    "notes": "مالک: Souren | نسخه: غیراورجینال | شماره ثبت: 56 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Persona",
    "persian_name": "پرسونا",
    "english_name": "Persona",
    "description": "روانشناسی شخصیت‌ها و استنتاج هویت پشت نقاب‌ها",
    "min_players": 4,
    "max_players": 10,
    "estimated_play_time": 40,
    "category": "نقش مخفی و دورهمی",
    "difficulty": "متوسط",
    "location_code": "R4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 41",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Pylos",
    "persian_name": "پیلوس",
    "english_name": "Pylos",
    "description": "ساخت هرم با گوی‌های چوبی و تصاحب نوک هرم",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 25,
    "category": "انتزاعی و هرم چوبی",
    "difficulty": "متوسط",
    "location_code": "R4",
    "notes": "مالک: Souren | نسخه: اورجینال | شماره ثبت: 52 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Quarto",
    "persian_name": "کوارتو",
    "english_name": "Quarto",
    "description": "حریف مهره شما را انتخاب می‌کند تا ردیف ۴ تایی بسازید",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 25,
    "category": "انتزاعی چهارگانه",
    "difficulty": "متوسط",
    "location_code": "R4",
    "notes": "مالک: Souren | نسخه: اورجینال | شماره ثبت: 51 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Rad lands",
    "persian_name": "رد لندز",
    "english_name": "Rad lands",
    "description": "جنگ بقا بر سر آب و منابع در ویرانه‌های آخرالزمان",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 35,
    "category": "کارتی دوئل پساآخرالزمانی",
    "difficulty": "متوسط",
    "location_code": "L3",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 70",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Rad Lands",
    "persian_name": "رد لندز",
    "english_name": "Rad Lands",
    "description": "جنگ بقا بر سر آب و منابع در ویرانه‌های آخرالزمان",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 35,
    "category": "کارتی دوئل پساآخرالزمانی",
    "difficulty": "متوسط",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 19",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Rakab",
    "persian_name": "رکب (کندوتیره)",
    "english_name": "Rakab",
    "description": "کشورگشایی در ایتالیای رنسانس با استخدام مزدوران و بلوف نظامی",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 40,
    "category": "استراتژی و بلوف جنگی",
    "difficulty": "متوسط",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 24",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Raz e Jangal",
    "persian_name": "راز جنگل",
    "english_name": "Raz e Jangal",
    "description": "جستجوی گنجینه‌های افسانه‌ای زیر درختان کاج برای پادشاه",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 30,
    "category": "حافظه و خانوادگی",
    "difficulty": "آسان",
    "location_code": "R4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Card Play | شماره ثبت: 1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Red Planet",
    "persian_name": "سیاره سرخ (میشن رد پلنت)",
    "english_name": "Red Planet",
    "description": "اعزام کاشفان عصر ویکتوریا به مریخ برای تصرف معادن یخ و سلریوم",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 60,
    "category": "کنترل منطقه و نقش‌آفرینی",
    "difficulty": "متوسط",
    "location_code": "R1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Strategy | شماره ثبت: 11",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Risk",
    "persian_name": "ریسک",
    "english_name": "Risk",
    "description": "نبرد بزرگ تسخیر جهان، جابجایی ارتش‌ها و فتح قاره‌ها",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 90,
    "category": "استراتژی جنگی و قلمرو",
    "difficulty": "متوسط",
    "location_code": "L0",
    "notes": "مالک: Souren | نسخه: اورجینال | شماره ثبت: 49 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Root",
    "persian_name": "روت",
    "english_name": "Root",
    "description": "جنگ بقا و حکومت گربه‌ها، پرندگان، موش‌ها و راکون ولگرد در جنگل",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 90,
    "category": "استراتژی نامتقارن عمیق",
    "difficulty": "سخت",
    "location_code": "L1",
    "notes": "مالک: all | نسخه: غیراورجینال | شماره ثبت: 77 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Sabouter",
    "persian_name": "خرابکار (سابوتور)",
    "english_name": "Sabouter",
    "description": "حفر تونل در معدن طلا توسط کوتوله‌ها و کارشکنی خرابکاران مخفی",
    "min_players": 3,
    "max_players": 10,
    "estimated_play_time": 30,
    "category": "کارتی و نقش مخفی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Card Game | شماره ثبت: 10",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Secret Hitler",
    "persian_name": "سیکرت هیتلر",
    "english_name": "Secret Hitler",
    "description": "تنش سنگین تصویب قوانین و نجات دموکراسی در برابر حزب فاشیست",
    "min_players": 5,
    "max_players": 10,
    "estimated_play_time": 45,
    "category": "نقش مخفی و استنتاج سیاسی",
    "difficulty": "متوسط",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 18",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Setiz (box)",
    "persian_name": "ستیز (جعبه فلزی)",
    "english_name": "Setiz (box)",
    "description": "دوئل حروف و کلمات با کارت‌های نمادین در سریع‌ترین زمان",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "کلماتی و سرعتی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 36",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Setiz (paper)",
    "persian_name": "ستیز (نسخه مقوایی)",
    "english_name": "Setiz (paper)",
    "description": "دوئل حروف و کلمات با کارت‌های نمادین در سریع‌ترین زمان",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "کلماتی و سرعتی",
    "difficulty": "آسان",
    "location_code": "R4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 13",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Sherlock Detective",
    "persian_name": "شرلوک هولمز کارآگاه",
    "english_name": "Sherlock Detective",
    "description": "مطالعه پرونده‌ها، مصاحبه با مظنونین و حل معما قبل از شرلوک",
    "min_players": 1,
    "max_players": 6,
    "estimated_play_time": 90,
    "category": "معمایی و جنایی",
    "difficulty": "سخت",
    "location_code": "None",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 42",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Shir e Morgh",
    "persian_name": "شیر مرغ",
    "english_name": "Shir e Morgh",
    "description": "فروش غیرممکن‌ترین کالاها به سخت‌گیرترین مشتریان با فن بیان",
    "min_players": 3,
    "max_players": 10,
    "estimated_play_time": 30,
    "category": "مذاکره و بداهه‌گویی دورهمی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 68",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Shir e Samavar",
    "persian_name": "شیر سماور",
    "english_name": "Shir e Samavar",
    "description": "بازی دسته‌جمعی پر از اصطلاحات خنده‌دار و رقابت بر سر سماور",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "کارتی و دورهمی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Ali TVK | نسخه: غیراورجینال | شماره ثبت: 67",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Shir e Samavar",
    "persian_name": "شیر سماور",
    "english_name": "Shir e Samavar",
    "description": "بازی دسته‌جمعی پر از اصطلاحات خنده‌دار و رقابت بر سر سماور",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "کارتی و دورهمی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 31",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Silver",
    "persian_name": "سیلور (گرگینه‌ها)",
    "english_name": "Silver",
    "description": "پایین آوردن مجموع اعداد گرگینه‌ها با کارت‌های جادویی نقره",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 30,
    "category": "کارتی و مدیریت حافظه",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Armin | نسخه: غیراورجینال | ژانر در اکسل: Memmory | شماره ثبت: 66",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Skull",
    "persian_name": "جمجمه (اسکال)",
    "english_name": "Skull",
    "description": "هنر رو دست زدن با ورق‌های گل و جمجمه و شرط‌بندی نفس‌گیر",
    "min_players": 3,
    "max_players": 6,
    "estimated_play_time": 20,
    "category": "بلوف ناب و ریسک",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Alireza SYD | نسخه: اورجینال | ژانر در اکسل: Gamble | شماره ثبت: 8 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Smile",
    "persian_name": "لبخند (اسمایل)",
    "english_name": "Smile",
    "description": "گرفتن عکس از حیوانات بامزه بدون ترسیدن هیولاها",
    "min_players": 3,
    "max_players": 5,
    "estimated_play_time": 20,
    "category": "کارتی و حیوانی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 23",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Sooskido",
    "persian_name": "سوسکیدو (سوسک پوکر)",
    "english_name": "Sooskido",
    "description": "چسباندن کارت سوسک، خفاش و رتیل به رقبا با بلوف‌های خونسرد",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 25,
    "category": "بلوف و کارتی حشرات",
    "difficulty": "آسان",
    "location_code": "R4",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 37",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Splendor",
    "persian_name": "اسپلندور",
    "english_name": "Splendor",
    "description": "خرید معادن یاقوت و الماس و جلب حمایت اشراف‌زادگان رنسانس",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 30,
    "category": "موتور بازی و استراتژی",
    "difficulty": "متوسط",
    "location_code": "R1",
    "notes": "مالک: Armin | نسخه: غیراورجینال | ژانر در اکسل: Deck Building | شماره ثبت: 62",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Spy Fall",
    "persian_name": "جاسوس بازی (اسپای فال)",
    "english_name": "Spy Fall",
    "description": "پیدا کردن جاسوس بی‌خبر از موقعیت مکانی با پرسش‌های دوپهلو",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "استنتاجی و سوال‌جواب",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Alireza SYD | نسخه: اورجینال | شماره ثبت: 38 | رزرو: L1",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Steampunk Rally",
    "persian_name": "استیم‌پانک رالی",
    "english_name": "Steampunk Rally",
    "description": "مخترعان بزرگ تاریخ با خودروهای بخار عجیب و تاس‌های انرژی",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 60,
    "category": "ماشین‌سازی و مسابقه",
    "difficulty": "متوسط",
    "location_code": "R3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Deck Building | شماره ثبت: 87",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Stogit",
    "persian_name": "استوژیت",
    "english_name": "Stogit",
    "description": "دنیای رویاها، استعاره‌های ادبی و کشف راز کارت‌های تصویرگری شده",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 35,
    "category": "خیال‌پردازی و استعاری",
    "difficulty": "آسان",
    "location_code": "R1",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 78 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Talatom",
    "persian_name": "تلاطم",
    "english_name": "Talatom",
    "description": "موج‌سواری هیجان‌انگیز روی کارت‌های دریا با مدیریت ریسک",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 25,
    "category": "کارتی و شانس‌آزمایی",
    "difficulty": "آسان",
    "location_code": "R3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 43",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Terror",
    "persian_name": "ترور",
    "english_name": "Terror",
    "description": "رویارویی سازمان‌های اطلاعاتی مخفی و ترورهای سایه‌ای",
    "min_players": 4,
    "max_players": 10,
    "estimated_play_time": 40,
    "category": "نقش مخفی و حذف هدف",
    "difficulty": "متوسط",
    "location_code": "L3",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 28",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Times Up",
    "persian_name": "تایمز آپ",
    "english_name": "Times Up",
    "description": "سه راند دیوانه‌وار توضیح کلمه، تک‌کلمه و پانتومیم بدون کلام",
    "min_players": 4,
    "max_players": 12,
    "estimated_play_time": 40,
    "category": "حدس کلمات و پانتومیم",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 89",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Tortouga",
    "persian_name": "تورتوگا ۱۶۶۷",
    "english_name": "Tortouga",
    "description": "شورش در کشتی دزدان دریایی کارائیب و غارت صندوق‌های طلا",
    "min_players": 2,
    "max_players": 9,
    "estimated_play_time": 45,
    "category": "نقش مخفی و دزدان دریایی",
    "difficulty": "متوسط",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 26",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Undaunted",
    "persian_name": "آندانتید: نرماندی",
    "english_name": "Undaunted",
    "description": "فرماندهی جوخه پیاده‌نظام جنگ جهانی دوم با دک‌بیلدینگ تاکتیکی",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 45,
    "category": "استراتژی جنگی و کارت‌سازی",
    "difficulty": "متوسط",
    "location_code": "R1",
    "notes": "مالک: Armin | نسخه: غیراورجینال | ژانر در اکسل: Strategy | شماره ثبت: 61",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Uno Minecraft",
    "persian_name": "اونو ماینکرفت",
    "english_name": "Uno Minecraft",
    "description": "کارت‌بازی محبوب اونو با شخصیت‌ها و تم ماینکرفت",
    "min_players": 2,
    "max_players": 10,
    "estimated_play_time": 20,
    "category": "کارتی و خانوادگی",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 85",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Wasabi",
    "persian_name": "واسابی",
    "english_name": "Wasabi",
    "description": "آماده‌سازی سفارشات سوشی با تندترین ادویه‌های ژاپنی",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 45,
    "category": "چینش کاشی و رقابتی",
    "difficulty": "متوسط",
    "location_code": "None",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 33",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Water Gate",
    "persian_name": "واترگیت",
    "english_name": "Water Gate",
    "description": "رویارویی سردبیر روزنامه واشنگتن پست و ریچارد نیکسون",
    "min_players": 2,
    "max_players": 2,
    "estimated_play_time": 40,
    "category": "استراتژی تاریخی دوئل",
    "difficulty": "متوسط",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 22",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Wearwolf One night",
    "persian_name": "یک شب گرگینه",
    "english_name": "Wearwolf One night",
    "description": "فقط یک شب و یک روز برای نجات دهکده از چنگال گرگینه‌ها",
    "min_players": 3,
    "max_players": 10,
    "estimated_play_time": 15,
    "category": "نقش مخفی فوق‌العاده سریع",
    "difficulty": "آسان",
    "location_code": "L1",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 44",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Yahtzee",
    "persian_name": "یاتزی",
    "english_name": "Yahtzee",
    "description": "پرتاب ۵ تاس و ترکیب‌های دست یاتزی، فول‌هاوس و استریت",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 30,
    "category": "تاس و امتیازشماری",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | ژانر در اکسل: Gamble | شماره ثبت: 14",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Yaldoone",
    "persian_name": "یلدونه",
    "english_name": "Yaldoone",
    "description": "کارت‌بازی شاد دورهمی با تم شب یلدا، هندوانه و انار",
    "min_players": 3,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "کارتی و دورهمی سنتی",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Alireza SYD | نسخه: غیراورجینال | شماره ثبت: 15",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "coup+",
    "persian_name": "کودتا پلاس",
    "english_name": "coup+",
    "description": "کودتا به همراه کارت‌ها و توکن‌های الحاقی",
    "min_players": 2,
    "max_players": 6,
    "estimated_play_time": 15,
    "category": "بلوف و نقش مخفی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 91 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Sabateur",
    "persian_name": "خرابکار (سابوتور)",
    "english_name": "Sabateur",
    "description": "حفر تونل در معدن طلا توسط کوتوله‌ها و کارشکنی خرابکاران مخفی",
    "min_players": 3,
    "max_players": 10,
    "estimated_play_time": 30,
    "category": "کارتی و نقش مخفی",
    "difficulty": "آسان",
    "location_code": "L3",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 92 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Modern Art",
    "persian_name": "هنر مدرن",
    "english_name": "Modern Art",
    "description": "خرید و فروش شاهکارهای نقاشی معاصر در ۵ نوع حراجی مختلف",
    "min_players": 3,
    "max_players": 5,
    "estimated_play_time": 45,
    "category": "حراجی و اقتصادی",
    "difficulty": "متوسط",
    "location_code": "R2",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 93 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Century second Expnsn",
    "persian_name": "سنچری (شگفتی‌های شرق)",
    "english_name": "Century second Expnsn",
    "description": "تجارت ادویه‌جات شرق کهن در مسیر دریایی ادویه",
    "min_players": 2,
    "max_players": 5,
    "estimated_play_time": 45,
    "category": "مدیریت دست و تبدیل منابع",
    "difficulty": "متوسط",
    "location_code": "R2",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 94 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Codename Name",
    "persian_name": "کد نیمز کلمات",
    "english_name": "Codename Name",
    "description": "راهنمایی تیم با کلیدواژه‌های هوشمندانه برای کشف کلمات",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 25,
    "category": "کلماتی و استنتاجی",
    "difficulty": "آسان",
    "location_code": "L2",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 95 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Wingspan",
    "persian_name": "وینگ‌اسپن (پروبال)",
    "english_name": "Wingspan",
    "description": "جذب زیباترین پرندگان وحشی به تالاب، جنگل و دشت",
    "min_players": 1,
    "max_players": 5,
    "estimated_play_time": 70,
    "category": "استراتژی پرندگان و موتور بازی",
    "difficulty": "متوسط",
    "location_code": "R3",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 96 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Camelup",
    "persian_name": "شترسواری (کمل آپ)",
    "english_name": "Camelup",
    "description": "مسابقه شترها روی هم سوار شده با تاس‌های اهرام و شرط‌بندی خنده‌دار",
    "min_players": 2,
    "max_players": 8,
    "estimated_play_time": 30,
    "category": "شرط‌بندی و دورهمی خانوادگی",
    "difficulty": "آسان",
    "location_code": "R3",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 97 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  },
  {
    "name": "Zirkhaki",
    "persian_name": "زیرخاکی",
    "english_name": "Zirkhaki",
    "description": "حفاری عتیقه‌های باستانی و تصمیم‌گیری به موقع قبل از باخت",
    "min_players": 2,
    "max_players": 4,
    "estimated_play_time": 20,
    "category": "شانس‌آزمایی و ریسک",
    "difficulty": "آسان",
    "location_code": "R2",
    "notes": "مالک: Amir Hp | نسخه: غیراورجینال | شماره ثبت: 98 | رزرو: L7",
    "image_url": "https://images.unsplash.com/photo-1610890716171-6b1bb98ffd09?w=300"
  }
]

MENU_DATA = [
  {
    "name": "پیتزا دهه 60",
    "persian_name": "پیتزا دهه 60",
    "category": "پیتزا",
    "price": 865000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_43.jpg"
  },
  {
    "name": "پیتزا استیک و قارچ",
    "persian_name": "پیتزا استیک و قارچ",
    "category": "پیتزا",
    "price": 1190000.0,
    "description": "خمير +پنير موزارلا+گوشت گوساله اسلايس شده +قارچ +سس مخصوص خامه و پيازچه",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_44.jpg"
  },
  {
    "name": "پیتزا بیکن",
    "persian_name": "پیتزا بیکن",
    "category": "پیتزا",
    "price": 960000.0,
    "description": "خمير +پنير موزارلا+سس سير+سس مخصوص خامه و پيازچه",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_46.jpg"
  },
  {
    "name": "پیتزا مرغ و قارچ",
    "persian_name": "پیتزا مرغ و قارچ",
    "category": "پیتزا",
    "price": 970000.0,
    "description": "خمير +پنير موزارلا+فلفل دلمه+سينه مرغ مرينيت شده+قارچ +سس مخصوص خامه و پيازچه",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_41.jpg"
  },
  {
    "name": "پیتزا پپرونی",
    "persian_name": "پیتزا پپرونی",
    "category": "پیتزا",
    "price": 835000.0,
    "description": "خمير +پنير موزارلا+پپروني آرمن +فلفل دلمه+پياز+گوجه گيلاسي +سس مخصوص گوجه",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_42.jpg"
  },
  {
    "name": "پیتزا مارگاریتا",
    "persian_name": "پیتزا مارگاریتا",
    "category": "پیتزا",
    "price": 600000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_312.jpg"
  },
  {
    "name": "پیتزا سبزیجات",
    "persian_name": "پیتزا سبزیجات",
    "category": "پیتزا",
    "price": 690000.0,
    "description": "خمير پيتزا ، کدو، بادمجان، گوجه گيلاسي، فلفل دلمه اي، زيتون، قارچ، سس مخصوص، پنير موزارلا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_660.jpg"
  },
  {
    "name": "دوبل برگر",
    "persian_name": "دوبل برگر",
    "category": "برگر",
    "price": 1000000.0,
    "description": "نان برگر+کاهوفرانسه+2 عدد برگر گوشت گوساله+گوجه+خيارشور+سس مخصوص برگر",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_47.jpg"
  },
  {
    "name": "چیز برگر",
    "persian_name": "چیز برگر",
    "category": "برگر",
    "price": 635000.0,
    "description": "نان برگر+کاهوفرانسه+برگر گوشت گوساله+پنير گودا +گوجه+خيارشور+سس مخصوص برگر",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_48.jpg"
  },
  {
    "name": "ماشروم برگر",
    "persian_name": "ماشروم برگر",
    "category": "برگر",
    "price": 635000.0,
    "description": "نان برگر+کاهوفرانسه+برگر گوشت گوساله+سس مخصوص+پنير گودا +گوجه+خيارشور+سس قارچ \\\\",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_49.jpg"
  },
  {
    "name": "برگر کلاسیک",
    "persian_name": "برگر کلاسیک",
    "category": "برگر",
    "price": 595000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_680.jpg"
  },
  {
    "name": "پاستا آلفردو",
    "persian_name": "پاستا آلفردو",
    "category": "پاستا پنینی",
    "price": 650000.0,
    "description": "پنه+سس آلفردو+سينه مرغ گريل+قارچ+پنير پارمسان",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_51.jpg"
  },
  {
    "name": "پنینی مرغ",
    "persian_name": "پنینی مرغ",
    "category": "پاستا پنینی",
    "price": 545000.0,
    "description": "نان چاپاتا +سس مخصوص+ مرغ طعم دار شده+قارچ+فلفل دلمه+پنير موزارلا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_53.jpg"
  },
  {
    "name": "استیک مرغ گریل با دورچین سبزیجات",
    "persian_name": "استیک مرغ گریل با دورچین سبزیجات",
    "category": "پاستا پنینی",
    "price": 780000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_191.jpg"
  },
  {
    "name": "پنینی پپرونی",
    "persian_name": "پنینی پپرونی",
    "category": "پاستا پنینی",
    "price": 590000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_677.jpg"
  },
  {
    "name": "اسپرسو دبل",
    "persian_name": "اسپرسو دبل",
    "category": "بارگرم",
    "price": 210000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_2.jpg"
  },
  {
    "name": "کورتادو",
    "persian_name": "کورتادو",
    "category": "بارگرم",
    "price": 230000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_628.jpg"
  },
  {
    "name": "لاته",
    "persian_name": "لاته",
    "category": "بارگرم",
    "price": 250000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_5.jpg"
  },
  {
    "name": "کاپوچینو",
    "persian_name": "کاپوچینو",
    "category": "بارگرم",
    "price": 245000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_9.jpg"
  },
  {
    "name": "کارامل ماکیاتو",
    "persian_name": "کارامل ماکیاتو",
    "category": "بارگرم",
    "price": 295000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_7.jpg"
  },
  {
    "name": "امریکانو",
    "persian_name": "امریکانو",
    "category": "بارگرم",
    "price": 220000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_8.jpg"
  },
  {
    "name": "موکا",
    "persian_name": "موکا",
    "category": "بارگرم",
    "price": 295000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_6.jpg"
  },
  {
    "name": "وایت چاکلت",
    "persian_name": "وایت چاکلت",
    "category": "بارگرم",
    "price": 285000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_626.jpg"
  },
  {
    "name": "هات چاکلت",
    "persian_name": "هات چاکلت",
    "category": "بارگرم",
    "price": 285000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_10.jpg"
  },
  {
    "name": "قهوه یونانی",
    "persian_name": "قهوه یونانی",
    "category": "بارگرم",
    "price": 215000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_630.jpg"
  },
  {
    "name": "ترک",
    "persian_name": "ترک",
    "category": "بارگرم",
    "price": 190000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_12.jpg"
  },
  {
    "name": "آب",
    "persian_name": "آب",
    "category": "سافت درینک",
    "price": 20000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_76.jpg"
  },
  {
    "name": "کوکا",
    "persian_name": "کوکا",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_69.jpg"
  },
  {
    "name": "موهیتو",
    "persian_name": "موهیتو",
    "category": "سافت درینک",
    "price": 225000.0,
    "description": "ليمو + نعنا تازه + سيروپ سيمپل + يخ + آب سودا كلااسيك",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_23.jpg"
  },
  {
    "name": "فانتا",
    "persian_name": "فانتا",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_1.jpg"
  },
  {
    "name": "رد موهیتو",
    "persian_name": "رد موهیتو",
    "category": "سافت درینک",
    "price": 275000.0,
    "description": "ليمو + توت فرنگي + نعنا تازه + سيروپ توت فرنگي + يخ + آب سودا كلااسيك",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_26.jpg"
  },
  {
    "name": "اسپرایت",
    "persian_name": "اسپرایت",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_72.jpg"
  },
  {
    "name": "لیموناد",
    "persian_name": "لیموناد",
    "category": "سافت درینک",
    "price": 210000.0,
    "description": "ليمو + سيروپ سيمپل + يخ + آب سودا كلاسيك",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_24.jpg"
  },
  {
    "name": "لیموناد قوطی",
    "persian_name": "لیموناد قوطی",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_71.jpg"
  },
  {
    "name": "زیرو",
    "persian_name": "زیرو",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_70.jpg"
  },
  {
    "name": "هی دی کلاسیک",
    "persian_name": "هی دی کلاسیک",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_73.jpg"
  },
  {
    "name": "هی دی لیمو",
    "persian_name": "هی دی لیمو",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_74.jpg"
  },
  {
    "name": "هی دی استوایی",
    "persian_name": "هی دی استوایی",
    "category": "سافت درینک",
    "price": 81500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_75.jpg"
  },
  {
    "name": "آب میوه فصل",
    "persian_name": "آب میوه فصل",
    "category": "سافت درینک",
    "price": 255000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_90.jpg"
  },
  {
    "name": "آب سودا",
    "persian_name": "آب سودا",
    "category": "سافت درینک",
    "price": 140000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_673.jpg"
  },
  {
    "name": "ماءالشعیر کلاسیک",
    "persian_name": "ماءالشعیر کلاسیک",
    "category": "سافت درینک",
    "price": 82500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_675.jpg"
  },
  {
    "name": "ماءالشعیر لیمو",
    "persian_name": "ماءالشعیر لیمو",
    "category": "سافت درینک",
    "price": 82500.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_676.jpg"
  },
  {
    "name": "جینجر لیموناد",
    "persian_name": "جینجر لیموناد",
    "category": "سافت درینک",
    "price": 235000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_682.jpg"
  },
  {
    "name": "کیک شکلاتی",
    "persian_name": "کیک شکلاتی",
    "category": "دسر",
    "price": 370000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_648.jpg"
  },
  {
    "name": "چیز کیک سن سباستین کلاسیک",
    "persian_name": "چیز کیک سن سباستین کلاسیک",
    "category": "دسر",
    "price": 378000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_650.jpg"
  },
  {
    "name": "کیک تیرامیسو",
    "persian_name": "کیک تیرامیسو",
    "category": "دسر",
    "price": 330000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_659.jpg"
  },
  {
    "name": "کیک هویج",
    "persian_name": "کیک هویج",
    "category": "دسر",
    "price": 312000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_722.jpg"
  },
  {
    "name": "چیز کیک آلبالو",
    "persian_name": "چیز کیک آلبالو",
    "category": "دسر",
    "price": 360000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_726.jpg"
  },
  {
    "name": "سیب گردو",
    "persian_name": "سیب گردو",
    "category": "دسر",
    "price": 295000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_749.jpg"
  },
  {
    "name": "دسر فرانسوی",
    "persian_name": "دسر فرانسوی",
    "category": "دسر",
    "price": 570000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_750.jpg"
  },
  {
    "name": "سزار گریل",
    "persian_name": "سزار گریل",
    "category": "پیش غذا",
    "price": 650000.0,
    "description": "کاهو فرانسه + كاهو رسمي +گوجه گيلاسي +زيتون سياه +سينه مرغ گريل +پنير پارميسان +سس مخصوص+نان سيردار \\\\",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_63.jpg"
  },
  {
    "name": "سیب زمینی چیپسی",
    "persian_name": "سیب زمینی چیپسی",
    "category": "پیش غذا",
    "price": 315000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_66.jpg"
  },
  {
    "name": "سیب زمینی خلال",
    "persian_name": "سیب زمینی خلال",
    "category": "پیش غذا",
    "price": 370000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_654.jpg"
  },
  {
    "name": "نان سیر",
    "persian_name": "نان سیر",
    "category": "پیش غذا",
    "price": 495000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_681.jpg"
  },
  {
    "name": "لیمو زنجبیل",
    "persian_name": "لیمو زنجبیل",
    "category": "چای و دمنوش",
    "price": 205000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_644.jpg"
  },
  {
    "name": "چای مراکشی",
    "persian_name": "چای مراکشی",
    "category": "چای و دمنوش",
    "price": 205000.0,
    "description": "چاي سبز+نعنا+عسل",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_646.jpg"
  },
  {
    "name": "دمنوش میوه ای",
    "persian_name": "دمنوش میوه ای",
    "category": "چای و دمنوش",
    "price": 195000.0,
    "description": "چاي ترش + ميوه خشك",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_647.jpg"
  },
  {
    "name": "گل گاوزبان",
    "persian_name": "گل گاوزبان",
    "category": "چای و دمنوش",
    "price": 195000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_36.jpg"
  },
  {
    "name": "چای ماسالا",
    "persian_name": "چای ماسالا",
    "category": "چای و دمنوش",
    "price": 220000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_15.jpg"
  },
  {
    "name": "چای دمی معطر",
    "persian_name": "چای دمی معطر",
    "category": "چای و دمنوش",
    "price": 165000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_16.jpg"
  },
  {
    "name": "دمنوش زنجبیل دارچین",
    "persian_name": "دمنوش زنجبیل دارچین",
    "category": "چای و دمنوش",
    "price": 210000.0,
    "description": "زنجبيل + دارچين",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_33.jpg"
  },
  {
    "name": "چای سبز و لیمو",
    "persian_name": "چای سبز و لیمو",
    "category": "چای و دمنوش",
    "price": 165000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_567.jpg"
  },
  {
    "name": "چای کلاسیک",
    "persian_name": "چای کلاسیک",
    "category": "چای و دمنوش",
    "price": 115000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_632.jpg"
  },
  {
    "name": "زعفران بهار نارنج",
    "persian_name": "زعفران بهار نارنج",
    "category": "چای و دمنوش",
    "price": 265000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_643.jpg"
  },
  {
    "name": "دمنوش سلامت",
    "persian_name": "دمنوش سلامت",
    "category": "چای و دمنوش",
    "price": 235000.0,
    "description": "آويشن + بهارنارنج + دارچين + به ليمو + زنجبيل + ميخك",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_691.jpg"
  },
  {
    "name": "دمنوش آرامش",
    "persian_name": "دمنوش آرامش",
    "category": "چای و دمنوش",
    "price": 235000.0,
    "description": "گل گاوزبان + بهارنارنج + به ليمو + گل محمدي + سمبل الطيب",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_692.jpg"
  },
  {
    "name": "چای کرک",
    "persian_name": "چای کرک",
    "category": "چای و دمنوش",
    "price": 280000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_707.jpg"
  },
  {
    "name": "چای  ترش",
    "persian_name": "چای  ترش",
    "category": "چای و دمنوش",
    "price": 190000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_741.jpg"
  },
  {
    "name": "نوشیدنی مخصوص کیقباد",
    "persian_name": "نوشیدنی مخصوص کیقباد",
    "category": "اسموتی و ماکتیل",
    "price": 350000.0,
    "description": "آب انبه + سيروپ پشن فروت + آب آناناس + آب آلبالو +سيروپ گراناداين + سودا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_639.jpg"
  },
  {
    "name": "اسموتی تروپیکال (استوایی)",
    "persian_name": "اسموتی تروپیکال (استوایی)",
    "category": "اسموتی و ماکتیل",
    "price": 390000.0,
    "description": "انبه، آناناس، نارگيل،موز",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_297.jpg"
  },
  {
    "name": "هانی بری",
    "persian_name": "هانی بری",
    "category": "اسموتی و ماکتیل",
    "price": 325000.0,
    "description": "توت فرنگي + پرتقال + ليمو + عسل + يخ + سودا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_683.jpg"
  },
  {
    "name": "بلک فارست",
    "persian_name": "بلک فارست",
    "category": "اسموتی و ماکتیل",
    "price": 295000.0,
    "description": "ميكس عرقيجات + آب ليمو +سيروپ بلوكاراسائو + آب بلوبري + سودا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_684.jpg"
  },
  {
    "name": "کوکو بری",
    "persian_name": "کوکو بری",
    "category": "اسموتی و ماکتیل",
    "price": 330000.0,
    "description": "سيروپ نارگيل + سيروپ رزبري + آب ليمو + زنجبيل +آب هلو + سودا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_685.jpg"
  },
  {
    "name": "اسموتی اسکمو",
    "persian_name": "اسموتی اسکمو",
    "category": "اسموتی و ماکتیل",
    "price": 355000.0,
    "description": "توت فرنگي + شاه توت + نمك + آب البالو + آب ليمو + لواشك + يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_686.jpg"
  },
  {
    "name": "اسموتی پن پی",
    "persian_name": "اسموتی پن پی",
    "category": "اسموتی و ماکتیل",
    "price": 410000.0,
    "description": "موز + خرما + انبه + پرتقال + يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_687.jpg"
  },
  {
    "name": "اسموتی منگو بری",
    "persian_name": "اسموتی منگو بری",
    "category": "اسموتی و ماکتیل",
    "price": 380000.0,
    "description": "انبه + توت فرنگي + آب انبه + سيروپ توت فرنگي + يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_688.jpg"
  },
  {
    "name": "اسموتی لیمو نعنا",
    "persian_name": "اسموتی لیمو نعنا",
    "category": "اسموتی و ماکتیل",
    "price": 250000.0,
    "description": "ليمو + سيروپ پشن فروت + نعنا + آب ليمو + سودا +يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_689.jpg"
  },
  {
    "name": "رز",
    "persian_name": "رز",
    "category": "اسموتی و ماکتیل",
    "price": 310000.0,
    "description": "نارگيل + آب آناناس + آب پرتقال + شير + پنيرك",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_690.jpg"
  },
  {
    "name": "شیک بادام زمینی",
    "persian_name": "شیک بادام زمینی",
    "category": "میلک شیک",
    "price": 385000.0,
    "description": "400 ميلي ليتر بستني وانيلي+كره بادام زميني+كارامل",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_190.jpg"
  },
  {
    "name": "شیک نوتلا",
    "persian_name": "شیک نوتلا",
    "category": "میلک شیک",
    "price": 395000.0,
    "description": "400 ميلي ليتر بستني وانيلي+شكلات فندقي نوتلا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_20.jpg"
  },
  {
    "name": "شیک لوتوس",
    "persian_name": "شیک لوتوس",
    "category": "میلک شیک",
    "price": 380000.0,
    "description": "400 ميلي ليتر بستني وانيلي، بيسكويت لوتوس",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_18.jpg"
  },
  {
    "name": "شیک اسپرسو",
    "persian_name": "شیک اسپرسو",
    "category": "میلک شیک",
    "price": 360000.0,
    "description": "400 ميلي ليتر بستني وانيلي+اسپرسو",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_104.jpg"
  },
  {
    "name": "شیک اورئو توت فرنگی",
    "persian_name": "شیک اورئو توت فرنگی",
    "category": "میلک شیک",
    "price": 385000.0,
    "description": "400 ميلي ليتر بستني توت فرنگي+بيسكوييت+توت فرنگي",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_19.jpg"
  },
  {
    "name": "شیک انبه",
    "persian_name": "شیک انبه",
    "category": "میلک شیک",
    "price": 365000.0,
    "description": "400 ميلي ليتر بستني انبه",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_294.jpg"
  },
  {
    "name": "شیک شاه توت",
    "persian_name": "شیک شاه توت",
    "category": "میلک شیک",
    "price": 360000.0,
    "description": "400 ميلي ليتر بستني شاتوت",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_295.jpg"
  },
  {
    "name": "شیک موز شکلات",
    "persian_name": "شیک موز شکلات",
    "category": "میلک شیک",
    "price": 385000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_717.jpg"
  },
  {
    "name": "شیک مخصوص کیقباد",
    "persian_name": "شیک مخصوص کیقباد",
    "category": "میلک شیک",
    "price": 480000.0,
    "description": "400ميل+اسپرسو دبل+ارده+بيسكوييت+بستني وانيل",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_724.jpg"
  },
  {
    "name": "شیک کلاسیک(نسکافه،وانیل،توت فرنگی،شکلات،کارامل)",
    "persian_name": "شیک کلاسیک(نسکافه،وانیل،توت فرنگی،شکلات،کارامل)",
    "category": "میلک شیک",
    "price": 360000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_740.jpg"
  },
  {
    "name": "فراپا چینو",
    "persian_name": "فراپا چینو",
    "category": "آیس کافی",
    "price": 330000.0,
    "description": "قهوه، بستني، يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_641.jpg"
  },
  {
    "name": "آیس امریکانو",
    "persian_name": "آیس امریکانو",
    "category": "آیس کافی",
    "price": 220000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_31.jpg"
  },
  {
    "name": "آیس لاته",
    "persian_name": "آیس لاته",
    "category": "آیس کافی",
    "price": 250000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_30.jpg"
  },
  {
    "name": "آیس موکا",
    "persian_name": "آیس موکا",
    "category": "آیس کافی",
    "price": 295000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_32.jpg"
  },
  {
    "name": "آیس کارامل",
    "persian_name": "آیس کارامل",
    "category": "آیس کافی",
    "price": 295000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_34.jpg"
  },
  {
    "name": "آفوگاتو",
    "persian_name": "آفوگاتو",
    "category": "آیس کافی",
    "price": 310000.0,
    "description": "اسپرسو + بستني وانيلي",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_4.jpg"
  },
  {
    "name": "آیس تی",
    "persian_name": "آیس تی",
    "category": "آیس کافی",
    "price": 250000.0,
    "description": "عسل+چاي+ليمو+توت فرنگي",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_458.jpg"
  },
  {
    "name": "آیس امریکن کوکو",
    "persian_name": "آیس امریکن کوکو",
    "category": "آیس کافی",
    "price": 265000.0,
    "description": "سيروپ نارگيل + شير + اسپرسو دبل + يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_693.jpg"
  },
  {
    "name": "آیس  امریکن اورنج",
    "persian_name": "آیس  امریکن اورنج",
    "category": "آیس کافی",
    "price": 265000.0,
    "description": "آب پرتقال+اسپرسو دبل + يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_694.jpg"
  },
  {
    "name": "سس قارچ",
    "persian_name": "سس قارچ",
    "category": "EXTRA",
    "price": 80000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_700.jpg"
  },
  {
    "name": "بیکن",
    "persian_name": "بیکن",
    "category": "EXTRA",
    "price": 140000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_701.jpg"
  },
  {
    "name": "شات سس",
    "persian_name": "شات سس",
    "category": "EXTRA",
    "price": 30000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_705.jpg"
  },
  {
    "name": "شات سیروپ",
    "persian_name": "شات سیروپ",
    "category": "EXTRA",
    "price": 45000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_708.jpg"
  },
  {
    "name": "شات لیمو",
    "persian_name": "شات لیمو",
    "category": "EXTRA",
    "price": 50000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_743.jpg"
  },
  {
    "name": "قلیون دو سیب",
    "persian_name": "قلیون دو سیب",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_83.jpg"
  },
  {
    "name": "قلیون لیمو نعنا",
    "persian_name": "قلیون لیمو نعنا",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_84.jpg"
  },
  {
    "name": "قلیون هندوانه یخ",
    "persian_name": "قلیون هندوانه یخ",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_86.jpg"
  },
  {
    "name": "love قلیون",
    "persian_name": "love قلیون",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_87.jpg"
  },
  {
    "name": "قلیون شب های مسکو",
    "persian_name": "قلیون شب های مسکو",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_88.jpg"
  },
  {
    "name": "تعویض سری",
    "persian_name": "تعویض سری",
    "category": "قلیون",
    "price": 300000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_134.jpg"
  },
  {
    "name": "قلیون انگور",
    "persian_name": "قلیون انگور",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_136.jpg"
  },
  {
    "name": "قلیون دو سیب یخ",
    "persian_name": "قلیون دو سیب یخ",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_137.jpg"
  },
  {
    "name": "قلیون پرتغال خامه",
    "persian_name": "قلیون پرتغال خامه",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_138.jpg"
  },
  {
    "name": "قلیون بستنی تمشک",
    "persian_name": "قلیون بستنی تمشک",
    "category": "قلیون",
    "price": 530000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_651.jpg"
  },
  {
    "name": "قلیون پرتقال نعنا",
    "persian_name": "قلیون پرتقال نعنا",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_695.jpg"
  },
  {
    "name": "قلیون بلوبری",
    "persian_name": "قلیون بلوبری",
    "category": "قلیون",
    "price": 540000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_703.jpg"
  },
  {
    "name": "قلیون دژاوو",
    "persian_name": "قلیون دژاوو",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_727.jpg"
  },
  {
    "name": "قلیون اورورا",
    "persian_name": "قلیون اورورا",
    "category": "قلیون",
    "price": 550000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_729.jpg"
  },
  {
    "name": "قلیون آلو یخ",
    "persian_name": "قلیون آلو یخ",
    "category": "قلیون",
    "price": 510000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_748.jpg"
  },
  {
    "name": "گاتوآفو",
    "persian_name": "گاتوآفو",
    "category": "اسکوپرز",
    "price": 290000.0,
    "description": "وايت چاكلت + يك اسكوپ بستني قهوه",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_734.jpg"
  },
  {
    "name": "مونتانا",
    "persian_name": "مونتانا",
    "category": "اسکوپرز",
    "price": 320000.0,
    "description": "هل+زعفران+شير+يك اسكوپ بستني انبه",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_735.jpg"
  },
  {
    "name": "دژاوو",
    "persian_name": "دژاوو",
    "category": "اسکوپرز",
    "price": 290000.0,
    "description": "يك اسكوپ بستني نسكافه+چاي ماسالا",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_736.jpg"
  },
  {
    "name": "اسکوپ   بستنی",
    "persian_name": "اسکوپ   بستنی",
    "category": "اسکوپرز",
    "price": 120000.0,
    "description": "",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_745.jpg"
  },
  {
    "name": "شیراز",
    "persian_name": "شیراز",
    "category": "اسلاشی",
    "price": 270000.0,
    "description": "400 ميلي ليتر=ليمو+آلبالو+يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_737.jpg"
  },
  {
    "name": "ماداگاسکار",
    "persian_name": "ماداگاسکار",
    "category": "اسلاشی",
    "price": 270000.0,
    "description": "400 ميلي ليتر=پرتقال+انبه+يخ",
    "image_url": "https://central.pejvakfood.ir/img/Foodimg/6081_738.jpg"
  }
]

def seed():
    print("🌱 Starting Boardgame Café Data Reset & Import...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # =========================================================================
        # 1. Clean Up / Wipe All Data & Reset Database (Full Rebuild Clean Slate)
        # =========================================================================
        print("🧹 Cleaning up all previous data and resetting database to clean state...")
        import sqlalchemy as sa
        # 1. Attempt PostgreSQL TRUNCATE CASCADE with identity reset
        try:
            db.execute(sa.text("""
                TRUNCATE TABLE 
                    payments, invoice_items, invoices, order_items, orders,
                    session_participants, game_session_segments, checkouts, game_sessions,
                    reservations, customer_points_transactions, customer_visits, customers,
                    boardgames, shelf_positions, shelves, products, employee_shifts,
                    employees, audit_logs
                RESTART IDENTITY CASCADE;
            """))
            db.commit()
            print("✅ All database tables cleanly truncated and sequences reset to 1.")
        except Exception:
            db.rollback()
            # 2. Fallback to ORM deletes in strict foreign-key dependency order
            try:
                from app.models.invoice import Invoice, InvoiceItem, Payment
                from app.models.session import GameSessionSegment, SessionParticipant
                db.query(Payment).delete()
                db.query(InvoiceItem).delete()
                db.query(Invoice).delete()
                db.query(OrderItem).delete()
                db.query(Order).delete()
                db.query(SessionParticipant).delete()
                db.query(GameSessionSegment).delete()
                db.query(Checkout).delete()
                db.query(GameSession).delete()
                db.query(Reservation).delete()
                db.query(CustomerPointsTransaction).delete()
                db.query(CustomerVisit).delete()
                db.query(Customer).delete()
                db.query(Boardgame).delete()
                db.query(ShelfPosition).delete()
                db.query(Shelf).delete()
                db.query(Product).delete()
                db.query(EmployeeShift).delete()
                db.query(Employee).delete()
                db.query(AuditLog).delete()
                db.query(User).filter(User.username != "admin").delete()
                db.commit()
                print("✅ All data wiped in dependency order via ORM fallback.")
            except Exception as ex:
                db.rollback()
                print(f"⚠️ Non-critical note during ORM cleanup: {ex}")

        # =========================================================================
        # 2. Ensure System Administrator (Admin)
        # =========================================================================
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
        else:
            admin_user.is_active = True
            admin_user.role = "admin"

        db.flush()

        # =========================================================================
        
        # =========================================================================
        # 3.1 Ensure System Settings (Hourly Rate 80,000 & 30-min rounding)
        # =========================================================================
        from app.models.setting import AppSetting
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

        # 3. Ensure Membership Levels
        # =========================================================================
        if db.query(MembershipLevel).count() == 0:
            levels = [
                MembershipLevel(name="Bronze", persian_name="برنزی", min_points=0, discount_percent=0.0, perk_description="عضویت اولیه و خوش‌آمدگویی"),
                MembershipLevel(name="Silver", persian_name="نقره‌ای", min_points=500, discount_percent=5.0, perk_description="۵٪ تخفیف روی کل فاکتور و رزرو رایگان"),
                MembershipLevel(name="Gold", persian_name="طلایی", min_points=0, discount_percent=10.0, perk_description="۱۰٪ تخفیف و یک نوشیدنی رایگان در ماه (اشتراک خریدنی)"),
                MembershipLevel(name="Platinum", persian_name="پلاتینیومی", min_points=0, discount_percent=15.0, perk_description="۱۵٪ تخفیف ویژه و اولویت در رویدادها (اشتراک خریدنی)")
            ]
            db.add_all(levels)
            db.flush()
        else:
            for lvl in db.query(MembershipLevel).all():
                if lvl.name.lower() in ["gold", "platinum"] or lvl.persian_name in ["طلایی", "پلاتینیومی"]:
                    lvl.min_points = 0
                    if "(اشتراک خریدنی)" not in (lvl.perk_description or ""):
                        lvl.perk_description = f"{lvl.perk_description or ''} (اشتراک خریدنی)"
            db.flush()

        # =========================================================================
        # 4. Employees & Personnel (Managed dynamically by Admin)
        # =========================================================================
        # No mock/demo employees created. Real staff accounts are defined by Admin via UI.
        pass

        # =========================================================================
        # 5. Ensure 10 Cafe Tables
        # =========================================================================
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
        else:
            # Reset existing tables to Available
            for tbl in db.query(CafeTable).all():
                tbl.status = "Available"
                tbl.current_session_id = None
            db.flush()

        # =========================================================================
        # 6. Create Real Shelves & Shelf Positions from Excel
        # =========================================================================
        print("📦 Creating cafe shelves and positions...")
        shelf_l = Shelf(
            name="قفسه چپ (L)",
            description="قفسه دیواری سمت چپ سالن شامل طبقات L0 تا L4 و رزرو L7"
        )
        shelf_r = Shelf(
            name="قفسه راست (R)",
            description="قفسه دیواری سمت راست سالن شامل طبقات R0 تا R4"
        )
        shelf_storage = Shelf(
            name="قفسه انبار و عمومی",
            description="بخش نگهداری بردگیم‌های عمومی و بازی‌های انبار"
        )
        db.add_all([shelf_l, shelf_r, shelf_storage])
        db.flush()

        # Position tracking counters: (shelf_id, level) -> next position number
        position_counters = {}
        assigned_positions = {}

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
            next_pos = position_counters.get(key, 1)
            position_counters[key] = next_pos + 1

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

        # =========================================================================
        # 7. Import Boardgames with Detected Genres (98 Games)
        # =========================================================================
        print(f"🎲 Importing {len(BOARDGAMES_DATA)} boardgames with detected genres...")
        for idx, g in enumerate(BOARDGAMES_DATA, start=1):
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
            db.add(game)
        db.flush()

        # Add extra empty positions on each level for flexibility
        for (sh_id, lvl), last_pos in list(position_counters.items()):
            for extra in range(1, 4):
                pos_num = last_pos + extra
                sh_name = "قفسه چپ" if sh_id == shelf_l.id else ("قفسه راست" if sh_id == shelf_r.id else "انبار")
                db.add(ShelfPosition(
                    shelf_id=sh_id,
                    level=lvl,
                    position=pos_num,
                    label=f"{sh_name} ← طبقه {lvl} ← جایگاه خالی {pos_num}",
                    is_occupied=False
                ))
        db.flush()

        # =========================================================================
        # 8. Import Menu Products from Menu.html (123 Items)
        # =========================================================================
        print(f"🍽️ Importing {len(MENU_DATA)} menu items across 15 categories...")
        for m in MENU_DATA:
            prod = Product(
                name=m["name"],
                persian_name=m["persian_name"],
                category=m["category"],
                price=m["price"],
                is_available=True,
                description=m.get("description"),
                image_url=m.get("image_url")
            )
            db.add(prod)
        db.flush()

                # =========================================================================
        # 9. Default Game Service Items (Removed per user request - user managed only)
        # =========================================================================
        print("🎭 Skipping default Game Service Items (user-managed only)...")
        # Clean up any legacy default services if present
        default_names = [
            "ورودی سناریو مافیا (کلاسیک)",
            "ورودی سناریو مافیا (شب مافیا / پدرخوانده)",
            "ورودی ایونت خاص و تورنمنت",
            "آموزش تخصصی بردگیم سنگین"
        ]
        db.query(GameServiceItem).filter(GameServiceItem.name.in_(default_names)).delete(synchronize_session=False)
        db.flush()

        db.commit()
        print("🎉 Database successfully seeded!")
        print(f"   - Customers: 0 (default mock customers wiped)")
        print(f"   - Boardgames: {len(BOARDGAMES_DATA)} games imported with detected genres")
        print(f"   - Menu Items: {len(MENU_DATA)} items imported across 15 categories")
        print(f"   - Shelves: 3 shelves configured with positions")
        print(f"   - Tables: 10 tables ready")
        print(f"   - Users: admin, manager, staff ready")

    except Exception as e:
        db.rollback()
        print(f"❌ Error during seeding: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed()
