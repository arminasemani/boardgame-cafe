"""Shared in-memory login rate limiter.

Keyed on the real client IP (trusted-proxy aware) plus the attempted username so
that a reverse proxy (e.g. the Next.js POS proxy) cannot collapse every user
onto one proxy IP and cause a global lockout.
"""
import ipaddress
import threading
import time
from typing import Dict, List, Optional

from fastapi import HTTPException, status

_LOCK = threading.Lock()
_FAILED_ATTEMPTS: Dict[str, List[float]] = {}
WINDOW_SEC = 300.0
MAX_ATTEMPTS = 10


def _is_trusted_proxy_host(host: Optional[str]) -> bool:
    """Trust X-Forwarded-For only when the direct peer is loopback/private."""
    if not host:
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        # TestClient uses the synthetic host "testclient"; treat it as local.
        return host in ("testclient", "localhost")
    return addr.is_loopback or addr.is_private


def client_ip_from_request(request) -> str:
    """Resolve the real client IP, honoring forwarded headers from trusted proxies."""
    if request is not None:
        direct_host = request.client.host if getattr(request, "client", None) else None
        if _is_trusted_proxy_host(direct_host):
            headers = getattr(request, "headers", None) or {}
            xff = headers.get("x-forwarded-for") or headers.get("X-Forwarded-For")
            if xff:
                first = str(xff).split(",")[0].strip()
                if first:
                    return first
            real_ip = headers.get("x-real-ip") or headers.get("X-Real-IP")
            if real_ip and str(real_ip).strip():
                return str(real_ip).strip()
        if direct_host:
            return direct_host
    return "unknown"


def login_rate_limit_key(request, username: str = "") -> str:
    """Key failed logins by real client IP *and* attempted username."""
    ip = client_ip_from_request(request)
    user = (username or "").strip().lower()
    return f"{ip}|{user}" if user else ip


def check_login_rate_limit(key: str) -> None:
    now = time.time()
    with _LOCK:
        attempts = [t for t in _FAILED_ATTEMPTS.get(key, []) if now - t < WINDOW_SEC]
        _FAILED_ATTEMPTS[key] = attempts
        if len(attempts) >= MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="تعداد تلاش‌های ناموفق بیش از حد مجاز است. لطفاً چند دقیقه دیگر دوباره تلاش کنید.",
            )


def record_failed_login(key: str) -> None:
    now = time.time()
    with _LOCK:
        attempts = [t for t in _FAILED_ATTEMPTS.get(key, []) if now - t < WINDOW_SEC]
        attempts.append(now)
        _FAILED_ATTEMPTS[key] = attempts


def clear_failed_login(key: str) -> None:
    with _LOCK:
        _FAILED_ATTEMPTS.pop(key, None)


def reset_all() -> None:
    """Testing helper: clear every tracked key."""
    with _LOCK:
        _FAILED_ATTEMPTS.clear()
