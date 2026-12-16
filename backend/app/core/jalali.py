"""
Pure Python Jalali (Shamsi) Date Conversion Utilities
Zero external dependencies.
"""
from typing import Optional, Tuple, List
from datetime import datetime, date, timedelta

JALALI_MONTH_NAMES: List[str] = [
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
]

_PERSIAN_TO_ASCII = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(text: str) -> str:
    return (text or "").translate(_PERSIAN_TO_ASCII)


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> Tuple[int, int, int]:
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = (gy + 1) if gm > 2 else gy
    days = (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100) + ((gy2 + 399) // 400) - 80 + gd + g_d_m[gm - 1]
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    jm = (1 + days // 31) if days < 186 else (7 + (days - 186) // 30)
    jd = (1 + days % 31) if days < 186 else (1 + (days - 186) % 30)
    return jy, jm, jd


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> Tuple[int, int, int]:
    if jy > 979:
        gy = 1600
        jy -= 979
    else:
        gy = 621
    days = (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + 78 + jd + ((jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186)
    gy += 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = 29 if ((gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)) else 28
    sal_a = [0, 31, leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    for idx in range(1, 13):
        v = sal_a[idx]
        if gd <= v:
            gm = idx
            break
        gd -= v
    return gy, gm, gd


def get_jalali_month_date_range(jy: int, jm: int) -> Tuple[datetime, datetime]:
    """
    Returns inclusive (start_datetime, end_datetime) in Gregorian UTC-naive
    for the given Jalali year (jy) and month (jm: 1..12).
    """
    start_gy, start_gm, start_gd = jalali_to_gregorian(jy, jm, 1)
    start_dt = datetime(start_gy, start_gm, start_gd, 0, 0, 0)
    if jm < 12:
        next_gy, next_gm, next_gd = jalali_to_gregorian(jy, jm + 1, 1)
    else:
        next_gy, next_gm, next_gd = jalali_to_gregorian(jy + 1, 1, 1)
    next_dt = datetime(next_gy, next_gm, next_gd, 0, 0, 0)
    end_dt = next_dt - timedelta(microseconds=1)
    return start_dt, end_dt


def parse_jalali_or_gregorian_date(value: Optional[str]) -> Optional[date]:
    """
    Parses a date string in either Jalali (e.g. '1405/08/30', '۱۴۰۵-۰۸-۳۰')
    or Gregorian ('2026-11-21', '2026/11/21') into a Python `date`.
    Years < 1700 are treated as Jalali and converted to Gregorian.
    """
    if not value:
        return None
    cleaned = normalize_digits(str(value).strip())
    if not cleaned:
        return None
    sep = "/" if "/" in cleaned else "-"
    parts = [p for p in cleaned.split(sep) if p]
    if len(parts) != 3:
        return None
    y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
    if y < 1700:
        gy, gm, gd = jalali_to_gregorian(y, m, d)
        return date(gy, gm, gd)
    return date(y, m, d)


def format_datetime_shamsi(dt: Optional[datetime]) -> str:
    if not dt:
        return ""
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return f"{jy:04d}/{jm:02d}/{jd:02d} {dt.hour:02d}:{dt.minute:02d}"


def format_date_shamsi(dt: Optional[datetime]) -> str:
    if not dt:
        return ""
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return f"{jy:04d}/{jm:02d}/{jd:02d}"


# Asia/Tehran is permanently GMT+03:30 (Iran has no daylight saving time).
TEHRAN_OFFSET = timedelta(hours=3, minutes=30)


def format_datetime_shamsi_local(dt: Optional[datetime]) -> str:
    """Format a stored naive-UTC datetime as Tehran (GMT+03:30) Shamsi wall-clock."""
    if not dt:
        return ""
    return format_datetime_shamsi(dt + TEHRAN_OFFSET)


def format_date_shamsi_local(dt: Optional[datetime]) -> str:
    """Format a stored naive-UTC datetime as its Tehran (GMT+03:30) Shamsi date."""
    if not dt:
        return ""
    return format_date_shamsi(dt + TEHRAN_OFFSET)
