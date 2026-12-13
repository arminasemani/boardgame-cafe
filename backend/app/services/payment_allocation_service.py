"""
Multi-Method Payment Allocation & Staff Account Settlement Service.

Handles:
1. Exact multi-method payment allocation validation (sum == final_amount, no negative/zero/fractional Toman).
2. Staff-account (`حساب پرسنلی`) authorization (`admin` / `manager` only), employee lookup,
   duplicate-post prevention via idempotency_key, and immutable ledger recording.
3. Consistent payment method display labels across invoices, thermal receipts, exports, and reports.
"""
import datetime
import math
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.employee import Employee
from app.models.invoice import Invoice, Payment
from app.models.payment_method import PaymentMethod
from app.models.staff_account import StaffAccountTransaction
from app.models.user import User


STAFF_ACCOUNT_METHOD_CODE = "staff_account"
MULTI_METHOD_CODE = "multi"

DEFAULT_METHOD_LABELS_FA: Dict[str, str] = {
    "card": "کارت‌خوان",
    "pos": "کارت‌خوان",
    "cash": "وجه نقد",
    "card_to_card": "کارت به کارت",
    "transfer": "کارت به کارت",
    "points": "امتیاز باشگاه",
    "staff_account": "حساب پرسنلی",
    "multi": "پرداخت ترکیبی",
}


def resolve_payment_method_label(db: Optional[Session], code: Optional[str]) -> str:
    c = (code or "").strip()
    if not c:
        return "کارت‌خوان"
    low = c.lower()
    if low in DEFAULT_METHOD_LABELS_FA:
        if db is not None and low not in ("staff_account", "multi"):
            pm = db.query(PaymentMethod).filter(PaymentMethod.code == c).first()
            if pm and pm.name:
                return pm.name
        return DEFAULT_METHOD_LABELS_FA[low]
    if db is not None:
        pm = db.query(PaymentMethod).filter(PaymentMethod.code == c).first()
        if pm and pm.name:
            return pm.name
    return c


def _validate_single_method_code(db: Session, method_code: str) -> str:
    clean = (method_code or "").strip()
    if not clean:
        raise HTTPException(status_code=400, detail="روش پرداخت نمی‌تواند خالی باشد")
    if clean.lower() == STAFF_ACCOUNT_METHOD_CODE:
        return STAFF_ACCOUNT_METHOD_CODE
    from app.services.session_service import validate_payment_method
    return validate_payment_method(db, clean)


