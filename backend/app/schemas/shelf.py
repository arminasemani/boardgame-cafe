from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field

class ShelfPositionBase(BaseModel):
    level: int = Field(..., ge=0, description="Level/tier number on the shelf (e.g. 1, 2, 3)")
    position: int = Field(..., ge=0, description="Horizontal slot index (e.g. 1, 2, 3, 4, 5)")
    label: Optional[str] = None

class ShelfPositionCreate(ShelfPositionBase):
    shelf_id: int

class ShelfPositionOut(ShelfPositionBase):
    id: int
    shelf_id: int
    label: str
    is_occupied: bool

    class Config:
        from_attributes = True
        orm_mode = True

class ShelfBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None

class ShelfCreate(ShelfBase):
    levels: int = Field(default=3, ge=0, le=10)
    positions_per_level: int = Field(default=5, ge=0, le=20)

class ShelfOut(ShelfBase):
    id: int
    created_at: datetime
    positions: List[ShelfPositionOut] = []

    class Config:
        from_attributes = True
        orm_mode = True


class AddShelfSlotRequest(BaseModel):
    level: int = Field(default=1, ge=0, description="شماره طبقه (می‌تواند از ۰ به بالا باشد)")
    position: Optional[int] = Field(default=None, ge=0)
    label: Optional[str] = None
