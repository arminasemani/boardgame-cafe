"""
Persistent "Normal Cafe Mode" (حالت کافه نرمال) Service & Enforcement Middleware.

- Persisted in `app_settings` under key `normal_cafe_mode` ("false" by default).
- Never deletes or modifies existing board-game data, shelves, settings, or historical invoices.
- Safely blocks enabling Normal Cafe Mode while active board-game sessions are still open.
- Enforces server-side API restriction across all hidden board-game endpoints when enabled.
"""
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.models.setting import AppSetting

logger = logging.getLogger("app.cafe_mode")

NORMAL_CAFE_MODE_KEY = "normal_cafe_mode"

# API prefixes completely blocked in Normal Cafe Mode
BLOCKED_API_PREFIXES: Tuple[str, ...] = (
    "/api/v1/boardgames",
    "/api/v1/shelves",
    "/api/v1/game-services",
    "/api/v1/sessions",
    "/api/v1/reports/boardgames",
)

# Board-game-specific table action endpoints blocked in Normal Cafe Mode
BLOCKED_TABLE_ACTION_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"^/api/v1/tables/\d+/change-game/?$"),
    re.compile(r"^/api/v1/tables/\d+/add-game/?$"),
    re.compile(r"^/api/v1/tables/\d+/stop-game/?$"),
    re.compile(r"^/api/v1/tables/\d+/resume-game/?$"),
    re.compile(r"^/api/v1/tables/\d+/segments(?:/.*)?$"),
    re.compile(r"^/api/v1/tables/\d+/hourly-rate/?$"),
)

# Settings keys that belong strictly to board-game configuration (blocked while in Normal Cafe Mode)
BOARDGAME_SETTING_FIELDS = {
    "game_service_hourly_price_per_person",
    "hourly_rate_per_person",
    "member_hourly_rate",
    "non_member_hourly_rate",
    "membership_discount_percent",
    "billing_interval_minutes",
    "rounding_minutes",
    "billing_grace_period_minutes",
    "grace_period_minutes",
    "max_billable_hours_per_person",
    "max_game_service_hours",
    "boardgame_team_cafe_share_rate",
    "boardgame_team_game_share_rate",
    "google_sheets_url",
    "google_sheets_sheet_name",
    "google_sheets_sync_enabled",
    "google_sheets_sync_interval_seconds",
    "google_sheets_credentials_json",
}


def is_normal_cafe_mode(db: Optional[Session]) -> bool:
    if db is None:
        return False
    try:
        row = db.query(AppSetting).filter(AppSetting.key == NORMAL_CAFE_MODE_KEY).first()
        if not row or row.value is None:
            return False
        return str(row.value).strip().lower() in ("true", "1", "yes", "on")
    except Exception:
        return False


def is_api_path_blocked_in_normal_cafe_mode(path: str, method: str = "GET") -> bool:
    if method.upper() == "OPTIONS":
        return False
    normalized = (path or "").rstrip("/") or "/"
    for pref in BLOCKED_API_PREFIXES:
        if normalized == pref or normalized.startswith(pref + "/"):
            return True
    for pat in BLOCKED_TABLE_ACTION_PATTERNS:
        if pat.match(normalized):
            return True
    return False


def get_active_boardgame_sessions_blocking_switch(db: Session) -> List[Dict[str, Any]]:
    """
    Returns any active board-game sessions or tables currently running a board-game session.
    Switching into Normal Cafe Mode is blocked until these are settled or closed cleanly.
    """
    from app.models.session import GameSession
    from app.models.table import CafeTable

    active_sessions = (
        db.query(GameSession)
        .filter((GameSession.status == "active") | (GameSession.end_time.is_(None)))
        .all()
    )
    blockers: List[Dict[str, Any]] = []
    seen_tables = set()
    for s in active_sessions:
        if str(getattr(s, "status", "") or "").lower() in ("completed", "cancelled"):
            continue
        tbl = db.query(CafeTable).filter(CafeTable.id == s.table_id).first() if s.table_id else None
        t_lbl = (tbl.name or f"میز {tbl.table_number}") if tbl else f"میز #{s.table_id}"
        blockers.append({
            "session_id": s.id,
            "table_id": s.table_id,
            "table_label": t_lbl,
        })
        if s.table_id:
            seen_tables.add(s.table_id)

    occ_tables = (
        db.query(CafeTable)
        .filter(CafeTable.status == "Occupied", CafeTable.current_session_id.isnot(None))
        .all()
    )
    for tbl in occ_tables:
        if tbl.id not in seen_tables:
            blockers.append({
                "session_id": tbl.current_session_id,
                "table_id": tbl.id,
                "table_label": tbl.name or f"میز {tbl.table_number}",
            })
    return blockers


