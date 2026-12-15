import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float, Boolean, Text, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=False)

class GameSession(Base):
    __tablename__ = "game_sessions"

    id = Column(Integer, primary_key=True, index=True)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="CASCADE"), nullable=False, index=True)
    boardgame_id = Column(Integer, ForeignKey("boardgames.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    staff_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    number_of_players = Column(Integer, default=2, nullable=False)
    
    start_time = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    end_time = Column(DateTime, nullable=True)
    duration_minutes = Column(Float, nullable=True)
    
    status = Column(String(20), default="active", nullable=False, index=True)  # active, completed, cancelled
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    table = relationship("CafeTable", back_populates="sessions", foreign_keys=[table_id])
    boardgame = relationship("Boardgame", back_populates="sessions")
    customer = relationship("Customer", back_populates="sessions")
    staff = relationship("User", foreign_keys=[staff_user_id])
    checkout = relationship(
        "Checkout",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True
    )
    invoices = relationship("Invoice", back_populates="session")
    orders = relationship("Order", back_populates="session")
    
    segments = relationship(
        "GameSessionSegment",
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="GameSessionSegment.start_time"
    )
    participants = relationship(
        "SessionParticipant",
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SessionParticipant.join_time"
    )

    @property
    def invoice(self):
        """Returns primary non-deleted invoice if any."""
        for inv in self.invoices:
            if not inv.is_deleted:
                return inv
        return self.invoices[0] if self.invoices else None

    @property
    def players(self):
        """Backward compatibility alias for participants."""
        return self.participants


class GameSessionSegment(Base):
    __tablename__ = "game_session_segments"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    boardgame_id = Column(Integer, ForeignKey("boardgames.id", ondelete="CASCADE"), nullable=False, index=True)
    start_time = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    end_time = Column(DateTime, nullable=True)
    notes = Column(String(255), nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Relationships
    session = relationship("GameSession", back_populates="segments")
    boardgame = relationship("Boardgame")
    created_by = relationship("User", foreign_keys=[created_by_id])


class SessionParticipant(Base):
    __tablename__ = "session_participants"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(100), nullable=False, default="بازیکن")
    phone = Column(String(20), nullable=True)
    join_time = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    leave_time = Column(DateTime, nullable=True)
    status = Column(String(20), default="active", nullable=False)  # active, completed
    
    actual_minutes = Column(Float, default=0.0, nullable=False)
    billable_minutes = Column(Float, default=0.0, nullable=False)
    applied_hourly_rate = Column(MONEY, default=80000.0, nullable=False)
    price_at_time_of_invoice = Column(MONEY, nullable=True)
    total_charge = Column(MONEY, default=0.0, nullable=False)
    points_earned = Column(Integer, default=0, nullable=False)
    notes = Column(String(255), nullable=True)

    def __init__(self, **kwargs):
        if "price_at_time_of_invoice" not in kwargs or kwargs["price_at_time_of_invoice"] is None:
            if "applied_hourly_rate" in kwargs and kwargs["applied_hourly_rate"] is not None:
                kwargs["price_at_time_of_invoice"] = kwargs["applied_hourly_rate"]
        super().__init__(**kwargs)

    # Relationships
    session = relationship("GameSession", back_populates="participants")
    customer = relationship("Customer")
    order_items = relationship("OrderItem", back_populates="participant")

    @property
    def is_club_member(self) -> bool:
        if hasattr(self, "_is_club_member_override") and self._is_club_member_override is not None:
            return bool(self._is_club_member_override)
        if self.notes and "[MEMBER]" in self.notes:
            return True
        if self.notes and "[NON_MEMBER]" in self.notes:
            return False
        if self.customer_id and self.customer:
            return getattr(self.customer, 'is_club_member', True)
        return False

    @is_club_member.setter
    def is_club_member(self, val: bool):
        self._is_club_member_override = bool(val)
        base_notes = (self.notes or "").replace("[MEMBER]", "").replace("[NON_MEMBER]", "").strip()
        tag = "[MEMBER]" if val else "[NON_MEMBER]"
        self.notes = (f"{tag} {base_notes}".strip())[:250]

    # Backward compatibility properties with SessionPlayer
    @property
    def player_name(self):
        return self.name

    @player_name.setter
    def player_name(self, val):
        self.name = val

    @property
    def player_phone(self):
        return self.phone

    @player_phone.setter
    def player_phone(self, val):
        self.phone = val

    @property
    def joined_at(self):
        return self.join_time

    @joined_at.setter
    def joined_at(self, val):
        self.join_time = val

    @property
    def left_at(self):
        return self.leave_time

    @left_at.setter
    def left_at(self, val):
        self.leave_time = val

    @property
    def is_settled(self):
        return self.status == "completed"

    @is_settled.setter
    def is_settled(self, val):
        self.status = "completed" if val else "active"

    @property
    def settled_fee(self):
        return self.total_charge

    @settled_fee.setter
    def settled_fee(self, val):
        self.total_charge = val


SessionPlayer = SessionParticipant


class Checkout(Base):
    __tablename__ = "checkouts"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), unique=True, nullable=False)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="SET NULL"), nullable=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    checkout_time = Column(DateTime, nullable=True)
    duration_minutes = Column(Float, nullable=False)
    
    game_fee = Column(MONEY, default=0.0, nullable=False)
    orders_fee = Column(MONEY, default=0.0, nullable=False)
    total_amount = Column(MONEY, default=0.0, nullable=False)
    discount_amount = Column(MONEY, default=0.0, nullable=False)
    final_amount = Column(MONEY, default=0.0, nullable=False)
    points_earned = Column(Integer, default=0, nullable=False)
    
    is_manual = Column(Boolean, default=False, nullable=False)
    is_historical = Column(Boolean, default=False, nullable=False)
    payment_method = Column(String(50), default="card", nullable=False)  # card, cash, points
    staff_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    session = relationship("GameSession", back_populates="checkout")
    table = relationship("CafeTable")
    customer = relationship("Customer")
    staff = relationship("User")
