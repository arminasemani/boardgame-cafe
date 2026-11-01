from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.printer import KitchenPrinter
from app.schemas.printer import KitchenPrinterCreate, KitchenPrinterUpdate, KitchenPrinterOut
from app.services.kitchen_printer_service import test_printer_connection
from app.services.audit_service import log_action

router = APIRouter()

@router.get("", response_model=List[KitchenPrinterOut])
def list_printers(
    active_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(KitchenPrinter)
    if active_only:
        query = query.filter(KitchenPrinter.is_active == True)
    return query.order_by(KitchenPrinter.id).all()

@router.post("", response_model=KitchenPrinterOut)
def create_printer(
    payload: KitchenPrinterCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    printer = KitchenPrinter(
        name=payload.name.strip(),
        ip_address=payload.ip_address.strip() if payload.ip_address else None,
        port=payload.port,
        connection_type=payload.connection_type,
        paper_width=payload.paper_width,
        is_active=payload.is_active,
        is_kitchen_selected=payload.is_kitchen_selected,
        is_invoice_selected=payload.is_invoice_selected,
        notes=payload.notes.strip() if payload.notes else None
    )
    db.add(printer)
    db.commit()
    db.refresh(printer)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_KITCHEN_PRINTER",
        entity="KitchenPrinter",
        entity_id=str(printer.id),
        details=f"افزودن چاپگر {printer.name} با اتصال {printer.connection_type}",
        user_id=current_user.id
    )
    return printer

@router.get("/{printer_id}", response_model=KitchenPrinterOut)
def get_printer(
    printer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == printer_id).first()
    if not printer:
        raise HTTPException(status_code=404, detail="چاپگر یافت نشد")
    return printer

@router.put("/{printer_id}", response_model=KitchenPrinterOut)
def update_printer(
    printer_id: int,
    payload: KitchenPrinterUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == printer_id).first()
    if not printer:
        raise HTTPException(status_code=404, detail="چاپگر یافت نشد")

    if payload.name is not None:
        printer.name = payload.name.strip()
    if payload.ip_address is not None:
        printer.ip_address = payload.ip_address.strip() if payload.ip_address else None
    if payload.port is not None:
        printer.port = payload.port
    if payload.connection_type is not None:
        printer.connection_type = payload.connection_type
    if payload.paper_width is not None:
        printer.paper_width = payload.paper_width
    if payload.is_active is not None:
        printer.is_active = payload.is_active
    if payload.is_kitchen_selected is not None:
        printer.is_kitchen_selected = payload.is_kitchen_selected
    if payload.is_invoice_selected is not None:
        printer.is_invoice_selected = payload.is_invoice_selected
    if payload.notes is not None:
        printer.notes = payload.notes.strip() if payload.notes else None

    db.commit()
    db.refresh(printer)

    log_action(
        db,
        username=current_user.username,
        action="UPDATE_KITCHEN_PRINTER",
        entity="KitchenPrinter",
        entity_id=str(printer.id),
        details=f"ویرایش چاپگر {printer.name}",
        user_id=current_user.id
    )
    return printer

@router.delete("/{printer_id}")
def delete_printer(
    printer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == printer_id).first()
    if not printer:
        raise HTTPException(status_code=404, detail="چاپگر یافت نشد")

    # If it has dispatches, deactivate rather than hard delete to preserve audit history
    if printer.dispatches:
        printer.is_active = False
        printer.is_kitchen_selected = False
        printer.is_invoice_selected = False
        db.commit()
        msg = f"چاپگر {printer.name} به دلیل دارا بودن سابقه چاپ غیرفعال شد."
    else:
        db.delete(printer)
        db.commit()
        msg = f"چاپگر {printer.name} با موفقیت حذف شد."

    log_action(
        db,
        username=current_user.username,
        action="DELETE_KITCHEN_PRINTER",
        entity="KitchenPrinter",
        entity_id=str(printer_id),
        details=msg,
        user_id=current_user.id
    )
    return {"message": msg}

@router.post("/{printer_id}/test")
def test_printer(
    printer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == printer_id).first()
    if not printer:
        raise HTTPException(status_code=404, detail="چاپگر یافت نشد")
    return test_printer_connection(printer)
