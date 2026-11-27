from app.core import format_datetime_shamsi
from typing import List, Optional, Any
from datetime import datetime, date, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse, StreamingResponse
import io
import html
from app.services.excel_export_service import build_invoices_excel
from sqlalchemy.orm import Session
from sqlalchemy import desc, or_, func

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_manager_or_admin, require_salon_or_above
from app.models.user import User
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.models.customer import Customer, CustomerPointsTransaction
from app.models.session import GameSession, SessionParticipant, Checkout, GameSessionSegment
from app.models.order import Order, OrderItem, Product
from app.models.table import CafeTable
from app.models.boardgame import Boardgame
from app.models.inventory import InvoiceInventoryProcessing, InventoryTransaction
from app.schemas.invoice import InvoiceOut, InvoiceDetailOut, InvoiceUpdate, InvoiceVoidRequest, ManualInvoiceCreate
from app.models.game_service import GameServiceItem, SessionGameService
from app.services.billing_service import (
    recalculate_customer_stats,
    calculate_participant_cost,
    get_game_service_hourly_price,
    get_billing_interval_minutes,
    get_billing_grace_period_minutes,
    get_tax_settings,
    get_points_award_rate,
    get_max_billable_hours
)
from app.services.session_service import to_utc_naive
from app.services.audit_service import log_action

router = APIRouter()


def _reverse_invoice_loyalty_points(db: Session, invoice: Invoice, reason_text: str, now: datetime):
    if int(invoice.points_earned or 0) <= 0:
        return
    reversed_any = False
    if invoice.session and not invoice.participant_id:
        for p in invoice.session.participants:
            if p.customer_id and int(p.points_earned or 0) > 0:
                db.add(CustomerPointsTransaction(
                    customer_id=p.customer_id,
                    points_change=-int(p.points_earned),
                    reason=reason_text,
                    session_id=invoice.session_id,
                    created_at=now
                ))
                p.points_earned = 0
                reversed_any = True
    if not reversed_any and invoice.customer_id:
        db.add(CustomerPointsTransaction(
            customer_id=invoice.customer_id,
            points_change=-int(invoice.points_earned),
            reason=reason_text,
            session_id=invoice.session_id,
            created_at=now
        ))


@router.get("", response_model=List[InvoiceOut])
def list_invoices(
    invoice_number: Optional[str] = None,
    customer_id: Optional[int] = None,
    customer_name: Optional[str] = None,
    customer_phone: Optional[str] = None,
    table_id: Optional[int] = None,
    table_number: Optional[int] = None,
    boardgame_id: Optional[int] = None,
    boardgame_ids: Optional[str] = None,
    product_ids: Optional[str] = None,
    employee_id: Optional[int] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    payment_status: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    include_voided: bool = True,
    only_deleted: bool = False,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    if only_deleted or (status_filter and status_filter.upper() in ["DELETED", "TRASH"]):
        query = db.query(Invoice).filter(Invoice.is_deleted == True)
    else:
        query = db.query(Invoice).filter(Invoice.is_deleted == False)
        if status_filter and status_filter.upper() not in ["ALL", ""]:
            query = query.filter(Invoice.status == status_filter)

    if invoice_number:
        query = query.filter(Invoice.invoice_number.ilike(f"%{invoice_number}%"))
    if customer_id:
        query = query.filter(Invoice.customer_id == customer_id)
    if customer_name or customer_phone:
        query = query.join(Customer, Invoice.customer_id == Customer.id, isouter=True)
        if customer_name:
            query = query.filter(Customer.name.ilike(f"%{customer_name}%"))
        if customer_phone:
            query = query.filter(Customer.phone.ilike(f"%{customer_phone}%"))
    if table_id:
        query = query.filter(Invoice.table_id == table_id)
    if table_number:
        query = query.join(CafeTable, Invoice.table_id == CafeTable.id, isouter=True).filter(CafeTable.table_number == table_number)
    if boardgame_ids:
        try:
            bg_ids = [int(b.strip()) for b in boardgame_ids.split(',') if b.strip()]
            if bg_ids:
                query = query.join(GameSession, Invoice.session_id == GameSession.id, isouter=True).filter(
                    or_(
                        GameSession.boardgame_id.in_(bg_ids),
                        GameSession.id.in_(
                            db.query(GameSessionSegment.session_id).filter(GameSessionSegment.boardgame_id.in_(bg_ids))
                        )
                    )
                ).distinct()
        except ValueError:
            pass
    elif boardgame_id:
        query = query.join(GameSession, Invoice.session_id == GameSession.id, isouter=True).filter(
            or_(
                GameSession.boardgame_id == boardgame_id,
                GameSession.id.in_(
                    db.query(GameSessionSegment.session_id).filter(GameSessionSegment.boardgame_id == boardgame_id)
                )
            )
        )
    if product_ids:
        try:
            pids = [int(p.strip()) for p in product_ids.split(',') if p.strip()]
            if pids:
                query = query.join(InvoiceItem, Invoice.id == InvoiceItem.invoice_id).filter(InvoiceItem.product_id.in_(pids)).distinct()
        except ValueError:
            pass
    if employee_id:
        query = query.filter(Invoice.created_by_id == employee_id)
    if not (only_deleted or (status_filter and status_filter.upper() in ["DELETED", "TRASH"])):
        if payment_status:
            query = query.filter(or_(Invoice.payment_status == payment_status, Invoice.status == payment_status.upper()))
        if not include_voided:
            query = query.filter(Invoice.is_voided == False, Invoice.status != "VOID", Invoice.status != "CANCELLED")
    if start_date:
        query = query.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        query = query.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
    if min_amount is not None:
        query = query.filter(Invoice.final_amount >= min_amount)
    if max_amount is not None:
        query = query.filter(Invoice.final_amount <= max_amount)

    return query.order_by(desc(Invoice.created_at)).offset(skip).limit(limit).all()

@router.get("/export/excel")
def export_invoices_excel(
    invoice_ids: Optional[str] = None,
    customer_name: Optional[str] = None,
    table_id: Optional[int] = None,
    table_number: Optional[int] = None,
    boardgame_id: Optional[int] = None,
    boardgame_ids: Optional[str] = None,
    product_ids: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    payment_method: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    search: Optional[str] = None,
    only_deleted: bool = False,
    export_type: str = "all",
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    query = db.query(Invoice)

    if only_deleted or (status_filter and status_filter.upper() in ["DELETED", "TRASH"]):
        query = query.filter(Invoice.is_deleted == True)
    else:
        query = query.filter(Invoice.is_deleted == False)

    if invoice_ids:
        try:
            ids = [int(i.strip()) for i in invoice_ids.split(",") if i.strip()]
            if ids:
                query = query.filter(Invoice.id.in_(ids))
        except ValueError:
            pass

    if status_filter and status_filter.upper() not in ["ALL", "DELETED", "TRASH"]:
        query = query.filter(Invoice.status == status_filter)

    if payment_method and payment_method.upper() != "ALL":
        query = query.filter(Invoice.payment_method == payment_method)

    if table_id:
        query = query.filter(Invoice.table_id == table_id)
    if boardgame_ids:
        try:
            bg_ids = [int(b.strip()) for b in boardgame_ids.split(',') if b.strip()]
            if bg_ids:
                query = query.join(GameSession, Invoice.session_id == GameSession.id, isouter=True).filter(
                    or_(
                        GameSession.boardgame_id.in_(bg_ids),
                        GameSession.id.in_(
                            db.query(GameSessionSegment.session_id).filter(GameSessionSegment.boardgame_id.in_(bg_ids))
                        )
                    )
                ).distinct()
        except ValueError:
            pass
    elif boardgame_id:
        query = query.join(GameSession, Invoice.session_id == GameSession.id, isouter=True).filter(
            or_(
                GameSession.boardgame_id == boardgame_id,
                GameSession.id.in_(
                    db.query(GameSessionSegment.session_id).filter(GameSessionSegment.boardgame_id == boardgame_id)
                )
            )
        )
    if product_ids:
        try:
            pids = [int(p.strip()) for p in product_ids.split(',') if p.strip()]
            if pids:
                query = query.join(InvoiceItem, Invoice.id == InvoiceItem.invoice_id).filter(InvoiceItem.product_id.in_(pids)).distinct()
        except ValueError:
            pass

    if start_date:
        query = query.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        query = query.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))

    if search:
        search_term = f"%{search.strip()}%"
        query = query.outerjoin(Customer, Invoice.customer_id == Customer.id).outerjoin(CafeTable, Invoice.table_id == CafeTable.id).filter(
            or_(
                Invoice.invoice_number.ilike(search_term),
                Customer.name.ilike(search_term),
                Customer.phone.ilike(search_term),
                Invoice.notes.ilike(search_term)
            )
        )

    invoices = query.order_by(desc(Invoice.created_at)).all()
    excel_bytes = build_invoices_excel(invoices, export_type=export_type)

    filename = f"invoices_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(excel_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Access-Control-Expose-Headers": "Content-Disposition"
        }
    )



def _resolve_player_club_customer(
    db: Session,
    customer_id: Optional[int],
    membership_id: Optional[str],
    phone: Optional[str],
    name: Optional[str],
    membership_status: str
) -> Optional[Customer]:
    if customer_id:
        cust = db.query(Customer).filter(Customer.id == customer_id).first()
        if cust:
            return cust
    search_token = (membership_id or phone or "").strip()
    if search_token:
        cust = db.query(Customer).filter(
            or_(
                Customer.phone == search_token,
                Customer.name == search_token
            )
        ).first()
        if cust:
            return cust
    if membership_status == "member" and name and name.strip():
        cust = db.query(Customer).filter(Customer.name == name.strip()).first()
        if cust:
            return cust
    return None


