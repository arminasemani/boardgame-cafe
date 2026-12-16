"""Shared Tehran-time helpers for the UTC-naive storage convention.

Every persisted datetime (sessions, invoices, orders, reservations, audit logs,
...) is stored as a naive UTC timestamp. Business days, reports, printed
receipts and exports are expressed in Asia/Tehran (permanent GMT+03:30, no DST),
so they must convert at the edges instead of assuming UTC midnight is the
start of a business day.

This module is the single source of truth for that conversion so dashboard
windows, report buckets, print/export formatters and reservation comparisons
cannot drift apart again.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Optional, Tuple

from app.core.jalali import TEHRAN_OFFSET, get_jalali_month_date_range

# Iran Standard Time (Asia/Tehran) is permanently GMT+03:30.
TEHRAN_TZ = timezone(TEHRAN_OFFSET)


def now_utc_naive() -> datetime:
    """Current UTC wall-clock time as a naive datetime (the storage convention)."""
    return datetime.utcnow()


def now_tehran_naive() -> datetime:
    """Current Tehran wall-clock time as a naive datetime (display convention)."""
    return datetime.now(TEHRAN_TZ).replace(tzinfo=None)


def to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize a datetime to naive UTC.

    Aware values are converted to UTC; naive values are assumed to already be
    UTC and are returned unchanged.
    """
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def to_tehran_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Convert a stored naive-UTC (or aware) datetime to Tehran wall-clock naive."""
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(TEHRAN_TZ).replace(tzinfo=None)
    return dt + TEHRAN_OFFSET


def tehran_local_to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Parse a user-supplied reservation datetime into naive UTC.

    Aware values (e.g. the frontend's explicit ``+03:30`` ISO strings) are
    converted to UTC. Naive values are treated as Tehran wall-clock time, which
    preserves the historical API contract for clients that omit the offset.
    """
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt - TEHRAN_OFFSET


def tehran_date_of(utc_dt: datetime) -> date:
    """Tehran calendar date for a naive-UTC timestamp."""
    return (utc_dt + TEHRAN_OFFSET).date()


def tehran_day_start_utc_naive(utc_dt: Optional[datetime] = None) -> datetime:
    """Naive-UTC instant of 00:00 Tehran for the Tehran day containing ``utc_dt``."""
    base = utc_dt if utc_dt is not None else now_utc_naive()
    tehran = base + TEHRAN_OFFSET
    tehran_midnight = tehran.replace(hour=0, minute=0, second=0, microsecond=0)
    return tehran_midnight - TEHRAN_OFFSET


def tehran_day_bounds_utc_naive(day: date) -> Tuple[datetime, datetime]:
    """Inclusive naive-UTC bounds ``[start, end]`` for a Tehran calendar date."""
    start_utc = datetime(day.year, day.month, day.day) - TEHRAN_OFFSET
    end_utc = start_utc + timedelta(days=1) - timedelta(microseconds=1)
    return start_utc, end_utc


def tehran_month_bounds_utc_naive(jy: int, jm: int) -> Tuple[datetime, datetime]:
    """Inclusive naive-UTC bounds for a Jalali month interpreted in Tehran time."""
    start_tehran, end_tehran = get_jalali_month_date_range(jy, jm)
    return start_tehran - TEHRAN_OFFSET, end_tehran - TEHRAN_OFFSET
