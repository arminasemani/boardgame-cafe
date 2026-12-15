import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Float, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=False)

class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(20), unique=True, index=True, nullable=False)
    username = Column(String(50), nullable=True)
    role = Column(String(20), default="staff", nullable=False)  # admin, manager, staff, salon
    is_active = Column(Boolean, default=True, nullable=False)
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    hire_date = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    account_balance = Column(MONEY, default=0.0, nullable=False)
    notes = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    user = relationship("User", foreign_keys=[user_id], back_populates="employee")
    deleted_by = relationship("User", foreign_keys=[deleted_by_id])
    shifts = relationship("EmployeeShift", back_populates="employee", cascade="all, delete-orphan")
    staff_transactions = relationship("StaffAccountTransaction", back_populates="employee", cascade="all, delete-orphan")
    boardgame_links = relationship(
        "BoardgamePersonnel",
        back_populates="employee",
        cascade="all, delete-orphan"
    )


class EmployeeShift(Base):
    __tablename__ = "employee_shifts"

    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    start_time = Column(DateTime, nullable=False, default=datetime.datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    duration_minutes = Column(Float, nullable=True)
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    employee = relationship("Employee", back_populates="shifts")
