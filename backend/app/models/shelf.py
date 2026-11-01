import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from app.core.database import Base

class Shelf(Base):
    __tablename__ = "shelves"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)  # e.g., "قفسه A" or "Shelf A"
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    positions = relationship(
        "ShelfPosition",
        back_populates="shelf",
        cascade="all, delete-orphan",
        order_by="ShelfPosition.level.asc(), ShelfPosition.position.asc()"
    )


class ShelfPosition(Base):
    __tablename__ = "shelf_positions"

    id = Column(Integer, primary_key=True, index=True)
    shelf_id = Column(Integer, ForeignKey("shelves.id", ondelete="CASCADE"), nullable=False, index=True)
    level = Column(Integer, nullable=False)        # 1, 2, 3
    position = Column(Integer, nullable=False)     # 1, 2, 3, 4, 5
    label = Column(String(100), nullable=False)    # e.g., "قفسه A ← طبقه ۲ ← جایگاه ۵"
    is_occupied = Column(Boolean, default=False, nullable=False)

    __table_args__ = (
        UniqueConstraint('shelf_id', 'level', 'position', name='_shelf_level_position_uc'),
    )

    shelf = relationship("Shelf", back_populates="positions")
    boardgame = relationship("Boardgame", back_populates="shelf_position", uselist=False)