def resolve_and_validate_payment_allocations(
    db: Session,
    *,
    final_amount: float,
    payment_method: Optional[str] = "card",
    payment_allocations: Optional[List[Any]] = None,
    staff_employee_id: Optional[int] = None,
    actor_user: Optional[User] = None,
    actor_user_id: Optional[int] = None,
) -> Tuple[str, List[Dict[str, Any]], Optional[Employee]]:
    """
    Validates either:
    - Staff-account settlement (`payment_method == 'staff_account'` or `staff_employee_id` provided)
    - Multi-method allocations (`payment_allocations` list)
    - Classic single-method settlement (`payment_method`)

    Returns:
      (invoice_payment_method_summary_code, normalized_allocations_list, target_employee_or_None)
    """
    target_amount = round(float(final_amount or 0.0), 2)
    if target_amount < 0:
        raise HTTPException(status_code=400, detail="مبلغ نهایی فاکتور نمی‌تواند منفی باشد")

    # Resolve actor role cleanly
    actor = actor_user
    if actor is None and actor_user_id is not None:
        actor = db.query(User).filter(User.id == actor_user_id).first()
    actor_role = (actor.role if actor else "").lower()

    allocs_raw = list(payment_allocations or [])
    is_staff_mode = (
        (payment_method or "").strip().lower() == STAFF_ACCOUNT_METHOD_CODE
        or staff_employee_id is not None
        or any(
            (getattr(a, "payment_method", None) or (a.get("payment_method") if isinstance(a, dict) else "") or "").strip().lower() == STAFF_ACCOUNT_METHOD_CODE
            for a in allocs_raw
        )
    )

    if is_staff_mode:
        # Strict RBAC: only مدیرکل (admin) and مدیرکافه (manager) may settle to staff account
        if actor_role not in ("admin", "manager"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="فقط مدیرکل و مدیرکافه مجاز به ثبت تسویه در حساب پرسنلی هستند",
            )
        if allocs_raw:
            # Disallow mixing staff_account with partial cash/card rows to avoid accounting misclassification
            non_staff = [
                a for a in allocs_raw
                if (getattr(a, "payment_method", None) or (a.get("payment_method") if isinstance(a, dict) else "") or "").strip().lower() != STAFF_ACCOUNT_METHOD_CODE
            ]
            if non_staff:
                raise HTTPException(
                    status_code=400,
                    detail="امکان ترکیب همزمان «حساب پرسنلی» با سایر روش‌های پرداخت در یک فاکتور وجود ندارد",
                )
        if not staff_employee_id:
            raise HTTPException(
                status_code=400,
                detail="برای تسویه با حساب پرسنلی، انتخاب پرسنل الزامی است",
            )
        emp = db.query(Employee).filter(
            Employee.id == int(staff_employee_id),
            Employee.is_deleted == False,
        ).with_for_update().first()
        if not emp:
            raise HTTPException(status_code=404, detail="پرسنل انتخاب‌شده یافت نشد")
        if not bool(emp.is_active):
            raise HTTPException(status_code=400, detail=f"پرسنل «{emp.name}» غیرفعال است و امکان ثبت در حساب او وجود ندارد")

        return (
            STAFF_ACCOUNT_METHOD_CODE,
            [
                {
                    "payment_method": STAFF_ACCOUNT_METHOD_CODE,
                    "amount": target_amount,
                    "reference_code": None,
                    "notes": f"ثبت در حساب پرسنلی {emp.name}",
                }
            ],
            emp,
        )

    # Multi-method allocation mode
    if allocs_raw:
        normalized: List[Dict[str, Any]] = []
        total_allocated = 0.0
        for idx, raw in enumerate(allocs_raw, start=1):
            pm_raw = raw.get("payment_method") if isinstance(raw, dict) else getattr(raw, "payment_method", None)
            amt_raw = raw.get("amount") if isinstance(raw, dict) else getattr(raw, "amount", None)
            ref_raw = raw.get("reference_code") if isinstance(raw, dict) else getattr(raw, "reference_code", None)

            if amt_raw is None or isinstance(amt_raw, bool):
                raise HTTPException(status_code=400, detail=f"مبلغ ردیف پرداخت {idx} نامعتبر است")
            try:
                amt = float(amt_raw)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"مبلغ ردیف پرداخت {idx} نامعتبر است")
            if not math.isfinite(amt) or amt <= 0:
                raise HTTPException(status_code=400, detail=f"مبلغ ردیف پرداخت {idx} باید بزرگتر از صفر باشد")
            # Reject fractional Toman increments (e.g. 100.5)
            if abs(amt - round(amt)) > 1e-6:
                raise HTTPException(status_code=400, detail=f"مبلغ ردیف پرداخت {idx} باید به صورت عدد صحیح (تومان) باشد")

            amt_rounded = round(amt, 2)
            clean_pm = _validate_single_method_code(db, str(pm_raw or ""))
            total_allocated += amt_rounded
            normalized.append({
                "payment_method": clean_pm,
                "amount": amt_rounded,
                "reference_code": (str(ref_raw).strip() if ref_raw else None),
                "notes": None,
            })

        total_allocated = round(total_allocated, 2)
        if abs(total_allocated - target_amount) > 0.01:
            diff = round(target_amount - total_allocated)
            if diff > 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"مجموع مبالغ پرداختی ({int(total_allocated):,} تومان) کمتر از مبلغ قابل پرداخت ({int(target_amount):,} تومان) است؛ کسری: {int(diff):,} تومان",
                )
            else:
                raise HTTPException(
                    status_code=400,
                    detail=f"مجموع مبالغ پرداختی ({int(total_allocated):,} تومان) بیشتر از مبلغ قابل پرداخت ({int(target_amount):,} تومان) است؛ مازاد: {int(abs(diff)):,} تومان",
                )

        distinct_methods = {a["payment_method"] for a in normalized}
        summary_code = normalized[0]["payment_method"] if len(distinct_methods) == 1 else MULTI_METHOD_CODE
        return summary_code, normalized, None

    # Legacy single-method mode
    clean_single = _validate_single_method_code(db, payment_method or "card")
    return (
        clean_single,
        [
            {
                "payment_method": clean_single,
                "amount": target_amount,
                "reference_code": None,
                "notes": None,
            }
        ],
        None,
    )


