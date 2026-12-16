from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.core.jalali import format_datetime_shamsi_local
from app.models.license import LicenseAuditLog
from app.models.user import User
from app.services.audit_service import log_action
from app.services.license_service import activate_license, evaluate_license_status

router = APIRouter()


class LicenseActivateRequest(BaseModel):
    license_key: str = Field(..., min_length=16, description="رشته لایسنس امضاشده (BGC1....)")


@router.get("/status")
def get_license_status(db: Session = Depends(get_db)):
    """
    دریافت وضعیت فعلی لایسنس سیستم.
    این مسیر حتی در حالت انقضا یا نامعتبر بودن لایسنس نیز در دسترس است تا صفحه لایسنس قابل نمایش باشد.
    """
    return evaluate_license_status(db)


@router.post("/activate")
def activate_system_license(
    payload: LicenseActivateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    فعال‌سازی، تمدید یا بازیابی لایسنس امضاشده توسط مدیر سیستم (admin / manager).
    """
    client_ip = request.client.host if request.client else None
    ok, status_data, error_msg = activate_license(
        db,
        license_token=payload.license_key,
        actor_username=current_user.username,
        client_ip=client_ip,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=error_msg or "فعالسازی لایسنس ناموفق بود")

    try:
        log_action(
            db,
            username=current_user.username,
            action="ACTIVATE_LICENSE",
            entity="License",
            entity_id=str(status_data.get("license_id") or ""),
            details=f"فعال‌سازی/تمدید لایسنس برای {status_data.get('customer_name')} تا {status_data.get('expires_at_jalali')}",
            user_id=current_user.id,
        )
    except Exception:
        pass

    return {
        "message": "لایسنس با موفقیت فعال‌سازی شد",
        "license": status_data,
    }


@router.get("/audit")
def list_license_audit_logs(
    limit: int = 30,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """
    مشاهده تاریخچه رویدادهای ممیزی لایسنس (فقط مدیران).
    """
    rows = (
        db.query(LicenseAuditLog)
        .order_by(LicenseAuditLog.created_at.desc())
        .limit(min(max(1, limit), 100))
        .all()
    )
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "status": r.status,
            "license_id": r.license_id,
            "actor_username": r.actor_username,
            "client_ip": r.client_ip,
            "details": r.details,
            "created_at": r.created_at.isoformat() + "Z" if r.created_at else None,
            "created_at_jalali": format_datetime_shamsi_local(r.created_at) if r.created_at else None,
        }
        for r in rows
    ]
