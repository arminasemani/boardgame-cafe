from typing import Optional, Literal
from datetime import datetime, date
from pydantic import BaseModel, Field, root_validator
from app.schemas.boardgame import BoardgameOut
from app.schemas.table import TableOut
from app.schemas.customer import CustomerOut

ReservationStatusLiteral = Literal["Pending", "Confirmed", "Active", "Completed", "Cancelled", "No-show"]

class ReservationBase(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=100)
    customer_phone: str = Field(..., min_length=10, max_length=20)
    table_id: int
    boardgame_id: Optional[int] = None
    number_of_people: int = Field(default=2, ge=1)
    reservation_date: date
    start_time: datetime
    end_time: datetime
    notes: Optional[str] = None

    @root_validator(skip_on_failure=True)
    def check_reservation_times(cls, values):
        start = values.get("start_time")
        end = values.get("end_time")
        if start and end and end <= start:
            raise ValueError("زمان پایان رزرو باید بعد از زمان شروع باشد")
        return values

class ReservationCreate(ReservationBase):
    customer_id: Optional[int] = None
    status: ReservationStatusLiteral = "Confirmed"

class ReservationUpdate(BaseModel):
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    table_id: Optional[int] = None
    boardgame_id: Optional[int] = None
    number_of_people: Optional[int] = Field(None, ge=1)
    reservation_date: Optional[date] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    status: Optional[ReservationStatusLiteral] = None
    notes: Optional[str] = None

    @root_validator(skip_on_failure=True)
    def check_update_times(cls, values):
        start = values.get("start_time")
        end = values.get("end_time")
        if start and end and end <= start:
            raise ValueError("زمان پایان رزرو باید بعد از زمان شروع باشد")
        return values

class ReservationOut(ReservationBase):
    id: int
    customer_id: Optional[int] = None
    status: str
    created_at: datetime
    
    table: Optional[TableOut] = None
    boardgame: Optional[BoardgameOut] = None
    customer: Optional[CustomerOut] = None

    class Config:
        from_attributes = True
        orm_mode = True
