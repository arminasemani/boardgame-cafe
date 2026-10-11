import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float, Text
from sqlalchemy.orm import relationship
from app.core.database import Base

class Boardgame(Base):
    __tablename__ = "boardgames"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    persian_name = Column(String(100), nullable=False, index=True)
    english_name = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    min_players = Column(Integer, default=2, nullable=False)
    max_players = Column(Integer, default=4, nullable=False)
    estimated_play_time = Column(Integer, default=45, nullable=False)  # in minutes
    category = Column(String(50), nullable=False, default="استراتژی")   # استراتژی, دورهمی, خانوادگی, کارتی, معمایی
    difficulty = Column(String(30), nullable=False, default="متوسط")    # آسان, متوسط, سخت, بسیار پیچیده
    shelf_position_id = Column(Integer, ForeignKey("shelf_positions.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(30), default="Available", nullable=False)   # Available, In Use, Reserved, Maintenance, Missing
    total_copies = Column(Integer, default=1, nullable=False)           # Physical copies in café inventory
    notes = Column(String(500), nullable=True)
    image_url = Column(String(255), nullable=True)
    qr_code_identifier = Column(String(50), unique=True, index=True, nullable=False)
    
    # Usage stats
    times_played = Column(Integer, default=0, nullable=False)
    total_play_minutes = Column(Float, default=0.0, nullable=False)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    shelf_position = relationship("ShelfPosition", back_populates="boardgame")
    sessions = relationship("GameSession", back_populates="boardgame")
    reservations = relationship("Reservation", back_populates="boardgame")
