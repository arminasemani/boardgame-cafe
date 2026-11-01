from typing import Optional
from datetime import datetime
from pydantic import BaseModel

class AuditLogBase(BaseModel):
    action: str
    entity: str
    entity_id: Optional[str] = None
    details: str
    ip_address: Optional[str] = None

class AuditLogCreate(AuditLogBase):
    user_id: Optional[int] = None
    username: str

class AuditLogOut(AuditLogBase):
    id: int
    user_id: Optional[int] = None
    username: str
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True
