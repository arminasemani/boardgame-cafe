import datetime
from sqlalchemy import Boolean, Column, Integer, String, Float, DateTime, ForeignKey, true, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=False)

class TableGroup(Base):
    __tablename__ = "table_groups"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)  # e.g. "سالن اصلی", "طبقه بالا", "فضای باز"
    display_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    tables = relationship("CafeTable", back_populates="group")


class CafeTable(Base):
    __tablename__ = "cafe_tables"

    id = Column(Integer, primary_key=True, index=True)
    table_number = Column(Integer, unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=True)  # نام نمایشی میز (اختیاری): مثل "میز شاه‌نشین", "VIP"
    group_id = Column(Integer, ForeignKey("table_groups.id", ondelete="SET NULL"), nullable=True, index=True)
    capacity = Column(Integer, default=4, nullable=False)
    status = Column(String(30), default="Available", nullable=False, index=True)  # Available, Occupied, Reserved, Cleaning, Out of service
    custom_hourly_rate = Column(MONEY, nullable=True)  # نرخ ساعتی اختصاصی میز به تومان (خالی = نرخ پیش‌فرض سامانه)
    current_session_id = Column(Integer, nullable=True)
    non_boardgame_customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    notes = Column(String(255), nullable=True)
    is_real = Column(Boolean, default=True, nullable=False, server_default=true())
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    group = relationship("TableGroup", back_populates="tables")
    sessions = relationship("GameSession", back_populates="table", foreign_keys="GameSession.table_id")
    reservations = relationship("Reservation", back_populates="table")
    orders = relationship("Order", back_populates="table")
    non_boardgame_customer = relationship("Customer", foreign_keys=[non_boardgame_customer_id])

    @property
    def display_name(self) -> str:
        if self.name and self.name.strip():
            return self.name.strip()
        return f"میز {self.table_number}"
