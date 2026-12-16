import json
import datetime
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.api.deps import (
    get_db,
    require_manager_or_admin,
    require_staff_or_above,
    require_salon_or_above,
)
from app.models.user import User
from app.models.invoice import Invoice
from app.models.order import Order
from app.models.table import CafeTable
from app.models.printer import KitchenPrinter, KitchenTicket, KitchenTicketDispatch
from app.schemas.printer import KitchenTicketOut, KitchenDispatchResponse
from app.services.kitchen_printer_service import (
    compute_kitchen_diff,
    format_kitchen_ticket_text,
    resolve_item_printers_map,
    send_kitchen_snapshot_to_printer,
)
from app.services.receipt_renderer import (
    build_kitchen_receipt_snapshot,
    extract_short_receipt_number,
    render_kitchen_receipt_html,
    sanitize_item_note,
)
from app.services.print_template_service import get_print_template_settings
from app.services.audit_service import log_action
from app.core.jalali import format_datetime_shamsi_local, parse_jalali_or_gregorian_date

router = APIRouter()


class KitchenDiffRequest(BaseModel):
    invoice_id: Optional[int] = None
    order_id: Optional[int] = None
    table_id: Optional[int] = None
    current_items: List[Dict[str, Any]]


class KitchenDispatchRequest(BaseModel):
    invoice_id: Optional[int] = None
    order_id: Optional[int] = None
    table_id: Optional[int] = None
    current_items: List[Dict[str, Any]]
    printer_ids: Optional[List[int]] = None
    recipient_name: Optional[str] = None


