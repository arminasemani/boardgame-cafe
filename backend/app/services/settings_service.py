"""Single-query, short-TTL loader for the UI settings payload.

The ``GET /settings`` endpoint used to resolve every field through an
individual helper, and each helper issued its own ``app_settings`` query
(~20 queries per call). The frontend also calls this endpoint from several
components on every page, so the redundancy was multiplied.

``get_ui_settings`` resolves the whole payload from **one** ``app_settings``
``IN`` query (plus a printer fallback query only when the stored printer id is
empty) and caches the assembled ``SettingsOut`` in-process for a short TTL.
The cache is invalidated whenever settings are written.
"""
import threading
import time
from typing import Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings as app_config
from app.models.setting import AppSetting
from app.schemas.setting import SettingsOut

UI_SETTING_KEYS = (
    "cafe_name",
    "game_service_hourly_price_per_person",
    "hourly_rate_per_person",
    "non_member_hourly_rate",
    "member_hourly_rate",
    "membership_discount_percent",
    "billing_interval_minutes",
    "rounding_minutes",
    "billing_grace_period_minutes",
    "grace_period_minutes",
    "points_award_rate",
    "boardgame_team_cafe_share_rate",
    "cafe_share_rate",
    "boardgame_team_game_share_rate",
    "game_share_rate",
    "max_billable_hours_per_person",
    "max_game_service_hours",
    "max_game_hours_cap",
    "tax_enabled",
    "tax_percent",
    "tax_rate",
    "tax_label",
    "default_invoice_printer_id",
    "normal_cafe_mode",
    "currency_mode",
)

_cache: Optional[SettingsOut] = None
_cache_at: float = 0.0
_cache_key: Optional[str] = None
_cache_lock = threading.Lock()


def _ttl() -> float:
    try:
        return float(getattr(app_config, "SETTINGS_CACHE_TTL_SECONDS", 30))
    except (TypeError, ValueError):
        return 30.0


def invalidate_settings_cache() -> None:
    """Drop the cached settings payload (call after any settings write)."""
    global _cache, _cache_at, _cache_key
    with _cache_lock:
        _cache = None
        _cache_at = 0.0
        _cache_key = None


def _engine_key(db: Session) -> Optional[str]:
    """Identify the bound database so tests using separate DBs never share a cache."""
    try:
        return str(db.get_bind().url)
    except Exception:
        return None


def load_settings_values(db: Session) -> Dict[str, str]:
    """Load every UI setting in a single ``IN`` query."""
    rows = db.execute(
        select(AppSetting.key, AppSetting.value).where(AppSetting.key.in_(UI_SETTING_KEYS))
    ).all()
    return {key: value for key, value in rows if value not in (None, "")}


def _first_float(values: Dict[str, str], keys, default: float) -> float:
    for key in keys:
        raw = values.get(key)
        if raw is None:
            continue
        try:
            return float(raw)
        except (TypeError, ValueError):
            continue
    return float(default)


def _first_int(values: Dict[str, str], keys, default: int) -> int:
    for key in keys:
        raw = values.get(key)
        if raw is None:
            continue
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            continue
    return int(default)


def _first_optional_float(values: Dict[str, str], keys) -> Optional[float]:
    for key in keys:
        raw = values.get(key)
        if raw is None:
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            continue
        if val > 0:
            return val
    return None


def _default_invoice_printer_id(db: Session, values: Dict[str, str]) -> Optional[int]:
    raw = values.get("default_invoice_printer_id")
    if raw:
        try:
            return int(str(raw).strip())
        except (TypeError, ValueError):
            pass
    from app.models.printer import KitchenPrinter

    printer = (
        db.query(KitchenPrinter)
        .filter(KitchenPrinter.is_active == True, KitchenPrinter.is_invoice_selected == True)  # noqa: E712
        .first()
    )
    return printer.id if printer else None


def build_settings_out(db: Session, values: Dict[str, str]) -> SettingsOut:
    base_rate = _first_float(
        values,
        ("game_service_hourly_price_per_person", "hourly_rate_per_person", "non_member_hourly_rate"),
        getattr(app_config, "DEFAULT_HOURLY_RATE_PER_PERSON", 80000.0),
    )
    member_rate = _first_float(values, ("member_hourly_rate",), base_rate)
    non_member_rate = _first_float(values, ("non_member_hourly_rate",), base_rate)
    interval = _first_int(values, ("billing_interval_minutes", "rounding_minutes"), 30)
    grace = max(0, _first_int(values, ("billing_grace_period_minutes", "grace_period_minutes"), 0))
    tax_rate = max(0.0, min(100.0, _first_float(values, ("tax_percent", "tax_rate"), 0.0)))
    tax_enabled = str(values.get("tax_enabled") or "").strip().lower() in ("true", "1", "yes", "t")
    currency_mode = str(
        values.get("currency_mode") or getattr(app_config, "DEFAULT_CURRENCY_MODE", "toman")
    ).strip().lower()
    if currency_mode not in ("toman", "rial"):
        currency_mode = "toman"
    max_hours = _first_optional_float(
        values, ("max_billable_hours_per_person", "max_game_service_hours", "max_game_hours_cap")
    )

    return SettingsOut(
        cafe_name=(values.get("cafe_name") or "").strip() or "کافه بردگیم",
        game_service_hourly_price_per_person=base_rate,
        member_hourly_rate=member_rate,
        non_member_hourly_rate=non_member_rate,
        membership_discount_percent=max(
            0.0, min(100.0, _first_float(values, ("membership_discount_percent",), 0.0))
        ),
        billing_interval_minutes=interval,
        billing_grace_period_minutes=grace,
        grace_period_minutes=grace,
        points_award_rate=_first_float(
            values, ("points_award_rate",), getattr(app_config, "POINTS_AWARD_RATE", 1.0)
        ),
        hourly_rate_per_person=base_rate,
        rounding_minutes=interval,
        boardgame_team_cafe_share_rate=_first_float(
            values, ("boardgame_team_cafe_share_rate", "cafe_share_rate"), 0.15
        ),
        boardgame_team_game_share_rate=_first_float(
            values, ("boardgame_team_game_share_rate", "game_share_rate"), 0.80
        ),
        max_billable_hours_per_person=max_hours,
        max_game_service_hours=max_hours,
        tax_enabled=tax_enabled,
        tax_percent=tax_rate,
        tax_rate=tax_rate,
        tax_label=(values.get("tax_label") or "").strip() or "مالیات ارزش افزوده",
        default_invoice_printer_id=_default_invoice_printer_id(db, values),
        normal_cafe_mode=str(values.get("normal_cafe_mode") or "").strip().lower()
        in ("true", "1", "yes", "on"),
        currency_mode=currency_mode,
    )


def get_ui_settings(db: Session, *, use_cache: bool = True) -> SettingsOut:
    """Return the assembled UI settings, served from cache when fresh."""
    global _cache, _cache_at, _cache_key

    ttl = _ttl()
    key = _engine_key(db)
    if use_cache and ttl > 0:
        with _cache_lock:
            if (
                _cache is not None
                and _cache_key == key
                and (time.monotonic() - _cache_at) < ttl
            ):
                return _cache

    payload = build_settings_out(db, load_settings_values(db))

    if use_cache and ttl > 0:
        with _cache_lock:
            _cache = payload
            _cache_at = time.monotonic()
            _cache_key = key
    return payload
