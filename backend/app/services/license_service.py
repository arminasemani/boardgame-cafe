"""
Cryptographic License Verification & Anti-Clock-Rollback Service.

Design:
- Verification uses ONLY an Ed25519 public key (loaded from LICENSE_PUBLIC_KEY
  or LICENSE_PUBLIC_KEY_PATH). No private signing key is ever stored or used
  inside the application.
- Anti-rollback protection combines:
  1. Signed `issued_at` and `expires_at` UTC timestamps in the license payload.
  2. Persisted `last_seen_utc` watermark in PostgreSQL (protected by an HMAC)
     and mirrored to a local state file (taking max of both).
  3. Process-lifetime monotonic clock anchor (`time.monotonic()`) to detect
     live wall-clock rollback while the server is running.
- If the clock moves significantly backwards (> tolerance, default 5 minutes),
  `clock_tampered` is latched in persistent state and access is denied until
  an authorized newly issued / recovery license is activated after fixing the
  system clock.
"""
import base64
import datetime
import hashlib
import hmac
import json
import logging
import math
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.jalali import format_date_shamsi_local, format_datetime_shamsi_local
from app.models.license import LicenseAuditLog, LicenseState

logger = logging.getLogger("app.license")

LICENSE_PREFIX = "BGC1"

# Process boot anchors for monotonic clock drift detection
_BOOT_WALL_UTC = datetime.datetime.utcnow()
_BOOT_MONOTONIC = time.monotonic()

# ---------------------------------------------------------------------------
# In-process licence evaluation cache
# ---------------------------------------------------------------------------
# The middleware runs on every API request. Re-verifying the Ed25519 signature,
# reloading the LicenseState row and advancing the anti-rollback watermark on
# every request turns each read into a DB read + DB write + file write. We cache
# a *successful* evaluation for a short TTL and keep a cheap monotonic clock
# guard so clock rollback is still detected even while the cache is warm.
_cache_lock = threading.Lock()
_cached_status: Optional[Dict[str, Any]] = None
_cached_at_mono: float = 0.0
_cached_expires_at: Optional[datetime.datetime] = None
_cached_settings_sig: Optional[Tuple[Any, ...]] = None

# Cheap process-lifetime wall/monotonic anchor used on cache hits.
_clock_guard_wall: Optional[datetime.datetime] = None
_clock_guard_mono: Optional[float] = None

# API paths allowed even when license is missing, expired, or invalid
LICENSE_EXEMPT_EXACT_PATHS = {
    "/",
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/api/v1/openapi.json",
    "/api/v1/auth/login",
    "/api/v1/auth/me",
    "/pos",
    "/pos/auth/login",
    "/pos/auth/logout",
    # Restore endpoints stay reachable (admin-authenticated) so a bad restore
    # that latched a clock-tamper flag can be recovered without a new license.
    "/api/v1/backup/import",
    "/api/v1/backup/upload",
    "/api/v1/backup/validate",
}

LICENSE_EXEMPT_PREFIXES = (
    "/api/v1/license",
)

PERSIAN_STATUS_LABELS: Dict[str, str] = {
    "active": "فعال",
    "missing": "ثبت نشده",
    "expired": "منقضی شده",
    "invalid_signature": "نامعتبر (امضای دیجیتال نادرست)",
    "invalid_format": "نامعتبر (فرمت لایسنس اشتباه است)",
    "invalid_product": "نامعتبر (مربوط به این نرم‌افزار نیست)",
    "invalid_installation": "نامعتبر (متعلق به این نصب نیست)",
    "clock_tampered": "نامعتبر / تغییر مشکوک ساعت سیستم",
    "public_key_missing": "نامعتبر (کلید عمومی لایسنس تنظیم نشده است)",
}


def is_path_license_exempt(path: str, method: str = "GET") -> bool:
    if method.upper() == "OPTIONS":
        return True
    normalized = (path or "").rstrip("/") or "/"
    if normalized in LICENSE_EXEMPT_EXACT_PATHS:
        return True
    for pref in LICENSE_EXEMPT_PREFIXES:
        if normalized == pref or normalized.startswith(pref + "/"):
            return True
    return False


def _b64url_decode(text: str) -> bytes:
    cleaned = text.strip()
    pad = "=" * ((4 - len(cleaned) % 4) % 4)
    return base64.urlsafe_b64decode((cleaned + pad).encode("ascii"))