def _attach_notes_to_diffs(diffs: List[Dict[str, Any]], current_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    lines_by_title: Dict[str, List[tuple]] = {}
    for it in (current_items or []):
        title = str(it.get("title") or f"کالا #{it.get('product_id')}").strip()
        qty_raw = float(it.get("quantity", 1.0) or 1.0)
        qty_disp = int(qty_raw) if qty_raw.is_integer() else qty_raw
        n = sanitize_item_note(it.get("notes") or it.get("note"))
        lines_by_title.setdefault(title, []).append((qty_disp, n))

    notes_by_title: Dict[str, List[str]] = {}
    for title, entries in lines_by_title.items():
        noted = [(q, n) for (q, n) in entries if n]
        if not noted:
            continue
        has_multiple_lines = len(entries) > 1
        formatted: List[str] = []
        for q, n in noted:
            lbl = f"{n} ({q} عدد)" if has_multiple_lines else n
            if lbl not in formatted:
                formatted.append(lbl)
        notes_by_title[title] = formatted

    enriched = []
    for d in diffs:
        copy_d = dict(d)
        t = str(copy_d.get("title") or "").strip()
        if not copy_d.get("notes") and t in notes_by_title:
            copy_d["notes"] = "\n".join(notes_by_title[t])
        enriched.append(copy_d)
    return enriched


def _dispatch_snapshot_list(
    db: Session,
    ticket: KitchenTicket,
    printers: List[KitchenPrinter],
    per_printer_snapshots: Dict[int, Dict[str, Any]],
    fallback_snapshot: Dict[str, Any],
    retry_only_failed: bool = False,
) -> Dict[str, Any]:
    tpl = get_print_template_settings(db)
    r_font = tpl.get("receipt_font_family")
    r_size = tpl.get("receipt_font_size")

    attempted = 0
    succeeded = 0
    failed = 0
    skipped = 0
    has_browser = False
    browser_htmls: List[str] = []

    prior_attempts: Dict[int, int] = {}
    latest_dispatch: Dict[int, KitchenTicketDispatch] = {}
    for d in (ticket.dispatches or []):
        if d.printer_id is None:
            continue
        prior_attempts[d.printer_id] = max(
            prior_attempts.get(d.printer_id, 0), int(d.attempt_count or 0)
        )
        prev = latest_dispatch.get(d.printer_id)
        if prev is None or int(d.id or 0) >= int(prev.id or 0):
            latest_dispatch[d.printer_id] = d
    prior_status: Dict[int, str] = {
        pid: str(d.status or "").strip().lower() for pid, d in latest_dispatch.items()
    }

    if retry_only_failed:
        remaining = [p for p in printers if prior_status.get(p.id) not in ("printed", "acknowledged", "submitted")]
        skipped = len(printers) - len(remaining)
        printers = remaining
        if not printers:
            return {
                "printers_attempted": 0,
                "printers_succeeded": 0,
                "printers_failed": 0,
                "has_browser_printer": False,
                "browser_htmls": [],
                "message": "همه چاپگرهای این فیش قبلاً با موفقیت چاپ شده‌اند؛ ارسال مجدد لازم نیست.",
            }

    if not printers:
        # Browser fallback when no hardware kitchen printer is configured
        html_doc = render_kitchen_receipt_html(
            fallback_snapshot,
            font_family=r_font or "Vazirmatn",
            font_size=int(r_size or 20),
            paper_width="80mm",
        )
        return {
            "printers_attempted": 0,
            "printers_succeeded": 0,
            "printers_failed": 0,
            "has_browser_printer": True,
            "browser_htmls": [html_doc],
            "message": "چاپگر سخت‌افزاری آشپزخانه تنظیم نشده است؛ فیش آماده چاپ در مرورگر است.",
        }

    for pr in printers:
        attempted += 1
        snap = per_printer_snapshots.get(pr.id, fallback_snapshot)
        ok, err_msg, b_html = send_kitchen_snapshot_to_printer(
            pr,
            snap,
            font_family=r_font,
            font_size=r_size,
        )
        disp = KitchenTicketDispatch(
            ticket_id=ticket.id,
            printer_id=pr.id,
            printer_name=pr.name,
            status=("acknowledged" if b_html else ("printed" if ok else "failed")),
            error_message=None if ok else err_msg,
            attempt_count=prior_attempts.get(pr.id, 0) + 1,
            dispatched_at=datetime.datetime.utcnow(),
        )
        db.add(disp)
        if b_html:
            has_browser = True
            browser_htmls.append(b_html)
            succeeded += 1
        elif ok:
            succeeded += 1
        else:
            failed += 1

    if succeeded == attempted:
        ticket.status = "printed" if not has_browser else "submitted"
    elif succeeded > 0:
        ticket.status = "partial_failed"
    else:
        ticket.status = "failed"
    ticket.dispatched_at = datetime.datetime.utcnow()
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    msg = f"ارسال به {attempted} چاپگر: {succeeded} موفق، {failed} ناموفق"
    if skipped:
        msg += f" ({skipped} چاپگر قبلاً موفق بود و دوباره چاپ نشد)"
    if has_browser:
        msg += " (شامل چاپگر مرورگر)"
    return {
        "printers_attempted": attempted,
        "printers_succeeded": succeeded,
        "printers_failed": failed,
        "has_browser_printer": has_browser,
        "browser_htmls": browser_htmls,
        "message": msg,
    }


@router.post("/diff")
def preview_kitchen_diff(
    payload: KitchenDiffRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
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

    diffs = _attach_notes_to_diffs(compute_kitchen_diff(last_dispatched, current_dict), payload.current_items)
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
            ticket_type="change" if last_dispatched else "new",
        )

    return {
        "has_changes": has_changes,
        "diffs": diffs,
        "previous_state": last_dispatched,
        "current_state": current_dict,
        "ticket_text": ticket_text,
        "table_name": table_name,
    }


@router.post("/dispatch", response_model=KitchenDispatchResponse)
def dispatch_kitchen_ticket(
    payload: KitchenDispatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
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

    diffs = _attach_notes_to_diffs(compute_kitchen_diff(last_dispatched, current_dict), payload.current_items)
    if not diffs:
        raise HTTPException(status_code=400, detail="هیچ تغییری در سفارشات نسبت به آخرین ارسال به آشپزخانه وجود ندارد")

    table_id = payload.table_id or (inv.table_id if inv else None) or (ord_obj.table_id if ord_obj else None)
    table_name = "سفارش کافه"
    if table_id:
        tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
        if tbl:
            table_name = tbl.display_name

    now = datetime.datetime.utcnow()
    is_correction = bool(last_dispatched)
    t_type = "change" if is_correction else "new"
    recipient = (payload.recipient_name or current_user.full_name or current_user.username).strip()
    ticket_num = f"KT-{now.strftime('%Y%m%d%H%M%S%f')[:18]}-{payload.invoice_id or payload.order_id or 0}"

    ticket = KitchenTicket(
        ticket_number=ticket_num,
        invoice_id=payload.invoice_id,
        order_id=payload.order_id,
        table_id=table_id,
        table_name=table_name,
        ticket_type=t_type,
        raw_content="",
        items_json=json.dumps(diffs, ensure_ascii=False),
        status="pending",
        created_by_id=current_user.id,
        created_at=now,
        recipient_name=recipient,
        resend_count=0,
    )
    db.add(ticket)
    db.flush()

    short_num = extract_short_receipt_number(ticket_num, fallback_id=ticket.id)
    ticket.short_receipt_number = short_num

    routed_map, used_per_item = resolve_item_printers_map(
        db=db,
        diffs=diffs,
        current_items=payload.current_items,
        override_printer_ids=payload.printer_ids,
    )

    target_printers: List[KitchenPrinter] = []
    per_printer_snapshots: Dict[int, Dict[str, Any]] = {}
    for pr_id, (pr_obj, pr_diffs) in routed_map.items():
        if not pr_diffs:
            continue
        target_printers.append(pr_obj)
        per_printer_snapshots[pr_id] = build_kitchen_receipt_snapshot(
            ticket_number=ticket_num,
            ticket_id=ticket.id,
            table_label=table_name,
            recipient_name=recipient,
            items=pr_diffs,
            is_correction=is_correction,
            created_at=datetime.datetime.utcnow(),
            printer_names=[pr_obj.name],
            printer_ids=[pr_obj.id],
        )

    master_snapshot = build_kitchen_receipt_snapshot(
        ticket_number=ticket_num,
        ticket_id=ticket.id,
        table_label=table_name,
        recipient_name=recipient,
        items=diffs,
        is_correction=is_correction,
        created_at=datetime.datetime.utcnow(),
        printer_names=[p.name for p in target_printers],
        printer_ids=[p.id for p in target_printers],
    )
    tpl = get_print_template_settings(db)
    rendered_html = render_kitchen_receipt_html(
        master_snapshot,
        font_family=tpl.get("receipt_font_family") or "Vazirmatn",
        font_size=int(tpl.get("receipt_font_size") or 20),
        paper_width="80mm",
    )
    ticket.snapshot_json = json.dumps(master_snapshot, ensure_ascii=False)
    # Persist the exact per-printer payloads so a resend reproduces station routing
    # instead of blasting the master (union) snapshot to every printer.
    ticket.per_printer_snapshots_json = json.dumps(
        {str(pid): snap for pid, snap in per_printer_snapshots.items()},
        ensure_ascii=False,
    ) if per_printer_snapshots else None
    ticket.rendered_html = rendered_html
    ticket.raw_content = format_kitchen_ticket_text(
        ticket_number=short_num,
        table_name=table_name,
        diffs=diffs,
        user_name=recipient,
        ticket_type=t_type,
    )

    if used_per_item and not target_printers:
        ticket.status = "submitted"
        ticket.dispatched_at = now
        new_dispatched_json = json.dumps(current_dict, ensure_ascii=False)
        if inv:
            inv.last_dispatched_kitchen_items = new_dispatched_json
        if ord_obj:
            ord_obj.last_dispatched_kitchen_items = new_dispatched_json
        db.commit()
        db.refresh(ticket)
        return {
            "ticket": ticket,
            "printers_attempted": 0,
            "printers_succeeded": 0,
            "printers_failed": 0,
            "message": "اقلام این سفارش بدون چاپگر آشپزخانه/بار تنظیم شده‌اند و نیازی به چاپ فیش ندارند.",
            "browser_print_required": False,
            "browser_ticket_content": rendered_html,
        }

    dispatch_res = _dispatch_snapshot_list(
        db=db,
        ticket=ticket,
        printers=target_printers,
        per_printer_snapshots=per_printer_snapshots,
        fallback_snapshot=master_snapshot,
    )

    if dispatch_res["printers_succeeded"] > 0 or dispatch_res["has_browser_printer"] or dispatch_res["printers_attempted"] == 0:
        new_dispatched_json = json.dumps(current_dict, ensure_ascii=False)
        if inv:
            inv.last_dispatched_kitchen_items = new_dispatched_json
        if ord_obj:
            ord_obj.last_dispatched_kitchen_items = new_dispatched_json
        db.commit()

    log_action(
        db,
        username=current_user.username,
        action="DISPATCH_KITCHEN_TICKET",
        entity="KitchenTicket",
        entity_id=str(ticket.id),
        details=f"ارسال فیش {'اصلاحی' if is_correction else 'آشپزخانه'} شماره {short_num} برای {table_name}: {dispatch_res['message']}",
        user_id=current_user.id,
    )

    browser_combined = "\n".join(dispatch_res.get("browser_htmls") or [rendered_html])
    return {
        "ticket": ticket,
        "printers_attempted": dispatch_res["printers_attempted"],
        "printers_succeeded": dispatch_res["printers_succeeded"],
        "printers_failed": dispatch_res["printers_failed"],
        "message": dispatch_res["message"],
        "browser_print_required": dispatch_res["has_browser_printer"],
        "browser_ticket_content": browser_combined,
    }


@router.get("/history")
def list_kitchen_receipt_history(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    ticket_type: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin),
):
    """تاریخچه کامل فیش‌های آشپزخانه (عادی و اصلاحی) با قابلیت فیلتر تاریخ/زمان و ارسال مجدد."""
    q = db.query(KitchenTicket)
    if date_from:
        d_from = parse_jalali_or_gregorian_date(date_from)
        if d_from:
            q = q.filter(KitchenTicket.created_at >= datetime.datetime(d_from.year, d_from.month, d_from.day, 0, 0, 0))
    if date_to:
        d_to = parse_jalali_or_gregorian_date(date_to)
        if d_to:
            q = q.filter(KitchenTicket.created_at <= datetime.datetime(d_to.year, d_to.month, d_to.day, 23, 59, 59))
    if ticket_type:
        if ticket_type == "correction":
            q = q.filter(KitchenTicket.ticket_type == "change")
        elif ticket_type == "standard":
            q = q.filter(KitchenTicket.ticket_type == "new")
        else:
            q = q.filter(KitchenTicket.ticket_type == ticket_type)
    if status_filter:
        q = q.filter(KitchenTicket.status == status_filter)

    rows = q.order_by(KitchenTicket.created_at.desc()).limit(limit).all()
    results = []
    search_low = (search or "").strip().lower()
    for t in rows:
        snap = {}
        if getattr(t, "snapshot_json", None):
            try:
                snap = json.loads(t.snapshot_json)
            except Exception:
                snap = {}
        short_num = getattr(t, "short_receipt_number", None) or snap.get("short_receipt_number") or extract_short_receipt_number(t.ticket_number, fallback_id=t.id)
        recipient = getattr(t, "recipient_name", None) or snap.get("recipient_name") or "پرسنل"
        items_list = snap.get("items") or []
        if not items_list and t.items_json:
            try:
                items_list = json.loads(t.items_json)
            except Exception:
                items_list = []

        if search_low:
            hay = " ".join([
                str(short_num),
                str(t.table_name or ""),
                str(recipient),
                " ".join(str(i.get("title") or "") + " " + str(i.get("notes") or "") for i in items_list),
            ]).lower()
            if search_low not in hay:
                continue

        dispatches_out = [
            {
                "id": d.id,
                "printer_id": d.printer_id,
                "printer_name": d.printer_name,
                "status": d.status,
                "error_message": d.error_message,
                "attempt_count": d.attempt_count,
                "dispatched_at": d.dispatched_at.isoformat() + "Z" if d.dispatched_at else None,
                "dispatched_at_jalali": format_datetime_shamsi_local(d.dispatched_at) if d.dispatched_at else None,
            }
            for d in (t.dispatches or [])
        ]
        results.append({
            "id": t.id,
            "short_receipt_number": short_num,
            "ticket_number": t.ticket_number,
            "ticket_type": t.ticket_type,
            "is_correction": bool(snap.get("is_correction", t.ticket_type == "change")),
            "table_id": t.table_id,
            "table_name": t.table_name or "سفارش کافه",
            "recipient_name": recipient,
            "status": t.status,
            "resend_count": int(getattr(t, "resend_count", 0) or 0),
            "items": items_list,
            "printer_names": snap.get("printer_names") or list({d["printer_name"] for d in dispatches_out}),
            "dispatches": dispatches_out,
            "created_at": t.created_at.isoformat() + "Z" if t.created_at else None,
            "created_at_jalali": format_datetime_shamsi_local(t.created_at) if t.created_at else None,
        })
    return results


@router.get("/{ticket_id}/html", response_class=HTMLResponse)
def get_kitchen_ticket_snapshot_html(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    """نمایش HTML دقیق اسنپ‌شات ذخیره‌شده فیش آشپزخانه."""
    ticket = db.query(KitchenTicket).filter(KitchenTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="فیش آشپزخانه یافت نشد")
    if getattr(ticket, "rendered_html", None):
        return HTMLResponse(content=ticket.rendered_html)
    if getattr(ticket, "snapshot_json", None):
        snap = json.loads(ticket.snapshot_json)
    else:
        diffs = json.loads(ticket.items_json or "[]")
        snap = build_kitchen_receipt_snapshot(
            ticket_number=ticket.ticket_number,
            ticket_id=ticket.id,
            table_label=ticket.table_name or "سفارش کافه",
            recipient_name=getattr(ticket, "recipient_name", None) or "پرسنل",
            items=diffs,
            is_correction=(ticket.ticket_type == "change"),
            created_at=ticket.created_at,
        )
    tpl = get_print_template_settings(db)
    return HTMLResponse(
        content=render_kitchen_receipt_html(
            snap,
            font_family=tpl.get("receipt_font_family") or "Vazirmatn",
            font_size=int(tpl.get("receipt_font_size") or 20),
        )
    )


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


@router.post("/{ticket_id}/resend", response_model=KitchenDispatchResponse)
@router.post("/{ticket_id}/retry", response_model=KitchenDispatchResponse)
def resend_kitchen_ticket_snapshot(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin),
):
    """
    ارسال مجدد فیش آشپزخانه دقیقاً بر اساس اسنپ‌شات تغییرناپذیر (immutable snapshot) ذخیره‌شده،
    نه داده‌های ویرایش‌شده فعلی منو یا سفارش. رویداد ارسال مجدد در لاگ ممیزی ثبت می‌شود.
    """
    ticket = db.query(KitchenTicket).filter(KitchenTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="فیش آشپزخانه یافت نشد")

    # Always reproduce from immutable stored snapshot
    if getattr(ticket, "snapshot_json", None):
        stored_snapshot = json.loads(ticket.snapshot_json)
    else:
        diffs = json.loads(ticket.items_json or "[]")
        stored_snapshot = build_kitchen_receipt_snapshot(
            ticket_number=ticket.ticket_number,
            ticket_id=ticket.id,
            table_label=ticket.table_name or "سفارش کافه",
            recipient_name=getattr(ticket, "recipient_name", None) or "پرسنل",
            items=diffs,
            is_correction=(ticket.ticket_type == "change"),
            created_at=ticket.created_at,
        )

    assigned_ids = stored_snapshot.get("printer_ids") or [
        d.printer_id for d in (ticket.dispatches or []) if d.printer_id is not None
    ]
    printers: List[KitchenPrinter] = []
    if assigned_ids:
        printers = db.query(KitchenPrinter).filter(
            KitchenPrinter.id.in_(list(set(assigned_ids))),
            KitchenPrinter.is_active == True,
        ).all()
        if not printers:
            raise HTTPException(
                status_code=409,
                detail="چاپگرهای این فیش دیگر فعال نیستند؛ برای ارسال مجدد ابتدا چاپگر را فعال کنید.",
            )
    else:
        printers = db.query(KitchenPrinter).filter(
            KitchenPrinter.is_active == True,
            KitchenPrinter.is_kitchen_selected == True,
        ).all()

    stored_per_printer: Dict[int, Dict[str, Any]] = {}
    raw_per_printer = getattr(ticket, "per_printer_snapshots_json", None)
    if raw_per_printer:
        try:
            stored_per_printer = {int(pid): snap for pid, snap in json.loads(raw_per_printer).items()}
        except (ValueError, TypeError, AttributeError):
            stored_per_printer = {}

    # Replay each printer's own immutable snapshot; legacy tickets without the
    # per-printer map keep the previous master-snapshot behaviour.
    per_printer_snaps: Dict[int, Dict[str, Any]] = {
        p.id: stored_per_printer[p.id] for p in printers if p.id in stored_per_printer
    }
    for p in printers:
        per_printer_snaps.setdefault(p.id, stored_snapshot)

    dispatch_res = _dispatch_snapshot_list(
        db=db,
        ticket=ticket,
        printers=printers,
        per_printer_snapshots=per_printer_snaps,
        fallback_snapshot=stored_snapshot,
        retry_only_failed=ticket.status in ("failed", "partial_failed"),
    )

    ticket.resend_count = int(getattr(ticket, "resend_count", 0) or 0) + 1
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    short_num = stored_snapshot.get("short_receipt_number") or getattr(ticket, "short_receipt_number", None) or str(ticket.id)
    log_action(
        db,
        username=current_user.username,
        action="RESEND_KITCHEN_TICKET",
        entity="KitchenTicket",
        entity_id=str(ticket.id),
        details=f"ارسال مجدد (دفعه {ticket.resend_count}) فیش شماره {short_num} از اسنپ‌شات اصلی ({ticket.table_name}): {dispatch_res['message']}",
        user_id=current_user.id,
    )

    browser_combined = "\n".join(dispatch_res.get("browser_htmls") or [getattr(ticket, "rendered_html", "") or ticket.raw_content])
    return {
        "ticket": ticket,
        "printers_attempted": dispatch_res["printers_attempted"],
        "printers_succeeded": dispatch_res["printers_succeeded"],
        "printers_failed": dispatch_res["printers_failed"],
        "message": f"ارسال مجدد فیش #{short_num}: {dispatch_res['message']}",
        "browser_print_required": dispatch_res["has_browser_printer"],
        "browser_ticket_content": browser_combined,
    }
