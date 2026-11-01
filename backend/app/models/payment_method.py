import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from app.core.database import Base

class PaymentMethod(Base):
    __tablename__ = "payment_methods"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)  # e.g. "کارت‌خوان", "نقدی", "انتقال بانکی"
    code = Column(String(50), unique=True, index=True, nullable=False)  # e.g. "card", "cash", "bank_transfer"
    description = Column(String(255), nullable=True)
    pos_port = Column(String(100), nullable=True)  # e.g. "192.168.1.100:9100"
    display_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