@router.post("/manual", response_model=InvoiceOut)
@router.post("", response_model=InvoiceOut)
def create_manual_invoice(
    payload: ManualInvoiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    """
    ثبت فاکتور دستی / قدیمی (Historical & Manual Invoice):
    - امکان تعیین تاریخ و ساعت دقیق صدور (created_at) و تسویه (checkout_time) در گذشته
    - مدیریت پویا و مجزای بازیکنان با نرخ ساعتی دستی (Snapshot) و اتصال هر بازیکن به باشگاه مشتریان
    - افزودن سفارشات کافه و خدمات بردگیم با قیمت واحد کاملاً قابل ویرایش دستی (price_at_time_of_invoice)
    - امکان تعیین درصد یا مبلغ مالیات به صورت دستی
    - ثبت علامت is_manual=True و is_historical=True بدون تغییر وضعیت میزها یا بردگیم‌های فعال فعلی
    """
    import json
    from app.services.session_service import validate_payment_method
    from app.services.billing_service import (
        calculate_single_player_entry,
        distribute_loyalty_points,
    )
    from app.services.customer_service import award_customer_points

    if not payload.players and not payload.cafe_items and not payload.game_service_items:
        raise HTTPException(
            status_code=400,
            detail="فاکتور دستی باید حداقل شامل یک بازیکن، یک سفارش کافه یا یک خدمت بردگیم باشد"
        )

    inv_created_at = to_utc_naive(payload.created_at) if payload.created_at else datetime.utcnow()
    inv_checkout_time = to_utc_naive(payload.checkout_time) if payload.checkout_time else inv_created_at
    if inv_checkout_time < inv_created_at:
        inv_checkout_time = inv_created_at

    clean_pm = validate_payment_method(db, payload.payment_method or "card")

    # 1. Process Per-Player Boardgame Entries (Snapshot hourlyRate & Club Discount)
    normalized_players = []
    players_game_fee = 0.0
    max_dur_mins = 0.0
    attached_club_customer_ids: List[int] = []

    for idx, p_in in enumerate(payload.players or []):
        if p_in.duration is None or float(p_in.duration) <= 0:
            raise HTTPException(status_code=400, detail=f"مدت بازی برای بازیکن ردیف {idx + 1} باید بزرگتر از صفر باشد")
        if p_in.hourlyRate is None or float(p_in.hourlyRate) < 0:
            raise HTTPException(status_code=400, detail=f"نرخ ساعتی برای بازیکن ردیف {idx + 1} نمی‌تواند منفی یا خالی باشد")

        cust_obj = _resolve_player_club_customer(
            db=db,
            customer_id=p_in.customer_id,
            membership_id=p_in.membershipId,
            phone=p_in.phone,
            name=p_in.name,
            membership_status=p_in.membershipStatus or "non_member"
        )

        eff_membership_status = p_in.membershipStatus or ("member" if (cust_obj and cust_obj.is_club_member) else "non_member")
        eff_discount_type = p_in.discountType or "percent"
        eff_discount = float(p_in.discount or 0.0)

        # If linked to a club member and discount wasn't manually overridden, auto-apply member tier discount if available
        if cust_obj and cust_obj.is_club_member:
            if cust_obj.id not in attached_club_customer_ids:
                attached_club_customer_ids.append(cust_obj.id)

        hourly_rate_snapshot = float(
            p_in.price_at_time_of_invoice
            if p_in.price_at_time_of_invoice is not None
            else p_in.hourlyRate
        )

        calc_res = calculate_single_player_entry(
            duration=float(p_in.duration),
            duration_unit=p_in.durationUnit or "minutes",
            hourly_rate=hourly_rate_snapshot,
            discount_type=eff_discount_type,
            discount=eff_discount,
        )
        dur_mins = calc_res["duration_minutes"]
        max_dur_mins = max(max_dur_mins, dur_mins)
        final_amt = calc_res["final_amount"]
        players_game_fee += final_amt

        clean_name = (p_in.name or "").strip() or (cust_obj.name if cust_obj else f"بازیکن {idx + 1}")
        clean_phone = (p_in.phone or p_in.membershipId or "").strip() or (cust_obj.phone if cust_obj else "")
        lvl_name = (
            cust_obj.membership_level.persian_name
            if (cust_obj and cust_obj.membership_level)
            else p_in.membershipLevelName
        )

        normalized_players.append({
            "name": clean_name,
            "customer_id": cust_obj.id if cust_obj else p_in.customer_id,
            "phone": clean_phone,
            "membershipStatus": eff_membership_status,
            "membershipId": clean_phone or (p_in.membershipId or "").strip(),
            "membershipLevelName": lvl_name,
            "duration": float(p_in.duration),
            "durationUnit": p_in.durationUnit or "minutes",
            "durationMinutes": dur_mins,
            "hourlyRate": hourly_rate_snapshot,
            "price_at_time_of_invoice": hourly_rate_snapshot,
            "discountType": eff_discount_type,
            "discount": eff_discount,
            "discountAmount": calc_res["discount_amount"],
            "grossAmount": calc_res["gross_amount"],
            "finalAmount": final_amt,
        })

    # 2. Process Extra Boardgame Services (e.g. game rental, table service fee, Mafia/event) with manual unit_price snapshot
    processed_game_services = []
    extra_services_fee = 0.0
    for gs_in in (payload.game_service_items or []):
        qty = float(gs_in.quantity or 0.0)
        if qty <= 0:
            continue
        gs_id = gs_in.game_service_id
        title = (gs_in.title or "").strip()
        raw_unit = gs_in.price_at_time_of_invoice if gs_in.price_at_time_of_invoice is not None else gs_in.unit_price
        gs_obj = db.query(GameServiceItem).filter(GameServiceItem.id == gs_id).first() if gs_id else None
        if gs_obj:
            if not title:
                title = gs_obj.name
            if raw_unit is None:
                raw_unit = float(gs_obj.price or 0.0)
        unit_price_snapshot = max(0.0, float(raw_unit if raw_unit is not None else 0.0))
        if not title:
            title = "خدمت بردگیم / سرویس میز"
        tot_price = float(gs_in.total_price) if gs_in.total_price is not None else round(qty * unit_price_snapshot)
        extra_services_fee += tot_price
        processed_game_services.append({
            "game_service_id": gs_id,
            "participant_id": gs_in.participant_id,
            "title": title,
            "quantity": qty,
            "unit_price": unit_price_snapshot,
            "price_at_time_of_invoice": unit_price_snapshot,
            "total_price": tot_price,
            "notes": f"[EXTRA_SERVICE] {gs_in.notes or ''}".strip(),
        })

    # 3. Process Cafe Order Items with manual unit_price snapshot
    processed_cafe_items = []
    total_orders_fee = 0.0
    for c_in in (payload.cafe_items or []):
        qty = float(c_in.quantity or 0.0)
        if qty <= 0:
            continue
        prod_id = c_in.product_id
        title = (c_in.title or "").strip()
        raw_unit = c_in.price_at_time_of_invoice if c_in.price_at_time_of_invoice is not None else c_in.unit_price
        prod_obj = db.query(Product).filter(Product.id == prod_id).first() if prod_id else None
        if prod_obj:
            if not title:
                title = prod_obj.persian_name or prod_obj.name
            if raw_unit is None:
                raw_unit = float(prod_obj.price or 0.0)
        unit_price_snapshot = max(0.0, float(raw_unit if raw_unit is not None else 0.0))
        if not title:
            title = "آیتم کافه"
        tot_price = float(c_in.total_price) if c_in.total_price is not None else round(qty * unit_price_snapshot)
        total_orders_fee += tot_price
        processed_cafe_items.append({
            "product_id": prod_obj.id if prod_obj else None,
            "participant_id": c_in.participant_id,
            "title": title,
            "quantity": qty,
            "unit_price": unit_price_snapshot,
            "price_at_time_of_invoice": unit_price_snapshot,
            "total_price": tot_price,
            "notes": c_in.notes,
        })

    # 4. Resolve Primary Customer & Table & Historical Session
    primary_customer_id = payload.customer_id or (attached_club_customer_ids[0] if attached_club_customer_ids else None)
    if primary_customer_id:
        p_cust = db.query(Customer).filter(Customer.id == primary_customer_id).first()
        if p_cust and p_cust.is_club_member and p_cust.id not in attached_club_customer_ids:
            attached_club_customer_ids.append(p_cust.id)

    is_non_bg = bool(payload.is_non_boardgame or (len(normalized_players) == 0 and len(processed_game_services) == 0))
    session_obj: Optional[GameSession] = None

    if not is_non_bg:
        target_table_id = payload.table_id
        if not target_table_id:
            first_tbl = db.query(CafeTable).order_by(CafeTable.table_number.asc()).first()
            if first_tbl:
                target_table_id = first_tbl.id
        target_bg_id = payload.boardgame_id
        if not target_bg_id:
            first_bg = db.query(Boardgame).order_by(Boardgame.id.asc()).first()
            if first_bg:
                target_bg_id = first_bg.id

        if target_table_id and target_bg_id:
            eff_dur = max_dur_mins if max_dur_mins > 0 else 60.0
            sess_start = inv_created_at
            sess_end = inv_checkout_time if inv_checkout_time > inv_created_at else (inv_created_at + timedelta(minutes=eff_dur))
            session_obj = GameSession(
                table_id=target_table_id,
                boardgame_id=target_bg_id,
                customer_id=primary_customer_id,
                staff_user_id=current_user.id,
                number_of_players=max(1, len(normalized_players)),
                start_time=sess_start,
                end_time=sess_end,
                duration_minutes=round(eff_dur, 1),
                status="completed",
                notes=f"[MANUAL_HISTORICAL] {payload.notes or 'فاکتور دستی گذشته'}"[:250],
                created_at=inv_created_at,
            )
            db.add(session_obj)
            db.flush()

            # Add completed GameSessionSegment so boardgame analytics reflect historical play without changing live status
            db.add(GameSessionSegment(
                session_id=session_obj.id,
                boardgame_id=target_bg_id,
                start_time=sess_start,
                end_time=sess_end,
                created_by_id=current_user.id,
                notes="ثبت از طریق فاکتور دستی/قدیمی"
            ))
            bg_obj = db.query(Boardgame).filter(Boardgame.id == target_bg_id).first()
            if bg_obj:
                bg_obj.times_played = int(bg_obj.times_played or 0) + 1
                bg_obj.total_play_minutes = float(bg_obj.total_play_minutes or 0.0) + eff_dur

            for p_data in normalized_players:
                p_dur = float(p_data["durationMinutes"] or eff_dur)
                sp = SessionParticipant(
                    session_id=session_obj.id,
                    customer_id=p_data["customer_id"],
                    name=p_data["name"],
                    phone=p_data["phone"] or None,
                    join_time=sess_start,
                    leave_time=sess_start + timedelta(minutes=p_dur),
                    status="completed",
                    actual_minutes=p_dur,
                    billable_minutes=p_dur,
                    applied_hourly_rate=p_data["hourlyRate"],
                    price_at_time_of_invoice=p_data["price_at_time_of_invoice"],
                    total_charge=p_data["finalAmount"],
                )
                sp.is_club_member = (p_data["membershipStatus"] == "member")
                db.add(sp)
            db.flush()

    # 5. Calculate Totals, Discounts, and Manual/Custom Tax
    total_game_fee = round(players_game_fee + extra_services_fee)
    total_orders_fee = round(total_orders_fee)
    subtotal = total_game_fee + total_orders_fee
    discount_amount = max(0.0, round(float(payload.discount_amount or 0.0)))
    taxable_base = max(0.0, subtotal - discount_amount)

    inv_tax_enabled = bool(payload.tax_enabled)
    inv_tax_rate = 0.0
    inv_tax_amount = 0.0
    inv_tax_label = (payload.tax_label or "").strip() or "مالیات ارزش افزوده"

    if inv_tax_enabled:
        if payload.tax_mode == "fixed" and payload.tax_amount is not None:
            inv_tax_amount = max(0.0, round(float(payload.tax_amount)))
            inv_tax_rate = round((inv_tax_amount / taxable_base) * 100.0, 2) if taxable_base > 0 else float(payload.tax_rate or 0.0)
        else:
            if payload.tax_rate is not None and float(payload.tax_rate) >= 0:
                inv_tax_rate = float(payload.tax_rate)
            else:
                _, cfg_rate, cfg_label = get_tax_settings(db)
                inv_tax_rate = cfg_rate
                if not payload.tax_label:
                    inv_tax_label = cfg_label
            inv_tax_amount = round(taxable_base * (inv_tax_rate / 100.0))

    final_amount = max(0.0, taxable_base + inv_tax_amount)

    # 6. Calculate Loyalty Points for Club Members
    pts_rate = get_points_award_rate(db)
    points_earned = int(taxable_base * (pts_rate / 100.0)) if attached_club_customer_ids else 0
    points_distribution = distribute_loyalty_points(points_earned, attached_club_customer_ids, db=db)

    if session_obj and points_distribution:
        for sp in session_obj.participants:
            if sp.customer_id and sp.customer_id in points_distribution:
                sp.points_earned = points_distribution[sp.customer_id]

    # 7. Create Historical Order & OrderItems if cafe items are linked to catalog products
    created_order_items_map = {}
    catalog_cafe_items = [ci for ci in processed_cafe_items if ci["product_id"] is not None]
    if catalog_cafe_items:
        hist_order = Order(
            customer_id=primary_customer_id,
            table_id=payload.table_id or (session_obj.table_id if session_obj else None),
            session_id=session_obj.id if session_obj else None,
            staff_user_id=current_user.id,
            status="delivered",
            payment_status="paid" if (payload.payment_status or "paid").lower() == "paid" else "unpaid",
            total_price=sum(ci["total_price"] for ci in catalog_cafe_items),
            notes="سفارش ثبت‌شده در فاکتور دستی/قدیمی",
            created_at=inv_created_at,
        )
        db.add(hist_order)
        db.flush()
        for idx_ci, ci in enumerate(processed_cafe_items):
            if ci["product_id"] is not None:
                oi = OrderItem(
                    order_id=hist_order.id,
                    product_id=ci["product_id"],
                    participant_id=ci["participant_id"],
                    quantity=max(1, int(round(ci["quantity"]))),
                    unit_price=ci["unit_price"],
                    price_at_time_of_invoice=ci["price_at_time_of_invoice"],
                    total_price=ci["total_price"],
                    is_shared=True,
                    is_paid=True,
                )
                db.add(oi)
                db.flush()
                created_order_items_map[idx_ci] = oi.id

    # 8. Create Invoice Record
    ts_str = inv_created_at.strftime("%Y%m%d%H%M%S")
    rand_suffix = int(datetime.utcnow().timestamp() * 1000) % 10000
    inv_num = f"INV-MAN-{ts_str}-{rand_suffix}"

    eff_notes = payload.notes or "فاکتور دستی / قدیمی"
    if is_non_bg and "غیر بردگیم" not in eff_notes:
        eff_notes = f"{eff_notes} (غیر بردگیم)".strip()

    invoice = Invoice(
        invoice_number=inv_num,
        session_id=session_obj.id if session_obj else None,
        table_id=payload.table_id or (session_obj.table_id if session_obj else None),
        customer_id=primary_customer_id,
        created_by_id=current_user.id,
        status=(payload.status or "PAID").upper(),
        payment_status=(payload.payment_status or "paid").lower(),
        payment_method=clean_pm,
        subtotal=subtotal,
        game_service_fee=total_game_fee,
        orders_fee=total_orders_fee,
        discount_amount=discount_amount,
        final_amount=final_amount,
        points_earned=points_earned,
        tax_enabled=inv_tax_enabled,
        tax_rate=inv_tax_rate,
        taxable_base=taxable_base,
        tax_amount=inv_tax_amount,
        tax_label=inv_tax_label if inv_tax_enabled else None,
        is_manual=True,
        is_historical=True,
        checkout_time=inv_checkout_time,
        created_at=inv_created_at,
        notes=eff_notes,
    )
    db.add(invoice)
    db.flush()

    # 9. Create InvoiceItem for Players Boardgame Entry
    if normalized_players:
        p_count = len(normalized_players)
        avg_unit = round(players_game_fee / p_count) if p_count > 0 else 0.0
        db.add(InvoiceItem(
            invoice_id=invoice.id,
            item_type="game_service",
            title="ورودی بردگیم",
            quantity=float(p_count),
            unit_price=float(avg_unit),
            price_at_time_of_invoice=float(avg_unit),
            total_price=float(players_game_fee),
            actual_minutes=float(max_dur_mins),
            billable_minutes=float(max_dur_mins),
            notes=json.dumps({"players": normalized_players}, ensure_ascii=False),
        ))

    # 10. Create InvoiceItems for Extra Boardgame Services
    for gs in processed_game_services:
        db.add(InvoiceItem(
            invoice_id=invoice.id,
            item_type="game_service",
            participant_id=gs["participant_id"],
            title=gs["title"],
            quantity=gs["quantity"],
            unit_price=gs["unit_price"],
            price_at_time_of_invoice=gs["price_at_time_of_invoice"],
            total_price=gs["total_price"],
            notes=gs["notes"],
        ))

    # 11. Create InvoiceItems for Cafe Orders
    for idx_ci, ci in enumerate(processed_cafe_items):
        db.add(InvoiceItem(
            invoice_id=invoice.id,
            item_type="product",
            product_id=ci["product_id"],
            order_item_id=created_order_items_map.get(idx_ci),
            participant_id=ci["participant_id"],
            title=ci["title"],
            quantity=ci["quantity"],
            unit_price=ci["unit_price"],
            price_at_time_of_invoice=ci["price_at_time_of_invoice"],
            total_price=ci["total_price"],
            notes=ci["notes"],
        ))

    db.flush()

    # 12. Create Payment & Checkout Records
    if invoice.payment_status in ["paid", "PAID"] and final_amount >= 0:
        db.add(Payment(
            invoice_id=invoice.id,
            amount=final_amount,
            payment_method=clean_pm,
            status="success",
            staff_user_id=current_user.id,
            created_at=inv_checkout_time,
        ))

    if session_obj:
        db.add(Checkout(
            session_id=session_obj.id,
            table_id=invoice.table_id,
            customer_id=primary_customer_id,
            start_time=session_obj.start_time,
            end_time=session_obj.end_time or inv_checkout_time,
            checkout_time=inv_checkout_time,
            duration_minutes=session_obj.duration_minutes or max_dur_mins or 60.0,
            game_fee=total_game_fee,
            orders_fee=total_orders_fee,
            total_amount=subtotal,
            discount_amount=discount_amount,
            final_amount=final_amount,
            points_earned=points_earned,
            is_manual=True,
            is_historical=True,
            payment_method=clean_pm,
            staff_user_id=current_user.id,
            notes=eff_notes[:250] if eff_notes else None,
            created_at=inv_created_at,
        ))

    # 13. Award Loyalty Points & Recalculate Customer Stats
    for cid, pts in points_distribution.items():
        if pts > 0:
            db.add(CustomerPointsTransaction(
                customer_id=cid,
                points_change=pts,
                reason=f"امتیاز فاکتور دستی {inv_num}",
                session_id=session_obj.id if session_obj else None,
                created_at=inv_created_at,
            ))

    if payload.deduct_inventory and catalog_cafe_items:
        from app.services.inventory_service import deduct_inventory_for_invoice
        deduct_inventory_for_invoice(db, invoice, user_id=current_user.id)

    db.commit()
    db.refresh(invoice)

    all_affected_cids = set(attached_club_customer_ids)
    if primary_customer_id:
        all_affected_cids.add(primary_customer_id)
    for p_data in normalized_players:
        if p_data.get("customer_id"):
            all_affected_cids.add(p_data["customer_id"])

    for cid in all_affected_cids:
        try:
            recalculate_customer_stats(db, cid)
        except Exception:
            pass
    if all_affected_cids:
        db.commit()
        db.refresh(invoice)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_MANUAL_INVOICE",
        entity="Invoice",
        entity_id=str(invoice.id),
        details=f"ثبت فاکتور دستی/قدیمی {invoice.invoice_number} برای تاریخ {format_datetime_shamsi(inv_created_at)} به مبلغ نهایی {int(final_amount):,} تومان",
        user_id=current_user.id,
    )

    return invoice


