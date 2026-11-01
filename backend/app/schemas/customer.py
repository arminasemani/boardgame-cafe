from typing import Optional, List, Any
from datetime import datetime
from pydantic import BaseModel, Field, validator

class MembershipLevelBase(BaseModel):
    name: str = Field(..., max_length=50)
    persian_name: str = Field(..., max_length=50)
    tier_type: str = Field(default="points")  # "points" (امتیاز محور) | "purchase" (خریدنی / اشتراکی)
    min_points: int = Field(default=0, ge=0)
    min_spend: float = Field(default=0.0, ge=0.0)
    discount_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    description: Optional[str] = None
    benefits: Optional[str] = None
    perk_description: Optional[str] = None
    display_order: int = Field(default=0)
    is_active: bool = True

class MembershipLevelCreate(MembershipLevelBase):
    pass

class MembershipLevelUpdate(BaseModel):
    name: Optional[str] = None
    persian_name: Optional[str] = None
    tier_type: Optional[str] = None
    min_points: Optional[int] = Field(None, ge=0)
    min_spend: Optional[float] = Field(None, ge=0.0)
    discount_percent: Optional[float] = Field(None, ge=0.0, le=100.0)
    description: Optional[str] = None
    benefits: Optional[str] = None
    perk_description: Optional[str] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None

class MembershipLevelOut(MembershipLevelBase):
    id: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True

class PointsTransactionOut(BaseModel):
    id: int
    customer_id: int
    points_change: int
    reason: str
    session_id: Optional[int] = None
    order_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True

class CustomerVisitCreate(BaseModel):
    arrival_time: Optional[datetime] = None
    table_id: Optional[int] = None
    number_of_people: int = Field(default=1, ge=1)
    notes: Optional[str] = None

class CustomerVisitOut(BaseModel):
    id: int
    customer_id: int
    arrival_time: datetime
    departure_time: Optional[datetime] = None
    table_id: Optional[int] = None
    number_of_people: int
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True

class CustomerBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    phone: Optional[str] = None
    is_club_member: bool = True
    notes: Optional[str] = None

    @validator("phone")
    def validate_phone(cls, v):
        if v is not None and v != "":
            cleaned = "".join([c for c in v if c.isdigit() or c == "+"])
            if len(cleaned) < 10:
                raise ValueError("شماره تلفن نامعتبر است (حداقل ۱۰ رقم)")
            return cleaned
        return v

class CustomerCreate(CustomerBase):
    membership_level_id: Optional[int] = None
    points: Optional[int] = Field(default=0, ge=0)

class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    is_club_member: Optional[bool] = None
    membership_level_id: Optional[int] = None
    points: Optional[int] = None
    notes: Optional[str] = None

    @validator("phone")
    def validate_phone(cls, v):
        if v is not None and v != "":
            cleaned = "".join([c for c in v if c.isdigit() or c == "+"])
            if len(cleaned) < 10:
                raise ValueError("شماره تلفن نامعتبر است")
            return cleaned
        return v

class CustomerOut(BaseModel):
    id: int
    name: str = ""
    phone: Optional[str] = None
    is_club_member: bool = True
    notes: Optional[str] = None
    registration_date: Optional[datetime] = None
    membership_level_id: Optional[int] = None
    membership_level: Optional[MembershipLevelOut] = None
    points: int = 0
    total_visits: int = 0
    total_game_hours: float = 0.0
    total_spending: float = 0.0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True

class CustomerDetailOut(CustomerOut):
    visits: List[CustomerVisitOut] = []
    points_transactions: List[PointsTransactionOut] = []
    recent_sessions: List[Any] = []
    recent_orders: List[Any] = []

    class Config:
        from_attributes = True
        orm_mode = True

class CustomerPointsAdjust(BaseModel):
    points_change: int
    reason: Optional[str] = None

class UpgradeSubscriptionRequest(BaseModel):
    level_id: Optional[int] = None
    level_name: Optional[str] = None
    notes: Optional[str] = None