def _parse_iso_utc(value: str) -> datetime.datetime:
    if not value or not isinstance(value, str):
        raise ValueError("Missing ISO timestamp")
    dt = datetime.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return dt


def load_public_key(
    public_key_override: Optional[str] = None,
    public_key_path_override: Optional[str] = None,
) -> Optional[Ed25519PublicKey]:
    raw = public_key_override
    if raw is None:
        raw = os.getenv("LICENSE_PUBLIC_KEY") or settings.LICENSE_PUBLIC_KEY
    key_path = public_key_path_override
    if key_path is None:
        key_path = os.getenv("LICENSE_PUBLIC_KEY_PATH") or settings.LICENSE_PUBLIC_KEY_PATH

    if (not raw or not raw.strip()) and key_path:
        p = Path(key_path).expanduser()
        if p.exists():
            raw = p.read_text(encoding="utf-8")

    if not raw or not raw.strip():
        return None

    cleaned = raw.strip().replace("\\n", "\n")
    try:
        if "BEGIN PUBLIC KEY" in cleaned:
            key = serialization.load_pem_public_key(cleaned.encode("utf-8"))
            if isinstance(key, Ed25519PublicKey):
                return key
            return None
        raw_bytes = base64.b64decode(cleaned)
        return Ed25519PublicKey.from_public_bytes(raw_bytes)
    except Exception as exc:
        logger.error("Failed to load Ed25519 license public key: %s", exc)
        return None


