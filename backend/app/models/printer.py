import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from app.core.database import Base

class KitchenPrinter(Base):
    __tablename__ = "kitchen_printers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    ip_address = Column(String(100), nullable=True)
    port = Column(Integer, default=9100, nullable=False)
    connection_type = Column(String(30), default="network", nullable=False)  # "network" | "usb" | "browser"
    usb_vendor_id = Column(String(16), nullable=True)
    usb_product_id = Column(String(16), nullable=True)
    usb_device_path = Column(String(255), nullable=True)
    usb_interface = Column(Integer, default=0, nullable=False)
    usb_in_endpoint = Column(String(16), nullable=True)
    usb_out_endpoint = Column(String(16), nullable=True)
    os_printer_name = Column(String(255), nullable=True)
    paper_width = Column(String(20), default="80mm", nullable=False)        # "80mm" | "58mm"
    is_active = Column(Boolean, default=True, nullable=False)
    is_kitchen_selected = Column(Boolean, default=True, nullable=False)     # Whether it receives kitchen tickets
    is_invoice_selected = Column(Boolean, default=False, nullable=False)    # Whether it prints customer invoices
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    dispatches = relationship("KitchenTicketDispatch", back_populates="printer")


class KitchenTicket(Base):
    __tablename__ = "kitchen_tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_number = Column(String(50), unique=True, index=True, nullable=False)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="SET NULL"), nullable=True)
    table_name = Column(String(100), nullable=True)
    ticket_type = Column(String(30), default="change", nullable=False)  # "new", "change", "cancellation", "full_reprint"
    raw_content = Column(Text, nullable=False)
    items_json = Column(Text, nullable=False)  # JSON serialized array of item diffs
    status = Column(String(30), default="submitted", nullable=False)  # "pending", "submitted", "partial_failed", "failed", "printed"
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    dispatched_at = Column(DateTime, nullable=True)
    short_receipt_number = Column(String(24), nullable=True)
    recipient_name = Column(String(120), nullable=True)
    snapshot_json = Column(Text, nullable=True)
    per_printer_snapshots_json = Column(Text, nullable=True)  # printer_id -> immutable snapshot
    rendered_html = Column(Text, nullable=True)
    resend_count = Column(Integer, default=0, nullable=False)

    created_by = relationship("User")
    invoice = relationship("Invoice")
    order = relationship("Order")
    table = relationship("CafeTable")
    dispatches = relationship("KitchenTicketDispatch", back_populates="ticket", cascade="all, delete-orphan")


class KitchenTicketDispatch(Base):
    __tablename__ = "kitchen_ticket_dispatches"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("kitchen_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    printer_id = Column(Integer, ForeignKey("kitchen_printers.id", ondelete="SET NULL"), nullable=True)
    printer_name = Column(String(100), nullable=False)
    status = Column(String(30), nullable=False)  # "submitted", "acknowledged", "printed", "failed"
    error_message = Column(Text, nullable=True)
    attempt_count = Column(Integer, default=1, nullable=False)
    dispatched_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    ticket = relationship("KitchenTicket", back_populates="dispatches")
    printer = relationship("KitchenPrinter", back_populates="dispatches")
