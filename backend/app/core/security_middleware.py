"""
Combined request-security middleware.

Replaces the previous stack of two `BaseHTTPMiddleware` classes
(`LicenseEnforcementMiddleware` + `NormalCafeModeMiddleware`), each of which
opened its own DB session per request. This single pure-ASGI middleware:

- runs the licence check first (cached, so warm reads touch no DB at all),
- then the Normal Cafe Mode restriction (only for blocked board-game paths),
- shares one lazily-created DB session across both checks, and never opens one
  for a normal read request whose licence result is cached.
"""
import logging
from typing import Any, Dict, Optional

from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.cafe_mode_service import (
    is_api_path_blocked_in_normal_cafe_mode,
    is_normal_cafe_mode,
)
from app.services.license_service import (
    evaluate_license_status_cached,
    is_path_license_exempt,
)

logger = logging.getLogger("app.security_middleware")


class SecurityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "") or ""
        method = scope.get("method", "GET")

        # Both checks only apply to API routes.
        if not path.startswith(settings.API_V1_STR):
            await self.app(scope, receive, send)
            return

        db: Optional[Session] = None

        def get_db() -> Session:
            nonlocal db
            if db is None:
                from app.core.database import SessionLocal

                db = SessionLocal()
            return db

        try:
            # 1) Licence enforcement (cached; no DB on warm valid reads).
            if settings.LICENSE_ENFORCEMENT_ENABLED and not is_path_license_exempt(path, method):
                try:
                    lic = evaluate_license_status_cached(get_db)
                except Exception as exc:  # safe-fail
                    logger.exception("License middleware check failed safely: %s", exc)
                    await self._send_json(
                        scope,
                        receive,
                        send,
                        503,
                        {
                            "code": "LICENSE_CHECK_ERROR",
                            "detail": "خطا در بررسی وضعیت لایسنس سیستم. لطفاً وضعیت پایگاه داده و تنظیمات لایسنس را بررسی کنید.",
                        },
                    )
                    return
                if not lic.get("is_valid"):
                    await self._send_json(
                        scope,
                        receive,
                        send,
                        403,
                        {
                            "code": "LICENSE_INVALID",
                            "license_status": lic.get("status"),
                            "status_label_fa": lic.get("status_label_fa"),
                            "detail": lic.get("message")
                            or "دسترسی به سامانه به دلیل نامعتبر یا منقضی بودن لایسنس مسدود شده است.",
                        },
                        headers={"X-License-Status": str(lic.get("status") or "invalid")},
                    )
                    return

            # 2) Normal Cafe Mode restriction for board-game paths.
            if is_api_path_blocked_in_normal_cafe_mode(path, method):
                try:
                    if is_normal_cafe_mode(get_db()):
                        await self._send_json(
                            scope,
                            receive,
                            send,
                            403,
                            {
                                "code": "NORMAL_CAFE_MODE_RESTRICTED",
                                "detail": "این بخش در حالت کافه نرمال غیرفعال است. برای دسترسی مجدد، حالت کافه نرمال را در تنظیمات غیرفعال کنید.",
                            },
                        )
                        return
                except Exception as exc:
                    logger.warning("NormalCafeMode check error: %s", exc)
        finally:
            if db is not None:
                db.close()

        await self.app(scope, receive, send)

    @staticmethod
    async def _send_json(
        scope,
        receive,
        send,
        status_code: int,
        content: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        response = JSONResponse(status_code=status_code, content=content, headers=headers)
        await response(scope, receive, send)
