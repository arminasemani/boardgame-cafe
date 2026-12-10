from app.models.table import CafeTable
from app.models.game_service import SessionGameService, GameServiceItem
from app.models.order import Order, OrderItem
from typing import List, Optional
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, or_

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_manager_or_admin, require_salon_or_above
from app.models.user import User
from app.models.session import GameSession, GameSessionSegment, SessionParticipant, Checkout
from app.models.boardgame import Boardgame
from app.models.customer import Customer, MembershipLevel, CustomerVisit
from app.models.invoice import Invoice, InvoiceItem
from app.schemas.session import (
    SessionCreate, SessionEndRequest, SessionOut,
    CheckoutCreate, CheckoutPreview, CheckoutOut,
    SessionPlayerCreate, SessionPlayerUpdate, SessionPlayerSettle, SessionPlayerOut,
    GameSessionSegmentOut, ChangeGameRequest, ResumeGameRequest, RegisterGuestToClubRequest,
    UpgradePlayerSubscriptionRequest
)
from app.services.session_service import (
    start_game_session,
    resume_game_session,
    pause_individual_player,
    resume_individual_player,
    change_boardgame_during_session,
    add_boardgame_to_session,
    stop_session_segment,
    calculate_checkout_preview,
    complete_session_checkout,
    settle_individual_participant,
    update_participant_times,
    stop_game_session
)

def to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt
from app.services.billing_service import (
    recalculate_customer_stats,
    calculate_participant_cost, get_game_service_hourly_price, get_billing_interval_minutes,
    get_billing_grace_period_minutes, get_max_billable_hours
)
from app.services.audit_service import log_action
try:
    from app.services.google_sheets_service import sheet_sync_manager
except ImportError:
    class _NoopSyncManager:
        def enqueue_boardgame_sync(self, *args, **kwargs): pass
    sheet_sync_manager = _NoopSyncManager()

router = APIRouter()

