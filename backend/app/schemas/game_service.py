from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field


class GameServiceItemBase(BaseModel):
    name: str = Field(..., max_length=100)
    category: str = Field("رویداد و ایونت", max_length=50)
    description: Optional[str] = Field(None, max_length=255)
    price: float = Field(..., ge=0)
    cafe_share_percent: float = Field(100.0, ge=0, le=100)


class GameServiceItemCreate(GameServiceItemBase):
    pass


class GameServiceItemUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    category: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = Field(None, max_length=255)
    price: Optional[float] = Field(None, ge=0)
    cafe_share_percent: Optional[float] = Field(None, ge=0, le=100)
    is_active: Optional[bool] = None


class GameServiceItemOut(GameServiceItemBase):
    id: int
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True


class SessionGameServiceCreate(BaseModel):
    game_service_id: int
    quantity: int = Field(1, ge=1)
    participant_id: Optional[int] = None
    notes: Optional[str] = None


class SessionGameServiceOut(BaseModel):
    id: int
    session_id: int
    table_id: Optional[int] = None
    game_service_id: int
    game_service_name: Optional[str] = None
    participant_id: Optional[int] = None
    participant_name: Optional[str] = None
    quantity: int
    unit_price: float
    total_price: float
    is_paid: bool
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True
