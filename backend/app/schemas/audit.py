from typing import Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict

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

    model_config = ConfigDict(from_attributes=True)
