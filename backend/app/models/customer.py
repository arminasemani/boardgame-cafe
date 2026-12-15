import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Float, Text, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=False)

class MembershipLevel(Base):
    __tablename__ = "membership_levels"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)  # Bronze, Silver, Gold, Platinum or custom name
    persian_name = Column(String(50), nullable=False)        # برنزی, نقره‌ای, طلایی, یا نام دلخواه
    tier_type = Column(String(30), default="points", nullable=False)  # "points" | "attendance" | "purchase"
    min_points = Column(Integer, nullable=False, default=0)
    min_visits = Column(Integer, nullable=False, default=0)  # حداقل تعداد حضور برای سطوح حضور محور
    visit_period = Column(String(20), nullable=True, default="month")  # "week" | "month"
    min_spend = Column(MONEY, nullable=False, default=0.0)  # حداقل مبلغ خرید یا هزینه خرید اشتراک به تومان
    discount_percent = Column(Float, nullable=False, default=0.0)
    description = Column(Text, nullable=True)               # توضیحات کامل سطح و شرایط احراز
    benefits = Column(Text, nullable=True)                  # مزایا و امکانات به صورت متن یا لیست
    perk_description = Column(String(255), nullable=True)   # برای سازگاری با کدهای قبلی
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    customers = relationship("Customer", back_populates="membership_level")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    phone = Column(String(20), unique=True, index=True, nullable=True)
    is_club_member = Column(Boolean, default=True, nullable=False)  # True = Club Member, False = Non-member/Guest
    registration_date = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    membership_level_id = Column(Integer, ForeignKey("membership_levels.id", ondelete="SET NULL"), nullable=True)
    paid_membership_expires_at = Column(DateTime, nullable=True)
    points = Column(Integer, default=0, nullable=False)
    notes = Column(String(500), nullable=True)

    # Aggregated stats (auto-updated)
    total_visits = Column(Integer, default=0, nullable=False)
    total_game_hours = Column(Float, default=0.0, nullable=False)
    total_spending = Column(MONEY, default=0.0, nullable=False)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    membership_level = relationship("MembershipLevel", back_populates="customers")
    points_transactions = relationship("CustomerPointsTransaction", back_populates="customer", cascade="all, delete-orphan")
    visits = relationship("CustomerVisit", back_populates="customer", cascade="all, delete-orphan")
    sessions = relationship("GameSession", back_populates="customer")
    reservations = relationship("Reservation", back_populates="customer")
    orders = relationship("Order", back_populates="customer")


class CustomerPointsTransaction(Base):
    __tablename__ = "customer_points_transactions"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    points_change = Column(Integer, nullable=False)  # positive for earn, negative for spend
    reason = Column(String(255), nullable=False)
    session_id = Column(Integer, nullable=True)
    order_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    customer = relationship("Customer", back_populates="points_transactions")


class CustomerVisit(Base):
    __tablename__ = "customer_visits"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    arrival_time = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    departure_time = Column(DateTime, nullable=True)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="SET NULL"), nullable=True)
    number_of_people = Column(Integer, default=1, nullable=False)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    customer = relationship("Customer", back_populates="visits")
    table = relationship("CafeTable")
