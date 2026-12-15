from typing import Optional, Any, Literal, List, Dict
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

TableStatusLiteral = Literal["Available", "Occupied", "Non-boardgame", "غیر بردگیم", "Reserved", "Cleaning", "Out of service"]

class TableGroupBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    display_order: int = Field(default=0)

class TableGroupCreate(TableGroupBase):
    pass

class TableGroupUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    display_order: Optional[int] = None

class TableGroupOut(TableGroupBase):
    id: int
    tables_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class TableGroupReorderItem(BaseModel):
    id: int
    display_order: int

class TableGroupReorder(BaseModel):
    items: List[TableGroupReorderItem]

class TableBase(BaseModel):
    table_number: int = Field(..., ge=1)
    name: Optional[str] = Field(None, max_length=100)  # نام نمایشی میز
    group_id: Optional[int] = None                     # گروه / تب میز
    capacity: int = Field(default=4, ge=1, le=20)
    status: TableStatusLiteral = "Available"
    custom_hourly_rate: Optional[float] = Field(None, ge=0)
    notes: Optional[str] = None
    is_real: bool = True

class TableCreate(TableBase):
    pass

class TableUpdate(BaseModel):
    table_number: Optional[int] = Field(None, ge=1)
    name: Optional[str] = Field(None, max_length=100)
    group_id: Optional[int] = None
    capacity: Optional[int] = Field(None, ge=1, le=20)
    status: Optional[TableStatusLiteral] = None
    custom_hourly_rate: Optional[float] = Field(None, ge=0)
    notes: Optional[str] = None
    is_real: Optional[bool] = None

class TableOut(TableBase):
    id: int
    current_session_id: Optional[int] = None
    group_name: Optional[str] = None
    display_name: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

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
    non_boardgame_customer_id: Optional[int] = None
    session_start_time: Optional[datetime] = None
    current_duration_minutes: Optional[float] = None
    unpaid_orders_count: int = 0
    unpaid_orders_total: float = 0.0
    game_services_count: int = 0
    game_services_total: float = 0.0
    is_game_stopped: bool = False
    participants: List[TableVisualParticipant] = []
    game_segments: List[TableVisualSegment] = []
    upcoming_reservation: Optional[Dict[str, Any]] = None
    reservation_alert_state: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class TableSummaryParticipant(BaseModel):
    """Lightweight participant record for the dashboard summary endpoint.

    Only the fields the dashboard's quick-action modals need to render and pick
    a participant are included; billing breakdowns stay on ``/tables/visual``.
    """
    id: int
    name: str = ""
    status: str = "active"
    is_active: bool = True
    is_paused: bool = False
    is_settled: bool = False


class TableSummaryOut(BaseModel):
    """Compact per-table payload for frequent dashboard polling."""
    id: int
    table_number: int
    name: Optional[str] = None
    group_id: Optional[int] = None
    group_name: Optional[str] = None
    display_name: Optional[str] = None
    capacity: int = 4
    status: str
    custom_hourly_rate: Optional[float] = None
    is_real: bool = True
    current_session_id: Optional[int] = None
    notes: Optional[str] = None
    non_boardgame_customer_id: Optional[int] = None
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
    participants: List[TableSummaryParticipant] = []
    upcoming_reservation: Optional[Dict[str, Any]] = None
    reservation_alert_state: Optional[str] = None


class TableTransferRequest(BaseModel):
    target_table_id: int
    notes: Optional[str] = None
    notify_kitchen: bool = False

class TableHourlyRateUpdate(BaseModel):
    custom_hourly_rate: Optional[float] = Field(None, ge=0)


class NonBoardgameCustomerRequest(BaseModel):
    customer_id: Optional[int] = None
