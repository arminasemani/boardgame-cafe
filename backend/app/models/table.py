import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base

class CafeTable(Base):
    __tablename__ = "cafe_tables"

    id = Column(Integer, primary_key=True, index=True)
    table_number = Column(Integer, unique=True, index=True, nullable=False)
    capacity = Column(Integer, default=4, nullable=False)
    status = Column(String(30), default="Available", nullable=False)  # Available, Occupied, Reserved, Cleaning, Out of service
    custom_hourly_rate = Column(Float, nullable=True)  # نرخ ساعتی اختصاصی میز به تومان (خالی = نرخ پیش‌فرض سامانه)
    current_session_id = Column(Integer, nullable=True)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    sessions = relationship("GameSession", back_populates="table", foreign_keys="GameSession.table_id")
    reservations = relationship("Reservation", back_populates="table")
    orders = relationship("Order", back_populates="table")
