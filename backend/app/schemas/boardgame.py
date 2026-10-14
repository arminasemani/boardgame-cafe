from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field, validator
from app.schemas.shelf import ShelfPositionOut

class BoardgameBase(BaseModel):
    name: str = Field(..., max_length=100)
    persian_name: str = Field(..., max_length=100)
    english_name: Optional[str] = None
    description: Optional[str] = None
    min_players: int = Field(default=2, ge=1)
    max_players: int = Field(default=4, ge=1)
    estimated_play_time: int = Field(default=45, ge=5)  # minutes
    category: str = "استراتژی"
    difficulty: str = "متوسط"
    shelf_position_id: Optional[int] = None
    status: str = "Available"
    total_copies: int = Field(default=1, ge=1)
    notes: Optional[str] = None
    image_url: Optional[str] = None
    qr_code_identifier: Optional[str] = None

    @validator("max_players")
    def validate_players(cls, v, values):
        if "min_players" in values and v < values["min_players"]:
            raise ValueError("حداکثر بازیکنان نمی‌تواند کمتر از حداقل باشد")
        return v

class BoardgameCreate(BoardgameBase):
    pass

class BoardgameUpdate(BaseModel):
    name: Optional[str] = None
    persian_name: Optional[str] = None
    english_name: Optional[str] = None
    description: Optional[str] = None
    min_players: Optional[int] = Field(None, ge=1)
    max_players: Optional[int] = Field(None, ge=1)
    estimated_play_time: Optional[int] = Field(None, ge=5)
    category: Optional[str] = None
    difficulty: Optional[str] = None
    shelf_position_id: Optional[int] = None
    status: Optional[str] = None
    total_copies: Optional[int] = Field(None, ge=1)
    notes: Optional[str] = None
    image_url: Optional[str] = None
    qr_code_identifier: Optional[str] = None

class BoardgameOut(BoardgameBase):
    id: int
    qr_code_identifier: str
    qr_svg: Optional[str] = None
    times_played: int
    total_play_minutes: float
    shelf_position: Optional[ShelfPositionOut] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True

class BoardgameDetailOut(BoardgameOut):
    current_active_session_id: Optional[int] = None
    qr_svg: Optional[str] = None

    class Config:
        from_attributes = True
        orm_mode = True
