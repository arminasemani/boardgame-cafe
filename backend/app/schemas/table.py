from typing import Optional, Any, Literal, List
from datetime import datetime
from pydantic import BaseModel, Field

TableStatusLiteral = Literal["Available", "Occupied", "Non-boardgame", "غیر بردگیم", "Reserved", "Cleaning", "Out of service"]

class TableBase(BaseModel):
    table_number: int = Field(..., ge=1)
    capacity: int = Field(default=4, ge=1, le=20)
    status: TableStatusLiteral = "Available"
    custom_hourly_rate: Optional[float] = Field(None, ge=0)
    notes: Optional[str] = None

class TableCreate(TableBase):
    pass

class TableUpdate(BaseModel):
    table_number: Optional[int] = Field(None, ge=1)
    capacity: Optional[int] = Field(None, ge=1, le=20)
    status: Optional[TableStatusLiteral] = None
    custom_hourly_rate: Optional[float] = Field(None, ge=0)
    notes: Optional[str] = None

class TableOut(TableBase):
    id: int
    current_session_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True

class TableVisualParticipant(BaseModel):
    id: int
    session_id: Optional[int] = None
    name: str = ""
    phone: Optional[str] = None
    customer_id: Optional[int] = None
    is_club_member: bool = False
    join_time: Optional[datetime] = None
    leave_time: Optional[datetime] = None
    status: str = "active"
    is_active: bool = True
    is_paused: bool = False
    actual_minutes: Optional[float] = 0.0
    billable_minutes: Optional[float] = 0.0
    game_fee: Optional[float] = 0.0
    orders_fee: Optional[float] = 0.0
    allocated_order_items: List[Any] = []
    game_services_fee: Optional[float] = 0.0
    allocated_game_services: List[Any] = []
    total_with_orders: Optional[float] = 0.0
    total_charge: Optional[float] = 0.0

class TableVisualSegment(BaseModel):
    id: int
    boardgame_id: int
    boardgame_name: str
    start_time: datetime
    end_time: Optional[datetime] = None
    is_active: bool = True

class TableVisualOut(TableOut):
    current_boardgame_name: Optional[str] = None
    current_boardgame_id: Optional[int] = None
    current_players: Optional[int] = None
    current_customer_name: Optional[str] = None
    current_customer_phone: Optional[str] = None
    session_start_time: Optional[datetime] = None
    current_duration_minutes: Optional[float] = None
    unpaid_orders_count: int = 0
    unpaid_orders_total: float = 0.0
    game_services_count: int = 0
    game_services_total: float = 0.0
    is_game_stopped: bool = False
    participants: List[TableVisualParticipant] = []
    game_segments: List[TableVisualSegment] = []

    class Config:
        from_attributes = True


class TableTransferRequest(BaseModel):
    target_table_id: int
    notes: Optional[str] = None


class TableHourlyRateUpdate(BaseModel):
    custom_hourly_rate: Optional[float] = Field(None, ge=0)
