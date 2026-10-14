import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float, Boolean, Text
from sqlalchemy.orm import relationship
from app.core.database import Base

class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    invoice_number = Column(String(50), unique=True, index=True, nullable=False)
    session_id = Column(Integer, ForeignKey("game_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="SET NULL"), nullable=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    participant_id = Column(Integer, ForeignKey("session_participants.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    status = Column(String(30), default="OPEN", nullable=False, index=True)  # DRAFT, OPEN, PAID, PARTIALLY_PAID, VOID, CANCELLED
    payment_status = Column(String(30), default="unpaid", nullable=False, index=True)  # paid, unpaid, voided, cancelled
    payment_method = Column(String(50), default="card", nullable=False)  # card, cash, points

    subtotal = Column(Float, default=0.0, nullable=False)
    game_service_fee = Column(Float, default=0.0, nullable=False)
    orders_fee = Column(Float, default=0.0, nullable=False)
    discount_amount = Column(Float, default=0.0, nullable=False)
    final_amount = Column(Float, default=0.0, nullable=False)
    points_earned = Column(Integer, default=0, nullable=False)

    # Tax Fields
    tax_enabled = Column(Boolean, default=False, nullable=False)
    tax_rate = Column(Float, default=0.0, nullable=False)
    taxable_base = Column(Float, default=0.0, nullable=False)
    tax_amount = Column(Float, default=0.0, nullable=False)
    tax_label = Column(String(50), nullable=True)

    is_voided = Column(Boolean, default=False, nullable=False, index=True)
    voided_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    voided_at = Column(DateTime, nullable=True)
    void_reason = Column(String(255), nullable=True)

    is_deleted = Column(Boolean, default=False, nullable=False)
    deleted_at = Column(DateTime, nullable=True)

    notes = Column(Text, nullable=True)
    last_dispatched_kitchen_items = Column(Text, nullable=True)  # JSON snapshot of last kitchen dispatch
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    session = relationship("GameSession", back_populates="invoices")
    table = relationship("CafeTable")
    customer = relationship("Customer")
    participant = relationship("SessionParticipant")
    created_by = relationship("User", foreign_keys=[created_by_id])
    voided_by = relationship("User", foreign_keys=[voided_by_id])
    items = relationship("InvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="invoice", cascade="all, delete-orphan")

    @property
    def boardgame_id(self):
        if self.session and self.session.boardgame_id:
            return self.session.boardgame_id
        return None

    @property
    def boardgame_name(self):
        if self.session and self.session.boardgame:
            return self.session.boardgame.persian_name or self.session.boardgame.name or ""
        return ""

    @property
    def is_non_boardgame(self) -> bool:
        if self.session_id is None:
            return True
        if self.notes and ("غیر بردگیم" in self.notes or "non_boardgame" in self.notes):
            return True
        return False


class InvoiceItem(Base):
    __tablename__ = "invoice_items"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    item_type = Column(String(30), default="game_service", nullable=False)  # game_service, product
    participant_id = Column(Integer, ForeignKey("session_participants.id", ondelete="SET NULL"), nullable=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    order_item_id = Column(Integer, ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True, index=True)

    title = Column(String(150), nullable=False)
    quantity = Column(Float, default=1.0, nullable=False)
    unit_price = Column(Float, default=0.0, nullable=False)
    total_price = Column(Float, default=0.0, nullable=False)

    actual_minutes = Column(Float, nullable=True)
    billable_minutes = Column(Float, nullable=True)
    notes = Column(String(255), nullable=True)

    @property
    def unit_price_at_purchase(self):
        return self.unit_price

    @unit_price_at_purchase.setter
    def unit_price_at_purchase(self, val):
        self.unit_price = val

    # Relationships
    invoice = relationship("Invoice", back_populates="items")
    participant = relationship("SessionParticipant")
    product = relationship("Product")
    order_item = relationship("OrderItem")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Float, nullable=False)
    payment_method = Column(String(50), default="card", nullable=False)
    status = Column(String(30), default="success", nullable=False)
    reference_code = Column(String(100), nullable=True)
    staff_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    invoice = relationship("Invoice", back_populates="payments")
    staff = relationship("User")
