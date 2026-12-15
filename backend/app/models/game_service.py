import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=False)


class GameServiceItem(Base):
    __tablename__ = "game_service_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    category = Column(String(50), default="رویداد و ایونت", nullable=False)  # رویداد و ایونت، مافیا، تورنمنت، آموزش
    description = Column(String(255), nullable=True)
    price = Column(MONEY, nullable=False, default=0.0)  # قیمت به تومان
    cafe_share_percent = Column(Float, nullable=False, default=100.0)  # سهم کافه (درصد)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    table_services = relationship("SessionGameService", back_populates="service_item")


class SessionGameService(Base):
    __tablename__ = "session_game_services"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("game_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="CASCADE"), nullable=True, index=True)
    game_service_id = Column(Integer, ForeignKey("game_service_items.id", ondelete="RESTRICT"), nullable=False, index=True)
    participant_id = Column(Integer, ForeignKey("session_participants.id", ondelete="SET NULL"), nullable=True, index=True)
    quantity = Column(Integer, default=1, nullable=False)
    unit_price = Column(MONEY, nullable=False)
    total_price = Column(MONEY, nullable=False)
    is_paid = Column(Boolean, default=False, nullable=False)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    service_item = relationship("GameServiceItem", back_populates="table_services")
    session = relationship("GameSession")
    participant = relationship("SessionParticipant")
