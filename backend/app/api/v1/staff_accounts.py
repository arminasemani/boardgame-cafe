"""
Staff Accounts (`حساب پرسنلی`) API:
- Every employee in Personnel/Shifts automatically has a staff account & immutable ledger.
- `admin` (مدیرکل) and `manager` (مدیرکافه) can view balances & transaction histories.
- ONLY `admin` (مدیرکل) can edit/adjust staff-account balances, and every edit creates
  an immutable, audited adjustment transaction (old value, new value, difference, reason, actor, timestamp).
"""
import datetime
from typing import Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin, require_manager_or_admin
from app.core.jalali import format_date_shamsi, parse_jalali_or_gregorian_date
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


class StaffAccountReportInvoiceOut(BaseModel):
    id: int
    invoice_number: str
    created_at: datetime.datetime
    final_amount: float
    subtotal: float = 0.0
    game_service_fee: float = 0.0
    orders_fee: float = 0.0
    discount_amount: float = 0.0
    tax_amount: float = 0.0
    status: str
    payment_status: str
    payment_method: str
    table_number: Optional[int] = None
    boardgame_name: Optional[str] = None
    customer_name: Optional[str] = None
    notes: Optional[str] = None


class StaffAccountActivityOut(StaffAccountTransactionOut):
    # True when the ledger row is an audited balance edit (`adjustment`) rather than a settlement charge
    is_edit: bool = False


class StaffAccountReportSummaryOut(BaseModel):
    invoices_count: int = 0
    invoices_total: float = 0.0
    settlements_total: float = 0.0
    adjustments_count: int = 0
    adjustments_total: float = 0.0
    activities_count: int = 0
    opening_balance: float = 0.0
    closing_balance: float = 0.0
    net_change: float = 0.0
    current_balance: float = 0.0


class StaffAccountReportOut(BaseModel):
    employee: StaffAccountSummaryOut
    start_date_jalali: Optional[str] = None
    end_date_jalali: Optional[str] = None
    start_date_gregorian: Optional[str] = None
    end_date_gregorian: Optional[str] = None
    invoices: List[StaffAccountReportInvoiceOut] = []
    activities: List[StaffAccountActivityOut] = []
    summary: StaffAccountReportSummaryOut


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


def _parse_report_date(raw: Optional[str]) -> Optional[datetime.date]:
    if not raw:
        return None
    try:
        parsed = parse_jalali_or_gregorian_date(raw)
    except (ValueError, TypeError):
        parsed = None
    if parsed is None:
        raise HTTPException(status_code=400, detail=f"فرمت تاریخ نامعتبر است: {raw}")
    return parsed


def _serialize_activity(
    tx: StaffAccountTransaction,
    employee_name: Optional[str],
    invoice_map: Dict[int, Invoice],
) -> StaffAccountActivityOut:
    inv = invoice_map.get(tx.invoice_id) if tx.invoice_id else None
    return StaffAccountActivityOut(
        id=tx.id,
        employee_id=tx.employee_id,
        employee_name=employee_name,
        invoice_id=tx.invoice_id,
        invoice_number=inv.invoice_number if inv else None,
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
        is_edit=(tx.transaction_type == "adjustment"),
    )


