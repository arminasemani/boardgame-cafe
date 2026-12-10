from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.customer import CustomerOut
from app.schemas.boardgame import BoardgameOut
from app.schemas.table import TableOut

class SessionPlayerCreate(BaseModel):
    customer_id: Optional[int] = None
    player_name: Optional[str] = None
    name: Optional[str] = None
    player_phone: Optional[str] = None
    phone: Optional[str] = None
    joined_at: Optional[datetime] = None
    join_time: Optional[datetime] = None
    notes: Optional[str] = None

class SessionPlayerUpdate(BaseModel):
    player_name: Optional[str] = None
    name: Optional[str] = None
    player_phone: Optional[str] = None
    phone: Optional[str] = None
    joined_at: Optional[datetime] = None
    join_time: Optional[datetime] = None
    left_at: Optional[datetime] = None
    leave_time: Optional[datetime] = None
    is_active: Optional[bool] = None
    customer_id: Optional[int] = None
    notes: Optional[str] = None

class SessionPlayerSettle(BaseModel):
    payment_method: str = "card"
    custom_fee: Optional[float] = None
    leave_time: Optional[datetime] = None
    notes: Optional[str] = None
    include_orders: bool = True
    order_item_ids: Optional[List[int]] = None
    order_item_quantities: Optional[Dict[int, int]] = None
    expected_item_versions: Optional[Dict[int, int]] = None
    include_game_services: bool = True
    game_service_ids: Optional[List[int]] = None

class RegisterGuestToClubRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    customer_id: Optional[int] = None
    notes: Optional[str] = None

class UpgradePlayerSubscriptionRequest(BaseModel):
    level_id: Optional[int] = None
    level_name: Optional[str] = None
    phone: Optional[str] = None
    name: Optional[str] = None
    notes: Optional[str] = None

class SessionPlayerOut(BaseModel):
    id: int
    session_id: int
    customer_id: Optional[int] = None
    name: Optional[str] = ""
    phone: Optional[str] = None
    player_name: Optional[str] = ""
    player_phone: Optional[str] = None
    join_time: Optional[datetime] = None
    leave_time: Optional[datetime] = None
    joined_at: Optional[datetime] = None
    left_at: Optional[datetime] = None
    status: Optional[str] = "active"
    is_settled: Optional[bool] = False
    is_paused: Optional[bool] = False
    is_club_member: Optional[bool] = False
    membership_level_name: Optional[str] = None
    discount_percent: Optional[float] = 0.0
    actual_minutes: Optional[float] = 0.0
    billable_minutes: Optional[float] = 0.0
    applied_hourly_rate: Optional[float] = 80000.0
    total_charge: Optional[float] = 0.0
    settled_fee: Optional[float] = 0.0
    points_earned: Optional[int] = 0
    notes: Optional[str] = None
    customer: Optional[CustomerOut] = None
    duration_minutes: Optional[float] = None
    formatted_duration: Optional[str] = None
    calculated_fee: Optional[float] = None
    game_fee: Optional[float] = None
    orders_fee: Optional[float] = 0.0
    allocated_order_items: List[Any] = []
    game_services_fee: Optional[float] = 0.0
    allocated_game_services: List[Any] = []
    total_with_orders: Optional[float] = None

    class Config:
        from_attributes = True
        orm_mode = True

SessionParticipantCreate = SessionPlayerCreate
SessionParticipantUpdate = SessionPlayerUpdate
SessionParticipantOut = SessionPlayerOut

class GameSessionSegmentOut(BaseModel):
    id: int
    session_id: int
    boardgame_id: int
    boardgame_name: Optional[str] = None
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_minutes: Optional[float] = None
    formatted_duration: Optional[str] = None
    notes: Optional[str] = None
    created_by_id: Optional[int] = None
    boardgame: Optional[BoardgameOut] = None

    class Config:
        from_attributes = True
        orm_mode = True