def set_normal_cafe_mode(
    db: Session,
    enabled: bool,
    *,
    actor_username: str,
    user_id: Optional[int] = None,
) -> bool:
    """
    Persists Normal Cafe Mode in `app_settings`.
    When enabling, blocks if any active board-game sessions are still open.
    Never deletes any historical board-game data.
    """
    if enabled:
        blockers = get_active_boardgame_sessions_blocking_switch(db)
        if blockers:
            labels = "، ".join(b["table_label"] for b in blockers[:5])
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"امکان فعال‌سازی حالت کافه نرمال وجود ندارد؛ هم‌اکنون {len(blockers)} نشست فعال بردگیم "
                    f"روی میزهای ({labels}) باز است. لطفاً ابتدا این میزها را تسویه یا ببندید."
                ),
            )

    val_str = "true" if enabled else "false"
    row = db.query(AppSetting).filter(AppSetting.key == NORMAL_CAFE_MODE_KEY).first()
    if row:
        row.value = val_str
    else:
        db.add(
            AppSetting(
                key=NORMAL_CAFE_MODE_KEY,
                value=val_str,
                description="حالت کافه نرمال (غیرفعال‌سازی نمایش و قابلیت‌های بردگیم بدون حذف داده‌ها)",
            )
        )
    db.commit()

    try:
        from app.services.settings_service import invalidate_settings_cache
        invalidate_settings_cache()
    except Exception:
        pass

    try:
        from app.services.dashboard_service import clear_dashboard_cache
        clear_dashboard_cache()
    except Exception:
        pass

    try:
        from app.services.audit_service import log_action
        log_action(
            db,
            username=actor_username,
            action="CHANGE_CAFE_MODE",
            entity="AppSetting",
            entity_id=NORMAL_CAFE_MODE_KEY,
            details=(
                "فعال‌سازی حالت کافه نرمال (کافه بدون بردگیم — داده‌های بردگیم حفظ شدند)"
                if enabled
                else "غیرفعال‌سازی حالت کافه نرمال (بازگشت کامل قابلیت‌ها و داده‌های بردگیم)"
            ),
            user_id=user_id,
        )
    except Exception:
        pass

    return enabled


class NormalCafeModeMiddleware(BaseHTTPMiddleware):
    """
    Blocks direct API calls to board-game endpoints whenever Normal Cafe Mode is active.
    """

    async def dispatch(self, request: Request, call_next):
        if not request.url.path.startswith(settings.API_V1_STR):
            return await call_next(request)

        if not is_api_path_blocked_in_normal_cafe_mode(request.url.path, request.method):
            return await call_next(request)

        from app.core.database import SessionLocal

        db = SessionLocal()
        try:
            if is_normal_cafe_mode(db):
                return JSONResponse(
                    status_code=403,
                    content={
                        "code": "NORMAL_CAFE_MODE_RESTRICTED",
                        "detail": "این بخش در حالت کافه نرمال غیرفعال است. برای دسترسی مجدد، حالت کافه نرمال را در تنظیمات غیرفعال کنید.",
                    },
                )
        except Exception as exc:
            logger.warning("NormalCafeModeMiddleware check error: %s", exc)
        finally:
            db.close()

        return await call_next(request)