@router.get("/{invoice_id}", response_model=InvoiceDetailOut)
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")

    out = InvoiceDetailOut.from_orm(invoice)
    if invoice.session:
        session = invoice.session
        out.game_segments = [
            {
                "id": seg.id,
                "boardgame_name": seg.boardgame.persian_name if seg.boardgame else "",
                "start_time": seg.start_time,
                "end_time": seg.end_time,
                "duration_minutes": round(max(0, (to_utc_naive(seg.end_time or invoice.created_at) - to_utc_naive(seg.start_time)).total_seconds() / 60.0), 1)
            }
            for seg in session.segments
        ]
        out.participants = [
            {
                "id": p.id,
                "name": p.name,
                "customer_id": p.customer_id,
                "is_club_member": p.is_club_member,
                "join_time": p.join_time,
                "leave_time": p.leave_time,
                "actual_minutes": p.actual_minutes,
                "billable_minutes": p.billable_minutes,
                "total_charge": p.total_charge,
                "status": p.status
            }
            for p in session.participants
        ]
    return out

@router.put("/{invoice_id}", response_model=InvoiceOut)
def update_invoice(
    invoice_id: int,
    inv_in: InvoiceUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.is_deleted == False).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")

    if invoice.is_voided:
        raise HTTPException(status_code=400, detail="امکان ویرایش فاکتور ابطال‌شده وجود ندارد")

    old_discount = invoice.discount_amount
    old_final = invoice.final_amount
    old_method = invoice.payment_method
    old_created_at = invoice.created_at
    old_game_fee = invoice.game_service_fee
    old_orders_fee = invoice.orders_fee
    old_points = int(invoice.points_earned or 0)

    update_data = inv_in.dict(exclude_unset=True)

    # 1. Update basic fields
    if "notes" in update_data:
        invoice.notes = update_data["notes"]

    if "payment_method" in update_data and update_data["payment_method"]:
        from app.services.session_service import validate_payment_method
        clean_pm = validate_payment_method(db, update_data["payment_method"], allow_existing=old_method)
        invoice.payment_method = clean_pm
        for pmt in invoice.payments:
            pmt.payment_method = clean_pm

    if "created_at" in update_data and update_data["created_at"]:
        new_created = to_utc_naive(update_data["created_at"])
        invoice.created_at = new_created
        for pmt in invoice.payments:
            pmt.created_at = new_created

    if "checkout_time" in update_data and update_data["checkout_time"]:
        invoice.checkout_time = to_utc_naive(update_data["checkout_time"])

    if "table_id" in update_data:
        invoice.table_id = update_data["table_id"]
        if invoice.session and update_data["table_id"]:
            invoice.session.table_id = update_data["table_id"]

    if "customer_id" in update_data:
        invoice.customer_id = update_data["customer_id"]

    if "is_manual" in update_data and update_data["is_manual"] is not None:
        invoice.is_manual = bool(update_data["is_manual"])

    if "is_historical" in update_data and update_data["is_historical"] is not None:
        invoice.is_historical = bool(update_data["is_historical"])

    if "payment_status" in update_data and update_data["payment_status"]:
        invoice.payment_status = update_data["payment_status"]

    if "status" in update_data and update_data["status"]:
        invoice.status = update_data["status"]

    # 2. Update Cafe Items if provided (reversing old inventory and re-deducting new inventory)
    cafe_items_updated = inv_in.cafe_items is not None
    if cafe_items_updated:
        from app.services.inventory_service import reverse_inventory_for_invoice, deduct_inventory_for_invoice
        reverse_inventory_for_invoice(db, invoice, reason="ویرایش اقلام کافه فاکتور", user_id=manager.id)
        db.query(InvoiceInventoryProcessing).filter(InvoiceInventoryProcessing.invoice_id == invoice.id).delete()

        existing_products = [it for it in invoice.items if it.item_type == "product"]
        for it in existing_products:
            db.delete(it)
        db.flush()

        for c_item in inv_in.cafe_items:
            qty = float(c_item.quantity or 0.0)
            if qty <= 0:
                continue
            prod_id = c_item.product_id
            title = c_item.title
            raw_unit = c_item.price_at_time_of_invoice if c_item.price_at_time_of_invoice is not None else c_item.unit_price
            unit_price = float(raw_unit) if raw_unit is not None else None
            if prod_id:
                prod = db.query(Product).filter(Product.id == prod_id).first()
                if prod:
                    if not title:
                        title = prod.persian_name or prod.name
                    if unit_price is None:
                        unit_price = float(prod.price)
            unit_price = max(0.0, float(unit_price if unit_price is not None else 0.0))
            if not title:
                title = "کالای کافه"
            tot_price = float(c_item.total_price) if c_item.total_price is not None else round(qty * unit_price)

            new_it = InvoiceItem(
                invoice_id=invoice.id,
                item_type="product",
                product_id=prod_id,
                participant_id=c_item.participant_id,
                title=title,
                quantity=qty,
                unit_price=unit_price,
                price_at_time_of_invoice=unit_price,
                total_price=tot_price,
                notes=c_item.notes
            )
            db.add(new_it)

    # 3. Update Per-Player Boardgame Entry (players array) or Legacy Aggregate Player Fields
    if inv_in.players is not None:
        import json
        from app.services.billing_service import (
            calculate_single_player_entry,
            get_member_hourly_rate,
            get_non_member_hourly_rate,
        )
        if len(inv_in.players) == 0 and not invoice.is_non_boardgame:
            raise HTTPException(status_code=400, detail="حداقل یک بازیکن باید تعریف شده باشد")

        existing_gs = [
            it for it in invoice.items
            if it.item_type == "game_service" and not (it.notes and "[EXTRA_SERVICE]" in it.notes)
        ]
        for it in existing_gs:
            db.delete(it)
        db.flush()

        normalized_players = []
        total_game_fee = 0.0
        max_dur_mins = 0.0

        for idx, p_in in enumerate(inv_in.players):
            if p_in.duration is None or float(p_in.duration) <= 0:
                raise HTTPException(status_code=400, detail=f"مدت بازی برای ردیف بازیکن {idx + 1} باید بزرگتر از صفر باشد")
            if p_in.hourlyRate is None or float(p_in.hourlyRate) < 0:
                raise HTTPException(status_code=400, detail=f"نرخ ساعتی برای ردیف بازیکن {idx + 1} نمی‌تواند خالی باشد")

            calc_res = calculate_single_player_entry(
                duration=float(p_in.duration),
                duration_unit=p_in.durationUnit or "minutes",
                hourly_rate=float(p_in.hourlyRate),
                discount_type=p_in.discountType or "percent",
                discount=float(p_in.discount or 0.0),
            )
            dur_mins = calc_res["duration_minutes"]
            max_dur_mins = max(max_dur_mins, dur_mins)
            final_amt = calc_res["final_amount"]
            total_game_fee += final_amt

            clean_name = (p_in.name or "").strip() or f"بازیکن {idx + 1}"
            normalized_players.append({
                "name": clean_name,
                "membershipStatus": p_in.membershipStatus or "non_member",
                "membershipId": (p_in.membershipId or "").strip(),
                "duration": float(p_in.duration),
                "durationUnit": p_in.durationUnit or "minutes",
                "durationMinutes": dur_mins,
                "hourlyRate": float(p_in.hourlyRate),
                "discountType": p_in.discountType or "percent",
                "discount": float(p_in.discount or 0.0),
                "discountAmount": calc_res["discount_amount"],
                "finalAmount": final_amt,
            })

        try:
            from sqlalchemy import text
            if db.bind and db.bind.dialect.name == "postgresql":
                with db.begin_nested():
                    db.execute(text("ALTER TABLE invoice_items ALTER COLUMN notes TYPE TEXT"))
        except Exception:
            pass

        player_count = len(normalized_players)
        if player_count > 0:
            avg_unit_price = round(total_game_fee / player_count)
            summary_gs = InvoiceItem(
                invoice_id=invoice.id,
                item_type="game_service",
                title="ورودی بردگیم",
                quantity=float(player_count),
                unit_price=float(avg_unit_price),
                total_price=float(total_game_fee),
                actual_minutes=float(max_dur_mins),
                billable_minutes=float(max_dur_mins),
                notes=json.dumps({"players": normalized_players}, ensure_ascii=False),
            )
            db.add(summary_gs)

        if invoice.session and player_count > 0:
            sess = invoice.session
            sess.number_of_players = player_count
            sess.duration_minutes = max_dur_mins
            if sess.start_time:
                sess.end_time = to_utc_naive(sess.start_time) + timedelta(minutes=max_dur_mins)
            if sess.status == "cancelled":
                sess.status = "completed"

            part_list = list(sess.participants)
            for idx in range(min(len(part_list), player_count)):
                p = part_list[idx]
                p_data = normalized_players[idx]
                p.name = p_data["name"]
                p.is_club_member = (p_data["membershipStatus"] == "member")
                p.actual_minutes = p_data["durationMinutes"]
                p.billable_minutes = p_data["durationMinutes"]
                p.applied_hourly_rate = p_data["hourlyRate"]
                p.total_charge = p_data["finalAmount"]
                if p.status == "cancelled":
                    p.status = "completed"
                db.add(p)
            for idx in range(len(part_list), player_count):
                p_data = normalized_players[idx]
                new_p = SessionParticipant(
                    session_id=sess.id,
                    name=p_data["name"],
                    is_club_member=(p_data["membershipStatus"] == "member"),
                    status="completed",
                    join_time=sess.start_time or invoice.created_at,
                    leave_time=sess.end_time or invoice.created_at,
                    actual_minutes=p_data["durationMinutes"],
                    billable_minutes=p_data["durationMinutes"],
                    applied_hourly_rate=p_data["hourlyRate"],
                    total_charge=p_data["finalAmount"],
                )
                db.add(new_p)
            if len(part_list) > player_count:
                for extra_p in part_list[player_count:]:
                    db.delete(extra_p)
            db.add(sess)

    elif inv_in.player_numbers is not None or inv_in.game_duration_minutes is not None or inv_in.game_service_items is not None:
        interval = get_billing_interval_minutes(db)
        grace = get_billing_grace_period_minutes(db)
        max_h = get_max_billable_hours(db)

        if inv_in.game_service_items is not None:
            existing_gs = [it for it in invoice.items if it.item_type == "game_service"]
            for it in existing_gs:
                db.delete(it)

            player_count = len(inv_in.game_service_items)
            dur_mins = float(inv_in.game_duration_minutes or 0.0)
            rate = float(inv_in.hourly_rate if inv_in.hourly_rate is not None else get_game_service_hourly_price(db))
            for idx, g_item in enumerate(inv_in.game_service_items):
                act_min = float(g_item.actual_minutes if g_item.actual_minutes is not None else (inv_in.game_duration_minutes or 60.0))
                dur_mins = max(dur_mins, act_min)
                p_rate = float(g_item.unit_price if g_item.unit_price is not None else rate)
                b_min, b_hrs, cost = calculate_participant_cost(act_min, p_rate, interval, grace_minutes=grace, max_hours=max_h)
                tot_price = float(g_item.total_price if g_item.total_price is not None else cost)

                new_gs = InvoiceItem(
                    invoice_id=invoice.id,
                    item_type="game_service",
                    participant_id=g_item.participant_id,
                    title=g_item.title or f"سرویس بازی (بازیکن {idx + 1})",
                    quantity=float(g_item.quantity or 1.0),
                    unit_price=p_rate,
                    total_price=tot_price,
                    actual_minutes=act_min,
                    billable_minutes=b_min,
                    notes=g_item.notes
                )
                db.add(new_gs)
        else:
            existing_gs = [it for it in invoice.items if it.item_type == "game_service"]
            for it in existing_gs:
                db.delete(it)

            player_count = int(inv_in.player_numbers if inv_in.player_numbers is not None else max(1, len(existing_gs), invoice.session.number_of_players if invoice.session else 1))
            dur_mins = float(inv_in.game_duration_minutes if inv_in.game_duration_minutes is not None else (
                (existing_gs[0].actual_minutes if existing_gs and existing_gs[0].actual_minutes else None) or
                (invoice.session.duration_minutes if invoice.session else 60.0) or 60.0
            ))
            rate = float(inv_in.hourly_rate if inv_in.hourly_rate is not None else (
                (existing_gs[0].unit_price if existing_gs and existing_gs[0].unit_price is not None else None)
                if (existing_gs and existing_gs[0].unit_price is not None) else get_game_service_hourly_price(db)
            ))
            b_min, b_hrs, cost = calculate_participant_cost(dur_mins, rate, interval, grace_minutes=grace, max_hours=max_h)

            if player_count > 0:
                for idx in range(1, player_count + 1):
                    new_gs = InvoiceItem(
                        invoice_id=invoice.id,
                        item_type="game_service",
                        title=f"سرویس بازی (بازیکن {idx})",
                        quantity=1.0,
                        unit_price=rate,
                        total_price=cost,
                        actual_minutes=dur_mins,
                        billable_minutes=b_min
                    )
                    db.add(new_gs)

        if invoice.session and player_count > 0:
            sess = invoice.session
            sess.number_of_players = player_count
            sess.duration_minutes = dur_mins
            if sess.start_time:
                sess.end_time = to_utc_naive(sess.start_time) + timedelta(minutes=dur_mins)
            if sess.status == "cancelled":
                sess.status = "completed"

            if sess.segments:
                if len(sess.segments) == 1:
                    seg = sess.segments[0]
                    if seg.start_time:
                        seg.end_time = to_utc_naive(seg.start_time) + timedelta(minutes=dur_mins)
                else:
                    tot_seg = sum(max(0.0, (to_utc_naive(s.end_time or sess.end_time or sess.created_at) - to_utc_naive(s.start_time)).total_seconds() / 60.0) for s in sess.segments if s.start_time)
                    if tot_seg > 0:
                        scale = dur_mins / tot_seg
                        cur_start = to_utc_naive(sess.start_time)
                        for s in sess.segments:
                            if s.start_time and s.end_time:
                                seg_d = max(0.0, (to_utc_naive(s.end_time) - to_utc_naive(s.start_time)).total_seconds() / 60.0) * scale
                                s.start_time = cur_start
                                s.end_time = cur_start + timedelta(minutes=seg_d)
                                cur_start = s.end_time

            part_list = sess.participants
            eff_rate = rate if "rate" in locals() else get_game_service_hourly_price(db)
            b_min, b_hrs, cost = calculate_participant_cost(dur_mins, eff_rate, interval, grace_minutes=grace, max_hours=max_h)
            for idx in range(min(len(part_list), player_count)):
                p = part_list[idx]
                p.actual_minutes = dur_mins
                p.billable_minutes = b_min
                p.total_charge = cost
                if p.status == "cancelled":
                    p.status = "completed"
                db.add(p)
            for idx in range(len(part_list), player_count):
                new_p = SessionParticipant(
                    session_id=sess.id,
                    name=f"بازیکن {idx + 1}",
                    status="completed",
                    join_time=sess.start_time or invoice.created_at,
                    leave_time=sess.end_time or invoice.created_at,
                    actual_minutes=dur_mins,
                    billable_minutes=b_min,
                    applied_hourly_rate=eff_rate,
                    total_charge=cost
                )
                db.add(new_p)
            if len(part_list) > player_count:
                for extra_p in part_list[player_count:]:
                    db.delete(extra_p)

            db.add(sess)

    # 4. Flush and recalculate financial totals
    db.flush()
    if cafe_items_updated:
        from app.services.inventory_service import deduct_inventory_for_invoice
        db.refresh(invoice)
        deduct_inventory_for_invoice(db, invoice, user_id=manager.id)

    curr_items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice.id).all()
    recalc_game_fee = sum(float(it.total_price or 0.0) for it in curr_items if it.item_type == "game_service")
    recalc_orders_fee = sum(float(it.total_price or 0.0) for it in curr_items if it.item_type == "product")

    invoice.game_service_fee = recalc_game_fee
    invoice.orders_fee = recalc_orders_fee
    invoice.subtotal = recalc_game_fee + recalc_orders_fee

    if "discount_amount" in update_data and update_data["discount_amount"] is not None:
        new_discount = float(update_data["discount_amount"])
        if new_discount < 0:
            raise HTTPException(status_code=400, detail="مبلغ تخفیف نمی‌تواند منفی باشد")
        invoice.discount_amount = new_discount

    taxable_base = max(0.0, invoice.subtotal - invoice.discount_amount)
    invoice.taxable_base = taxable_base

    if inv_in.extra_game_services is not None:
        existing_extra_gs = [
            it for it in db.query(InvoiceItem).filter(
                InvoiceItem.invoice_id == invoice.id,
                InvoiceItem.item_type == "game_service"
            ).all()
            if it.notes and "[EXTRA_SERVICE]" in it.notes
        ]
        for it in existing_extra_gs:
            db.delete(it)
        db.flush()
        for gs_in in inv_in.extra_game_services:
            qty = float(gs_in.quantity or 0.0)
            if qty <= 0:
                continue
            raw_u = gs_in.price_at_time_of_invoice if gs_in.price_at_time_of_invoice is not None else gs_in.unit_price
            gs_obj = db.query(GameServiceItem).filter(GameServiceItem.id == gs_in.game_service_id).first() if gs_in.game_service_id else None
            title = (gs_in.title or "").strip() or (gs_obj.name if gs_obj else "خدمت بردگیم")
            if raw_u is None and gs_obj:
                raw_u = float(gs_obj.price or 0.0)
            u_price = max(0.0, float(raw_u if raw_u is not None else 0.0))
            tot_p = float(gs_in.total_price) if gs_in.total_price is not None else round(qty * u_price)
            db.add(InvoiceItem(
                invoice_id=invoice.id,
                item_type="game_service",
                participant_id=gs_in.participant_id,
                title=title,
                quantity=qty,
                unit_price=u_price,
                price_at_time_of_invoice=u_price,
                total_price=tot_p,
                notes=f"[EXTRA_SERVICE] {gs_in.notes or ''}".strip(),
            ))
        db.flush()
        curr_items = db.query(InvoiceItem).filter(InvoiceItem.invoice_id == invoice.id).all()
        invoice.game_service_fee = sum(float(it.total_price or 0.0) for it in curr_items if it.item_type == "game_service")
        invoice.orders_fee = sum(float(it.total_price or 0.0) for it in curr_items if it.item_type == "product")
        invoice.subtotal = invoice.game_service_fee + invoice.orders_fee
        taxable_base = max(0.0, invoice.subtotal - invoice.discount_amount)
        invoice.taxable_base = taxable_base

    if "tax_enabled" in update_data and update_data["tax_enabled"] is not None:
        invoice.tax_enabled = bool(update_data["tax_enabled"])
    if "tax_label" in update_data and update_data["tax_label"]:
        invoice.tax_label = update_data["tax_label"]

    if getattr(invoice, "tax_enabled", False):
        if update_data.get("tax_mode") == "fixed" and update_data.get("tax_amount") is not None:
            invoice.tax_amount = max(0.0, round(float(update_data["tax_amount"])))
            invoice.tax_rate = round((invoice.tax_amount / taxable_base) * 100.0, 2) if taxable_base > 0 else float(invoice.tax_rate or 0.0)
        else:
            if "tax_rate" in update_data and update_data["tax_rate"] is not None:
                invoice.tax_rate = max(0.0, float(update_data["tax_rate"]))
            t_rate = float(invoice.tax_rate or 0.0)
            if t_rate <= 0.0 and "tax_rate" not in update_data:
                g_en, g_r, g_l = get_tax_settings(db)
                t_rate = g_r
                invoice.tax_rate = t_rate
                invoice.tax_label = invoice.tax_label or g_l
            invoice.tax_amount = round(taxable_base * (t_rate / 100.0))
        invoice.final_amount = taxable_base + invoice.tax_amount
    else:
        invoice.tax_amount = 0.0
        invoice.final_amount = taxable_base

    if invoice.payments:
        if len(invoice.payments) == 1:
            invoice.payments[0].amount = invoice.final_amount
            if "payment_method" in update_data and update_data["payment_method"]:
                invoice.payments[0].payment_method = invoice.payment_method
            if "created_at" in update_data and update_data["created_at"]:
                invoice.payments[0].created_at = invoice.created_at
    else:
        pmt = Payment(
            invoice_id=invoice.id,
            amount=invoice.final_amount,
            payment_method=invoice.payment_method,
            status="success",
            created_at=invoice.created_at
        )
        db.add(pmt)

    pts_rate = get_points_award_rate(db)
    has_club_member = bool(invoice.customer_id) or (
        invoice.session is not None and any(p.customer_id and p.is_club_member for p in invoice.session.participants)
    )
    new_points = int(taxable_base * (pts_rate / 100.0)) if has_club_member else 0
    invoice.points_earned = new_points
    pts_delta = new_points - old_points
    if pts_delta != 0 and invoice.customer_id:
        db.add(CustomerPointsTransaction(
            customer_id=invoice.customer_id,
            points_change=pts_delta,
            reason=f"اصلاح امتیاز فاکتور {invoice.invoice_number}",
            session_id=invoice.session_id,
            created_at=datetime.utcnow()
        ))

    db.commit()
    db.refresh(invoice)

    if invoice.customer_id:
        recalculate_customer_stats(db, invoice.customer_id)
    if invoice.session:
        for p in invoice.session.participants:
            if p.customer_id:
                recalculate_customer_stats(db, p.customer_id)
    db.commit()

    changes = []
    if "discount_amount" in update_data and old_discount != invoice.discount_amount:
        changes.append(f"تخفیف از {int(old_discount)} به {int(invoice.discount_amount)}")
    if old_game_fee != invoice.game_service_fee:
        changes.append(f"هزینه بازی از {int(old_game_fee)} به {int(invoice.game_service_fee)}")
    if old_orders_fee != invoice.orders_fee:
        changes.append(f"سفارشات کافه از {int(old_orders_fee)} به {int(invoice.orders_fee)}")
    if old_final != invoice.final_amount:
        changes.append(f"مبلغ نهایی از {int(old_final)} به {int(invoice.final_amount)}")
    if "payment_method" in update_data and old_method != invoice.payment_method:
        changes.append(f"روش پرداخت از {old_method} به {invoice.payment_method}")
    if "created_at" in update_data and old_created_at != invoice.created_at:
        changes.append(f"تاریخ ثبت به {invoice.created_at}")
    if "notes" in update_data:
        changes.append("یادداشت")

    log_action(
        db,
        username=manager.username,
        action="UPDATE_INVOICE",
        entity="Invoice",
        entity_id=str(invoice.id),
        details=f"ویرایش فاکتور {invoice.invoice_number}: {', '.join(changes)}",
        user_id=manager.id
    )

    return invoice

