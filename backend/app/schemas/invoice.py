from typing import Optional, List, Any, Literal
from datetime import datetime
from pydantic import BaseModel, Field, validator
from app.schemas.customer import CustomerOut
from app.schemas.table import TableOut
from app.schemas.user import UserOut

class InvoicePlayerEntry(BaseModel):
    name: Optional[str] = ""
    customer_id: Optional[int] = None
    phone: Optional[str] = ""
    membershipStatus: Literal["member", "non_member"] = "non_member"
    membershipId: Optional[str] = ""
    membershipLevelName: Optional[str] = None
    duration: float = Field(..., gt=0, description="مدت بازی (بزرگتر از صفر)")
    durationUnit: Literal["minutes", "hours"] = "minutes"
    hourlyRate: float = Field(..., ge=0, description="نرخ ساعتی بازیکن (Snapshot)")
    price_at_time_of_invoice: Optional[float] = None
    discountType: Literal["percent", "fixed"] = "percent"
    discount: float = Field(0.0, ge=0.0, description="تخفیف عضویت (درصد یا مبلغ ثابت)")
    finalAmount: Optional[float] = None

    @validator("duration")
    def validate_duration_positive(cls, v):
        if v is None or float(v) <= 0:
            raise ValueError("مدت بازی باید بزرگتر از صفر باشد")
        return float(v)

    @validator("hourlyRate")
    def validate_hourly_rate_present(cls, v):
        if v is None or float(v) < 0:
            raise ValueError("نرخ ساعتی نمی‌تواند خالی یا منفی باشد")
        return float(v)

class InvoiceItemOut(BaseModel):
    id: int
    invoice_id: int
    item_type: str
    participant_id: Optional[int] = None
    product_id: Optional[int] = None
    title: str
    quantity: float
    unit_price: float
    price_at_time_of_invoice: Optional[float] = None
    total_price: float
    actual_minutes: Optional[float] = None
    billable_minutes: Optional[float] = None
    notes: Optional[str] = None

    class Config:
        from_attributes = True
        orm_mode = True

class InvoicePaymentOut(BaseModel):
    id: int
    invoice_id: int
    amount: float
    payment_method: str
    status: str
    reference_code: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True

class InvoiceOut(BaseModel):
    id: int
    invoice_number: str
    session_id: Optional[int] = None
    table_id: Optional[int] = None
    customer_id: Optional[int] = None
    participant_id: Optional[int] = None
    created_by_id: Optional[int] = None

    status: str = "OPEN"
    payment_status: str
    payment_method: str

    subtotal: float
    game_service_fee: float
    orders_fee: float
    discount_amount: float
    final_amount: float
    points_earned: int

    # Tax Fields
    tax_enabled: bool = False
    tax_rate: float = 0.0
    taxable_base: float = 0.0
    tax_amount: float = 0.0
    tax_label: Optional[str] = "مالیات ارزش افزوده"
    total_payable: Optional[float] = None

    # Historical / Manual Fields
    is_manual: bool = False
    is_historical: bool = False
    checkout_time: Optional[datetime] = None

    is_voided: bool
    voided_by_id: Optional[int] = None
    voided_at: Optional[datetime] = None
    void_reason: Optional[str] = None

    is_deleted: bool = False
    deleted_at: Optional[datetime] = None

    notes: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    table: Optional[TableOut] = None
    customer: Optional[CustomerOut] = None
    created_by: Optional[UserOut] = None

    boardgame_id: Optional[int] = None
    boardgame_name: Optional[str] = None
    is_non_boardgame: bool = False
    items: List[InvoiceItemOut] = []
    payments: List[InvoicePaymentOut] = []
    players: List[Any] = []

    class Config:
        from_attributes = True
        orm_mode = True

class InvoiceDetailOut(InvoiceOut):
    items: List[InvoiceItemOut] = []
    payments: List[InvoicePaymentOut] = []
    game_segments: List[Any] = []
    participants: List[Any] = []
    players: List[Any] = []

    class Config:
        from_attributes = True
        orm_mode = True

class InvoiceItemInput(BaseModel):
    id: Optional[int] = None
    item_type: str = "product"  # product, game_service
    product_id: Optional[int] = None
    game_service_id: Optional[int] = None
    participant_id: Optional[int] = None
    title: Optional[str] = None
    quantity: float = 1.0
    unit_price: Optional[float] = None
    price_at_time_of_invoice: Optional[float] = None
    total_price: Optional[float] = None
    actual_minutes: Optional[float] = None
    billable_minutes: Optional[float] = None
    notes: Optional[str] = None

class ManualInvoiceCreate(BaseModel):
    created_at: Optional[datetime] = Field(None, description="تاریخ و زمان صدور فاکتور (در گذشته)")
    checkout_time: Optional[datetime] = Field(None, description="تاریخ و زمان تسویه فاکتور")
    table_id: Optional[int] = None
    boardgame_id: Optional[int] = None
    customer_id: Optional[int] = None
    is_non_boardgame: bool = False
    is_manual: bool = True
    is_historical: bool = True

    payment_method: str = "card"
    payment_status: str = "paid"
    status: str = "PAID"

    players: List[InvoicePlayerEntry] = []
    cafe_items: List[InvoiceItemInput] = []
    game_service_items: List[InvoiceItemInput] = []

    discount_amount: float = Field(0.0, ge=0.0, description="تخفیف کلی روی فاکتور (تومان)")
    tax_enabled: bool = False
    tax_mode: Literal["percent", "fixed"] = "percent"
    tax_rate: Optional[float] = 0.0
    tax_amount: Optional[float] = 0.0
    tax_label: Optional[str] = "مالیات ارزش افزوده"

    deduct_inventory: bool = False
    notes: Optional[str] = None

class InvoiceUpdate(BaseModel):
    status: Optional[str] = None
    discount_amount: Optional[float] = None
    final_amount: Optional[float] = None
    payment_method: Optional[str] = None
    payment_status: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None
    checkout_time: Optional[datetime] = None
    is_manual: Optional[bool] = None
    is_historical: Optional[bool] = None
    table_id: Optional[int] = None
    boardgame_id: Optional[int] = None
    customer_id: Optional[int] = None

    # Tax Fields
    tax_enabled: Optional[bool] = None
    tax_mode: Optional[Literal["percent", "fixed"]] = None
    tax_rate: Optional[float] = None
    taxable_base: Optional[float] = None
    tax_amount: Optional[float] = None
    tax_label: Optional[str] = None

    cafe_items: Optional[List[InvoiceItemInput]] = None
    # New per-player boardgame entry array
    players: Optional[List[InvoicePlayerEntry]] = None
    # Extra boardgame services (game rental, service fee, Mafia, etc.)
    extra_game_services: Optional[List[InvoiceItemInput]] = None
    # Legacy aggregate fields preserved for backward compatibility
    player_numbers: Optional[int] = None
    game_duration_minutes: Optional[float] = None
    hourly_rate: Optional[float] = None
    game_service_items: Optional[List[InvoiceItemInput]] = None

class InvoiceVoidRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=255)