@router.get("", response_model=List[SessionOut])
def list_sessions(
    status_filter: Optional[str] = Query(None, alias="status"),
    table_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(GameSession)
    if status_filter == "completed":
        paid_session_subquery = db.query(Invoice.session_id).filter(
            Invoice.session_id.isnot(None),
            Invoice.is_deleted == False,
            Invoice.is_voided == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"])
        ).distinct()

        healed = db.query(GameSession).filter(
            GameSession.id.in_(paid_session_subquery),
            GameSession.status != "completed"
        ).all()
        if healed:
            for s in healed:
                s.status = "completed"
                db.add(s)
            try:
                db.commit()
            except Exception:
                db.rollback()

        query = query.filter(
            or_(
                GameSession.status == "completed",
                GameSession.id.in_(paid_session_subquery)
            )
        )
    elif status_filter:
        query = query.filter(GameSession.status == status_filter)
    if table_id:
        query = query.filter(GameSession.table_id == table_id)
    return query.order_by(desc(GameSession.start_time)).offset(skip).limit(limit).all()

@router.get("/active", response_model=List[SessionOut])
def list_active_sessions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return db.query(GameSession).filter(GameSession.status == "active").all()

@router.get("/{session_id}", response_model=SessionOut)
def get_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    return session

@router.post("", response_model=SessionOut)
def create_session(
    session_in: SessionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    return start_game_session(
        db=db,
        table_id=session_in.table_id,
        boardgame_id=session_in.boardgame_id,
        number_of_players=session_in.number_of_players,
        customer_id=session_in.customer_id,
        customer_ids=session_in.customer_ids,
        staff_user_id=current_user.id,
        notes=session_in.notes
    )

@router.post("/{session_id}/change-game", response_model=SessionOut)
def change_game(
    session_id: int,
    payload: ChangeGameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    """
    Changes or adds boardgames during a table session without resetting player times or table.
    """
    target_bg_id = payload.new_boardgame_id or payload.boardgame_id or payload.game_id
    if not target_bg_id:
        raise HTTPException(status_code=400, detail="شناسه بردگیم جدید (new_boardgame_id) الزامی است")

    eff_mode = getattr(payload, 'mode', None) or ("add" if getattr(payload, 'add_simultaneous', False) else "replace")
    return change_boardgame_during_session(
        db=db,
        session_id=session_id,
        new_boardgame_id=target_bg_id,
        staff_user_id=current_user.id,
        notes=payload.notes,
        mode=eff_mode
    )

@router.post("/{session_id}/add-game", response_model=SessionOut)
def add_game(
    session_id: int,
    payload: ChangeGameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    """
    Adds an additional simultaneous boardgame to an active table session (e.g. 2 playing Chess, 2 playing Backgammon).
    """
    target_bg_id = payload.new_boardgame_id or payload.boardgame_id or payload.game_id
    if not target_bg_id:
        raise HTTPException(status_code=400, detail="شناسه بردگیم الزامی است")

    add_boardgame_to_session(
        db=db,
        session_id=session_id,
        boardgame_id=target_bg_id,
        staff_user_id=current_user.id,
        notes=payload.notes
    )
    return db.query(GameSession).filter(GameSession.id == session_id).first()

@router.post("/{session_id}/segments/{segment_id}/stop", response_model=GameSessionSegmentOut)
def stop_segment(
    session_id: int,
    segment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    """
    Stops a specific boardgame segment and returns the game to shelf without closing the session.
    """
    return stop_session_segment(
        db=db,
        session_id=session_id,
        segment_id=segment_id,
        staff_user_id=current_user.id
    )

@router.get("/{session_id}/segments", response_model=List[GameSessionSegmentOut])
def get_session_segments(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    now = datetime.utcnow()
    results = []
    for seg in session.segments:
        end_t = seg.end_time or now
        dur = max(0.0, (to_utc_naive(end_t) - to_utc_naive(seg.start_time)).total_seconds() / 60.0)
        seg_out = GameSessionSegmentOut(
            id=seg.id,
            session_id=seg.session_id,
            boardgame_id=seg.boardgame_id,
            boardgame_name=seg.boardgame.persian_name if seg.boardgame else "",
            start_time=seg.start_time,
            end_time=seg.end_time,
            duration_minutes=round(dur, 1),
            formatted_duration=f"{int(dur)} دقیقه",
            notes=seg.notes,
            created_by_id=seg.created_by_id,
            boardgame=seg.boardgame
        )
        results.append(seg_out)
    return results

@router.get("/{session_id}/checkout-preview")
def get_checkout_preview(
    session_id: int,
    table_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if session_id <= 0 and table_id:
        from app.api.v1.tables import get_table_checkout_preview
        return get_table_checkout_preview(db=db, table_id=table_id)
    return calculate_checkout_preview(db=db, session_id=session_id)

@router.post("/{session_id}/checkout")
def checkout_session(
    session_id: int,
    checkout_in: CheckoutCreate,
    table_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    if session_id <= 0 and table_id:
        from app.api.v1.tables import checkout_table_logic
        return checkout_table_logic(db=db, table_id=table_id, payload=checkout_in, current_user_id=current_user.id)
    return complete_session_checkout(
        db=db,
        session_id=session_id,
        staff_user_id=current_user.id,
        payment_method=checkout_in.payment_method,
        payment_allocations=getattr(checkout_in, "payment_allocations", None),
        staff_employee_id=getattr(checkout_in, "staff_employee_id", None),
        custom_discount_amount=checkout_in.custom_discount_amount,
        discount_target=getattr(checkout_in, "discount_target", "invoice"),
        discount_type=getattr(checkout_in, "discount_type", "fixed"),
        discount_value=getattr(checkout_in, "discount_value", None),
        customer_id=checkout_in.customer_id,
        customer_ids=checkout_in.customer_ids,
        notes=checkout_in.notes,
        selected_participant_ids=checkout_in.selected_participant_ids,
        selected_order_item_ids=checkout_in.selected_order_item_ids,
        selected_order_item_quantities=getattr(checkout_in, "selected_order_item_quantities", None),
        expected_item_versions=getattr(checkout_in, "expected_item_versions", None),
        selected_game_service_ids=checkout_in.selected_game_service_ids,
        is_early_settlement=checkout_in.is_early_settlement,
        tax_enabled=checkout_in.tax_enabled
    )

@router.post("/{session_id}/stop-game", response_model=SessionOut)
def stop_game(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    session = stop_game_session(db=db, session_id=session_id, staff_user_id=current_user.id)
    log_action(
        db,
        username=current_user.username,
        action="STOP_GAME",
        entity="GameSession",
        entity_id=str(session.id),
        details=f"توقف بازی روی میز {session.table.table_number if session.table else ''} و آزادسازی بردگیم",
        user_id=current_user.id
    )
    return session

@router.post("/{session_id}/resume-game", response_model=SessionOut)
def resume_game(
    session_id: int,
    payload: Optional[ResumeGameRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    bg_id = getattr(payload, 'boardgame_id', None) if payload else None
    session = resume_game_session(db=db, session_id=session_id, boardgame_id=bg_id, staff_user_id=current_user.id)
    log_action(
        db,
        username=current_user.username,
        action="RESUME_GAME",
        entity="GameSession",
        entity_id=str(session.id),
        details=f"ادامه بازی روی میز {session.table.table_number if session.table else ''} و از سرگیری تایمر",
        user_id=current_user.id
    )
    return session

@router.post("/{session_id}/cancel")
def cancel_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    bg_name = session.boardgame.persian_name if session.boardgame else ""
    holder_table = db.query(CafeTable).filter(CafeTable.current_session_id == session.id).first()
    effective_table = holder_table or session.table
    table_num = effective_table.table_number if effective_table else ""

    # 1. Release any tables associated with this session (including all transferred tables)
    tables_to_free = db.query(CafeTable).filter(
        (CafeTable.current_session_id == session.id) | (CafeTable.id == session.table_id)
    ).all()
    freed_table_ids = [tbl.id for tbl in tables_to_free]
    if session.table_id and session.table_id not in freed_table_ids:
        freed_table_ids.append(session.table_id)
    for tbl in tables_to_free:
        tbl.status = "Available"
        tbl.current_session_id = None

    # 2. Release boardgames
    if session.boardgame and session.boardgame.status == "In Use":
        session.boardgame.status = "Available"

    for seg in session.segments:
        bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
        if bg and bg.status == "In Use":
            bg.status = "Available"

    # 3. If this session was already completed and has a valid PAID invoice, only release the stuck table(s)
    # without destroying historical financial records (paid Invoice & Checkout)
    has_paid_invoice = any(
        not inv.is_deleted and not inv.is_voided and inv.status not in ["VOID", "CANCELLED"] and inv.payment_status in ["paid", "PAID"]
        for inv in session.invoices
    )
    if session.status == "completed" and has_paid_invoice:
        if holder_table and session.table_id != holder_table.id:
            session.table_id = holder_table.id
            if session.checkout:
                session.checkout.table_id = holder_table.id
            for inv in session.invoices:
                if not inv.is_deleted:
                    inv.table_id = holder_table.id
        db.commit()
        log_action(
            db,
            username=current_user.username,
            action="RELEASE_STUCK_TABLE",
            entity="GameSession",
            entity_id=str(session_id),
            details=f"آزادسازی میز {table_num} برای نشست تسویه‌شده #{session_id}",
            user_id=current_user.id
        )
        return {"message": "میز با موفقیت آزاد شد (این نشست قبلاً تسویه شده بود)"}

    # 4. Explicitly delete associated Checkout record(s) to prevent NotNullViolation on checkouts.session_id
    if session.checkout:
        db.delete(session.checkout)
    db.query(Checkout).filter(Checkout.session_id == session.id).delete(synchronize_session=False)

    # 5. Clean up session game services
    db.query(SessionGameService).filter(SessionGameService.session_id == session.id).delete(synchronize_session=False)

    # 6. Delete all associated invoices
    for inv in list(session.invoices):
        db.delete(inv)

    # 7. Delete all unpaid/cancelled orders of this cancelled session and associated tables
    orders_to_delete = db.query(Order).filter(
        (Order.session_id == session.id) |
        ((Order.table_id.in_(freed_table_ids)) & (Order.payment_status.in_(["unpaid", "cancelled", "pending"])))
    ).all()
    for ord_obj in orders_to_delete:
        db.delete(ord_obj)

    # 8. Clean up customer visits
    if freed_table_ids:
        visits = db.query(CustomerVisit).filter(
            (CustomerVisit.table_id.in_(freed_table_ids)) & (CustomerVisit.departure_time.is_(None))
        ).all()
        for v in visits:
            db.delete(v)

    db.flush()

    cancelled_bg_id = session.boardgame_id
    # 9. Delete the session itself so it is completely removed and never counted in reports
    db.delete(session)
    db.commit()
    if cancelled_bg_id:
        sheet_sync_manager.enqueue_boardgame_sync(db, cancelled_bg_id)

    log_action(
        db,
        username=current_user.username,
        action="CANCEL_SESSION",
        entity="GameSession",
        entity_id=str(session_id),
        details=f"لغو و حذف کامل نشست بازی روی میز {table_num} ({bg_name})",
        user_id=current_user.id
    )
    return {"message": "نشست بازی با موفقیت لغو و حذف شد"}

@router.delete("/{session_id}")
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    bg_name = session.boardgame.persian_name if session.boardgame else ""
    table_num = session.table.table_number if session.table else ""

    # 1. Release any tables pointing to this session
    tables_to_free = db.query(CafeTable).filter(
        (CafeTable.current_session_id == session.id) | (CafeTable.id == session.table_id)
    ).all()
    for tbl in tables_to_free:
        if tbl.current_session_id == session.id:
            tbl.current_session_id = None
            if tbl.status == "Occupied":
                tbl.status = "Available"

    # 2. Release boardgame if in use
    if session.boardgame and session.boardgame.status == "In Use":
        session.boardgame.status = "Available"

    for seg in session.segments:
        bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
        if bg and bg.status == "In Use":
            bg.status = "Available"

    # 3. Clean up associated checkouts
    if session.checkout:
        db.delete(session.checkout)

    # 4. Clean up associated invoices
    for inv in list(session.invoices):
        db.delete(inv)

    # 5. Clean up associated orders
    orders = db.query(Order).filter(Order.session_id == session.id).all()
    for o in orders:
        db.delete(o)

    # 6. Clean up customer visits
    visits = db.query(CustomerVisit).filter(
        (CustomerVisit.table_id == session.table_id) & (CustomerVisit.departure_time.is_(None))
    ).all()
    for v in visits:
        db.delete(v)

    # 7. Track affected customer ids for stats recalculation
    affected_customer_ids = set()
    if session.customer_id:
        affected_customer_ids.add(session.customer_id)
    for p in session.participants:
        if p.customer_id:
            affected_customer_ids.add(p.customer_id)

    # 8. Delete session (cascades to segments, participants)
    db.delete(session)
    db.commit()

    for c_id in affected_customer_ids:
        try:
            recalculate_customer_stats(db, c_id)
        except Exception:
            pass
    db.commit()

    log_action(
        db,
        username=current_user.username,
        action="DELETE_SESSION",
        entity="GameSession",
        entity_id=str(session_id),
        details=f"حذف کامل نشست بازی #{session_id} (میز {table_num}، بازی {bg_name})",
        user_id=current_user.id
    )
    return {"message": "نشست بازی با موفقیت حذف شد"}

@router.get("/{session_id}/players", response_model=List[SessionPlayerOut])
@router.get("/{session_id}/participants", response_model=List[SessionPlayerOut])
def list_session_participants(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    now = datetime.utcnow()
    interval_minutes = get_billing_interval_minutes(db)
    grace_minutes = get_billing_grace_period_minutes(db)
    current_hourly_rate = get_game_service_hourly_price(db)
    max_hours = get_max_billable_hours(db)
    tbl_rate = getattr(session.table, 'custom_hourly_rate', None) if session.table else None
    table_effective_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate

    results = []
    for p in session.participants:
        if p.status == "paused" or (p.leave_time is not None and p.status != "active"):
            p_dur = float(p.actual_minutes or 0.0)
        else:
            running = max(0.0, (to_utc_naive(now) - to_utc_naive(p.join_time)).total_seconds() / 60.0)
            p_dur = float(p.actual_minutes or 0.0) + running
        rate = p.applied_hourly_rate if (p.applied_hourly_rate is not None and p.applied_hourly_rate >= 0) else table_effective_rate
        b_min, b_hrs, cost = calculate_participant_cost(p_dur, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)

        fee = p.total_charge if (p.status == "completed" and p.total_charge > 0) else cost

        # Check unpaid order items allocated to this participant
        unpaid_part_items = db.query(OrderItem).join(Order, OrderItem.order_id == Order.id).filter(
            OrderItem.participant_id == p.id,
            OrderItem.is_paid == False,
            Order.status != "cancelled",
            Order.session_id == session.id
        ).all()
        orders_fee = sum(float(it.total_price) for it in unpaid_part_items)
        allocated_items_summary = [
            {
                "id": it.id,
                "product_name": it.product.persian_name if it.product else "کالا",
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "total_price": it.total_price
            }
            for it in unpaid_part_items
        ]

        # Check unpaid game services allocated to this participant
        unpaid_part_services = db.query(SessionGameService).filter(
            SessionGameService.session_id == session.id,
            SessionGameService.participant_id == p.id,
            SessionGameService.is_paid == False
        ).all()
        game_services_fee = sum(float(gs.total_price) for gs in unpaid_part_services)
        allocated_services_summary = [
            {
                "id": gs.id,
                "game_service_id": gs.game_service_id,
                "name": gs.service_item.name if gs.service_item else "خدمت بازی",
                "category": gs.service_item.category if gs.service_item else "رویداد و ایونت",
                "quantity": gs.quantity,
                "unit_price": gs.unit_price,
                "total_price": gs.total_price
            }
            for gs in unpaid_part_services
        ]
        total_with_orders = fee + orders_fee + game_services_fee

        lvl_name = None
        disc_pct = 0.0
        if p.customer and p.customer.membership_level:
            lvl_name = p.customer.membership_level.persian_name or p.customer.membership_level.name
            disc_pct = float(p.customer.membership_level.discount_percent or 0.0)

        p_out = SessionPlayerOut(
            id=p.id,
            session_id=p.session_id,
            customer_id=p.customer_id,
            name=p.name,
            phone=p.phone,
            player_name=p.name,
            player_phone=p.phone,
            join_time=p.join_time,
            leave_time=p.leave_time,
            joined_at=p.join_time,
            left_at=p.leave_time,
            status=p.status,
            is_settled=(p.status == "completed"),
            is_paused=(p.status == "paused"),
            is_club_member=p.is_club_member,
            membership_level_name=lvl_name,
            discount_percent=disc_pct,
            actual_minutes=round(p_dur, 1),
            billable_minutes=b_min,
            applied_hourly_rate=rate,
            game_fee=fee,
            orders_fee=orders_fee,
            allocated_order_items=allocated_items_summary,
            game_services_fee=game_services_fee,
            allocated_game_services=allocated_services_summary,
            total_with_orders=total_with_orders,
            total_charge=total_with_orders,
            settled_fee=fee,
            calculated_fee=fee,
            points_earned=p.points_earned,
            notes=p.notes,
            customer=p.customer,
            duration_minutes=round(p_dur, 1),
            formatted_duration=f"{int(p_dur)} دقیقه (رند به {int(b_min)} دقیقه)"
        )
        results.append(p_out)

    return results

@router.post("/{session_id}/players", response_model=SessionPlayerOut)
@router.post("/{session_id}/participants", response_model=SessionPlayerOut)
def add_session_participant(
    session_id: int,
    player_in: SessionPlayerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    if session.status != "active":
        raise HTTPException(status_code=400, detail="این نشست بازی دیگر فعال نیست")

    p_name = player_in.name or player_in.player_name or "بازیکن جدید"
    p_phone = player_in.phone or player_in.player_phone
    if player_in.customer_id:
        cust = db.query(Customer).filter(Customer.id == player_in.customer_id).first()
        if cust:
            p_name = cust.name
            p_phone = cust.phone

    now_utc = datetime.utcnow()
    raw_join = player_in.join_time or player_in.joined_at
    join_t = to_utc_naive(raw_join) if raw_join else now_utc
    if join_t > now_utc + timedelta(minutes=1):
        raise HTTPException(status_code=400, detail="زمان ورود بازیکن نمی‌تواند در آینده باشد")
    current_hourly_rate = get_game_service_hourly_price(db)
    tbl_rate = getattr(session.table, 'custom_hourly_rate', None) if session.table else None
    effective_hourly_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate

    participant = SessionParticipant(
        session_id=session.id,
        customer_id=player_in.customer_id,
        name=p_name,
        phone=p_phone,
        join_time=join_t,
        leave_time=None,
        status="active",
        applied_hourly_rate=effective_hourly_rate,
        notes=player_in.notes
    )
    db.add(participant)
    session.number_of_players = len(session.participants) + 1
    db.commit()
    db.refresh(participant)

    log_action(
        db,
        username=current_user.username,
        action="ADD_PLAYER",
        entity="SessionParticipant",
        entity_id=str(participant.id),
        details=f"افزودن بازیکن '{participant.name}' به میز {session.table.table_number if session.table else ''}",
        user_id=current_user.id
    )

    return SessionPlayerOut(
        id=participant.id,
        session_id=participant.session_id,
        customer_id=participant.customer_id,
        name=participant.name,
        phone=participant.phone,
        player_name=participant.name,
        player_phone=participant.phone,
        join_time=participant.join_time,
        leave_time=participant.leave_time,
        joined_at=participant.join_time,
        left_at=participant.leave_time,
        status=participant.status,
        is_settled=False,
        is_club_member=participant.is_club_member,
        applied_hourly_rate=participant.applied_hourly_rate,
        total_charge=0.0,
        settled_fee=0.0,
        notes=participant.notes
    )

@router.put("/{session_id}/players/{player_id}", response_model=SessionPlayerOut)
@router.put("/{session_id}/participants/{player_id}", response_model=SessionPlayerOut)
def update_session_participant_details(
    session_id: int,
    player_id: int,
    player_in: SessionPlayerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    participant = db.query(SessionParticipant).filter(
        SessionParticipant.id == player_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="شرکت‌کننده یافت نشد")

    new_join = player_in.join_time or player_in.joined_at or participant.join_time
    fields_set = getattr(player_in, "__fields_set__", None) or getattr(player_in, "model_fields_set", set())

    if player_in.is_active is True:
        new_leave = None
    elif "leave_time" in fields_set:
        new_leave = player_in.leave_time
    elif "left_at" in fields_set:
        new_leave = player_in.left_at
    else:
        new_leave = participant.leave_time

    updated = update_participant_times(
        db=db,
        session_id=session_id,
        participant_id=player_id,
        join_time=new_join,
        leave_time=new_leave,
        name=player_in.name or player_in.player_name,
        phone=player_in.phone or player_in.player_phone,
        customer_id=player_in.customer_id,
        staff_user_id=current_user.id
    )

    lvl_name = None
    disc_pct = 0.0
    if updated.customer and updated.customer.membership_level:
        lvl_name = updated.customer.membership_level.persian_name or updated.customer.membership_level.name
        disc_pct = float(updated.customer.membership_level.discount_percent or 0.0)

    # Calculate allocated orders fee
    unpaid_orders = db.query(OrderItem).join(Order, OrderItem.order_id == Order.id).filter(
        OrderItem.participant_id == updated.id,
        OrderItem.is_paid == False,
        Order.status != "cancelled",
        Order.session_id == session_id
    ).all()
    orders_fee = sum(float(it.total_price) for it in unpaid_orders)
    allocated_items_summary = [
        {
            "id": it.id,
            "product_name": it.product.persian_name if it.product else "کالا",
            "quantity": it.quantity,
            "unit_price": it.unit_price,
            "total_price": it.total_price
        }
        for it in unpaid_orders
    ]
    unpaid_services = db.query(SessionGameService).filter(
        SessionGameService.session_id == session_id,
        SessionGameService.participant_id == updated.id,
        SessionGameService.is_paid == False
    ).all()
    game_services_fee = sum(float(gs.total_price) for gs in unpaid_services)
    allocated_services_summary = [
        {
            "id": gs.id,
            "game_service_id": gs.game_service_id,
            "name": gs.service_item.name if gs.service_item else "خدمت بازی",
            "category": gs.service_item.category if gs.service_item else "رویداد و ایونت",
            "quantity": gs.quantity,
            "unit_price": gs.unit_price,
            "total_price": gs.total_price
        }
        for gs in unpaid_services
    ]
    total_with_orders = float(updated.total_charge) + orders_fee + game_services_fee

    return SessionPlayerOut(
        id=updated.id,
        session_id=updated.session_id,
        customer_id=updated.customer_id,
        name=updated.name,
        phone=updated.phone,
        player_name=updated.name,
        player_phone=updated.phone,
        join_time=updated.join_time,
        leave_time=updated.leave_time,
        joined_at=updated.join_time,
        left_at=updated.leave_time,
        status=updated.status,
        is_settled=(updated.status == "completed"),
        is_paused=(updated.status == "paused"),
        is_club_member=updated.is_club_member,
        membership_level_name=lvl_name,
        discount_percent=disc_pct,
        actual_minutes=updated.actual_minutes,
        billable_minutes=updated.billable_minutes,
        applied_hourly_rate=updated.applied_hourly_rate,
        game_fee=updated.total_charge,
        orders_fee=orders_fee,
        allocated_order_items=allocated_items_summary,
        game_services_fee=game_services_fee,
        allocated_game_services=allocated_services_summary,
        total_with_orders=total_with_orders,
        total_charge=total_with_orders,
        settled_fee=updated.total_charge,
        calculated_fee=updated.total_charge,
        points_earned=updated.points_earned,
        notes=updated.notes,
        customer=updated.customer,
        duration_minutes=updated.actual_minutes,
        formatted_duration=f"{int(float(updated.actual_minutes or 0.0))} دقیقه"
    )

@router.post("/{session_id}/players/{player_id}/pause", response_model=SessionPlayerOut)
@router.post("/{session_id}/participants/{player_id}/pause", response_model=SessionPlayerOut)
def pause_player(
    session_id: int,
    player_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    p = pause_individual_player(db=db, session_id=session_id, participant_id=player_id, staff_user_id=current_user.id)
    return SessionPlayerOut(
        id=p.id,
        session_id=p.session_id,
        customer_id=p.customer_id,
        name=p.name,
        phone=p.phone,
        player_name=p.name,
        player_phone=p.phone,
        join_time=p.join_time,
        leave_time=p.leave_time,
        joined_at=p.join_time,
        left_at=p.leave_time,
        status=p.status,
        is_settled=False,
        is_paused=True,
        is_club_member=p.is_club_member,
        actual_minutes=p.actual_minutes,
        billable_minutes=p.billable_minutes,
        applied_hourly_rate=p.applied_hourly_rate,
        game_fee=p.total_charge,
        total_charge=p.total_charge,
        total_with_orders=p.total_charge,
        settled_fee=p.total_charge,
        notes=p.notes,
        customer=p.customer,
        duration_minutes=p.actual_minutes,
        formatted_duration=f"{int(float(p.actual_minutes or 0.0))} دقیقه"
    )

@router.post("/{session_id}/players/{player_id}/resume", response_model=SessionPlayerOut)
@router.post("/{session_id}/participants/{player_id}/resume", response_model=SessionPlayerOut)
def resume_player(
    session_id: int,
    player_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    p = resume_individual_player(db=db, session_id=session_id, participant_id=player_id, staff_user_id=current_user.id)
    return SessionPlayerOut(
        id=p.id,
        session_id=p.session_id,
        customer_id=p.customer_id,
        name=p.name,
        phone=p.phone,
        player_name=p.name,
        player_phone=p.phone,
        join_time=p.join_time,
        leave_time=p.leave_time,
        joined_at=p.join_time,
        left_at=p.leave_time,
        status=p.status,
        is_settled=False,
        is_paused=False,
        is_club_member=p.is_club_member,
        actual_minutes=p.actual_minutes,
        billable_minutes=p.billable_minutes,
        applied_hourly_rate=p.applied_hourly_rate,
        game_fee=p.total_charge,
        total_charge=p.total_charge,
        total_with_orders=p.total_charge,
        settled_fee=p.total_charge,
        notes=p.notes,
        customer=p.customer,
        duration_minutes=p.actual_minutes,
        formatted_duration=f"{int(float(p.actual_minutes or 0.0))} دقیقه"
    )

@router.delete("/{session_id}/players/{player_id}")
@router.delete("/{session_id}/participants/{player_id}")
def remove_session_participant(
    session_id: int,
    player_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    participant = db.query(SessionParticipant).filter(
        SessionParticipant.id == player_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="شرکت‌کننده یافت نشد")

    p_name = participant.name
    session = participant.session
    if session and session.number_of_players > 1:
        session.number_of_players -= 1

    # Unbind any allocated cafe orders so they remain as shared table orders
    part_orders = db.query(OrderItem).filter(
        OrderItem.participant_id == participant.id
    ).all()
    for it in part_orders:
        it.participant_id = None
        if not it.is_paid:
            it.is_shared = True

    # Unbind any allocated game services so they remain as shared table services
    part_services = db.query(SessionGameService).filter(
        SessionGameService.participant_id == participant.id
    ).all()
    for gs in part_services:
        gs.participant_id = None

    # Unbind any invoices or invoice items
    part_invoices = db.query(Invoice).filter(
        Invoice.participant_id == participant.id
    ).all()
    for inv in part_invoices:
        inv.participant_id = None

    part_inv_items = db.query(InvoiceItem).filter(
        InvoiceItem.participant_id == participant.id
    ).all()
    for inv_it in part_inv_items:
        inv_it.participant_id = None

    db.delete(participant)
    db.commit()

    log_action(
        db,
        username=current_user.username,
        action="REMOVE_PLAYER",
        entity="SessionParticipant",
        entity_id=str(player_id),
        details=f"حذف بازیکن '{p_name}' از میز",
        user_id=current_user.id
    )
    return {"message": f"بازیکن '{p_name}' با موفقیت از میز حذف شد"}

@router.post("/{session_id}/players/{player_id}/settle")
@router.post("/{session_id}/participants/{player_id}/settle")
@router.post("/{session_id}/participants/{player_id}/leave")
def settle_participant_early(
    session_id: int,
    player_id: int,
    settle_in: SessionPlayerSettle,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    return settle_individual_participant(
        db=db,
        session_id=session_id,
        participant_id=player_id,
        payment_method=settle_in.payment_method,
        custom_fee=settle_in.custom_fee,
        leave_time=settle_in.leave_time,
        notes=settle_in.notes,
        staff_user_id=current_user.id,
        include_orders=settle_in.include_orders,
        order_item_ids=settle_in.order_item_ids,
        order_item_quantities=getattr(settle_in, "order_item_quantities", None),
        expected_item_versions=getattr(settle_in, "expected_item_versions", None),
        include_game_services=getattr(settle_in, 'include_game_services', True),
        game_service_ids=getattr(settle_in, 'game_service_ids', None)
    )


@router.post("/{session_id}/players/{player_id}/register-club", response_model=SessionPlayerOut)
@router.post("/{session_id}/participants/{player_id}/register-club", response_model=SessionPlayerOut)
def register_guest_to_club(
    session_id: int,
    player_id: int,
    payload: RegisterGuestToClubRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    participant = db.query(SessionParticipant).filter(
        SessionParticipant.id == player_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="بازیکن یافت نشد")

    name_clean = (payload.name or participant.name or "مشتری باشگاه").strip()

    if payload.customer_id:
        # Link an existing club customer (selected via customer search) to this player
        customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
        if not customer:
            raise HTTPException(status_code=404, detail="مشتری انتخاب‌شده یافت نشد")
        customer.is_club_member = True
        if name_clean and (not customer.name or customer.name in ["مشتری جدید", "مشتری باشگاه"]):
            customer.name = name_clean
    else:
        phone_clean = (payload.phone or "").strip()
        if not phone_clean:
            raise HTTPException(status_code=400, detail="شماره تلفن همراه برای عضویت در باشگاه الزامی است")

        customer = db.query(Customer).filter(Customer.phone == phone_clean).first()
        if customer:
            customer.is_club_member = True
            if name_clean and (not customer.name or customer.name in ["مشتری جدید", "مشتری باشگاه"]):
                customer.name = name_clean
        else:
            customer = Customer(
                name=name_clean,
                phone=phone_clean,
                is_club_member=True,
                registration_date=datetime.utcnow(),
                points=0,
                total_visits=1,
                notes=payload.notes or f"عضویت در باشگاه حین تسویه میز {session.table.table_number if session.table else ''}"
            )
            db.add(customer)
            db.flush()

    participant.customer_id = customer.id
    participant.name = customer.name
    participant.phone = customer.phone

    if not session.customer_id:
        session.customer_id = customer.id

    from app.services.customer_service import recalculate_customer_membership
    recalculate_customer_membership(db, customer)

    db.commit()
    db.refresh(participant)
    db.refresh(customer)

    log_action(
        db,
        username=current_user.username,
        action="REGISTER_GUEST_TO_CLUB",
        entity="Customer",
        entity_id=str(customer.id),
        details=f"افزودن بازیکن مهمان '{customer.name}'{(f' با شماره {customer.phone}' if customer.phone else '')} به باشگاه مشتریان حین تسویه میز",
        user_id=current_user.id
    )

    interval_minutes = get_billing_interval_minutes(db)
    grace_minutes = get_billing_grace_period_minutes(db)
    current_hourly_rate = get_game_service_hourly_price(db)
    max_hours = get_max_billable_hours(db)
    ref_end = participant.leave_time or datetime.utcnow()
    p_join = to_utc_naive(participant.join_time) or (to_utc_naive(session.start_time) if session else None) or to_utc_naive(datetime.utcnow())
    p_dur = max(0.0, (to_utc_naive(ref_end) - p_join).total_seconds() / 60.0)
    rate = float(participant.applied_hourly_rate) if (participant.applied_hourly_rate is not None and participant.applied_hourly_rate >= 0) else current_hourly_rate
    b_min, b_hrs, cost = calculate_participant_cost(p_dur, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)
    fee = float(participant.total_charge or 0.0) if (participant.status == "completed" and participant.total_charge is not None and participant.total_charge > 0) else cost

    return SessionPlayerOut(
        id=participant.id,
        session_id=participant.session_id,
        customer_id=participant.customer_id,
        name=participant.name,
        phone=participant.phone,
        player_name=participant.name,
        player_phone=participant.phone,
        join_time=participant.join_time,
        leave_time=participant.leave_time,
        joined_at=participant.join_time,
        left_at=participant.leave_time,
        status=participant.status,
        is_settled=(participant.status == "completed"),
        is_club_member=True,
        actual_minutes=round(p_dur, 1),
        billable_minutes=b_min,
        applied_hourly_rate=rate,
        total_charge=fee,
        settled_fee=fee,
        calculated_fee=fee,
        points_earned=participant.points_earned,
        notes=participant.notes,
        customer=customer,
        duration_minutes=round(p_dur, 1),
        formatted_duration=f"{int(p_dur)} دقیقه (رند به {int(b_min)} دقیقه)"
    )


@router.post("/{session_id}/players/{player_id}/upgrade-subscription", response_model=SessionPlayerOut)
@router.post("/{session_id}/participants/{player_id}/upgrade-subscription", response_model=SessionPlayerOut)
def upgrade_session_player_subscription(
    session_id: int,
    player_id: int,
    payload: UpgradePlayerSubscriptionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    participant = db.query(SessionParticipant).filter(
        SessionParticipant.id == player_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="بازیکن یافت نشد")

    level = None
    if getattr(payload, "level_id", None):
        level = db.query(MembershipLevel).filter(MembershipLevel.id == payload.level_id).first()

    if not level and payload.level_name:
        target_name = payload.level_name.strip().lower()
        level = db.query(MembershipLevel).filter(
            (func.lower(MembershipLevel.name) == target_name) |
            (MembershipLevel.persian_name == payload.level_name.strip())
        ).first()
        if not level:
            if "طلا" in payload.level_name:
                level = db.query(MembershipLevel).filter(func.lower(MembershipLevel.name) == "gold").first()
            elif "پلاتین" in payload.level_name:
                level = db.query(MembershipLevel).filter(func.lower(MembershipLevel.name) == "platinum").first()

    if not level:
        raise HTTPException(
            status_code=404,
            detail="سطح اشتراک انتخاب‌شده یافت نشد یا معتبر نیست."
        )

    if not level.is_active:
        raise HTTPException(
            status_code=400,
            detail=f"سطح اشتراک «{level.persian_name}» غیرفعال است و امکان ارتقا به آن وجود ندارد."
        )
    is_purchase_type = (getattr(level, "tier_type", "points") == "purchase") or (level.name.lower() in ["gold", "platinum"])
    if not is_purchase_type:
        raise HTTPException(
            status_code=400,
            detail="سطح انتخاب‌شده از نوع امتیاز محور است و ارتقای دستی به آن مجاز نیست."
        )

    customer = None
    if participant.customer_id:
        customer = db.query(Customer).filter(Customer.id == participant.customer_id).first()

    if not customer:
        phone_clean = (payload.phone or participant.phone or "").strip()
        if not phone_clean:
            raise HTTPException(status_code=400, detail="شماره همراه بازیکن برای ارتقای اشتراک الزامی است")

        name_clean = (payload.name or participant.name or "مشتری اشتراکی").strip()
        customer = db.query(Customer).filter(Customer.phone == phone_clean).first()
        if not customer:
            customer = Customer(
                name=name_clean,
                phone=phone_clean,
                is_club_member=True,
                registration_date=datetime.utcnow(),
                points=0,
                total_visits=1,
                notes=payload.notes or f"خرید اشتراک {level.persian_name} سر میز {session.table.table_number if session.table else ''}"
            )
            db.add(customer)
            db.flush()
        else:
            customer.is_club_member = True
            if name_clean and (not customer.name or customer.name in ["مشتری جدید", "مشتری باشگاه"]):
                customer.name = name_clean

        participant.customer_id = customer.id
        participant.name = customer.name
        participant.phone = customer.phone
        if not session.customer_id:
            session.customer_id = customer.id

    customer.is_club_member = True
    customer.membership_level_id = level.id
    db.commit()
    db.refresh(participant)
    db.refresh(customer)

    log_action(
        db,
        username=current_user.username,
        action="UPGRADE_PLAYER_SUBSCRIPTION",
        entity="SessionParticipant",
        entity_id=str(participant.id),
        details=f"ارتقای بازیکن '{participant.name}' سر میز به اشتراک {level.persian_name}",
        user_id=current_user.id
    )

    interval_minutes = get_billing_interval_minutes(db)
    grace_minutes = get_billing_grace_period_minutes(db)
    current_hourly_rate = get_game_service_hourly_price(db)
    max_hours = get_max_billable_hours(db)
    ref_end = participant.leave_time or datetime.utcnow()
    p_join = to_utc_naive(participant.join_time) or (to_utc_naive(session.start_time) if session else None) or to_utc_naive(datetime.utcnow())
    p_dur = max(0.0, (to_utc_naive(ref_end) - p_join).total_seconds() / 60.0)
    rate = float(participant.applied_hourly_rate) if (participant.applied_hourly_rate is not None and participant.applied_hourly_rate >= 0) else current_hourly_rate
    b_min, b_hrs, cost = calculate_participant_cost(p_dur, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)
    fee = float(participant.total_charge or 0.0) if (participant.status == "completed" and participant.total_charge is not None and participant.total_charge > 0) else cost

    return SessionPlayerOut(
        id=participant.id,
        session_id=participant.session_id,
        customer_id=participant.customer_id,
        name=participant.name,
        phone=participant.phone,
        player_name=participant.name,
        player_phone=participant.phone,
        join_time=participant.join_time,
        leave_time=participant.leave_time,
        joined_at=participant.join_time,
        left_at=participant.leave_time,
        status=participant.status,
        is_settled=(participant.status == "completed"),
        is_club_member=True,
        membership_level_name=level.persian_name,
        discount_percent=level.discount_percent,
        actual_minutes=round(p_dur, 1),
        billable_minutes=b_min,
        applied_hourly_rate=rate,
        total_charge=fee,
        settled_fee=fee,
        calculated_fee=fee,
        points_earned=participant.points_earned,
        notes=participant.notes,
        customer=customer,
        duration_minutes=round(p_dur, 1),
        formatted_duration=f"{int(p_dur)} دقیقه (رند به {int(b_min)} دقیقه)"
    )


@router.put("/{session_id}/customer", response_model=SessionOut)
def assign_session_customer(
    session_id: int,
    payload: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    session = db.query(GameSession).filter(GameSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    cid = payload.get("customer_id")
    if cid is not None:
        cust = db.query(Customer).filter(Customer.id == cid).first()
        if not cust:
            raise HTTPException(status_code=404, detail="مشتری یافت نشد")
        session.customer_id = cust.id
    else:
        session.customer_id = None
    db.commit()
    db.refresh(session)
    return session
