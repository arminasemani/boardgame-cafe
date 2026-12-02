from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class ProductPrinterSummary(BaseModel):
    id: int
    name: str
    connection_type: str = "network"
    is_active: bool = True


class ProductBase(BaseModel):
    name: str = Field(..., max_length=100)
    persian_name: str = Field(..., max_length=100)
    category: str = "Drinks"
    price: float = Field(..., ge=0)
    is_available: bool = True
    description: Optional[str] = None
    image_url: Optional[str] = None


class ProductCreate(ProductBase):
    printer_ids: Optional[List[int]] = None


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    persian_name: Optional[str] = None
    category: Optional[str] = None
    price: Optional[float] = Field(None, ge=0)
    is_available: Optional[bool] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    printer_ids: Optional[List[int]] = None


class ProductOut(ProductBase):
    id: int
    has_custom_printers: bool = False
    printer_ids: List[int] = []
    printers: List[ProductPrinterSummary] = []
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True


class OrderItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(default=1, ge=1)
    participant_id: Optional[int] = None
    is_shared: bool = False
    unit_price: Optional[float] = None
    notes: Optional[str] = Field(default=None, max_length=250)


class OrderItemUpdate(BaseModel):
    quantity: int = Field(..., ge=0)
    participant_id: Optional[int] = None
    is_shared: Optional[bool] = None
    notes: Optional[str] = Field(default=None, max_length=250)


class OrderItemOut(BaseModel):
    id: int
    product_id: int
    participant_id: Optional[int] = None
    quantity: int
    unit_price: float
    total_price: float
    is_shared: bool = False
    is_paid: bool = False
    notes: Optional[str] = None
    version: int = 1
    product: Optional[ProductOut] = None

    class Config:
        from_attributes = True
        orm_mode = True


class OrderCreate(BaseModel):
    table_id: int = Field(..., description="شناسه میز اجباری است")
    session_id: Optional[int] = None
    customer_id: Optional[int] = None
    items: List[OrderItemCreate]
    notes: Optional[str] = None


class OrderOut(BaseModel):
    id: int
    customer_id: Optional[int] = None
    table_id: Optional[int] = None
    session_id: Optional[int] = None
    staff_user_id: Optional[int] = None
    status: str
    payment_status: str
    total_price: float
    notes: Optional[str] = None
    created_at: datetime
    items: List[OrderItemOut] = []

    class Config:
        from_attributes = True
        orm_mode = True