@router.post("/{invoice_id}/void", response_model=InvoiceOut)
@router.post("/{invoice_id}/cancel", response_model=InvoiceOut)
def void_or_cancel_invoice(
    invoice_id: int,
    req: Optional[InvoiceVoidRequest] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.is_deleted == False).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")

    if invoice.is_voided:
        raise HTTPException(status_code=400, detail="این فاکتور قبلاً ابطال شده است")

    reason = req.reason.strip() if req and req.reason else "ابطال توسط مدیر"

    now = datetime.utcnow()
    invoice.is_voided = True
    invoice.voided_at = now
    invoice.voided_by_id = manager.id
    invoice.void_reason = reason
    invoice.status = "VOID"
    invoice.payment_status = "voided"

    # 1. Reverse Points across invoice customer and session participants
    _reverse_invoice_loyalty_points(
        db,
        invoice,
        reason_text=f"ابطال امتیازات فاکتور {invoice.invoice_number} (علت: {reason})",
        now=now
    )

    affected_customer_ids = set()
    if invoice.customer_id:
        affected_customer_ids.add(invoice.customer_id)

    # 2. Release table & boardgame & cancel session only if no other paid invoice exists
    if invoice.participant_id:
        p = db.query(SessionParticipant).filter(SessionParticipant.id == invoice.participant_id).first()
        if p:
            if p.customer_id:
                affected_customer_ids.add(p.customer_id)
            other_part_inv = db.query(Invoice).filter(
                Invoice.participant_id == p.id,
                Invoice.id != invoice.id,
                Invoice.is_deleted == False,
                Invoice.is_voided == False,
                Invoice.status.notin_(["VOID", "CANCELLED"]),
                Invoice.payment_status.in_(["paid", "PAID"])
            ).first()
            if not other_part_inv:
                p.status = "cancelled"

    if invoice.session:
        sess = invoice.session
        for p in sess.participants:
            if p.customer_id:
                affected_customer_ids.add(p.customer_id)
        other_paid_sess_inv = db.query(Invoice).filter(
            Invoice.session_id == sess.id,
            Invoice.id != invoice.id,
            Invoice.is_deleted == False,
            Invoice.is_voided == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"])
        ).first()

        if not other_paid_sess_inv and (invoice.payment_status in ["paid", "PAID", "voided"] or float(invoice.final_amount or 0.0) > 0):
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
                p.status = "cancelled"

            orders_to_delete = db.query(Order).filter(
                (Order.session_id == sess.id) |
                ((Order.table_id == sess.table_id) & (Order.payment_status.in_(["unpaid", "cancelled"])))
            ).all()
            for ord_obj in orders_to_delete:
                db.delete(ord_obj)

    # 2.5 If standalone order invoice, mark linked order(s) as cancelled/voided so reports do not count them
    if invoice.session_id is None:
        linked_ord_item_ids = [it.order_item_id for it in invoice.items if getattr(it, "order_item_id", None)]
        if linked_ord_item_ids:
            linked_orders = db.query(Order).join(OrderItem, OrderItem.order_id == Order.id).filter(
                OrderItem.id.in_(linked_ord_item_ids)
            ).all()
            for lo in linked_orders:
                lo.payment_status = "voided"
                lo.status = "cancelled"

    # 3. Mark all payments linked to this invoice as voided
    for pmt in invoice.payments:
        pmt.status = "voided"

    # 4. Remove any legacy Checkout record for this session
    if invoice.session_id is None:
        linked_ord_item_ids = [it.order_item_id for it in invoice.items if getattr(it, "order_item_id", None)]
        if linked_ord_item_ids:
            linked_orders = db.query(Order).join(OrderItem, OrderItem.order_id == Order.id).filter(
                OrderItem.id.in_(linked_ord_item_ids)
            ).all()
            for lo in linked_orders:
                lo.payment_status = "voided"
                lo.status = "cancelled"

    if invoice.session_id:
        co = db.query(Checkout).filter(Checkout.session_id == invoice.session_id).first()
        if co:
            db.delete(co)

    # 5. Restore consumed inventory for this invoice if any
    from app.services.inventory_service import reverse_inventory_for_invoice
    reverse_inventory_for_invoice(db, invoice, reason=reason, user_id=manager.id)

    db.commit()
    db.refresh(invoice)

    for cid in affected_customer_ids:
        recalculate_customer_stats(db, cid)
    if affected_customer_ids:
        db.commit()

    log_action(
        db,
        username=manager.username,
        action="VOID_INVOICE",
        entity="Invoice",
        entity_id=str(invoice.id),
        details=f"ابطال/لغو فاکتور {invoice.invoice_number}: {reason}",
        user_id=manager.id
    )

    return invoice

