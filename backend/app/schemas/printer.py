from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

class KitchenPrinterBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    ip_address: Optional[str] = None
    port: int = Field(default=9100, ge=1, le=65535)
    connection_type: str = Field(default="network")  # "network" | "usb" | "browser"
    usb_vendor_id: Optional[str] = None
    usb_product_id: Optional[str] = None
    usb_device_path: Optional[str] = None
    usb_interface: int = 0
    usb_in_endpoint: Optional[str] = None
    usb_out_endpoint: Optional[str] = None
    os_printer_name: Optional[str] = None
    paper_width: str = Field(default="80mm")         # "80mm" | "58mm"
    is_active: bool = True
    is_kitchen_selected: bool = True
    is_invoice_selected: bool = False
    notes: Optional[str] = None

class KitchenPrinterCreate(KitchenPrinterBase):
    pass

class KitchenPrinterUpdate(BaseModel):
    name: Optional[str] = None
    ip_address: Optional[str] = None
    port: Optional[int] = Field(None, ge=1, le=65535)
    connection_type: Optional[str] = None
    usb_vendor_id: Optional[str] = None
    usb_product_id: Optional[str] = None
    usb_device_path: Optional[str] = None
    usb_interface: Optional[int] = None
    usb_in_endpoint: Optional[str] = None
    usb_out_endpoint: Optional[str] = None
    os_printer_name: Optional[str] = None
    paper_width: Optional[str] = None
    is_active: Optional[bool] = None
    is_kitchen_selected: Optional[bool] = None
    is_invoice_selected: Optional[bool] = None
    notes: Optional[str] = None

class KitchenPrinterOut(KitchenPrinterBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True

class KitchenTicketItemDiff(BaseModel):
    product_id: Optional[int] = None
    title: str
    old_quantity: float = 0.0
    new_quantity: float = 0.0
    delta: float = 0.0
    change_type: str  # "added", "increased", "decreased", "cancelled"

class KitchenTicketDispatchOut(BaseModel):
    id: int
    ticket_id: int
    printer_id: Optional[int] = None
    printer_name: str
    status: str
    error_message: Optional[str] = None
    attempt_count: int
    dispatched_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True

class KitchenTicketOut(BaseModel):
    id: int
    ticket_number: str
    invoice_id: Optional[int] = None
    order_id: Optional[int] = None
    table_id: Optional[int] = None
    table_name: Optional[str] = None
    ticket_type: str
    raw_content: str
    items_json: str
    status: str
    created_by_id: Optional[int] = None
    created_at: datetime
    dispatched_at: Optional[datetime] = None
    short_receipt_number: Optional[str] = None
    recipient_name: Optional[str] = None
    snapshot_json: Optional[str] = None
    rendered_html: Optional[str] = None
    resend_count: int = 0
    dispatches: List[KitchenTicketDispatchOut] = []

    class Config:
        from_attributes = True
        orm_mode = True

class KitchenDispatchResponse(BaseModel):
    ticket: KitchenTicketOut
    printers_attempted: int
    printers_succeeded: int
    printers_failed: int
    message: str
    browser_print_required: bool = False
    browser_ticket_content: Optional[str] = None
