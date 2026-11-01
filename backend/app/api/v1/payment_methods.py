from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.payment_method import PaymentMethod
from app.models.invoice import Payment, Invoice
from app.schemas.payment_method import (
    PaymentMethodCreate, PaymentMethodUpdate, PaymentMethodOut, PaymentMethodReorder
)
from app.services.audit_service import log_action

router = APIRouter()

@router.get("", response_model=List[PaymentMethodOut])
def list_payment_methods(
    active_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Auto-seed standard default payment methods if table is completely empty
    if db.query(PaymentMethod).count() == 0:
        default_methods = [
            ("کارت‌خوان", "card", "پرداخت از طریق کارت‌خوان بانکی (POS)", 1, True),
            ("وجه نقد", "cash", "پرداخت نقدی", 2, True),
            ("امتیاز باشگاه", "points", "کسر از امتیازات باشگاه مشتریان", 3, True),
        ]
        for name, code, desc, order, active in default_methods:
            db.add(PaymentMethod(
                name=name,
                code=code,
                description=desc,
                display_order=order,
                is_active=active
            ))
        db.commit()

    query = db.query(PaymentMethod)
    if active_only:
        query = query.filter(PaymentMethod.is_active == True)
    return query.order_by(PaymentMethod.display_order.asc(), PaymentMethod.id.asc()).all()

@router.post("", response_model=PaymentMethodOut)
def create_payment_method(
    payload: PaymentMethodCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    clean_code = payload.code.strip().lower()
    existing = db.query(PaymentMethod).filter(PaymentMethod.code == clean_code).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"روش پرداخت با شناسه انگلیسی «{clean_code}» از قبل وجود دارد")

    pm = PaymentMethod(
        name=payload.name.strip(),
        code=clean_code,
        description=payload.description.strip() if payload.description else None,
        pos_port=payload.pos_port.strip() if payload.pos_port else None,
        display_order=payload.display_order,
        is_active=payload.is_active
    )
    db.add(pm)
    db.commit()
    db.refresh(pm)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_PAYMENT_METHOD",
        entity="PaymentMethod",
        entity_id=str(pm.id),
        details=f"تعریف روش پرداخت جدید: «{pm.name}» (کد: {pm.code})",
        user_id=current_user.id
    )
    return pm

@router.put("/reorder", response_model=List[PaymentMethodOut])
def reorder_payment_methods(
    payload: PaymentMethodReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    for item in payload.items:
        db.query(PaymentMethod).filter(PaymentMethod.id == item.id).update(
            {"display_order": item.display_order}
        )
    db.commit()
    return db.query(PaymentMethod).order_by(PaymentMethod.display_order.asc(), PaymentMethod.id.asc()).all()

@router.get("/{method_id}", response_model=PaymentMethodOut)
def get_payment_method(
    method_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    pm = db.query(PaymentMethod).filter(PaymentMethod.id == method_id).first()
    if not pm:
        raise HTTPException(status_code=404, detail="روش پرداخت یافت نشد")
    return pm

@router.put("/{method_id}", response_model=PaymentMethodOut)
def update_payment_method(
    method_id: int,
    payload: PaymentMethodUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    pm = db.query(PaymentMethod).filter(PaymentMethod.id == method_id).first()
    if not pm:
        raise HTTPException(status_code=404, detail="روش پرداخت یافت نشد")

    if payload.code is not None:
        clean_code = payload.code.strip().lower()
        conflict = db.query(PaymentMethod).filter(PaymentMethod.code == clean_code, PaymentMethod.id != method_id).first()
        if conflict:
            raise HTTPException(status_code=400, detail=f"روش پرداخت دیگری با شناسه «{clean_code}» وجود دارد")
        pm.code = clean_code

    if payload.name is not None:
        pm.name = payload.name.strip()
    if payload.description is not None:
        pm.description = payload.description.strip() if payload.description else None
    if payload.pos_port is not None:
        pm.pos_port = payload.pos_port.strip() if payload.pos_port else None
    if payload.display_order is not None:
        pm.display_order = payload.display_order
    if payload.is_active is not None:
        pm.is_active = payload.is_active

    db.commit()
    db.refresh(pm)

    log_action(
        db,
        username=current_user.username,
        action="UPDATE_PAYMENT_METHOD",
        entity="PaymentMethod",
        entity_id=str(pm.id),
        details=f"ویرایش روش پرداخت «{pm.name}» (وضعیت فعال: {pm.is_active})",
        user_id=current_user.id
    )
    return pm

@router.delete("/{method_id}")
def delete_payment_method(
    method_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    pm = db.query(PaymentMethod).filter(PaymentMethod.id == method_id).first()
    if not pm:
        raise HTTPException(status_code=404, detail="روش پرداخت یافت نشد")

    # Check if historically referenced in payments or invoices
    has_payments = db.query(Payment).filter(Payment.payment_method == pm.code).count() > 0
    has_invoices = db.query(Invoice).filter(Invoice.payment_method == pm.code).count() > 0

    if has_payments or has_invoices:
        # Safe archival: deactivate instead of breaking historical financial records
        pm.is_active = False
        db.commit()
        msg = f"روش پرداخت «{pm.name}» به دلیل دارا بودن سوابق پرداخت مالی غیرفعال شد تا اطلاعات گذشته حفظ گردد."
    else:
        db.delete(pm)
        db.commit()
        msg = f"روش پرداخت «{pm.name}» با موفقیت حذف شد."

    log_action(
        db,
        username=current_user.username,
        action="DELETE_PAYMENT_METHOD",
        entity="PaymentMethod",
        entity_id=str(method_id),
        details=msg,
        user_id=current_user.id
    )
    return {"message": msg}