@router.delete("/{invoice_id}")
def delete_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.is_deleted == False).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")

    now = datetime.utcnow()
    invoice.is_deleted = True
    invoice.deleted_at = now

    affected_customer_ids = set()
    if invoice.customer_id:
        affected_customer_ids.add(invoice.customer_id)

    if invoice.participant_id:
        p = db.query(SessionParticipant).filter(SessionParticipant.id == invoice.participant_id).first()
        if p:
            if p.customer_id:
                affected_customer_ids.add(p.customer_id)
            other_part_inv = db.query(Invoice).filter(
                Invoice.participant_id == p.id,
                Invoice.id != invoice.id,
                Invoice.is_deleted == False,
                Invoice.is_voided == False,
                Invoice.status.notin_(["VOID", "CANCELLED"]),
                Invoice.payment_status.in_(["paid", "PAID"])
            ).first()
            if not other_part_inv:
                p.status = "cancelled"

    if invoice.session:
        sess = invoice.session
        for p in sess.participants:
            if p.customer_id:
                affected_customer_ids.add(p.customer_id)
        other_paid_sess_inv = db.query(Invoice).filter(
            Invoice.session_id == sess.id,
            Invoice.id != invoice.id,
            Invoice.is_deleted == False,
            Invoice.is_voided == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"])
        ).first()

        if not other_paid_sess_inv and (invoice.payment_status in ["paid", "PAID"] or float(invoice.final_amount or 0.0) > 0):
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
            orders_to_delete = db.query(Order).filter(
                (Order.session_id == sess.id) |
                ((Order.table_id == sess.table_id) & (Order.payment_status.in_(["unpaid", "cancelled"])))
            ).all()
            for ord_obj in orders_to_delete:
                db.delete(ord_obj)

    if invoice.session_id:
        co = db.query(Checkout).filter(Checkout.session_id == invoice.session_id).first()
        if co:
            db.delete(co)

    if not invoice.is_voided:
        _reverse_invoice_loyalty_points(
            db,
            invoice,
            reason_text=f"حذف فاکتور {invoice.invoice_number}",
            now=now
        )

    from app.services.inventory_service import reverse_inventory_for_invoice
    reverse_inventory_for_invoice(db, invoice, reason="حذف فاکتور", user_id=manager.id)

    db.commit()

    for cid in affected_customer_ids:
        recalculate_customer_stats(db, cid)
    if affected_customer_ids:
        db.commit()

    log_action(
        db,
        username=manager.username,
        action="DELETE_INVOICE",
        entity="Invoice",
        entity_id=str(invoice.id),
        details=f"حذف نرم فاکتور {invoice.invoice_number} توسط {manager.username}",
        user_id=manager.id
    )

    return {"message": f"فاکتور {invoice.invoice_number} با موفقیت حذف شد"}

