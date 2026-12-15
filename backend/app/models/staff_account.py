import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float, Text, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=False)


class StaffAccountTransaction(Base):
    """
    Immutable financial ledger for employee staff accounts (`حساب پرسنلی`).
    Never mutated or overwritten in place; every balance change or edit
    creates a new immutable transaction record with actor, timestamp, and reason.
    """
    __tablename__ = "staff_account_transactions"

    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)

    # Positive amount = charge added to staff account; negative amount = repayment / downward adjustment
    amount = Column(MONEY, nullable=False)
    old_balance = Column(MONEY, nullable=False, default=0.0)
    new_balance = Column(MONEY, nullable=False, default=0.0)
    difference = Column(MONEY, nullable=False, default=0.0)
    balance_after = Column(MONEY, nullable=False, default=0.0)

    # settlement_charge, adjustment, repayment
    transaction_type = Column(String(40), nullable=False, default="settlement_charge", index=True)
    # table_settlement, non_boardgame_settlement, manual_adjustment, repayment
    source = Column(String(60), nullable=False, default="table_settlement")
    reason = Column(Text, nullable=True)

    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(100), nullable=False, default="system")

    # Prevents duplicate posting on retry or concurrent settlement
    idempotency_key = Column(String(120), unique=True, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)

    employee = relationship("Employee", back_populates="staff_transactions")
    invoice = relationship("Invoice")
    actor = relationship("User", foreign_keys=[actor_user_id])
