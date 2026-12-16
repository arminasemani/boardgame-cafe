import csv
import io
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.api.deps import get_db, require_manager_or_admin
from app.models.user import User
from app.models.audit import AuditLog
from app.schemas.audit import AuditLogOut
from app.services.audit_service import log_action
from app.core.jalali import format_datetime_shamsi_local
from app.core.time_utils import to_tehran_naive

router = APIRouter()

@router.get("", response_model=List[AuditLogOut])
def list_audit_logs(
    action: Optional[str] = None,
    entity: Optional[str] = None,
    username: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if entity:
        query = query.filter(AuditLog.entity == entity)
    if username:
        query = query.filter(AuditLog.username.ilike(f"%{username}%"))
        
    return query.order_by(desc(AuditLog.created_at)).offset(skip).limit(limit).all()

@router.get("/export")
def export_audit_logs(
    action: Optional[str] = None,
    username: Optional[str] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    """
    Exports audit logs as a downloadable CSV with UTF-8 BOM encoding for Persian Excel compatibility.
    Includes Shamsi and Gregorian timestamps, username, action, entity, and details.
    """
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if username:
        query = query.filter(AuditLog.username.ilike(f"%{username}%"))
    logs = query.order_by(desc(AuditLog.created_at)).all()

    output = io.StringIO()
    output.write('\ufeff')
    writer = csv.writer(output)
    writer.writerow([
        "شناسه",
        "تاریخ و زمان (شمسی)",
        "تاریخ میلادی",
        "نام کاربری",
        "نوع عملیات",
        "موجودیت",
        "شناسه موجودیت",
        "شرح جزئیات عملیات"
    ])

    for log in logs:
        shamsi_dt = format_datetime_shamsi_local(log.created_at) if log.created_at else ""
        greg_dt = to_tehran_naive(log.created_at).strftime("%Y-%m-%d %H:%M:%S") if log.created_at else ""
        writer.writerow([
            log.id,
            shamsi_dt,
            greg_dt,
            log.username or "",
            log.action or "",
            log.entity or "",
            log.entity_id or "",
            log.details or ""
        ])

    csv_data = output.getvalue().encode("utf-8")
    now_str = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = f"audit_logs_{now_str}.csv"
    return StreamingResponse(
        io.BytesIO(csv_data),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.delete("/clear")
def clear_audit_logs(
    days: Optional[int] = Query(None, description="Clear logs older than X days. If omitted or 0, clears all logs."),
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    """
    Clears audit logs from database to free up server disk space.
    """
    query = db.query(AuditLog)
    if days and days > 0:
        cutoff = datetime.utcnow() - timedelta(days=days)
        query = query.filter(AuditLog.created_at < cutoff)
    
    count = query.delete(synchronize_session=False)
    db.commit()

    log_action(
        db,
        username=manager.username,
        action="CLEAR_AUDIT_LOGS",
        entity="AuditLog",
        details=f"پاک‌سازی {count} لاگ سیستم جهت بهینه‌سازی دیتابیس و خلوت کردن سرور",
        user_id=manager.id
    )

    return {
        "message": f"تعداد {count} لاگ سیستم با موفقیت حذف و پایگاه داده خلوت شد.",
        "deleted_count": count
    }