def verify_signed_token(
    token: str,
    public_key: Ed25519PublicKey,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Verifies a `BGC1.<base64url-payload>.<base64url-sig>` token using Ed25519 public key.
    Returns (payload_dict, error_code) where error_code is None on success.
    """
    if not token or not isinstance(token, str):
        return None, "invalid_format"
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != LICENSE_PREFIX:
        return None, "invalid_format"
    try:
        payload_bytes = _b64url_decode(parts[1])
        sig_bytes = _b64url_decode(parts[2])
    except Exception:
        return None, "invalid_format"

    try:
        public_key.verify(sig_bytes, payload_bytes)
    except InvalidSignature:
        return None, "invalid_signature"
    except Exception:
        return None, "invalid_signature"

    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(payload, dict):
            return None, "invalid_format"
        for req_field in ("product_id", "customer_id", "issued_at", "expires_at"):
            if not payload.get(req_field):
                return None, "invalid_format"
        # Validate date parsing
        issued_dt = _parse_iso_utc(payload["issued_at"])
        expires_dt = _parse_iso_utc(payload["expires_at"])
        if expires_dt <= issued_dt:
            return None, "invalid_format"
    except Exception:
        return None, "invalid_format"

    return payload, None


def _compute_watermark_mac(installation_id: str, last_seen_utc: datetime.datetime, clock_tampered: bool) -> str:
    secret = (settings.SECRET_KEY or "bgc_watermark_key").encode("utf-8")
    msg = f"{installation_id}|{last_seen_utc.replace(microsecond=0).isoformat()}|{int(bool(clock_tampered))}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def _read_clock_mirror(clock_state_path: str, installation_id: str) -> Tuple[Optional[datetime.datetime], bool]:
    try:
        p = Path(clock_state_path)
        if not p.exists():
            return None, False
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("installation_id") != installation_id:
            return None, False
        raw_ts = data.get("last_seen_utc")
        tampered = bool(data.get("clock_tampered", False))
        if not raw_ts:
            return None, tampered
        ts = _parse_iso_utc(raw_ts)
        expected_mac = _compute_watermark_mac(installation_id, ts, tampered)
        if not hmac.compare_digest(str(data.get("mac", "")), expected_mac):
            return None, True  # Mirror file was tampered with
        return ts, tampered
    except Exception:
        return None, False


def _write_clock_mirror(
    clock_state_path: str,
    installation_id: str,
    last_seen_utc: datetime.datetime,
    clock_tampered: bool,
) -> None:
    try:
        p = Path(clock_state_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        ts_clean = last_seen_utc.replace(microsecond=0)
        payload = {
            "installation_id": installation_id,
            "last_seen_utc": ts_clean.isoformat() + "Z",
            "clock_tampered": bool(clock_tampered),
            "mac": _compute_watermark_mac(installation_id, ts_clean, clock_tampered),
        }
        p.write_text(json.dumps(payload), encoding="utf-8")
    except Exception:
        # Mirror is defense-in-depth; DB remains primary state if FS is read-only
        pass


def get_or_create_license_state(db: Session) -> LicenseState:
    state = db.query(LicenseState).order_by(LicenseState.id.asc()).first()
    if not state:
        state = LicenseState(
            installation_id=f"INST-{uuid.uuid4().hex[:12].upper()}",
            clock_tampered=False,
        )
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def record_license_audit(
    db: Session,
    *,
    event_type: str,
    status: str,
    license_id: Optional[str] = None,
    actor_username: Optional[str] = None,
    client_ip: Optional[str] = None,
    details: Optional[str] = None,
) -> LicenseAuditLog:
    entry = LicenseAuditLog(
        event_type=event_type,
        status=status,
        license_id=license_id,
        actor_username=actor_username,
        client_ip=client_ip,
        details=details,
        created_at=datetime.datetime.utcnow(),
    )
    db.add(entry)
    db.commit()
    logger.info(
        "License audit event=%s status=%s license_id=%s actor=%s details=%s",
        event_type,
        status,
        license_id,
        actor_username,
        details,
    )
    return entry


def _build_status_response(
    state: LicenseState,
    *,
    status_code: str,
    is_valid: bool,
    message: str,
    now_utc: datetime.datetime,
    days_remaining: Optional[int] = None,
) -> Dict[str, Any]:
    return {
        "is_valid": is_valid,
        "status": status_code,
        "status_label_fa": PERSIAN_STATUS_LABELS.get(status_code, "نامعتبر"),
        "message": message,
        "installation_id": state.installation_id,
        "license_id": state.license_id,
        "product_id": state.product_id or settings.LICENSE_PRODUCT_ID,
        "customer_id": state.customer_id,
        "customer_name": state.customer_name,
        "issued_at": state.issued_at.isoformat() + "Z" if state.issued_at else None,
        "issued_at_jalali": format_date_shamsi_local(state.issued_at) if state.issued_at else None,
        "expires_at": state.expires_at.isoformat() + "Z" if state.expires_at else None,
        "expires_at_jalali": format_date_shamsi_local(state.expires_at) if state.expires_at else None,
        "days_remaining": days_remaining,
        "clock_tampered": bool(state.clock_tampered),
        "tamper_reason": state.tamper_reason,
        "last_seen_utc": state.last_seen_utc.isoformat() + "Z" if state.last_seen_utc else None,
        "activated_at": state.activated_at.isoformat() + "Z" if state.activated_at else None,
        "activated_at_jalali": format_datetime_shamsi_local(state.activated_at) if state.activated_at else None,
        "activated_by": state.activated_by,
        "server_time_utc": now_utc.replace(microsecond=0).isoformat() + "Z",
        "enforcement_enabled": bool(settings.LICENSE_ENFORCEMENT_ENABLED),
    }


def _license_settings_signature() -> Tuple[Any, ...]:
    """Cheap signature of settings that affect licence evaluation."""
    return (
        settings.LICENSE_PRODUCT_ID,
        bool((settings.LICENSE_PUBLIC_KEY or "").strip() or (settings.LICENSE_PUBLIC_KEY_PATH or "").strip()),
        bool(settings.LICENSE_ENFORCEMENT_ENABLED),
        int(settings.LICENSE_CLOCK_TOLERANCE_SECONDS),
    )


def invalidate_license_cache() -> None:
    """Drop the cached licence evaluation (call after activation / state changes)."""
    global _cached_status, _cached_at_mono, _cached_expires_at, _cached_settings_sig
    with _cache_lock:
        _cached_status = None
        _cached_at_mono = 0.0
        _cached_expires_at = None
        _cached_settings_sig = None


def _clock_guard_check(now_utc: datetime.datetime, mono_now: float, tolerance_seconds: int) -> bool:
    """
    Cheap live clock-rollback guard using the process monotonic clock.

    Returns True when the wall clock moved backwards more than the tolerance
    relative to the monotonic clock since the last observation. This mirrors
    Check 2 of `evaluate_license_status` but avoids any DB access so it can run
    on every request, including cache hits.
    """
    global _clock_guard_wall, _clock_guard_mono
    if _clock_guard_wall is None:
        _clock_guard_wall = now_utc
        _clock_guard_mono = mono_now
        return False
    elapsed = max(0.0, mono_now - (_clock_guard_mono or mono_now))
    expected_wall = _clock_guard_wall + datetime.timedelta(seconds=elapsed)
    if now_utc + datetime.timedelta(seconds=tolerance_seconds) < expected_wall:
        # Do not advance the anchor on a backwards jump; keep flagging until the
        # persisted tamper latch (set by the full evaluation) takes over.
        return True
    _clock_guard_wall = now_utc
    _clock_guard_mono = mono_now
    return False


def evaluate_license_status_cached(get_db: Callable[[], Session]) -> Dict[str, Any]:
    """
    Cached wrapper around `evaluate_license_status` for the request middleware.

    - On a warm cache hit with a still-valid licence: returns immediately with
      zero DB access (no reads, no writes, no file writes).
    - A cheap monotonic clock guard runs on every call so rollback is detected
      even while the cache is warm; on suspicion the cache is dropped and a full
      evaluation runs (which latches `clock_tampered`).
    - Only *valid* evaluations are cached, and only until the signed expiry.
    """
    global _cached_status, _cached_at_mono, _cached_expires_at, _cached_settings_sig

    now_utc = datetime.datetime.utcnow().replace(microsecond=0)
    mono_now = time.monotonic()
    tol = int(settings.LICENSE_CLOCK_TOLERANCE_SECONDS)
    ttl = max(0, int(settings.LICENSE_CACHE_TTL_SECONDS))
    sig = _license_settings_signature()

    tamper_suspected = _clock_guard_check(now_utc, mono_now, tol)

    with _cache_lock:
        if tamper_suspected:
            _cached_status = None
            _cached_at_mono = 0.0
            _cached_expires_at = None
            _cached_settings_sig = None
        elif (
            _cached_status is not None
            and _cached_status.get("is_valid")
            and _cached_settings_sig == sig
            and (mono_now - _cached_at_mono) < ttl
            and (_cached_expires_at is None or now_utc < _cached_expires_at)
        ):
            return _cached_status

    status = evaluate_license_status(get_db())

    if status.get("is_valid"):
        expires_raw = status.get("expires_at")
        expires_dt: Optional[datetime.datetime] = None
        if expires_raw:
            try:
                expires_dt = _parse_iso_utc(expires_raw)
            except Exception:
                expires_dt = None
        with _cache_lock:
            _cached_status = status
            _cached_at_mono = time.monotonic()
            _cached_expires_at = expires_dt
            _cached_settings_sig = sig
    else:
        with _cache_lock:
            _cached_status = None
            _cached_at_mono = 0.0
            _cached_expires_at = None
            _cached_settings_sig = None

    return status


def evaluate_license_status(
    db: Session,
    *,
    now_fn: Optional[Callable[[], datetime.datetime]] = None,
    monotonic_fn: Optional[Callable[[], float]] = None,
    boot_wall_utc: Optional[datetime.datetime] = None,
    boot_monotonic: Optional[float] = None,
    public_key_override: Optional[str] = None,
    clock_state_path: Optional[str] = None,
    tolerance_seconds: Optional[int] = None,
    expected_product_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluates the persisted license against:
    1. Public key availability & Ed25519 cryptographic signature.
    2. Product ID & optional Installation ID binding.
    3. Multi-layer clock rollback detection (DB watermark + file mirror + monotonic clock + issued_at).
    4. Expiration timestamp.
    """
    now_utc = (now_fn() if now_fn else datetime.datetime.utcnow()).replace(microsecond=0)
    mono_now = monotonic_fn() if monotonic_fn else time.monotonic()
    ref_boot_wall = (boot_wall_utc or _BOOT_WALL_UTC).replace(microsecond=0)
    ref_boot_mono = _BOOT_MONOTONIC if boot_monotonic is None else boot_monotonic
    tol = settings.LICENSE_CLOCK_TOLERANCE_SECONDS if tolerance_seconds is None else tolerance_seconds
    mirror_path = clock_state_path or settings.LICENSE_CLOCK_STATE_PATH
    prod_id = expected_product_id or settings.LICENSE_PRODUCT_ID

    state = get_or_create_license_state(db)

    if not state.license_token:
        return _build_status_response(
            state,
            status_code="missing",
            is_valid=False,
            message="هیچ لایسنس فعالی برای این نصب ثبت نشده است. لطفاً لایسنس معتبر را وارد کنید.",
            now_utc=now_utc,
            days_remaining=0,
        )

    pub_key = load_public_key(public_key_override=public_key_override)
    if pub_key is None:
        return _build_status_response(
            state,
            status_code="public_key_missing",
            is_valid=False,
            message="کلید عمومی اعتبارسنجی لایسنس (LICENSE_PUBLIC_KEY) روی سرور تنظیم نشده است.",
            now_utc=now_utc,
            days_remaining=0,
        )

    payload, err = verify_signed_token(state.license_token, pub_key)
    if err or not payload:
        return _build_status_response(
            state,
            status_code=err or "invalid_signature",
            is_valid=False,
            message="امضای دیجیتال یا ساختار لایسنس نامعتبر است.",
            now_utc=now_utc,
            days_remaining=0,
        )

    if payload.get("product_id") != prod_id:
        return _build_status_response(
            state,
            status_code="invalid_product",
            is_valid=False,
            message="این لایسنس متعلق به این محصول نرم‌افزاری نیست.",
            now_utc=now_utc,
            days_remaining=0,
        )

    lic_inst_id = payload.get("installation_id")
    if lic_inst_id and lic_inst_id != state.installation_id:
        return _build_status_response(
            state,
            status_code="invalid_installation",
            is_valid=False,
            message=f"این لایسنس برای شناسه نصب دیگری ({lic_inst_id}) صادر شده است.",
            now_utc=now_utc,
            days_remaining=0,
        )

    issued_dt = _parse_iso_utc(payload["issued_at"])
    expires_dt = _parse_iso_utc(payload["expires_at"])

    # Check if already latched as clock_tampered
    if state.clock_tampered:
        return _build_status_response(
            state,
            status_code="clock_tampered",
            is_valid=False,
            message=state.tamper_reason
            or "تغییر مشکوک یا بازگردانی ساعت سیستم شناسایی شده است. لطفاً ساعت سرور را اصلاح کرده و لایسنس جدید/بازیابی ثبت کنید.",
            now_utc=now_utc,
            days_remaining=0,
        )

    # Verify DB watermark integrity MAC if present
    tamper_reason: Optional[str] = None
    if state.last_seen_utc and state.watermark_mac:
        expected_mac = _compute_watermark_mac(state.installation_id, state.last_seen_utc, False)
        if not hmac.compare_digest(state.watermark_mac, expected_mac):
            tamper_reason = "عدم تطابق امضای داخلی زمان ثبت‌شده در پایگاه داده (احتمال دستکاری ساعت یا رکورد لایسنس)."

    # Check mirrored file watermark
    mirror_ts, mirror_tampered = _read_clock_mirror(mirror_path, state.installation_id)
    if mirror_tampered and not tamper_reason:
        tamper_reason = "دستکاری در فایل وضعیت زمان لایسنس شناسایی شد."

    effective_last_seen: Optional[datetime.datetime] = state.last_seen_utc
    if mirror_ts and (effective_last_seen is None or mirror_ts > effective_last_seen):
        effective_last_seen = mirror_ts

    # Check 1: Wall clock moved backwards relative to persisted last_seen_utc
    if not tamper_reason and effective_last_seen is not None:
        if now_utc + datetime.timedelta(seconds=tol) < effective_last_seen:
            tamper_reason = (
                f"بازگردانی ساعت سیستم به عقب شناسایی شد "
                f"(زمان فعلی {now_utc.isoformat()}Z عقب‌تر از آخرین زمان معتبر {effective_last_seen.isoformat()}Z)."
            )

    # Check 2: Wall clock moved backwards relative to process monotonic clock
    if not tamper_reason:
        elapsed_mono = max(0.0, mono_now - ref_boot_mono)
        expected_wall_from_mono = ref_boot_wall + datetime.timedelta(seconds=elapsed_mono)
        if now_utc + datetime.timedelta(seconds=tol) < expected_wall_from_mono:
            tamper_reason = (
                "عقب‌کشیدن ساعت سیستم در حین اجرای سرویس (بر اساس ساعت یکنوای هسته) شناسایی شد."
            )

    # Check 3: Wall clock is significantly earlier than the license's signed issue date
    if not tamper_reason and now_utc + datetime.timedelta(seconds=tol) < issued_dt:
        tamper_reason = (
            f"ساعت سیستم عقب‌تر از تاریخ صدور لایسنس ({issued_dt.isoformat()}Z) است."
        )

    if tamper_reason:
        state.clock_tampered = True
        state.tamper_detected_at = now_utc
        state.tamper_reason = tamper_reason
        if effective_last_seen:
            state.watermark_mac = _compute_watermark_mac(state.installation_id, effective_last_seen, True)
            _write_clock_mirror(mirror_path, state.installation_id, effective_last_seen, True)
        db.commit()
        record_license_audit(
            db,
            event_type="LICENSE_CLOCK_TAMPER_DETECTED",
            status="clock_tampered",
            license_id=state.license_id,
            details=tamper_reason,
        )
        return _build_status_response(
            state,
            status_code="clock_tampered",
            is_valid=False,
            message=tamper_reason + " برای ادامه فعالیت، ساعت سیستم را اصلاح کرده و لایسنس تمدید/بازیابی ثبت کنید.",
            now_utc=now_utc,
            days_remaining=0,
        )

    # Advance persisted last_seen_utc watermark monotonically, but at most once
    # per `LICENSE_WATERMARK_INTERVAL_SECONDS` so ordinary reads do not each
    # trigger a DB commit + mirror-file write. Rollback detection still works:
    # a backwards jump is caught below/above regardless of how often we advance.
    watermark_interval = max(0, int(settings.LICENSE_WATERMARK_INTERVAL_SECONDS))
    if state.last_seen_utc is None or now_utc > state.last_seen_utc:
        if (
            state.last_seen_utc is None
            or (now_utc - state.last_seen_utc).total_seconds() >= watermark_interval
        ):
            state.last_seen_utc = now_utc
            state.watermark_mac = _compute_watermark_mac(state.installation_id, now_utc, False)
            db.commit()
            _write_clock_mirror(mirror_path, state.installation_id, now_utc, False)

    # Check expiration
    if now_utc >= expires_dt:
        return _build_status_response(
            state,
            status_code="expired",
            is_valid=False,
            message=f"مهلت لایسنس در تاریخ {format_date_shamsi_local(expires_dt)} به پایان رسیده است. لطفاً لایسنس جدید ثبت کنید.",
            now_utc=now_utc,
            days_remaining=0,
        )

    remaining_seconds = (expires_dt - now_utc).total_seconds()
    days_remaining = max(0, int(math.ceil(remaining_seconds / 86400.0)))

    return _build_status_response(
        state,
        status_code="active",
        is_valid=True,
        message=f"لایسنس معتبر و فعال است ({days_remaining} روز باقی‌مانده تا {format_date_shamsi_local(expires_dt)}).",
        now_utc=now_utc,
        days_remaining=days_remaining,
    )


def activate_license(
    db: Session,
    *,
    license_token: str,
    actor_username: str,
    client_ip: Optional[str] = None,
    now_fn: Optional[Callable[[], datetime.datetime]] = None,
    monotonic_fn: Optional[Callable[[], float]] = None,
    boot_wall_utc: Optional[datetime.datetime] = None,
    boot_monotonic: Optional[float] = None,
    public_key_override: Optional[str] = None,
    clock_state_path: Optional[str] = None,
    tolerance_seconds: Optional[int] = None,
    expected_product_id: Optional[str] = None,
) -> Tuple[bool, Dict[str, Any], Optional[str]]:
    """
    Validates and activates/renews/recovers a signed license token.
    Returns (success, status_dict, error_message_fa).
    """
    now_utc = (now_fn() if now_fn else datetime.datetime.utcnow()).replace(microsecond=0)
    tol = settings.LICENSE_CLOCK_TOLERANCE_SECONDS if tolerance_seconds is None else tolerance_seconds
    mirror_path = clock_state_path or settings.LICENSE_CLOCK_STATE_PATH
    prod_id = expected_product_id or settings.LICENSE_PRODUCT_ID

    # Any activation attempt may change persisted licence state; drop the cache.
    invalidate_license_cache()

    state = get_or_create_license_state(db)
    pub_key = load_public_key(public_key_override=public_key_override)
    if pub_key is None:
        msg = "کلید عمومی لایسنس (LICENSE_PUBLIC_KEY) روی سرور پیکربندی نشده است."
        record_license_audit(
            db,
            event_type="LICENSE_ACTIVATE_FAILED",
            status="public_key_missing",
            actor_username=actor_username,
            client_ip=client_ip,
            details=msg,
        )
        return False, evaluate_license_status(
            db, now_fn=now_fn, monotonic_fn=monotonic_fn,
            public_key_override=public_key_override, clock_state_path=mirror_path,
            tolerance_seconds=tol, expected_product_id=prod_id,
        ), msg

    payload, err = verify_signed_token(license_token, pub_key)
    if err or not payload:
        msg = "امضای دیجیتال یا فرمت لایسنس واردشده نامعتبر است."
        record_license_audit(
            db,
            event_type="LICENSE_ACTIVATE_FAILED",
            status=err or "invalid_signature",
            actor_username=actor_username,
            client_ip=client_ip,
            details=msg,
        )
        return False, evaluate_license_status(
            db, now_fn=now_fn, monotonic_fn=monotonic_fn,
            public_key_override=public_key_override, clock_state_path=mirror_path,
            tolerance_seconds=tol, expected_product_id=prod_id,
        ), msg

    if payload.get("product_id") != prod_id:
        msg = "این لایسنس متعلق به این محصول نرم‌افزاری نیست."
        record_license_audit(
            db,
            event_type="LICENSE_ACTIVATE_FAILED",
            status="invalid_product",
            license_id=payload.get("license_id"),
            actor_username=actor_username,
            client_ip=client_ip,
            details=msg,
        )
        return False, evaluate_license_status(
            db, now_fn=now_fn, monotonic_fn=monotonic_fn,
            public_key_override=public_key_override, clock_state_path=mirror_path,
            tolerance_seconds=tol, expected_product_id=prod_id,
        ), msg

    lic_inst_id = payload.get("installation_id")
    if lic_inst_id and lic_inst_id != state.installation_id:
        msg = f"شناسه نصب لایسنس ({lic_inst_id}) با شناسه نصب این سرور ({state.installation_id}) مطابقت ندارد."
        record_license_audit(
            db,
            event_type="LICENSE_ACTIVATE_FAILED",
            status="invalid_installation",
            license_id=payload.get("license_id"),
            actor_username=actor_username,
            client_ip=client_ip,
            details=msg,
        )
        return False, evaluate_license_status(
            db, now_fn=now_fn, monotonic_fn=monotonic_fn,
            public_key_override=public_key_override, clock_state_path=mirror_path,
            tolerance_seconds=tol, expected_product_id=prod_id,
        ), msg

    issued_dt = _parse_iso_utc(payload["issued_at"])
    expires_dt = _parse_iso_utc(payload["expires_at"])

    if now_utc >= expires_dt:
        msg = f"این لایسنس در تاریخ {format_date_shamsi_local(expires_dt)} منقضی شده و قابل فعال‌سازی نیست."
        record_license_audit(
            db,
            event_type="LICENSE_ACTIVATE_FAILED",
            status="expired",
            license_id=payload.get("license_id"),
            actor_username=actor_username,
            client_ip=client_ip,
            details=msg,
        )
        return False, evaluate_license_status(
            db, now_fn=now_fn, monotonic_fn=monotonic_fn,
            public_key_override=public_key_override, clock_state_path=mirror_path,
            tolerance_seconds=tol, expected_product_id=prod_id,
        ), msg

    if now_utc + datetime.timedelta(seconds=tol) < issued_dt:
        msg = "ساعت سیستم عقب‌تر از تاریخ صدور لایسنس است. لطفاً ابتدا ساعت سرور را اصلاح کنید."
        record_license_audit(
            db,
            event_type="LICENSE_ACTIVATE_FAILED",
            status="clock_tampered",
            license_id=payload.get("license_id"),
            actor_username=actor_username,
            client_ip=client_ip,
            details=msg,
        )
        return False, evaluate_license_status(
            db, now_fn=now_fn, monotonic_fn=monotonic_fn,
            public_key_override=public_key_override, clock_state_path=mirror_path,
            tolerance_seconds=tol, expected_product_id=prod_id,
        ), msg

    # Authorized recovery check when clock_tampered was latched
    was_tampered = bool(state.clock_tampered)
    if was_tampered:
        new_lic_id = payload.get("license_id")
        same_license = bool(state.license_id and new_lic_id and new_lic_id == state.license_id)
        if same_license and not payload.get("recovery_nonce"):
            msg = "برای بازیابی پس از خطای ساعت سیستم، باید یک لایسنس جدید یا لایسنس بازیابی (با تاریخ صدور جدید) ثبت شود."
            record_license_audit(
                db,
                event_type="LICENSE_RECOVERY_REJECTED",
                status="clock_tampered",
                license_id=new_lic_id,
                actor_username=actor_username,
                client_ip=client_ip,
                details=msg,
            )
            return False, evaluate_license_status(
                db, now_fn=now_fn, monotonic_fn=monotonic_fn,
                public_key_override=public_key_override, clock_state_path=mirror_path,
                tolerance_seconds=tol, expected_product_id=prod_id,
            ), msg

    # Persist valid license & reset tamper latch if recovered
    state.license_token = license_token.strip()
    state.license_id = payload.get("license_id") or f"LIC-{uuid.uuid4().hex[:8].upper()}"
    state.product_id = payload["product_id"]
    state.customer_id = payload["customer_id"]
    state.customer_name = payload.get("customer_name") or payload["customer_id"]
    state.issued_at = issued_dt
    state.expires_at = expires_dt
    state.clock_tampered = False
    state.tamper_detected_at = None
    state.tamper_reason = None
    state.last_seen_utc = now_utc
    state.watermark_mac = _compute_watermark_mac(state.installation_id, now_utc, False)
    state.activated_at = now_utc
    state.activated_by = actor_username
    db.commit()
    db.refresh(state)
    _write_clock_mirror(mirror_path, state.installation_id, now_utc, False)
    invalidate_license_cache()

    event = "LICENSE_RECOVERY_SUCCESS" if was_tampered else "LICENSE_ACTIVATE_SUCCESS"
    record_license_audit(
        db,
        event_type=event,
        status="active",
        license_id=state.license_id,
        actor_username=actor_username,
        client_ip=client_ip,
        details=f"فعال‌سازی موفق لایسنس برای {state.customer_name} تا تاریخ {format_date_shamsi_local(expires_dt)}",
    )

    status_data = evaluate_license_status(
        db,
        now_fn=now_fn,
        monotonic_fn=monotonic_fn,
        boot_wall_utc=boot_wall_utc if boot_wall_utc is not None else (now_utc if now_fn else None),
        boot_monotonic=boot_monotonic if boot_monotonic is not None else ((monotonic_fn() if monotonic_fn else None) if now_fn else None),
        public_key_override=public_key_override,
        clock_state_path=mirror_path,
        tolerance_seconds=tol,
        expected_product_id=prod_id,
    )
    return True, status_data, None


class LicenseEnforcementMiddleware(BaseHTTPMiddleware):
    """
    Denies all non-exempt API endpoints whenever the installation license is
    missing, expired, invalid, or flagged for suspicious clock rollback.
    """

    async def dispatch(self, request: Request, call_next):
        if not settings.LICENSE_ENFORCEMENT_ENABLED:
            return await call_next(request)

        if is_path_license_exempt(request.url.path, request.method):
            return await call_next(request)

        # Only enforce on API routes
        if not request.url.path.startswith(settings.API_V1_STR):
            return await call_next(request)

        from app.core.database import SessionLocal

        db = SessionLocal()
        try:
            lic = evaluate_license_status(db)
            if not lic.get("is_valid"):
                return JSONResponse(
                    status_code=403,
                    content={
                        "code": "LICENSE_INVALID",
                        "license_status": lic.get("status"),
                        "status_label_fa": lic.get("status_label_fa"),
                        "detail": lic.get("message") or "دسترسی به سامانه به دلیل نامعتبر یا منقضی بودن لایسنس مسدود شده است.",
                    },
                    headers={"X-License-Status": str(lic.get("status") or "invalid")},
                )
        except Exception as exc:
            logger.exception("License middleware check failed safely: %s", exc)
            return JSONResponse(
                status_code=503,
                content={
                    "code": "LICENSE_CHECK_ERROR",
                    "detail": "خطا در بررسی وضعیت لایسنس سیستم. لطفاً وضعیت پایگاه داده و تنظیمات لایسنس را بررسی کنید.",
                },
            )
        finally:
            db.close()

        return await call_next(request)
