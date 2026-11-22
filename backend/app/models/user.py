import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False)
    role = Column(String(20), default="staff", nullable=False)  # admin, manager, staff, salon
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    employee = relationship("Employee", foreign_keys="Employee.user_id", back_populates="user", uselist=False)
    audit_logs = relationship("AuditLog", back_populates="user")
    boardgame_links = relationship(
        "BoardgamePersonnel",
        back_populates="user",
        cascade="all, delete-orphan"
    )

    @property
    def teachable_boardgames(self):
        return [link.boardgame for link in (self.boardgame_links or []) if link.boardgame]
