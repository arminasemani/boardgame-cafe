from typing import Optional, List, Literal
from datetime import datetime
from pydantic import BaseModel, Field, validator

class EmployeeShiftBase(BaseModel):
    notes: Optional[str] = None

class ShiftClockIn(EmployeeShiftBase):
    pass

class ShiftClockOut(BaseModel):
    notes: Optional[str] = None

class EmployeeShiftOut(BaseModel):
    id: int
    employee_id: int
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_minutes: Optional[float] = None
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True

class EmployeeBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(..., min_length=10, max_length=20)
    username: Optional[str] = None
    role: Literal["admin", "manager", "staff", "salon"] = "staff"
    is_active: bool = True
    notes: Optional[str] = None

class EmployeeCreate(EmployeeBase):
    user_id: Optional[int] = None
    password: Optional[str] = Field(None, min_length=4, max_length=100, description="کلمه عبور برای ایجاد حساب ورود به سامانه")
    hire_date: Optional[datetime] = None

class EmployeeSetPassword(BaseModel):
    username: Optional[str] = Field(None, min_length=3, max_length=50)
    password: str = Field(..., min_length=4, max_length=100)

class EmployeeUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    username: Optional[str] = None
    role: Optional[Literal["admin", "manager", "staff", "salon"]] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None

class EmployeeOut(EmployeeBase):
    id: int
    user_id: Optional[int] = None
    is_deleted: bool = False
    deleted_at: Optional[datetime] = None
    deleted_by_id: Optional[int] = None
    hire_date: datetime
    created_at: datetime
    active_shift: Optional[EmployeeShiftOut] = None
    account_balance: float = 0.0
    teachable_games_count: int = 0
    teaching_percentage: float = 0.0

    class Config:
        from_attributes = True
        orm_mode = True


class EmployeeShiftUpdate(BaseModel):
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    notes: Optional[str] = None

class EmployeeShiftDetailOut(EmployeeShiftOut):
    employee_name: Optional[str] = None
    employee_role: Optional[str] = None