@router.delete("/{invoice_id}/permanent")
def permanent_delete_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")

    invoice_number = invoice.invoice_number
    cust_id = invoice.customer_id
    sess_id = invoice.session_id
    part_id = invoice.participant_id

    affected_customer_ids = set()
    if cust_id:
        affected_customer_ids.add(cust_id)
    if invoice.session:
        for p in invoice.session.participants:
            if p.customer_id:
                affected_customer_ids.add(p.customer_id)

    # Restore inventory if invoice wasn't already voided or soft-deleted
    if not invoice.is_voided and not invoice.is_deleted:
        from app.services.inventory_service import reverse_inventory_for_invoice
        reverse_inventory_for_invoice(db, invoice, reason=f"حذف دائمی فاکتور {invoice_number}", user_id=manager.id)

    # Detach historical inventory transactions from invoice & invoice items so ledger audit trail remains intact
    inv_txs = db.query(InventoryTransaction).filter(InventoryTransaction.invoice_id == invoice.id).all()
    for tx in inv_txs:
        tx.invoice_id = None
        tx.invoice_item_id = None

    # 1. Delete associated points transactions for this specific invoice
    filters = [CustomerPointsTransaction.reason.ilike(f"%{invoice_number}%")]
    if sess_id is not None and part_id is None:
        other_sess_inv = db.query(Invoice).filter(Invoice.session_id == sess_id, Invoice.id != invoice.id).first()
        if not other_sess_inv:
            filters.append(CustomerPointsTransaction.session_id == sess_id)
    elif sess_id is not None and cust_id is not None:
        filters.append(
            (CustomerPointsTransaction.session_id == sess_id) &
            (CustomerPointsTransaction.customer_id == cust_id)
        )
    pts_txs = db.query(CustomerPointsTransaction).filter(or_(*filters)).all()
    for tx in pts_txs:
        db.delete(tx)

    # 2. Delete legacy Checkout record if exists
    if sess_id:
        co = db.query(Checkout).filter(Checkout.session_id == sess_id).first()
        if co:
            db.delete(co)

    # 3. Clean up any unpaid or cancelled orders associated with this session
    if sess_id:
        orders_to_delete = db.query(Order).filter(
            (Order.session_id == sess_id) & (Order.payment_status.in_(["unpaid", "cancelled", "voided"]))
        ).all()
        for ord_obj in orders_to_delete:
            db.delete(ord_obj)

    # 4. Explicitly delete invoice items & payments
    for it in list(invoice.items):
        db.delete(it)
    for pm in list(invoice.payments):
        db.delete(pm)

    # 5. Delete the Invoice itself
    db.delete(invoice)
    db.commit()

    # 6. Recalculate customer statistics
    for cid in affected_customer_ids:
        recalculate_customer_stats(db, cid)
    if affected_customer_ids:
        db.commit()

    log_action(
        db,
        username=manager.username,
        action="PERMANENT_DELETE_INVOICE",
        entity="Invoice",
        entity_id=str(invoice_id),
        details=f"حذف کامل و دائمی فاکتور {invoice_number} و کلیه وابستگان توسط {manager.username}",
        user_id=manager.id
    )

    return {
        "message": f"فاکتور {invoice_number} و کلیه وابستگان آن با موفقیت بصورت دائمی حذف شدند",
        "id": invoice_id
    }