@router.get("/{employee_id}/report", response_model=StaffAccountReportOut)
def get_staff_account_report(
    employee_id: int,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
):
    """
    Printable report of a staff member's related invoices plus every account
    activity (including audited balance edits) within an optional Jalali
    (Shamsi) or Gregorian date range.
    """
    emp = db.query(Employee).filter(Employee.id == employee_id, Employee.is_deleted == False).first()
    if not emp:
        raise HTTPException(status_code=404, detail="پرسنل یافت نشد")

    parsed_start = _parse_report_date(start_date)
    parsed_end = _parse_report_date(end_date)
    if parsed_start and parsed_end and parsed_end < parsed_start:
        raise HTTPException(status_code=400, detail="تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد")

    start_dt = datetime.datetime.combine(parsed_start, datetime.time.min) if parsed_start else None
    end_dt = datetime.datetime.combine(parsed_end, datetime.time.max) if parsed_end else None

    query = db.query(StaffAccountTransaction).filter(StaffAccountTransaction.employee_id == emp.id)
    if start_dt:
        query = query.filter(StaffAccountTransaction.created_at >= start_dt)
    if end_dt:
        query = query.filter(StaffAccountTransaction.created_at <= end_dt)
    txs = query.order_by(
        StaffAccountTransaction.created_at.asc(),
        StaffAccountTransaction.id.asc(),
    ).all()

    # Opening balance: latest balance before the range start (falls back to zero)
    opening_balance = 0.0
    if start_dt is not None:
        prior = (
            db.query(StaffAccountTransaction)
            .filter(
                StaffAccountTransaction.employee_id == emp.id,
                StaffAccountTransaction.created_at < start_dt,
            )
            .order_by(desc(StaffAccountTransaction.created_at), desc(StaffAccountTransaction.id))
            .first()
        )
        opening_balance = round(float(prior.balance_after), 2) if prior else 0.0

    invoice_map: Dict[int, Invoice] = {}
    invoice_ids = sorted({tx.invoice_id for tx in txs if tx.invoice_id})
    if invoice_ids:
        for inv in db.query(Invoice).filter(Invoice.id.in_(invoice_ids)).all():
            invoice_map[inv.id] = inv

    invoice_rows: List[StaffAccountReportInvoiceOut] = []
    seen_invoice_ids = set()
    for tx in txs:
        if not tx.invoice_id or tx.invoice_id in seen_invoice_ids:
            continue
        inv = invoice_map.get(tx.invoice_id)
        if not inv:
            continue
        seen_invoice_ids.add(tx.invoice_id)
        invoice_rows.append(
            StaffAccountReportInvoiceOut(
                id=inv.id,
                invoice_number=inv.invoice_number,
                created_at=inv.created_at,
                final_amount=round(float(inv.final_amount or 0.0), 2),
                subtotal=round(float(inv.subtotal or 0.0), 2),
                game_service_fee=round(float(inv.game_service_fee or 0.0), 2),
                orders_fee=round(float(inv.orders_fee or 0.0), 2),
                discount_amount=round(float(inv.discount_amount or 0.0), 2),
                tax_amount=round(float(getattr(inv, "tax_amount", 0.0) or 0.0), 2),
                status=inv.status,
                payment_status=inv.payment_status,
                payment_method=inv.payment_method,
                table_number=inv.table.table_number if inv.table else None,
                boardgame_name=inv.boardgame_name or None,
                customer_name=inv.customer.name if inv.customer else None,
                notes=inv.notes,
            )
        )

    activities = [_serialize_activity(tx, emp.name, invoice_map) for tx in txs]

    invoices_total = round(sum(r.final_amount for r in invoice_rows), 2)
    settlements_total = round(
        sum(float(tx.difference) for tx in txs if tx.transaction_type != "adjustment"), 2
    )
    adjustment_txs = [tx for tx in txs if tx.transaction_type == "adjustment"]
    adjustments_total = round(sum(float(tx.difference) for tx in adjustment_txs), 2)
    net_change = round(sum(float(tx.difference) for tx in txs), 2)
    current_balance = round(float(getattr(emp, "account_balance", 0.0) or 0.0), 2)

    return StaffAccountReportOut(
        employee=StaffAccountSummaryOut(
            employee_id=emp.id,
            name=emp.name,
            phone=emp.phone,
            role=emp.role,
            is_active=bool(emp.is_active),
            account_balance=current_balance,
            transactions_count=len(txs),
            last_transaction_at=txs[-1].created_at if txs else None,
        ),
        start_date_jalali=format_date_shamsi(datetime.datetime.combine(parsed_start, datetime.time.min)) if parsed_start else None,
        end_date_jalali=format_date_shamsi(datetime.datetime.combine(parsed_end, datetime.time.min)) if parsed_end else None,
        start_date_gregorian=parsed_start.isoformat() if parsed_start else None,
        end_date_gregorian=parsed_end.isoformat() if parsed_end else None,
        invoices=invoice_rows,
        activities=activities,
        summary=StaffAccountReportSummaryOut(
            invoices_count=len(invoice_rows),
            invoices_total=invoices_total,
            settlements_total=settlements_total,
            adjustments_count=len(adjustment_txs),
            adjustments_total=adjustments_total,
            activities_count=len(txs),
            opening_balance=opening_balance,
            closing_balance=round(opening_balance + net_change, 2),
            net_change=net_change,
            current_balance=current_balance,
        ),
    )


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
