from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, require_admin
from app.models.user import User
from app.models.printer import KitchenPrinter
from app.schemas.printer import KitchenPrinterCreate, KitchenPrinterUpdate, KitchenPrinterOut
from app.services.kitchen_printer_service import test_printer_connection, discover_usb_printers, discover_os_printers
from app.services.audit_service import log_action

router = APIRouter()

VALID_CONNECTION_TYPES = ("network", "usb", "os", "browser")


def _validate_printer_connection(
    connection_type: str,
    ip_address: Optional[str],
    usb_device_path: Optional[str],
    usb_vendor_id: Optional[str],
    usb_product_id: Optional[str],
    os_printer_name: Optional[str] = None,
) -> None:
    ct = (connection_type or "network").strip().lower()
    if ct not in VALID_CONNECTION_TYPES:
        raise HTTPException(status_code=400, detail="نوع اتصال چاپگر نامعتبر است (network، usb یا browser)")
    if ct == "os" and not (os_printer_name and os_printer_name.strip()):
        raise HTTPException(status_code=400, detail="برای چاپگر سیستم‌عامل انتخاب نام چاپگر از لیست Devices & Printers الزامی است")
    if ct == "network" and not (ip_address and ip_address.strip()):
        raise HTTPException(status_code=400, detail="برای چاپگر شبکه وارد کردن آدرس IP الزامی است")
    if ct == "usb":
        has_path = bool(usb_device_path and usb_device_path.strip())
        has_vid_pid = bool(usb_vendor_id and usb_vendor_id.strip() and usb_product_id and usb_product_id.strip())
        if not (has_path or has_vid_pid):
            raise HTTPException(
                status_code=400,
                detail="برای چاپگر USB باید مسیر دستگاه (مثلاً /dev/usb/lp0) یا شناسه Vendor/Product (VID/PID) مشخص شود",
            )


@router.get("/os/discover")
def discover_connected_os_printers(
    current_user: User = Depends(require_admin),
):
    """دریافت لیست کامل چاپگرهای متصل سیستم‌عامل (Devices & Printers / CUPS)."""
    return discover_os_printers()


@router.get("/usb/discover")
def discover_connected_usb_printers(
    current_user: User = Depends(require_admin),
):
    """جستجوی چاپگرهای USB متصل به سرور (سمت بک‌اند)."""
    return discover_usb_printers()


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
    current_user: User = Depends(require_admin)
):
    ct = (payload.connection_type or "network").strip().lower()
    _validate_printer_connection(
        ct,
        payload.ip_address,
        payload.usb_device_path,
        payload.usb_vendor_id,
        payload.usb_product_id,
        getattr(payload, 'os_printer_name', None),
    )
    printer = KitchenPrinter(
        name=payload.name.strip(),
        ip_address=payload.ip_address.strip() if payload.ip_address else None,
        port=payload.port,
        connection_type=ct,
        usb_vendor_id=payload.usb_vendor_id.strip() if payload.usb_vendor_id else None,
        usb_product_id=payload.usb_product_id.strip() if payload.usb_product_id else None,
        usb_device_path=payload.usb_device_path.strip() if payload.usb_device_path else None,
        usb_interface=int(payload.usb_interface or 0),
        usb_in_endpoint=payload.usb_in_endpoint.strip() if payload.usb_in_endpoint else None,
        usb_out_endpoint=payload.usb_out_endpoint.strip() if payload.usb_out_endpoint else None,
        os_printer_name=payload.os_printer_name.strip() if getattr(payload, 'os_printer_name', None) else None,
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
    current_user: User = Depends(require_admin)
):
    printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == printer_id).first()
    if not printer:
        raise HTTPException(status_code=404, detail="چاپگر یافت نشد")

    new_ct = (payload.connection_type.strip().lower() if payload.connection_type is not None else printer.connection_type)
    new_ip = (payload.ip_address.strip() if payload.ip_address else None) if payload.ip_address is not None else printer.ip_address
    new_path = (payload.usb_device_path.strip() if payload.usb_device_path else None) if payload.usb_device_path is not None else getattr(printer, "usb_device_path", None)
    new_vid = (payload.usb_vendor_id.strip() if payload.usb_vendor_id else None) if payload.usb_vendor_id is not None else getattr(printer, "usb_vendor_id", None)
    new_pid = (payload.usb_product_id.strip() if payload.usb_product_id else None) if payload.usb_product_id is not None else getattr(printer, "usb_product_id", None)
    new_os = (payload.os_printer_name.strip() if payload.os_printer_name else None) if payload.os_printer_name is not None else getattr(printer, "os_printer_name", None)
    _validate_printer_connection(new_ct, new_ip, new_path, new_vid, new_pid, new_os)

    if payload.name is not None:
        printer.name = payload.name.strip()
    printer.ip_address = new_ip
    if payload.port is not None:
        printer.port = payload.port
    printer.connection_type = new_ct
    printer.usb_device_path = new_path
    printer.usb_vendor_id = new_vid
    printer.usb_product_id = new_pid
    printer.os_printer_name = new_os
    if payload.usb_interface is not None:
        printer.usb_interface = int(payload.usb_interface)
    if payload.usb_in_endpoint is not None:
        printer.usb_in_endpoint = payload.usb_in_endpoint.strip() if payload.usb_in_endpoint else None
    if payload.usb_out_endpoint is not None:
        printer.usb_out_endpoint = payload.usb_out_endpoint.strip() if payload.usb_out_endpoint else None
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
    current_user: User = Depends(require_admin)
):
    printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == printer_id).first()
    if not printer:
        raise HTTPException(status_code=404, detail="چاپگر یافت نشد")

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
    current_user: User = Depends(require_admin)
):
    printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == printer_id).first()
    if not printer:
        raise HTTPException(status_code=404, detail="چاپگر یافت نشد")
    return test_printer_connection(printer, db=db)
