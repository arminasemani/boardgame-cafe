from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field

class PaymentMethodBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    code: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None
    pos_port: Optional[str] = None
    display_order: int = Field(default=0)
    is_active: bool = True

class PaymentMethodCreate(PaymentMethodBase):
    pass

class PaymentMethodUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    description: Optional[str] = None
    pos_port: Optional[str] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None

class PaymentMethodOut(PaymentMethodBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True

class PaymentMethodReorderItem(BaseModel):
    id: int
    display_order: int

class PaymentMethodReorder(BaseModel):
    items: List[PaymentMethodReorderItem]