@router.post("/{invoice_id}/restore", response_model=InvoiceOut)
def restore_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")

    if not invoice.is_deleted and not invoice.is_voided:
        raise HTTPException(status_code=400, detail="این فاکتور فعال است و نیازی به بازیابی ندارد")

    invoice.is_deleted = False
    invoice.deleted_at = None
    invoice.is_voided = False
    invoice.voided_at = None
    invoice.voided_by_id = None
    invoice.void_reason = None
    invoice.status = "PAID"
    invoice.payment_status = "paid"

    for pmt in invoice.payments:
        if pmt.status == "voided":
            pmt.status = "success"

    if invoice.session_id is None:
        linked_ord_item_ids = [it.order_item_id for it in invoice.items if getattr(it, "order_item_id", None)]
        if linked_ord_item_ids:
            linked_orders = db.query(Order).join(OrderItem, OrderItem.order_id == Order.id).filter(
                OrderItem.id.in_(linked_ord_item_ids)
            ).all()
            for lo in linked_orders:
                lo.payment_status = "paid"
                lo.status = "delivered"

    # Restore points if void or soft-delete had reversed them
    if int(invoice.points_earned or 0) > 0:
        del_rev_txs = db.query(CustomerPointsTransaction).filter(
            (CustomerPointsTransaction.reason == f"حذف فاکتور {invoice.invoice_number}") |
            (CustomerPointsTransaction.reason.ilike(f"%ابطال امتیازات فاکتور {invoice.invoice_number}%"))
        ).all()
        for tx in del_rev_txs:
            db.delete(tx)

    from app.services.inventory_service import deduct_inventory_for_invoice
    deduct_inventory_for_invoice(db, invoice, user_id=manager.id)

    db.commit()
    db.refresh(invoice)

    affected_customer_ids = set()
    if invoice.customer_id:
        affected_customer_ids.add(invoice.customer_id)
    if invoice.session:
        for p in invoice.session.participants:
            if p.customer_id:
                affected_customer_ids.add(p.customer_id)
    for cid in affected_customer_ids:
        recalculate_customer_stats(db, cid)
    if affected_customer_ids:
        db.commit()

    log_action(
        db,
        username=manager.username,
        action="RESTORE_INVOICE",
        entity="Invoice",
        entity_id=str(invoice.id),
        details=f"بازیابی فاکتور حذف‌شده {invoice.invoice_number} توسط {manager.username}",
        user_id=manager.id
    )
    return invoice

def _to_persian_digits_str(val) -> str:
    trans = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    return str(val).translate(trans)

def _fmt_price_persian(amount) -> str:
    try:
        formatted = f"{int(round(float(amount or 0))):,}"
    except Exception:
        formatted = "0"
    return _to_persian_digits_str(formatted)

