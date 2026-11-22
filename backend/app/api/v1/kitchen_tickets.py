import json
import datetime
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_salon_or_above
from app.models.user import User
from app.models.invoice import Invoice
from app.models.order import Order
from app.models.table import CafeTable
from app.models.printer import KitchenPrinter, KitchenTicket, KitchenTicketDispatch
from app.schemas.printer import KitchenTicketOut, KitchenDispatchResponse, KitchenTicketItemDiff
from app.services.kitchen_printer_service import (
    compute_kitchen_diff,
    format_kitchen_ticket_text,
    resolve_item_printers_map,
    dispatch_ticket_to_printers,
)
from app.services.audit_service import log_action

router = APIRouter()


class KitchenDiffRequest(BaseModel):
    invoice_id: Optional[int] = None
    order_id: Optional[int] = None
    table_id: Optional[int] = None
    current_items: List[Dict[str, Any]]  # [{"title": str, "quantity": float, "product_id": Optional[int]}]


class KitchenDispatchRequest(BaseModel):
    invoice_id: Optional[int] = None
    order_id: Optional[int] = None
    table_id: Optional[int] = None
    current_items: List[Dict[str, Any]]
    printer_ids: Optional[List[int]] = None  # Optional specific printer destination override


@router.post("/diff")
def preview_kitchen_diff(
    payload: KitchenDiffRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    """
    Computes pending kitchen changes between last dispatched state and current items.
    """
    last_dispatched: Dict[str, float] = {}

    if payload.invoice_id:
        inv = db.query(Invoice).filter(Invoice.id == payload.invoice_id).first()
        if inv and inv.last_dispatched_kitchen_items:
            try:
                last_dispatched = json.loads(inv.last_dispatched_kitchen_items)
            except Exception:
                last_dispatched = {}
    elif payload.order_id:
        ord_obj = db.query(Order).filter(Order.id == payload.order_id).first()
        if ord_obj and ord_obj.last_dispatched_kitchen_items:
            try:
                last_dispatched = json.loads(ord_obj.last_dispatched_kitchen_items)
            except Exception:
                last_dispatched = {}

    current_dict: Dict[str, float] = {}
    for it in payload.current_items:
        t = it.get("title") or f"کالا #{it.get('product_id')}"
        q = float(it.get("quantity", 1.0))
        current_dict[t] = current_dict.get(t, 0.0) + q

    diffs = compute_kitchen_diff(last_dispatched, current_dict)
    has_changes = len(diffs) > 0

    table_name = "سفارش کافه"
    if payload.table_id:
        tbl = db.query(CafeTable).filter(CafeTable.id == payload.table_id).first()
        if tbl:
            table_name = tbl.display_name

    ticket_text = ""
    if has_changes:
        ticket_text = format_kitchen_ticket_text(
            ticket_number="PREVIEW",
            table_name=table_name,
            diffs=diffs,
            user_name=current_user.full_name or current_user.username,
            ticket_type="change"
        )

    return {
        "has_changes": has_changes,
        "diffs": diffs,
        "previous_state": last_dispatched,
        "current_state": current_dict,
        "ticket_text": ticket_text,
        "table_name": table_name
    }


@router.post("/dispatch", response_model=KitchenDispatchResponse)
def dispatch_kitchen_ticket(
    payload: KitchenDispatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    """
    Generates and dispatches a kitchen/bar ticket using per-menu-item printer routing
    (with backward-compatible fallback to global kitchen-selected printers for legacy items).
    Only updates last_dispatched_kitchen_items upon success/submission.
    """
    last_dispatched: Dict[str, float] = {}
    inv = None
    ord_obj = None

    if payload.invoice_id:
        inv = db.query(Invoice).filter(Invoice.id == payload.invoice_id).first()
        if inv and inv.last_dispatched_kitchen_items:
            try:
                last_dispatched = json.loads(inv.last_dispatched_kitchen_items)
            except Exception:
                last_dispatched = {}

    if payload.order_id:
        ord_obj = db.query(Order).filter(Order.id == payload.order_id).first()
        if ord_obj and ord_obj.last_dispatched_kitchen_items:
            try:
                last_dispatched = json.loads(ord_obj.last_dispatched_kitchen_items)
            except Exception:
                last_dispatched = {}

    current_dict: Dict[str, float] = {}
    for it in payload.current_items:
        t = it.get("title") or f"کالا #{it.get('product_id')}"
        q = float(it.get("quantity", 1.0))
        current_dict[t] = current_dict.get(t, 0.0) + q

    diffs = compute_kitchen_diff(last_dispatched, current_dict)
    if not diffs:
        raise HTTPException(status_code=400, detail="هیچ تغییری در سفارشات نسبت به آخرین ارسال به آشپزخانه وجود ندارد")

    table_id = payload.table_id
    if not table_id and inv:
        table_id = inv.table_id
    if not table_id and ord_obj:
        table_id = ord_obj.table_id

    table_name = "سفارش کافه"
    if table_id:
        tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
        if tbl:
            table_name = tbl.display_name

    now = datetime.datetime.utcnow()
    ticket_num = f"KT-{now.strftime('%Y%m%d%H%M%S%f')[:18]}-{payload.invoice_id or payload.order_id or 0}"
    t_type = "change" if last_dispatched else "new"
    user_display = current_user.full_name or current_user.username

    ticket_text = format_kitchen_ticket_text(
        ticket_number=ticket_num,
        table_name=table_name,
        diffs=diffs,
        user_name=user_display,
        ticket_type=t_type
    )

    ticket = KitchenTicket(
        ticket_number=ticket_num,
        invoice_id=payload.invoice_id,
        order_id=payload.order_id,
        table_id=table_id,
        table_name=table_name,
        ticket_type=t_type,
        raw_content=ticket_text,
        items_json=json.dumps(diffs, ensure_ascii=False),
        status="pending",
        created_by_id=current_user.id,
        created_at=now
    )
    db.add(ticket)
    db.flush()

    # Route each diff item to its assigned kitchen/bar printer(s)
    routed_map, used_per_item = resolve_item_printers_map(
        db=db,
        diffs=diffs,
        current_items=payload.current_items,
        override_printer_ids=payload.printer_ids,
    )

    target_printers: List[KitchenPrinter] = []
    per_printer_content: Dict[int, str] = {}
    for pr_id, (pr_obj, pr_diffs) in routed_map.items():
        if not pr_diffs:
            continue
        target_printers.append(pr_obj)
        per_printer_content[pr_id] = format_kitchen_ticket_text(
            ticket_number=ticket_num,
            table_name=table_name,
            diffs=pr_diffs,
            user_name=user_display,
            ticket_type=t_type,
            printer_name=pr_obj.name,
        )

    if used_per_item and not target_printers:
        # All items explicitly have zero printers assigned
        ticket.status = "submitted"
        ticket.dispatched_at = now
        db.add(ticket)
        new_dispatched_json = json.dumps(current_dict, ensure_ascii=False)
        if inv:
            inv.last_dispatched_kitchen_items = new_dispatched_json
            db.add(inv)
        if ord_obj:
            ord_obj.last_dispatched_kitchen_items = new_dispatched_json
            db.add(ord_obj)
        db.commit()
        db.refresh(ticket)
        return {
            "ticket": ticket,
            "printers_attempted": 0,
            "printers_succeeded": 0,
            "printers_failed": 0,
            "message": "اقلام این سفارش بدون چاپگر آشپزخانه/بار تنظیم شده‌اند و نیازی به چاپ فیش ندارند.",
            "browser_print_required": False,
            "browser_ticket_content": ticket.raw_content,
        }

    dispatch_res = dispatch_ticket_to_printers(
        db,
        ticket,
        target_printers,
        per_printer_content=per_printer_content,
    )

    if dispatch_res["printers_succeeded"] > 0 or dispatch_res["has_browser_printer"] or dispatch_res["printers_attempted"] == 0:
        new_dispatched_json = json.dumps(current_dict, ensure_ascii=False)
        if inv:
            inv.last_dispatched_kitchen_items = new_dispatched_json
            db.add(inv)
        if ord_obj:
            ord_obj.last_dispatched_kitchen_items = new_dispatched_json
            db.add(ord_obj)
        db.commit()

    log_action(
        db,
        username=current_user.username,
        action="DISPATCH_KITCHEN_TICKET",
        entity="KitchenTicket",
        entity_id=str(ticket.id),
        details=f"ارسال فیش تغییرات آشپزخانه {ticket_num} برای {table_name}: {dispatch_res['message']}",
        user_id=current_user.id
    )

    browser_combined = "\n".join(dispatch_res.get("browser_contents") or [ticket.raw_content])
    return {
        "ticket": ticket,
        "printers_attempted": dispatch_res["printers_attempted"],
        "printers_succeeded": dispatch_res["printers_succeeded"],
        "printers_failed": dispatch_res["printers_failed"],
        "message": dispatch_res["message"],
        "browser_print_required": dispatch_res["has_browser_printer"],
        "browser_ticket_content": browser_combined
    }


@router.get("", response_model=List[KitchenTicketOut])
def list_kitchen_tickets(
    invoice_id: Optional[int] = None,
    order_id: Optional[int] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    q = db.query(KitchenTicket)
    if invoice_id:
        q = q.filter(KitchenTicket.invoice_id == invoice_id)
    if order_id:
        q = q.filter(KitchenTicket.order_id == order_id)
    return q.order_by(KitchenTicket.created_at.desc()).limit(limit).all()


@router.post("/{ticket_id}/retry", response_model=KitchenDispatchResponse)
def retry_kitchen_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    ticket = db.query(KitchenTicket).filter(KitchenTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="فیش آشپزخانه یافت نشد")

    try:
        diffs = json.loads(ticket.items_json or "[]")
    except Exception:
        diffs = []

    routed_map, _ = resolve_item_printers_map(db=db, diffs=diffs)
    target_printers: List[KitchenPrinter] = []
    per_printer_content: Dict[int, str] = {}
    user_display = current_user.full_name or current_user.username
    for pr_id, (pr_obj, pr_diffs) in routed_map.items():
        if not pr_diffs:
            continue
        target_printers.append(pr_obj)
        per_printer_content[pr_id] = format_kitchen_ticket_text(
            ticket_number=ticket.ticket_number,
            table_name=ticket.table_name or "سفارش کافه",
            diffs=pr_diffs,
            user_name=user_display,
            ticket_type=ticket.ticket_type or "change",
            printer_name=pr_obj.name,
        )

    dispatch_res = dispatch_ticket_to_printers(
        db,
        ticket,
        target_printers,
        per_printer_content=per_printer_content,
    )

    log_action(
        db,
        username=current_user.username,
        action="RETRY_KITCHEN_TICKET",
        entity="KitchenTicket",
        entity_id=str(ticket.id),
        details=f"تلاش مجدد ارسال فیش آشپزخانه {ticket.ticket_number}: {dispatch_res['message']}",
        user_id=current_user.id
    )

    return {
        "ticket": ticket,
        "printers_attempted": dispatch_res["printers_attempted"],
        "printers_succeeded": dispatch_res["printers_succeeded"],
        "printers_failed": dispatch_res["printers_failed"],
        "message": dispatch_res["message"],
        "browser_print_required": dispatch_res["has_browser_printer"],
        "browser_ticket_content": "\n".join(dispatch_res.get("browser_contents") or [ticket.raw_content])
    }
