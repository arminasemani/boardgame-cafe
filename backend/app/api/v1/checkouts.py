from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.api.deps import get_db, get_current_user, require_manager_or_admin, require_staff_or_above
from app.models.user import User
from app.models.invoice import Invoice
from app.schemas.invoice import InvoiceOut, InvoiceUpdate
from app.services.billing_service import recalculate_customer_stats
from app.services.audit_service import log_action

router = APIRouter()

@router.get("", response_model=List[InvoiceOut])
def list_checkouts(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    return db.query(Invoice).filter(Invoice.is_deleted == False).order_by(desc(Invoice.created_at)).offset(skip).limit(limit).all()

@router.get("/{id}", response_model=InvoiceOut)
def get_checkout(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    inv = db.query(Invoice).filter(Invoice.id == id, Invoice.is_deleted == False).first()
    if not inv:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")
    return inv

@router.put("/{id}", response_model=InvoiceOut)
def update_checkout(
    id: int,
    payload: InvoiceUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    inv = db.query(Invoice).filter(Invoice.id == id, Invoice.is_deleted == False).first()
    if not inv:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")
    update_data = payload.dict(exclude_unset=True)
    if "notes" in update_data:
        inv.notes = update_data["notes"]
    if "payment_status" in update_data and update_data["payment_status"]:
        inv.payment_status = update_data["payment_status"]
    if "payment_method" in update_data and update_data["payment_method"]:
        inv.payment_method = update_data["payment_method"]
    if "discount_amount" in update_data and update_data["discount_amount"] is not None:
        inv.discount_amount = max(0.0, float(update_data["discount_amount"]))
        taxable_base = max(0.0, float(inv.subtotal or 0.0) - inv.discount_amount)
        inv.taxable_base = taxable_base
        if getattr(inv, "tax_enabled", False):
            inv.tax_amount = round(taxable_base * (float(inv.tax_rate or 0.0) / 100.0))
            inv.final_amount = taxable_base + inv.tax_amount
        else:
            inv.tax_amount = 0.0
            inv.final_amount = taxable_base
    if "final_amount" in update_data and update_data["final_amount"] is not None:
        inv.final_amount = float(update_data["final_amount"])

    inv.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(inv)

    if inv.customer_id:
        recalculate_customer_stats(db, inv.customer_id)
        db.commit()

    log_action(db, username=manager.username, action="EDIT_INVOICE", entity="Invoice", entity_id=str(inv.id), details=f"ویرایش فاکتور {inv.invoice_number}", user_id=manager.id)
    return inv

@router.delete("/{id}")
def delete_checkout(
    id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    inv = db.query(Invoice).filter(Invoice.id == id, Invoice.is_deleted == False).first()
    if not inv:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")
    now = datetime.utcnow()
    inv.is_deleted = True
    inv.deleted_at = now

    # Cancel associated session only if no other paid invoice exists
    if inv.session:
        other_paid_sess_inv = db.query(Invoice).filter(
            Invoice.session_id == inv.session_id,
            Invoice.id != inv.id,
            Invoice.is_deleted == False,
            Invoice.is_voided == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"])
        ).first()

        if not other_paid_sess_inv and (inv.payment_status in ["paid", "PAID"] or float(inv.final_amount or 0.0) > 0):
            from app.models.boardgame import Boardgame
            sess = inv.session
            sess.status = "cancelled"
            if not sess.end_time:
                sess.end_time = now
            if sess.table and sess.table.current_session_id == sess.id:
                sess.table.status = "Available"
                sess.table.current_session_id = None
            if sess.boardgame and sess.boardgame.status == "In Use":
                sess.boardgame.status = "Available"
            for seg in sess.segments:
                if seg.end_time is None:
                    seg.end_time = now
                bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
                if bg and bg.status == "In Use":
                    bg.status = "Available"
            for p in sess.participants:
                if p.status != "completed":
                    p.status = "cancelled"
                if p.customer_id:
                    recalculate_customer_stats(db, p.customer_id)
            for o in sess.orders:
                o.status = "cancelled"
                o.payment_status = "cancelled"
                for it in o.items:
                    it.is_paid = False

    from app.models.session import Checkout
    if inv.session_id:
        co = db.query(Checkout).filter(Checkout.session_id == inv.session_id).first()
        if co:
            db.delete(co)

    if not inv.is_voided:
        from app.api.v1.invoices import _reverse_invoice_loyalty_points
        _reverse_invoice_loyalty_points(db, inv, reason_text=f"حذف فاکتور {inv.invoice_number}", now=now)

    from app.services.inventory_service import reverse_inventory_for_invoice
    reverse_inventory_for_invoice(db, inv, reason="حذف فاکتور تسویه", user_id=manager.id)

    db.commit()
    if inv.customer_id:
        recalculate_customer_stats(db, inv.customer_id)
        db.commit()
    log_action(db, username=manager.username, action="DELETE_INVOICE", entity="Invoice", entity_id=str(inv.id), details=f"حذف فاکتور {inv.invoice_number}", user_id=manager.id)
    return {"message": "فاکتور با موفقیت حذف شد"}