@router.get("/{invoice_id}/print", response_class=HTMLResponse)
@router.get("/{invoice_id}/pdf", response_class=HTMLResponse)
def print_invoice_html(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")

    from app.models.setting import Setting
    cafe_name_row = db.query(Setting).filter(Setting.key == "cafe_name").first()
    cafe_name = html.escape(cafe_name_row.value.strip()) if (cafe_name_row and cafe_name_row.value and cafe_name_row.value.strip()) else "کافه بردگیم"

    from app.models.payment_method import PaymentMethod
    pm_obj = db.query(PaymentMethod).filter(
        (PaymentMethod.code == invoice.payment_method) |
        (func.lower(PaymentMethod.code) == (invoice.payment_method or '').lower())
    ).first()
    pm_display = html.escape(pm_obj.name if pm_obj else (
        "کارت‌خوان" if invoice.payment_method == "card" else
        "وجه نقد" if invoice.payment_method == "cash" else
        "امتیاز باشگاه" if invoice.payment_method == "points" else
        (invoice.payment_method or "کارت‌خوان")
    ))

    customer_name = html.escape(invoice.customer.name if invoice.customer else "مشتری مهمان")
    customer_phone = html.escape(_to_persian_digits_str(invoice.customer.phone) if invoice.customer and invoice.customer.phone else "")
    table_str = html.escape(
        f"{invoice.table.name} (میز {_to_persian_digits_str(invoice.table.table_number)})"
        if (invoice.table and getattr(invoice.table, "name", None))
        else (f"میز {_to_persian_digits_str(invoice.table.table_number)}" if invoice.table else "سفارش خارج از میز")
    )
    safe_inv_num = html.escape(str(invoice.invoice_number or ""))

    items_html = ""
    if invoice.items:
        gs_items = [it for it in invoice.items if it.item_type == "game_service"]
        prod_items = [it for it in invoice.items if it.item_type != "game_service"]
        row_idx = 0

        if gs_items:
            row_idx += 1
            total_gs_fee = sum(float(it.total_price or 0.0) for it in gs_items)
            players_list = invoice.players or []
            p_count = len(players_list) if players_list else len(gs_items)
            qty_str = f"{_to_persian_digits_str(p_count)} نفر"
            avg_unit = round(total_gs_fee / max(1, p_count))

            subtable_html = ""
            if 1 <= len(players_list) <= 5:
                sub_rows = ""
                for p_idx, pl in enumerate(players_list, start=1):
                    p_name = html.escape(str(pl.get("name") or f"بازیکن {_to_persian_digits_str(p_idx)}"))
                    p_mem = "عضو" if pl.get("membershipStatus") == "member" else "غیرعضو"
                    p_dur = pl.get("duration", 0)
                    p_unit = "ساعت" if pl.get("durationUnit") == "hours" else "دقیقه"
                    p_dur_str = f"{_to_persian_digits_str(p_dur)} {p_unit}"
                    p_amt = _fmt_price_persian(pl.get("finalAmount", 0))
                    sub_rows += f"<tr><td>{p_name} ({p_mem})</td><td>{p_dur_str}</td><td style='text-align:left;font-weight:700;'>{p_amt}</td></tr>"
                subtable_html = f"""
                <table style="width:100%; border-collapse:collapse; margin-top:3px; font-size:7.5pt; border-top:1px dashed #64748b;">
                    <thead>
                        <tr style="color:#334155;">
                            <th style="border:none; padding:1px 2px; text-align:right;">بازیکن</th>
                            <th style="border:none; padding:1px 2px; text-align:center;">مدت</th>
                            <th style="border:none; padding:1px 2px; text-align:left;">مبلغ</th>
                        </tr>
                    </thead>
                    <tbody>{sub_rows}</tbody>
                </table>
                """

            items_html += f"""
            <tr>
                <td class="col-idx">{_to_persian_digits_str(row_idx)}</td>
                <td class="col-title"><div style="font-weight:800;">ورودی بردگیم</div></td>
                <td class="col-qty">{qty_str}</td>
                <td class="col-num">{_fmt_price_persian(avg_unit)}</td>
                <td class="col-num col-total">{_fmt_price_persian(total_gs_fee)}</td>
            </tr>
            """
            if subtable_html:
                items_html += f"""
            <tr class="players-subrow">
                <td colspan="5" style="padding:2px 4px; background:#f8fafc;">{subtable_html}</td>
            </tr>
                """

        for it in prod_items:
            row_idx += 1
            duration_str = f"{_to_persian_digits_str(int(it.quantity or 1))} عدد"
            unit_p = it.unit_price if (it.unit_price and float(it.unit_price) > 0) else (float(it.total_price or 0) / max(1.0, float(it.quantity or 1)))
            safe_title = html.escape(str(it.title or ""))
            items_html += f"""
            <tr>
                <td class="col-idx">{_to_persian_digits_str(row_idx)}</td>
                <td class="col-title">{safe_title}</td>
                <td class="col-qty">{duration_str}</td>
                <td class="col-num">{_fmt_price_persian(unit_p)}</td>
                <td class="col-num col-total">{_fmt_price_persian(it.total_price)}</td>
            </tr>
            """
    else:
        items_html = f"""
        <tr>
            <td class="col-idx">۱</td>
            <td class="col-title">خدمات بازی بردگیم</td>
            <td class="col-qty">۱ نشست</td>
            <td class="col-num">{_fmt_price_persian(invoice.game_service_fee)}</td>
            <td class="col-num col-total">{_fmt_price_persian(invoice.game_service_fee)}</td>
        </tr>
        """

    void_banner = ""
    if invoice.is_voided or invoice.status in ["VOID", "CANCELLED"]:
        safe_reason = html.escape(str(invoice.void_reason or "ثبت نشده"))
        void_banner = f"""
        <div class="void-banner">
            <div>🚫 وضعیت فاکتور: باطل / لغو شده (فاقد اعتبار مالی)</div>
            <div style="font-weight: normal; margin-top: 2px;">علت ابطال: {safe_reason}</div>
        </div>
        """

    from app.services.print_template_service import get_print_template_settings, get_css_font_stack
    from app.services.discount_service import DISCOUNT_TARGET_LABELS_FA
    _inv_tpl = get_print_template_settings(db)
    _inv_css_font = get_css_font_stack(_inv_tpl["invoice_font_family"])
    _inv_font_pt = _inv_tpl["invoice_font_size"]

    discount_row = ""
    _mem_disc = float(getattr(invoice, "membership_discount_amount", 0.0) or 0.0)
    _cust_disc = float(getattr(invoice, "custom_discount_amount", 0.0) or 0.0)
    _tot_disc = float(invoice.discount_amount or 0.0)
    if _mem_disc > 0 or _cust_disc > 0:
        if _mem_disc > 0:
            discount_row += f"""
            <div class="summary-row discount-row">
                <span>تخفیف سطح عضویت باشگاه:</span>
                <span class="num">- {_fmt_price_persian(_mem_disc)} تومان</span>
            </div>
            """
        if _cust_disc > 0:
            _t_key = getattr(invoice, "discount_target", None) or "invoice"
            _t_lbl = DISCOUNT_TARGET_LABELS_FA.get(_t_key, "کل فاکتور")
            _d_type = getattr(invoice, "discount_type", None) or "fixed"
            _d_val = float(getattr(invoice, "discount_value", 0.0) or 0.0)
            if _d_type == "percent" and _d_val > 0:
                _v_str = _to_persian_digits_str(int(_d_val) if _d_val.is_integer() else _d_val)
                _cust_lbl = f"تخفیف {_v_str}٪ روی {_t_lbl}:"
            else:
                _cust_lbl = f"تخفیف مبلغ ثابت روی {_t_lbl}:"
            discount_row += f"""
            <div class="summary-row discount-row">
                <span>{_cust_lbl}</span>
                <span class="num">- {_fmt_price_persian(_cust_disc)} تومان</span>
            </div>
            """
    elif _tot_disc > 0:
        discount_row = f"""
        <div class="summary-row discount-row">
            <span>تخفیف باشگاه مشتریان / تخفیف ویژه:</span>
            <span class="num">- {_fmt_price_persian(_tot_disc)} تومان</span>
        </div>
        """

    tax_row = ""
    if getattr(invoice, "tax_enabled", False) and float(getattr(invoice, "tax_amount", 0.0) or 0.0) > 0:
        safe_tax_label = html.escape(str(getattr(invoice, "tax_label", None) or "مالیات ارزش افزوده"))
        tax_rate_str = _to_persian_digits_str(getattr(invoice, "tax_rate", 0))
        tax_row = f"""
        <div class="summary-row tax-row">
            <span>{safe_tax_label} ({tax_rate_str}٪):</span>
            <span class="num">+ {_fmt_price_persian(invoice.tax_amount)} تومان</span>
        </div>
        """

    points_row = ""
    if int(invoice.points_earned or 0) > 0:
        points_row = f"""
        <div class="summary-row" style="font-size: 9.5pt; padding-top: 4px;">
            <span>امتیاز وفاداری کسب‌شده:</span>
            <span class="num" style="font-weight: 700;">⭐ {_to_persian_digits_str(int(invoice.points_earned))} امتیاز</span>
        </div>
        """


    created_at_str = html.escape(_to_persian_digits_str(format_datetime_shamsi(invoice.created_at)) if invoice.created_at else "")
    phone_html = f"<div class=\"num\">شماره تماس: <strong>{customer_phone}</strong></div>" if customer_phone else ""

    html_doc = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
    <meta charset="UTF-8">
    <title>فاکتور شماره {safe_inv_num} — {cafe_name}</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;700;800;900&display=swap');
        @page {{{{
            size: 80mm auto;
            margin: 1.5mm 2mm;
        }}}}
        * {{{{
            box-sizing: border-box;
        }}}}
        body {{{{
            font-family: {_inv_css_font};
            background: #f8fafc;
            color: #0f172a;
            margin: 0;
            padding: 20px;
            font-size: {_inv_font_pt}pt;
            line-height: 1.5;
            direction: rtl;
        }}}}
        .receipt-card {{{{
            max-width: 310px;
            width: 100%;
            margin: 0 auto;
            background: #ffffff;
            border: 2px solid #0f172a;
            border-radius: 12px;
            padding: 14px 12px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.06);
        }}}}
        .header-box {{{{
            text-align: center;
            border-bottom: 2px solid #0f172a;
            padding-bottom: 12px;
            margin-bottom: 14px;
        }}}}
        .header-box h1 {{{{
            margin: 0;
            font-size: 16pt;
            font-weight: 900;
            color: #000000;
        }}}}
        .header-box p {{{{
            margin: 4px 0 0 0;
            font-size: 10pt;
            font-weight: 700;
            color: #1e293b;
        }}}}
        .meta-strip {{{{
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 10px;
            padding-top: 8px;
            border-top: 1px dashed #334155;
            font-size: 9.5pt;
            color: #000000;
        }}}}
        .void-banner {{{{
            border: 2px solid #be123c;
            background: #fff1f2;
            color: #881337;
            padding: 8px 12px;
            border-radius: 8px;
            margin-bottom: 12px;
            font-size: 10pt;
            font-weight: 800;
        }}}}
        .customer-box {{{{
            background: #f8fafc;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 8px 12px;
            margin-bottom: 14px;
            font-size: 10pt;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
        }}}}
        table.items-table {{{{
            width: 100%;
            max-width: 100%;
            table-layout: fixed;
            border-collapse: collapse;
            font-size: 8.5pt;
            margin-bottom: 10px;
            border: 1.5px solid #000000;
        }}}}
        table.items-table thead {{{{
            display: table-header-group;
            background: #f1f5f9;
        }}}}
        table.items-table tr {{{{
            page-break-inside: avoid;
            break-inside: avoid;
        }}}}
        table.items-table th,
        table.items-table td {{{{
            border: 1px solid #000000;
            padding: 3px 4px;
            color: #000000;
            word-break: break-word;
            overflow-wrap: anywhere;
        }}}}
        table.items-table th {{{{
            font-weight: 800;
            border-bottom: 1.5px solid #000000;
        }}}}
        .col-idx {{{{ width: 7%; text-align: center; font-variant-numeric: tabular-nums; padding: 2px !important; }}}}
        .col-title {{{{ width: 33%; text-align: right; font-weight: 500; word-break: break-word; overflow-wrap: anywhere; }}}}
        .col-qty {{{{ width: 14%; text-align: center; font-variant-numeric: tabular-nums; font-size: 7pt; padding: 2px !important; }}}}
        .col-num {{{{ width: 23%; text-align: left; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 7pt; padding: 2px 3px !important; letter-spacing: -0.25px; }}}}
        .col-total {{{{ font-weight: 800; }}}}
        .num {{{{ font-variant-numeric: tabular-nums; }}}}
        .totals-box {{{{
            border-top: 2px solid #000000;
            padding-top: 10px;
            font-size: 10pt;
            page-break-inside: avoid;
            break-inside: avoid;
        }}}}
        .summary-row {{{{
            display: flex;
            justify-content: space-between;
            margin-bottom: 4px;
            color: #000000;
        }}}}
        .discount-row {{{{ font-weight: 700; }}}}
        .tax-row {{{{ font-weight: 600; }}}}
        .final-row {{{{
            display: flex;
            justify-content: space-between;
            margin-top: 8px;
            padding-top: 8px;
            border-top: 1.5px solid #000000;
            font-size: 12pt;
            font-weight: 900;
            color: #000000;
        }}}}
        .notes-box {{{{
            margin-top: 10px;
            padding-top: 8px;
            border-top: 1px dashed #334155;
            font-size: 9.5pt;
            color: #000000;
            white-space: pre-wrap;
        }}}}
        .footer-box {{{{
            text-align: center;
            font-size: 9pt;
            color: #1e293b;
            margin-top: 16px;
            border-top: 1px dashed #334155;
            padding-top: 8px;
        }}}}
        .btn {{{{
            background: #92400e;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 8px;
            font-weight: bold;
            cursor: pointer;
            font-size: 13px;
            font-family: inherit;
        }}}}
        .btn:hover {{{{ background: #78350f; }}}}
        @media print {{{{
            body {{{{
                background: #ffffff !important;
                color: #000000 !important;
                padding: 0 !important;
                margin: 0 !important;
                -webkit-print-color-adjust: exact !important;
                print-color-adjust: exact !important;
            }}}}
            html, body {{{{
                width: 80mm !important;
                max-width: 100% !important;
                margin: 0 auto !important;
                padding: 0 !important;
            }}}}
            .receipt-card {{{{
                border: 1px solid #000000 !important;
                box-shadow: none !important;
                border-radius: 0 !important;
                width: 74mm !important;
                max-width: 100% !important;
                margin: 0 auto !important;
                padding: 2mm 1.5mm !important;
            }}}}
            .void-banner {{{{
                border: 2px solid #000000 !important;
                background: #f8fafc !important;
                color: #000000 !important;
            }}}}
            .customer-box {{{{
                background: transparent !important;
                border: 1px solid #000000 !important;
            }}}}
            .no-print {{{{ display: none !important; }}}}
        }}}}
    </style>
</head>
<body>
    <div class="no-print" style="max-width: 560px; margin: 0 auto 16px auto; display: flex; justify-content: space-between; align-items: center;">
        <span style="font-size: 13px; color: #334155; font-weight: 700;">پیش‌نمایش چاپ فاکتور رسمی (A4 / PDF)</span>
        <button class="btn" onclick="window.print()">🖨️ چاپ فاکتور / ذخیره PDF</button>
    </div>
    <div class="receipt-card">
        <div class="header-box">
            <h1>{cafe_name}</h1>
            <p>صورت‌حساب رسمی و رسید تسویه مشتری</p>
            <div class="meta-strip num">
                <span>شماره فاکتور: <strong>{safe_inv_num}</strong></span>
                <span>تاریخ: <strong>{created_at_str}</strong></span>
                <span>موقعیت: <strong>{table_str}</strong></span>
            </div>
        </div>

        {void_banner}

        <div class="customer-box">
            <div><span>طرف حساب: </span><strong>{customer_name}</strong></div>
            {phone_html}
            <div><span>روش پرداخت: </span><strong>{pm_display}</strong></div>
        </div>

        <table class="items-table">
            <thead>
                <tr>
                    <th class="col-idx">#</th>
                    <th class="col-title">شرح کالا / خدمات</th>
                    <th class="col-qty">مدت / تعداد</th>
                    <th class="col-num">قیمت واحد</th>
                    <th class="col-num">مبلغ کل (تومان)</th>
                </tr>
            </thead>
            <tbody>
                {items_html}
            </tbody>
        </table>

        <div class="totals-box">
            <div class="summary-row">
                <span>جمع خدمات بردگیم:</span>
                <span class="num">{_fmt_price_persian(invoice.game_service_fee)} تومان</span>
            </div>
            <div class="summary-row">
                <span>جمع سفارشات بوفه/کافه:</span>
                <span class="num">{_fmt_price_persian(invoice.orders_fee)} تومان</span>
            </div>
            {discount_row}
            {tax_row}
            <div class="final-row">
                <span>مبلغ نهایی پرداخت‌شده:</span>
                <span class="num">{_fmt_price_persian(invoice.final_amount)} تومان</span>
            </div>
            {points_row}
        </div>

        <div class="footer-box">
            با تشکر از حضور و انتخاب شما • {cafe_name}
        </div>
    </div>
    <script>
        if (window.location.search.includes("autoprint=1")) {{{{
            window.onload = function() {{{{ window.print(); }}}};
        }}}}
    </script>
</body>
</html>"""
    return HTMLResponse(content=html_doc)


@router.post("/{invoice_id}/dispatch-pos")
def dispatch_invoice_pos(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    from app.services.kitchen_printer_service import dispatch_pos_or_invoice_fallback
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.is_deleted == False).first()
    if not inv:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")
    return dispatch_pos_or_invoice_fallback(db, inv, inv.payment_method)


@router.post("/{invoice_id}/print-default")
def print_invoice_to_default_printer(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    from app.services.kitchen_printer_service import dispatch_invoice_to_default_printer
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.is_deleted == False).first()
    if not inv:
        raise HTTPException(status_code=404, detail="فاکتور یافت نشد")
    return dispatch_invoice_to_default_printer(db, inv)