def record_invoice_payments_and_staff_account(
    db: Session,
    *,
    invoice: Invoice,
    allocations: List[Dict[str, Any]],
    staff_employee: Optional[Employee] = None,
    actor_user_id: Optional[int] = None,
    actor_username: str = "system",
    source: str = "table_settlement",
    now: Optional[datetime.datetime] = None,
) -> List[Payment]:
    """
    Atomically writes Payment allocation rows and (when staff_employee is set)
    appends an immutable StaffAccountTransaction with idempotency protection.
    """
    ts = now or datetime.datetime.utcnow()
    created_payments: List[Payment] = []

    for alloc in allocations:
        amt = float(alloc.get("amount") or 0.0)
        if amt <= 0 and len(allocations) > 1:
            continue
        pmt = Payment(
            invoice_id=invoice.id,
            amount=amt,
            payment_method=alloc["payment_method"],
            status="success",
            reference_code=alloc.get("reference_code"),
            notes=alloc.get("notes"),
            staff_user_id=actor_user_id,
            created_at=ts,
        )
        db.add(pmt)
        created_payments.append(pmt)

    if staff_employee is not None:
        idem_key = f"inv:{invoice.id}:emp:{staff_employee.id}:settlement"
        existing_tx = db.query(StaffAccountTransaction).filter(
            StaffAccountTransaction.idempotency_key == idem_key
        ).first()
        if existing_tx:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="این فاکتور قبلاً در حساب پرسنلی ثبت شده است",
            )

        charge_amount = round(float(invoice.final_amount or 0.0), 2)
        old_bal = round(float(getattr(staff_employee, "account_balance", 0.0) or 0.0), 2)
        new_bal = round(old_bal + charge_amount, 2)
        staff_employee.account_balance = new_bal

        tx = StaffAccountTransaction(
            employee_id=staff_employee.id,
            invoice_id=invoice.id,
            amount=charge_amount,
            old_balance=old_bal,
            new_balance=new_bal,
            difference=charge_amount,
            balance_after=new_bal,
            transaction_type="settlement_charge",
            source=source,
            reason=f"تسویه فاکتور {invoice.invoice_number} به حساب پرسنلی {staff_employee.name}",
            actor_user_id=actor_user_id,
            actor_username=actor_username or "system",
            idempotency_key=idem_key,
            created_at=ts,
        )
        db.add(tx)

    db.flush()
    return created_payments


def format_payment_breakdown_fa(db: Optional[Session], invoice: Any) -> List[Dict[str, Any]]:
    """Returns readable Persian payment breakdown rows for an invoice."""
    payments = [
        p for p in (getattr(invoice, "payments", None) or [])
        if (getattr(p, "status", "success") or "success").lower() != "voided"
    ]
    if payments:
        return [
            {
                "payment_method": p.payment_method,
                "label": resolve_payment_method_label(db, p.payment_method),
                "amount": float(p.amount or 0.0),
                "reference_code": getattr(p, "reference_code", None),
                "notes": getattr(p, "notes", None),
            }
            for p in payments
        ]
    pm_code = getattr(invoice, "payment_method", "card") or "card"
    return [
        {
            "payment_method": pm_code,
            "label": resolve_payment_method_label(db, pm_code),
            "amount": float(getattr(invoice, "final_amount", 0.0) or 0.0),
            "reference_code": None,
            "notes": None,
        }
    ]