class ChangeGameRequest(BaseModel):
    new_boardgame_id: Optional[int] = None
    boardgame_id: Optional[int] = None
    game_id: Optional[int] = None
    mode: Optional[str] = "replace"
    add_simultaneous: Optional[bool] = False
    notes: Optional[str] = None

class ResumeGameRequest(BaseModel):
    boardgame_id: Optional[int] = None
    notes: Optional[str] = None

class SessionCreate(BaseModel):
    table_id: int
    boardgame_id: int
    number_of_players: int = Field(default=2, ge=1)
    customer_id: Optional[int] = None
    customer_ids: Optional[List[int]] = None
    notes: Optional[str] = None

class SessionEndRequest(BaseModel):
    end_time: Optional[datetime] = None
    notes: Optional[str] = None

class SessionOut(BaseModel):
    id: int
    table_id: int
    boardgame_id: int
    customer_id: Optional[int] = None
    staff_user_id: Optional[int] = None
    number_of_players: int
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_minutes: Optional[float] = None
    status: str
    notes: Optional[str] = None
    created_at: datetime
    
    table: Optional[TableOut] = None
    boardgame: Optional[BoardgameOut] = None
    customer: Optional[CustomerOut] = None
    players: List[SessionPlayerOut] = []
    segments: List[GameSessionSegmentOut] = []

    class Config:
        from_attributes = True
        orm_mode = True

class PaymentAllocationInput(BaseModel):
    payment_method: str
    amount: float = Field(..., gt=0)
    reference_code: Optional[str] = None


class CheckoutCreate(BaseModel):
    payment_method: str = "card"
    payment_allocations: Optional[List[PaymentAllocationInput]] = None
    staff_employee_id: Optional[int] = None
    custom_discount_amount: float = Field(default=0.0, ge=0)
    discount_target: Optional[str] = "invoice"
    discount_type: Optional[str] = "fixed"
    discount_value: Optional[float] = None
    customer_id: Optional[int] = None
    customer_ids: Optional[List[int]] = None
    notes: Optional[str] = None
    selected_participant_ids: Optional[List[int]] = None
    selected_order_item_ids: Optional[List[int]] = None
    selected_order_item_quantities: Optional[Dict[int, int]] = None
    expected_item_versions: Optional[Dict[int, int]] = None
    selected_game_service_ids: Optional[List[int]] = None
    is_early_settlement: bool = False
    tax_enabled: Optional[bool] = None

class CheckoutPreview(BaseModel):
    session_id: int
    table_id: int
    table_number: int
    boardgame_name: str
    number_of_players: int
    start_time: datetime
    end_time: datetime
    duration_minutes: float
    formatted_duration: str
    
    game_hourly_rate: float
    hourly_game_fee: Optional[float] = None
    game_services_fee: float = 0.0
    game_fee: float
    orders_fee: float
    subtotal: float
    
    membership_discount_percent: float
    discount_amount: float
    final_amount: float
    
    # Tax Configuration & Previews
    tax_available: bool = False
    tax_rate: float = 0.0
    tax_label: str = "مالیات ارزش افزوده"
    taxable_base: float = 0.0
    tax_amount: float = 0.0
    total_payable_with_tax: float = 0.0
    total_payable_without_tax: float = 0.0
    
    points_to_earn: int
    points_per_customer: int
    
    orders_items: List[Any] = []
    game_services_items: List[Any] = []
    customers: List[CustomerOut] = []
    participants: List[Any] = []
    game_segments: List[Any] = []

class CheckoutOut(BaseModel):
    id: int
    invoice_number: Optional[str] = None
    session_id: int
    table_id: Optional[int] = None
    customer_id: Optional[int] = None
    start_time: datetime
    end_time: datetime
    duration_minutes: float
    game_fee: float
    orders_fee: float
    subtotal: Optional[float] = None
    total_amount: float
    discount_amount: float
    tax_rate: float = 0.0
    tax_amount: float = 0.0
    tax_label: Optional[str] = None
    final_amount: float
    points_earned: int
    payment_method: str
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True
