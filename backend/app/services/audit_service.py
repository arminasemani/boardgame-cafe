from sqlalchemy.orm import Session
from app.models.audit import AuditLog
from typing import Optional

def log_action(
    db: Session,
    username: str,
    action: str,
    entity: str,
    details: str,
    user_id: Optional[int] = None,
    entity_id: Optional[str] = None,
    ip_address: Optional[str] = None
):
    audit_entry = AuditLog(
        user_id=user_id,
        username=username or "سیستم",
        action=action,
        entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details,
        ip_address=ip_address
    )
    db.add(audit_entry)
    db.commit()
    return audit_entry
