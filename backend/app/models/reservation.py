import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Date
from sqlalchemy.orm import relationship
from app.core.database import Base

class Reservation(Base):
    __tablename__ = "reservations"

    id = Column(Integer, primary_key=True, index=True)
    customer_name = Column(String(100), nullable=False)
    customer_phone = Column(String(20), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="CASCADE"), nullable=False, index=True)
    boardgame_id = Column(Integer, ForeignKey("boardgames.id", ondelete="SET NULL"), nullable=True)
    
    number_of_people = Column(Integer, default=2, nullable=False)
    reservation_date = Column(Date, nullable=False, index=True)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    
    status = Column(String(30), default="Pending", nullable=False, index=True)  # Pending, Confirmed, Active, Completed, Cancelled, No-show
    notes = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    customer = relationship("Customer", back_populates="reservations")
    table = relationship("CafeTable", back_populates="reservations")
    boardgame = relationship("Boardgame", back_populates="reservations")
