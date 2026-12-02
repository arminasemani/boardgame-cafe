"""
Staff Accounts (`حساب پرسنلی`) API:
- Every employee in Personnel/Shifts automatically has a staff account & immutable ledger.
- `admin` (مدیرکل) and `manager` (مدیرکافه) can view balances & transaction histories.
- ONLY `admin` (مدیرکل) can edit/adjust staff-account balances, and every edit creates
  an immutable, audited adjustment transaction (old value, new value, difference, reason, actor, timestamp).
"""
import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin, require_manager_or_admin
from app.models.employee import Employee
from app.models.invoice import Invoice
from app.models.staff_account import StaffAccountTransaction
from app.models.user import User
from app.services.audit_service import log_action

router = APIRouter()


class StaffAccountSummaryOut(BaseModel):
    employee_id: int
    name: str
    phone: str
    role: str
    is_active: bool
    account_balance: float
    transactions_count: int = 0
    last_transaction_at: Optional[datetime.datetime] = None


class StaffAccountTransactionOut(BaseModel):
    id: int
    employee_id: int
    employee_name: Optional[str] = None
    invoice_id: Optional[int] = None
    invoice_number: Optional[str] = None
    amount: float
    old_balance: float
    new_balance: float
    difference: float
    balance_after: float
    transaction_type: str
    source: str
    reason: Optional[str] = None
    actor_user_id: Optional[int] = None
    actor_username: str
    created_at: datetime.datetime

    class Config:
        from_attributes = True
        orm_mode = True


class StaffAccountAdjustRequest(BaseModel):
    new_balance: Optional[float] = None
    difference: Optional[float] = None
    reason: str = Field(..., min_length=2, max_length=500, description="دلیل تغییر مانده حساب پرسنلی الزامی است")


@router.get("", response_model=List[StaffAccountSummaryOut])
def list_staff_accounts(
    include_inactive: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
):
    query = db.query(Employee).filter(Employee.is_deleted == False)
    if not include_inactive:
        query = query.filter(Employee.is_active == True)
    employees = query.order_by(Employee.name.asc()).all()

    results: List[StaffAccountSummaryOut] = []
    for emp in employees:
        txs = (
            db.query(StaffAccountTransaction)
            .filter(StaffAccountTransaction.employee_id == emp.id)
            .order_by(desc(StaffAccountTransaction.created_at), desc(StaffAccountTransaction.id))
            .all()
        )
        results.append(
            StaffAccountSummaryOut(
                employee_id=emp.id,
                name=emp.name,
                phone=emp.phone,
                role=emp.role,
                is_active=bool(emp.is_active),
                account_balance=round(float(getattr(emp, "account_balance", 0.0) or 0.0), 2),
                transactions_count=len(txs),
                last_transaction_at=txs[0].created_at if txs else None,
            )
        )
    return results


@router.get("/{employee_id}/transactions", response_model=List[StaffAccountTransactionOut])
def list_staff_account_transactions(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
):
    emp = db.query(Employee).filter(Employee.id == employee_id, Employee.is_deleted == False).first()
    if not emp:
        raise HTTPException(status_code=404, detail="پرسنل یافت نشد")

    txs = (
        db.query(StaffAccountTransaction)
        .filter(StaffAccountTransaction.employee_id == emp.id)
        .order_by(desc(StaffAccountTransaction.created_at), desc(StaffAccountTransaction.id))
        .all()
    )
    out: List[StaffAccountTransactionOut] = []
    for tx in txs:
        inv_num = None
        if tx.invoice_id:
            inv = db.query(Invoice).filter(Invoice.id == tx.invoice_id).first()
            inv_num = inv.invoice_number if inv else None
        out.append(
            StaffAccountTransactionOut(
                id=tx.id,
                employee_id=tx.employee_id,
                employee_name=emp.name,
                invoice_id=tx.invoice_id,
                invoice_number=inv_num,
                amount=float(tx.amount),
                old_balance=float(tx.old_balance),
                new_balance=float(tx.new_balance),
                difference=float(tx.difference),
                balance_after=float(tx.balance_after),
                transaction_type=tx.transaction_type,
                source=tx.source,
                reason=tx.reason,
                actor_user_id=tx.actor_user_id,
                actor_username=tx.actor_username,
                created_at=tx.created_at,
            )
        )
    return out


@router.post("/{employee_id}/adjust", response_model=StaffAccountTransactionOut)
def adjust_staff_account_balance(
    employee_id: int,
    payload: StaffAccountAdjustRequest,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_admin),
):
    """
    ONLY `admin` (مدیرکل) may edit/adjust a staff account balance.
    Creates an immutable adjustment record without mutating or deleting prior transactions.
    """
    clean_reason = (payload.reason or "").strip()
    if len(clean_reason) < 2:
        raise HTTPException(status_code=400, detail="ثبت دلیل تغییر مانده حساب پرسنلی الزامی است")

    if payload.new_balance is None and payload.difference is None:
        raise HTTPException(status_code=400, detail="مبلغ جدید یا مبلغ تغییر باید مشخص شود")

    emp = (
        db.query(Employee)
        .filter(Employee.id == employee_id, Employee.is_deleted == False)
        .with_for_update()
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="پرسنل یافت نشد")

    old_bal = round(float(getattr(emp, "account_balance", 0.0) or 0.0), 2)
    if payload.new_balance is not None:
        new_bal = round(float(payload.new_balance), 2)
        diff = round(new_bal - old_bal, 2)
    else:
        diff = round(float(payload.difference or 0.0), 2)
        new_bal = round(old_bal + diff, 2)

    if abs(diff) < 1e-6:
        raise HTTPException(status_code=400, detail="مبلغ جدید با مانده فعلی برابر است و تغییری ثبت نشد")

    now = datetime.datetime.utcnow()
    emp.account_balance = new_bal

    tx = StaffAccountTransaction(
        employee_id=emp.id,
        invoice_id=None,
        amount=diff,
        old_balance=old_bal,
        new_balance=new_bal,
        difference=diff,
        balance_after=new_bal,
        transaction_type="adjustment",
        source="manual_adjustment",
        reason=clean_reason,
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        idempotency_key=None,
        created_at=now,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)

    log_action(
        db,
        username=admin_user.username,
        action="ADJUST_STAFF_ACCOUNT",
        entity="Employee",
        entity_id=str(emp.id),
        details=(
            f"تعدیل حساب پرسنلی «{emp.name}»: از {int(old_bal):,} به {int(new_bal):,} تومان "
            f"(تغییر: {'+' if diff > 0 else ''}{int(diff):,}) | دلیل: {clean_reason}"
        ),
        user_id=admin_user.id,
    )

    return StaffAccountTransactionOut(
        id=tx.id,
        employee_id=tx.employee_id,
        employee_name=emp.name,
        invoice_id=None,
        invoice_number=None,
        amount=float(tx.amount),
        old_balance=float(tx.old_balance),
        new_balance=float(tx.new_balance),
        difference=float(tx.difference),
        balance_after=float(tx.balance_after),
        transaction_type=tx.transaction_type,
        source=tx.source,
        reason=tx.reason,
        actor_user_id=tx.actor_user_id,
        actor_username=tx.actor_username,
        created_at=tx.created_at,
    )
