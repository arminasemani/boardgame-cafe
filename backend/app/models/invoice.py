import datetime
import json
from typing import List, Dict, Any
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float, Boolean, Text, Index, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

# Exact 2-decimal money columns (stored as NUMERIC in the DB, returned as float
# in Python to keep the existing arithmetic behavior). L1.
MONEY = Numeric(14, 2, asdecimal=False)

class Invoice(Base):
    __tablename__ = "invoices"

    # Composite index covering the invoices report query
    # (date range + soft-delete/void filters + payment status).
    __table_args__ = (
        Index("ix_invoices_report", "created_at", "is_deleted", "is_voided", "payment_status"),
    )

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

    subtotal = Column(MONEY, default=0.0, nullable=False)
    game_service_fee = Column(MONEY, default=0.0, nullable=False)
    orders_fee = Column(MONEY, default=0.0, nullable=False)
    discount_amount = Column(MONEY, default=0.0, nullable=False)
    discount_target = Column(String(30), default="invoice", nullable=True)
    discount_type = Column(String(20), default="fixed", nullable=True)
    discount_value = Column(MONEY, default=0.0, nullable=False)
    custom_discount_amount = Column(MONEY, default=0.0, nullable=False)
    membership_discount_amount = Column(MONEY, default=0.0, nullable=False)
    discount_breakdown_json = Column(Text, nullable=True)
    final_amount = Column(MONEY, default=0.0, nullable=False)
    points_earned = Column(Integer, default=0, nullable=False)

    # Tax Fields
    tax_enabled = Column(Boolean, default=False, nullable=False)
    tax_rate = Column(Float, default=0.0, nullable=False)
    taxable_base = Column(MONEY, default=0.0, nullable=False)
    tax_amount = Column(MONEY, default=0.0, nullable=False)
    tax_label = Column(String(50), nullable=True)

    # Historical / Manual Invoice Fields
    is_manual = Column(Boolean, default=False, nullable=False, index=True)
    is_historical = Column(Boolean, default=False, nullable=False, index=True)
    # Canonical café-only flag. True means the invoice has no boardgame activity:
    # its café sales are excluded from the boardgame team share and its game fee
    # must be zero. Never derive this from session_id / notes at read time.
    is_non_boardgame = Column(Boolean, default=False, nullable=False, index=True)
    checkout_time = Column(DateTime, nullable=True)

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
        if self.is_non_boardgame:
            return None
        if self.session and self.session.boardgame_id:
            return self.session.boardgame_id
        return None

    @property
    def boardgame_name(self):
        if self.is_non_boardgame:
            return ""
        if self.session and self.session.boardgame:
            return self.session.boardgame.persian_name or self.session.boardgame.name or ""
        return ""

    @property
    def players(self) -> List[Dict[str, Any]]:
        """
        Returns the structured per-player boardgame entry array:
        [{ name, customer_id, phone, membershipStatus, membershipId, duration, durationUnit, hourlyRate, price_at_time_of_invoice, discountType, discount, finalAmount }]
        - First checks if a structured players JSON array is stored in game_service InvoiceItem.notes.
        - Otherwise synthesizes player entries from legacy game_service InvoiceItems or SessionParticipants
          to preserve 100% backward compatibility with older invoices.
        """
        gs_items = [it for it in (self.items or []) if it.item_type == "game_service"]
        for it in gs_items:
            if it.notes:
                raw = it.notes.strip()
                if raw.startswith("{") or raw.startswith("["):
                    try:
                        parsed = json.loads(raw)
                        if isinstance(parsed, dict) and isinstance(parsed.get("players"), list):
                            return parsed["players"]
                        if isinstance(parsed, list):
                            return parsed
                    except Exception:
                        pass

        # Backward compatibility: build player rows from legacy game_service items (excluding extra service items)
        legacy_gs = [
            it for it in gs_items
            if not (it.notes and ("[EXTRA_SERVICE]" in it.notes or '"extra_service"' in it.notes))
        ]
        if legacy_gs:
            legacy_players: List[Dict[str, Any]] = []
            for idx, it in enumerate(legacy_gs):
                part = it.participant
                is_member = bool(part and (getattr(part, "is_club_member", False) or getattr(part, "customer_id", None)))
                mem_id = ""
                if part and getattr(part, "customer", None) and getattr(part.customer, "phone", None):
                    mem_id = str(part.customer.phone)
                dur_min = float(it.actual_minutes or it.billable_minutes or (self.session.duration_minutes if self.session else 60.0) or 60.0)
                rate = float(it.price_at_time_of_invoice or it.unit_price or 80000.0)
                final_amt = float(it.total_price or 0.0)
                clean_name = (part.name if part and part.name else None) or (
                    it.title.replace("سرویس بازی", "").replace("ورودی بردگیم", "").strip(" ()-")
                    if it.title else ""
                ) or f"بازیکن {idx + 1}"
                legacy_players.append({
                    "name": clean_name,
                    "customer_id": part.customer_id if part else None,
                    "phone": part.phone if part else mem_id,
                    "membershipStatus": "member" if is_member else "non_member",
                    "membershipId": mem_id,
                    "duration": dur_min,
                    "durationUnit": "minutes",
                    "hourlyRate": rate,
                    "price_at_time_of_invoice": rate,
                    "discountType": "fixed",
                    "discount": 0.0,
                    "finalAmount": final_amt,
                })
            return legacy_players

        # Secondary fallback if session participants exist on a boardgame invoice
        if self.session and self.session.participants and not self.is_non_boardgame:
            sess_players: List[Dict[str, Any]] = []
            for idx, p in enumerate(self.session.participants):
                if p.status == "cancelled":
                    continue
                is_member = bool(getattr(p, "is_club_member", False) or getattr(p, "customer_id", None))
                dur_min = float(p.actual_minutes or p.billable_minutes or self.session.duration_minutes or 60.0)
                rate = float(getattr(p, "price_at_time_of_invoice", None) or p.applied_hourly_rate or 80000.0)
                final_amt = float(p.total_charge or 0.0)
                sess_players.append({
                    "name": p.name or f"بازیکن {idx + 1}",
                    "customer_id": p.customer_id,
                    "phone": p.phone,
                    "membershipStatus": "member" if is_member else "non_member",
                    "membershipId": str(p.customer.phone) if getattr(p, "customer", None) and getattr(p.customer, "phone", None) else (p.phone or ""),
                    "duration": dur_min,
                    "durationUnit": "minutes",
                    "hourlyRate": rate,
                    "price_at_time_of_invoice": rate,
                    "discountType": "fixed",
                    "discount": 0.0,
                    "finalAmount": final_amt,
                })
            return sess_players

        return []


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
    unit_price = Column(MONEY, default=0.0, nullable=False)
    price_at_time_of_invoice = Column(MONEY, nullable=True)
    total_price = Column(MONEY, default=0.0, nullable=False)

    actual_minutes = Column(Float, nullable=True)
    billable_minutes = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)

    def __init__(self, **kwargs):
        if "price_at_time_of_invoice" not in kwargs or kwargs["price_at_time_of_invoice"] is None:
            if "unit_price" in kwargs and kwargs["unit_price"] is not None:
                kwargs["price_at_time_of_invoice"] = kwargs["unit_price"]
        super().__init__(**kwargs)

    @property
    def unit_price_at_purchase(self):
        return self.price_at_time_of_invoice if self.price_at_time_of_invoice is not None else self.unit_price

    @unit_price_at_purchase.setter
    def unit_price_at_purchase(self, val):
        self.unit_price = val
        self.price_at_time_of_invoice = val

    # Relationships
    invoice = relationship("Invoice", back_populates="items")
    participant = relationship("SessionParticipant")
    product = relationship("Product")
    order_item = relationship("OrderItem")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(MONEY, nullable=False)
    payment_method = Column(String(50), default="card", nullable=False)
    status = Column(String(30), default="success", nullable=False)
    reference_code = Column(String(100), nullable=True)
    notes = Column(String(255), nullable=True)
    staff_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    invoice = relationship("Invoice", back_populates="payments")
    staff = relationship("User")
