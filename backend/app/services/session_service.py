from app.models.game_service import GameServiceItem, SessionGameService
import math
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple, Dict, Any, List
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.table import CafeTable
from app.models.boardgame import Boardgame
from app.models.session import GameSession, GameSessionSegment, SessionParticipant, Checkout
from app.models.order import Order, OrderItem
from app.models.customer import Customer, CustomerVisit, CustomerPointsTransaction
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.services.billing_service import (
    get_game_service_hourly_price,
    get_billing_interval_minutes,
    get_billing_grace_period_minutes,
    get_tax_settings,
    get_points_award_rate,
    calculate_billable_minutes,
    calculate_participant_cost,
    get_max_billable_hours,
    format_duration_persian,
    distribute_loyalty_points,
    recalculate_customer_stats
)
from app.services.customer_service import award_customer_points, recalculate_customer_membership
from app.services.audit_service import log_action
try:
    from app.services.google_sheets_service import sheet_sync_manager
except ImportError:
    class _NoopSyncManager:
        def enqueue_boardgame_sync(self, *args, **kwargs): pass
    sheet_sync_manager = _NoopSyncManager()


def to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt

def get_current_hourly_rate(db: Session) -> float:
    return get_game_service_hourly_price(db)

def get_rounding_minutes(db: Session) -> int:
    return get_billing_interval_minutes(db)

def calculate_billed_duration(duration_minutes: float, rounding_step: int = 30, grace_minutes: int = 0) -> Tuple[float, float]:
    billable_min = calculate_billable_minutes(duration_minutes, rounding_step, grace_minutes)
    return billable_min, billable_min / 60.0

def start_game_session(
    db: Session,
    table_id: int,
    boardgame_id: int,
    number_of_players: int,
    customer_id: Optional[int] = None,
    customer_ids: Optional[List[int]] = None,
    staff_user_id: Optional[int] = None,
    notes: Optional[str] = None
) -> GameSession:
    # Lock the table row so two concurrent starts on the same table cannot both
    # pass the status check and create duplicate active sessions (L7).
    table = db.query(CafeTable).filter(CafeTable.id == table_id).with_for_update().first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    
    if table.status in ["Occupied", "Out of service"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"امکان شروع بازی روی میز {table.table_number} وجود ندارد (وضعیت فعلی: {table.status})"
        )
    
    boardgame = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not boardgame:
        raise HTTPException(status_code=404, detail="بردگیم مورد نظر یافت نشد")
    
    # Check physical copies availability
    active_playing_count = db.query(GameSessionSegment).join(GameSession).filter(
        GameSessionSegment.boardgame_id == boardgame_id,
        GameSessionSegment.end_time.is_(None),
        GameSession.status == "active"
    ).count()
    total_copies = getattr(boardgame, 'total_copies', 1) or 1
    if active_playing_count >= total_copies:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"تمام {total_copies} نسخه فیزیکی بردگیم '{boardgame.persian_name}' در حال حاضر روی میزهای دیگر در حال استفاده است."
        )

    now = datetime.utcnow()
    table_rate = getattr(table, 'custom_hourly_rate', None)
    current_hourly_rate = float(table_rate) if (table_rate is not None and table_rate >= 0) else get_game_service_hourly_price(db)

    all_c_ids: List[int] = []
    if customer_id:
        all_c_ids.append(customer_id)
    if customer_ids:
        for cid in customer_ids:
            if cid and cid not in all_c_ids:
                all_c_ids.append(cid)

    primary_customer_id = all_c_ids[0] if all_c_ids else None
    total_slots = max(number_of_players, len(all_c_ids))

    session = GameSession(
        table_id=table_id,
        boardgame_id=boardgame_id,
        customer_id=primary_customer_id,
        staff_user_id=staff_user_id,
        number_of_players=total_slots,
        start_time=now,
        status="active",
        notes=notes
    )
    db.add(session)
    db.flush()

    segment = GameSessionSegment(
        session_id=session.id,
        boardgame_id=boardgame_id,
        start_time=now,
        end_time=None,
        created_by_id=staff_user_id,
        notes=f"شروع بازی با {boardgame.persian_name}"
    )
    db.add(segment)

    # Transfer existing unpaid cafe orders on this table into the new session as shared orders
    existing_unpaid_orders = db.query(Order).filter(
        Order.table_id == table_id,
        Order.session_id.is_(None),
        Order.status != "cancelled",
        Order.payment_status.in_(["unpaid", "pending", "partial"])
    ).all()
    for o in existing_unpaid_orders:
        o.session_id = session.id
        for it in o.items:
            if not it.participant_id:
                it.is_shared = True

    for i in range(total_slots):
        c_id = all_c_ids[i] if i < len(all_c_ids) else None
        c_obj = db.query(Customer).filter(Customer.id == c_id).first() if c_id else None
        p_name = c_obj.name if c_obj else f"بازیکن {i+1}"
        p_phone = c_obj.phone if c_obj else None
        
        participant = SessionParticipant(
            session_id=session.id,
            customer_id=c_id,
            name=p_name,
            phone=p_phone,
            join_time=now,
            leave_time=None,
            status="active",
            applied_hourly_rate=current_hourly_rate
        )
        db.add(participant)
        
        if c_obj:
            visit = CustomerVisit(
                customer_id=c_obj.id,
                arrival_time=now,
                table_id=table_id,
                number_of_people=total_slots,
                notes=f"بازی: {boardgame.persian_name}"
            )
            db.add(visit)

    # No initial dummy 0-amount invoice is created on session start; invoice is created upon checkout/settlement

    table.status = "Occupied"
    table.current_session_id = session.id
    boardgame.status = "In Use"
    
    db.commit()
    db.refresh(session)
    sheet_sync_manager.enqueue_boardgame_sync(db, boardgame.id)

    staff_username = "پرسنل"
    if staff_user_id:
        from app.models.user import User
        u = db.query(User).filter(User.id == staff_user_id).first()
        if u:
            staff_username = u.username

    log_action(
        db,
        username=staff_username,
        action="START_SESSION",
        entity="GameSession",
        entity_id=str(session.id),
        details=f"شروع بازی {boardgame.persian_name} روی میز {table.table_number} برای {total_slots} نفر",
        user_id=staff_user_id
    )

    return session

def change_boardgame_during_session(
    db: Session,
    session_id: int,
    new_boardgame_id: int,
    staff_user_id: Optional[int] = None,
    notes: Optional[str] = None,
    mode: str = "replace"
) -> GameSession:
    if mode == "add":
        add_boardgame_to_session(db, session_id, new_boardgame_id, staff_user_id, notes)
        return db.query(GameSession).filter(GameSession.id == session_id).first()
    session = db.query(GameSession).filter(GameSession.id == session_id).with_for_update().first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    if session.status != "active":
        raise HTTPException(status_code=400, detail="این نشست بازی دیگر فعال نیست")

    if session.boardgame_id == new_boardgame_id:
        raise HTTPException(status_code=400, detail="بردگیم انتخابی همان بازی در حال اجرای فعلی است")

    new_boardgame = db.query(Boardgame).filter(Boardgame.id == new_boardgame_id).first()
    if not new_boardgame:
        raise HTTPException(status_code=404, detail="بردگیم جدید یافت نشد")
        
    # Check physical copies availability for new game
    active_playing_count = db.query(GameSessionSegment).join(GameSession).filter(
        GameSessionSegment.boardgame_id == new_boardgame_id,
        GameSessionSegment.end_time.is_(None),
        GameSession.status == "active",
        GameSession.id != session_id
    ).count()
    total_copies = getattr(new_boardgame, 'total_copies', 1) or 1
    if active_playing_count >= total_copies:
        raise HTTPException(
            status_code=400,
            detail=f"تمام {total_copies} نسخه فیزیکی بردگیم '{new_boardgame.persian_name}' در حال حاضر روی میزهای دیگر در حال استفاده است."
        )

    now = datetime.utcnow()

    # Close active segment
    active_segment = db.query(GameSessionSegment).filter(
        GameSessionSegment.session_id == session.id,
        GameSessionSegment.end_time.is_(None)
    ).order_by(GameSessionSegment.start_time.desc()).first()

    old_game_name = "بازی قبلی"
    if active_segment:
        active_segment.end_time = now
        old_bg = db.query(Boardgame).filter(Boardgame.id == active_segment.boardgame_id).first()
        if old_bg:
            old_bg.status = "Available"
            seg_minutes = max(0.0, (to_utc_naive(now) - to_utc_naive(active_segment.start_time)).total_seconds() / 60.0)
            old_bg.times_played += 1
            old_bg.total_play_minutes += seg_minutes
            old_game_name = old_bg.persian_name

    prev_boardgame = session.boardgame
    if prev_boardgame and prev_boardgame.status == "In Use":
        prev_boardgame.status = "Available"

    new_boardgame.status = "In Use"
    session.boardgame_id = new_boardgame.id

    new_segment = GameSessionSegment(
        session_id=session.id,
        boardgame_id=new_boardgame.id,
        start_time=now,
        end_time=None,
        created_by_id=staff_user_id,
        notes=notes or f"تغییر بازی از {old_game_name} به {new_boardgame.persian_name}"
    )
    db.add(new_segment)

    db.commit()
    db.refresh(session)
    if prev_boardgame:
        sheet_sync_manager.enqueue_boardgame_sync(db, prev_boardgame.id)
    sheet_sync_manager.enqueue_boardgame_sync(db, new_boardgame.id)

    staff_username = "سیستم"
    if staff_user_id:
        from app.models.user import User
        u = db.query(User).filter(User.id == staff_user_id).first()
        if u:
            staff_username = u.username

    log_action(
        db,
        username=staff_username,
        action="CHANGE_GAME",
        entity="GameSession",
        entity_id=str(session.id),
        details=f"تغییر بازی میز {session.table.table_number if session.table else ''} از {old_game_name} به {new_boardgame.persian_name}",
        user_id=staff_user_id
    )

    return session

def add_boardgame_to_session(
    db: Session,
    session_id: int,
    boardgame_id: int,
    staff_user_id: Optional[int] = None,
    notes: Optional[str] = None
) -> GameSessionSegment:
    """
    Adds an additional simultaneous boardgame to an active table session (e.g. 2 players playing Chess, 2 players playing Backgammon).
    """
    session = db.query(GameSession).filter(GameSession.id == session_id).with_for_update().first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    if session.status != "active":
        raise HTTPException(status_code=400, detail="این نشست بازی دیگر فعال نیست")

    # Check if this boardgame is already actively on this table
    existing_active = db.query(GameSessionSegment).filter(
        GameSessionSegment.session_id == session.id,
        GameSessionSegment.boardgame_id == boardgame_id,
        GameSessionSegment.end_time.is_(None)
    ).first()
    if existing_active:
        raise HTTPException(status_code=400, detail="این بردگیم هم‌اکنون به صورت فعال روی این میز قرار دارد")

    new_boardgame = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not new_boardgame:
        raise HTTPException(status_code=404, detail="بردگیم مورد نظر یافت نشد")

    # Check physical copy availability across all active sessions
    active_playing_count = db.query(GameSessionSegment).join(GameSession).filter(
        GameSessionSegment.boardgame_id == boardgame_id,
        GameSessionSegment.end_time.is_(None),
        GameSession.status == "active"
    ).count()
    total_copies = getattr(new_boardgame, 'total_copies', 1) or 1
    if active_playing_count >= total_copies:
        raise HTTPException(
            status_code=400,
            detail=f"تمام {total_copies} نسخه فیزیکی بردگیم '{new_boardgame.persian_name}' در حال حاضر روی میزهای دیگر در حال استفاده است."
        )

    now = datetime.utcnow()
    new_boardgame.status = "In Use"

    new_segment = GameSessionSegment(
        session_id=session.id,
        boardgame_id=new_boardgame.id,
        start_time=now,
        end_time=None,
        created_by_id=staff_user_id,
        notes=notes or f"افزودن بازی همزمان '{new_boardgame.persian_name}' به میز"
    )
    db.add(new_segment)
    db.commit()
    db.refresh(new_segment)
    db.refresh(session)
    sheet_sync_manager.enqueue_boardgame_sync(db, new_boardgame.id)

    staff_username = "سیستم"
    if staff_user_id:
        from app.models.user import User
        u = db.query(User).filter(User.id == staff_user_id).first()
        if u:
            staff_username = u.username

    log_action(
        db,
        username=staff_username,
        action="ADD_BOARDGAME_TO_SESSION",
        entity="GameSessionSegment",
        entity_id=str(new_segment.id),
        details=f"افزودن بردگیم همزمان '{new_boardgame.persian_name}' به میز {session.table.table_number if session.table else ''}",
        user_id=staff_user_id
    )

    return new_segment

def stop_session_segment(
    db: Session,
    session_id: int,
    segment_id: int,
    staff_user_id: Optional[int] = None
) -> GameSessionSegment:
    """
    Stops a specific active boardgame segment on the table without closing the entire session or other active games.
    """
    session = db.query(GameSession).filter(GameSession.id == session_id).with_for_update().first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    seg = db.query(GameSessionSegment).filter(
        GameSessionSegment.id == segment_id,
        GameSessionSegment.session_id == session_id
    ).first()
    if not seg:
        raise HTTPException(status_code=404, detail="سگمنت بازی یافت نشد")
    if seg.end_time is not None:
        raise HTTPException(status_code=400, detail="این بازی قبلاً متوقف شده است")

    now = datetime.utcnow()
    seg.end_time = now

    bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
    if bg:
        # Check if any OTHER active segment in this session or other active sessions still uses this bg
        other_active = db.query(GameSessionSegment).join(GameSession).filter(
            GameSessionSegment.boardgame_id == bg.id,
            GameSessionSegment.end_time.is_(None),
            GameSession.status == "active",
            GameSessionSegment.id != seg.id
        ).count()
        if other_active == 0:
            bg.status = "Available"
        seg_dur = max(0.0, (to_utc_naive(now) - to_utc_naive(seg.start_time)).total_seconds() / 60.0)
        bg.times_played += 1
        bg.total_play_minutes += seg_dur

    db.commit()
    db.refresh(seg)
    if bg:
        sheet_sync_manager.enqueue_boardgame_sync(db, bg.id)

    staff_username = "سیستم"
    if staff_user_id:
        from app.models.user import User
        u = db.query(User).filter(User.id == staff_user_id).first()
        if u:
            staff_username = u.username

    log_action(
        db,
        username=staff_username,
        action="STOP_BOARDGAME_SEGMENT",
        entity="GameSessionSegment",
        entity_id=str(seg.id),
        details=f"پایان بازی '{bg.persian_name if bg else ''}' روی میز {session.table.table_number if session.table else ''}",
        user_id=staff_user_id
    )

    return seg



def _ensure_boardgame_visit_and_recalc_membership(
    db: Session,
    customer: Customer,
    session_obj: Optional[GameSession],
    now: datetime,
) -> None:
    """
    Ensures a boardgame CustomerVisit is recorded for this club member and
    re-evaluates attendance-based / points-based membership levels (respecting Paid > Attendance > Points).
    """
    if not customer or not getattr(customer, "is_club_member", True):
        return
    window_start = (
        to_utc_naive(session_obj.start_time) - timedelta(minutes=10)
        if (session_obj and getattr(session_obj, "start_time", None))
        else now - timedelta(hours=6)
    )
    existing_visit = (
        db.query(CustomerVisit)
        .filter(
            CustomerVisit.customer_id == customer.id,
            CustomerVisit.arrival_time >= window_start,
        )
        .first()
    )
    if not existing_visit:
        db.add(
            CustomerVisit(
                customer_id=customer.id,
                arrival_time=to_utc_naive(session_obj.start_time) if (session_obj and session_obj.start_time) else now,
                departure_time=now,
                table_id=session_obj.table_id if session_obj else None,
                number_of_people=1,
                notes=f"حضور بردگیم نشست #{session_obj.id}" if session_obj else "حضور بردگیم",
            )
        )
        customer.total_visits = int(customer.total_visits or 0) + 1
        db.flush()
    recalculate_customer_membership(db, customer, now=now)


def calculate_checkout_preview(db: Session, session_id: int) -> Dict[str, Any]:
    session = db.query(GameSession).filter(GameSession.id == session_id).with_for_update().first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")

    # Sync session.table_id if a table transfer updated CafeTable.current_session_id
    holder_table = db.query(CafeTable).filter(CafeTable.current_session_id == session.id).first()
    if holder_table and session.table_id != holder_table.id:
        session.table_id = holder_table.id
        session.table = holder_table
        db.flush()

    now = datetime.utcnow()
    interval_minutes = get_billing_interval_minutes(db)
    grace_minutes = get_billing_grace_period_minutes(db)
    current_hourly_rate = get_game_service_hourly_price(db)
    max_hours = get_max_billable_hours(db)
    tbl_rate = getattr(session.table, 'custom_hourly_rate', None) if session.table else None
    table_effective_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate

    total_game_fee = 0.0
    payable_game_fee = 0.0
    participants_summary = []
    registered_customer_ids: List[int] = []
    part_charge_map: Dict[int, float] = {}

    for p in session.participants:
        indiv_inv = db.query(Invoice).filter(
            Invoice.session_id == session.id,
            Invoice.participant_id == p.id,
            Invoice.is_deleted == False,
            Invoice.status.in_(["PAID", "paid"])
        ).first()
        is_already_settled = (indiv_inv is not None)

        if p.status == "paused" or is_already_settled or (p.leave_time is not None and p.status != "active"):
            act_dur = float(p.actual_minutes or 0.0)
        else:
            running_min = max(0.0, (to_utc_naive(now) - to_utc_naive(p.join_time)).total_seconds() / 60.0)
            act_dur = float(p.actual_minutes or 0.0) + running_min
        rate = p.applied_hourly_rate if (p.applied_hourly_rate is not None and p.applied_hourly_rate >= 0) else table_effective_rate
        b_min, b_hrs, cost = calculate_participant_cost(act_dur, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)

        charge = p.total_charge if (is_already_settled and p.total_charge > 0) else cost
        part_charge_map[p.id] = float(charge)

        total_game_fee += charge
        if not is_already_settled:
            payable_game_fee += charge
            if p.customer_id:
                registered_customer_ids.append(p.customer_id)

        p_disc_pct = 0.0
        p_disc_name = None
        if p.customer and p.is_club_member and p.customer.membership_level and p.customer.membership_level.discount_percent > 0:
            p_disc_pct = float(p.customer.membership_level.discount_percent)
            p_disc_name = p.customer.membership_level.persian_name
        p_disc_amt = round((charge * p_disc_pct) / 100.0, 2)

        participants_summary.append({
            "id": p.id,
            "name": p.name,
            "phone": p.phone,
            "customer_id": p.customer_id,
            "is_club_member": p.is_club_member,
            "membership_level_name": p_disc_name,
            "discount_percent": p_disc_pct,
            "discount_amount": p_disc_amt,
            "join_time": p.join_time,
            "leave_time": p.leave_time,
            "status": p.status,
            "is_active": p.leave_time is None and p.status == "active",
            "is_settled": is_already_settled,
            "actual_minutes": round(act_dur, 1),
            "billable_minutes": b_min,
            "billable_hours": round(b_hrs, 2),
            "applied_hourly_rate": rate,
            "total_charge": charge,
            "points_earned": p.points_earned,
            "formatted_duration": f"{int(act_dur)} دقیقه (رند به {int(b_min)} دقیقه)"
        })

    # Normalize any legacy duplicate unpaid order items into grouped lines (never split into qty=1!)
    from app.services.order_grouping_service import normalize_open_orders
    normalize_open_orders(db, session_id=session.id, commit=True)

    # Orders fee: sum all UNPAID order items across unpaid & partial orders for this session/table
    orders = db.query(Order).filter(
        Order.status != "cancelled",
        (Order.session_id == session.id) |
        ((Order.table_id == session.table_id) & (Order.payment_status.in_(["unpaid", "partial"])))
    ).all()

    orders_summary = []
    payable_orders_fee = 0.0
    for order in orders:
        for item in order.items:
            is_item_paid = bool(getattr(item, 'is_paid', False))
            if not is_item_paid and order.payment_status in ("unpaid", "partial"):
                payable_orders_fee += float(item.total_price or 0.0)
            prod_title = (item.product.persian_name if item.product else None) or getattr(item, "title", None) or "آیتم"
            orders_summary.append({
                "id": item.id,
                "order_id": order.id,
                "product_id": item.product_id,
                "title": prod_title,
                "product_name": prod_title,
                "quantity": int(item.quantity or 1),
                "unit_price": float(item.unit_price or 0.0),
                "total_price": float(item.total_price or 0.0),
                "participant_id": item.participant_id,
                "is_shared": bool(getattr(item, 'is_shared', False)),
                "is_paid": is_item_paid,
                "notes": getattr(item, "notes", None),
                "version": int(getattr(item, "version", 1) or 1),
            })

    # Include unpaid session game services (Mafia admission, events, etc.)
    unpaid_game_services = db.query(SessionGameService).filter(
        SessionGameService.session_id == session.id,
        SessionGameService.is_paid == False
    ).all()
    game_services_fee = sum(float(gs.total_price) for gs in unpaid_game_services)
    
    game_services_summary = []
    for gs in unpaid_game_services:
        game_services_summary.append({
            "id": gs.id,
            "game_service_id": gs.game_service_id,
            "name": gs.service_item.name if gs.service_item else "خدمت بازی",
            "category": gs.service_item.category if gs.service_item else "رویداد و ایونت",
            "participant_id": gs.participant_id,
            "participant_name": gs.participant.name if gs.participant else None,
            "quantity": gs.quantity,
            "unit_price": gs.unit_price,
            "total_price": gs.total_price,
            "is_paid": gs.is_paid,
            "notes": gs.notes
        })

    hourly_game_fee = payable_game_fee
    total_payable_game_fee = hourly_game_fee + game_services_fee
    subtotal = total_payable_game_fee + payable_orders_fee

    # Requirement 2: Calculate membership discount strictly per player on their OWN boardgame fee
    total_membership_discount = 0.0
    best_discount_percent = 0.0
    attached_customers = []
    for p in session.participants:
        indiv_inv = db.query(Invoice).filter(
            Invoice.session_id == session.id,
            Invoice.participant_id == p.id,
            Invoice.is_deleted == False,
            Invoice.status.in_(["PAID", "paid"])
        ).first()
        if not indiv_inv:
            if p.customer:
                c = p.customer
                if c.is_club_member:
                    attached_customers.append(c)
                    if c.membership_level and c.membership_level.discount_percent > 0:
                        p_fee = float(part_charge_map.get(p.id, p.total_charge or 0.0))
                        disc_pct = float(c.membership_level.discount_percent)
                        if disc_pct > best_discount_percent:
                            best_discount_percent = disc_pct
                        p_disc = round((p_fee * disc_pct) / 100.0, 2)
                        total_membership_discount += p_disc

    discount_amount = total_membership_discount
    taxable_base = max(0.0, subtotal - discount_amount)
    tax_available, tax_rate, tax_label = get_tax_settings(db)
    tax_amount = round(taxable_base * (tax_rate / 100.0)) if tax_available else 0.0
    total_payable_with_tax = taxable_base + round(taxable_base * (tax_rate / 100.0))
    total_payable_without_tax = taxable_base
    final_amount = total_payable_without_tax

    award_rate = get_points_award_rate(db)
    points_to_earn = int(final_amount * award_rate / 100) if attached_customers else 0
    
    customer_points_map = distribute_loyalty_points(points_to_earn, [c.id for c in attached_customers], db=db)
    points_per_customer = points_to_earn // len(customer_points_map) if customer_points_map else 0

    session_start = session.start_time
    session_end = now
    total_session_minutes = max(0.0, (to_utc_naive(session_end) - to_utc_naive(session_start)).total_seconds() / 60.0)

    # Segments history
    segments_summary = []
    for seg in session.segments:
        s_end = seg.end_time or now
        s_dur = max(0.0, (to_utc_naive(s_end) - to_utc_naive(seg.start_time)).total_seconds() / 60.0)
        segments_summary.append({
            "id": seg.id,
            "boardgame_name": seg.boardgame.persian_name if seg.boardgame else "",
            "start_time": seg.start_time,
            "end_time": seg.end_time,
            "duration_minutes": round(s_dur, 1),
            "formatted_duration": format_duration_persian(s_dur)
        })

    return {
        "session_id": session.id,
        "table_id": session.table_id,
        "table_number": session.table.table_number if session.table else 0,
        "boardgame_name": session.boardgame.persian_name if session.boardgame else "",
        "number_of_players": len(participants_summary),
        "start_time": session_start,
        "end_time": session_end,
        "duration_minutes": round(total_session_minutes, 1),
        "formatted_duration": format_duration_persian(total_session_minutes),
        "game_hourly_rate": current_hourly_rate,
        "hourly_game_fee": hourly_game_fee,
        "game_services_fee": game_services_fee,
        "game_services_items": game_services_summary,
        "game_fee": total_payable_game_fee,
        "total_historical_game_fee": total_game_fee + game_services_fee,
        "orders_fee": payable_orders_fee,
        "subtotal": subtotal,
        "membership_discount_percent": best_discount_percent,
        "discount_amount": discount_amount,
        "final_amount": final_amount,
        "tax_available": tax_available,
        "tax_rate": tax_rate,
        "tax_label": tax_label,
        "taxable_base": taxable_base,
        "tax_amount": tax_amount,
        "total_payable_with_tax": total_payable_with_tax,
        "total_payable_without_tax": total_payable_without_tax,
        "points_to_earn": points_to_earn,
        "points_per_customer": points_per_customer,
        "orders_items": orders_summary,
        "customers": [
            {
                "id": c.id,
                "name": c.name,
                "phone": c.phone or "",
                "is_club_member": c.is_club_member,
                "level": c.membership_level.persian_name if c.membership_level else "عادی",
                "discount": c.membership_level.discount_percent if c.membership_level else 0
            }
            for c in attached_customers
        ],
        "participants": participants_summary,
        "game_segments": segments_summary
    }

def validate_payment_method(db: Session, method_str: Optional[str], allow_existing: Optional[str] = None) -> str:
    from app.models.payment_method import PaymentMethod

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

    clean = (method_str or "").strip()
    clean_lower = clean.lower()

    active_methods = db.query(PaymentMethod).filter(PaymentMethod.is_active == True).order_by(PaymentMethod.display_order.asc(), PaymentMethod.id.asc()).all()

    # If method_str is empty, default to first active method or "card"
    if not clean:
        if active_methods:
            return active_methods[0].code
        return "card"

    # If it matches existing historical record payment method, preserve it without failing
    if allow_existing and clean_lower == str(allow_existing).strip().lower():
        return method_str

    # Direct match on code, name, id
    for pm in active_methods:
        if (pm.code.lower() == clean_lower or
            pm.name.strip().lower() == clean_lower or
            str(pm.id) == clean_lower):
            return pm.code

    # Partial / substring match
    for pm in active_methods:
        if clean_lower in pm.name.lower() or pm.name.lower() in clean_lower:
            return pm.code
        if clean_lower in pm.code.lower() or pm.code.lower() in clean_lower:
            return pm.code

    # Common aliases
    alias_map = {
        "کارت": "card",
        "کارتخوان": "card",
        "کارت‌خوان": "card",
        "pos": "card",
        "نقد": "cash",
        "نقدی": "cash",
        "وجه نقد": "cash",
        "امتیاز": "points",
        "امتیازات": "points",
        "باشگاه": "points",
    }
    for alias_k, canonical in alias_map.items():
        if alias_k in clean_lower:
            for pm in active_methods:
                if pm.code.lower() == canonical:
                    return pm.code
            return canonical

    # Built-in standard fallbacks
    if clean_lower in ["card", "cash", "points"]:
        return clean_lower

    if allow_existing:
        return method_str

    # Fallback to first active method if available, else clean_lower
    if active_methods:
        return active_methods[0].code

    return clean_lower or "card"

def settle_individual_participant(
    db: Session,
    session_id: int,
    participant_id: int,
    payment_method: str = "card",
    custom_fee: Optional[float] = None,
    leave_time: Optional[datetime] = None,
    notes: Optional[str] = None,
    staff_user_id: Optional[int] = None,
    include_orders: bool = True,
    order_item_ids: Optional[List[int]] = None,
    order_item_quantities: Optional[Dict[int, int]] = None,
    expected_item_versions: Optional[Dict[int, int]] = None,
    include_game_services: bool = True,
    game_service_ids: Optional[List[int]] = None
) -> Dict[str, Any]:
    """
    Partial / Individual checkout for a single participant:
    - Billed for their own game service duration (rounded to 30 min)
    - Billed for any café orders specifically allocated to them
    - Generates an individual PAID invoice
    - Marks participant completed and leaves
    - Table session remains ACTIVE if other active players exist
    - If last active participant checks out, closes entire session!
    """
    participant = db.query(SessionParticipant).filter(
        SessionParticipant.id == participant_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="شرکت‌کننده یافت نشد")
    if participant.status == "completed":
        raise HTTPException(status_code=400, detail="این بازیکن قبلاً تسویه شده است")

    payment_method = validate_payment_method(db, payment_method)
    now = leave_time or datetime.utcnow()
    participant.leave_time = now
    participant.status = "completed"

    interval_minutes = get_billing_interval_minutes(db)
    grace_minutes = get_billing_grace_period_minutes(db)
    max_hours = get_max_billable_hours(db)
    dur_min = max(0.0, (to_utc_naive(now) - to_utc_naive(participant.join_time)).total_seconds() / 60.0)
    tbl_rate = getattr(participant.session.table, 'custom_hourly_rate', None) if (participant.session and participant.session.table) else None
    eff_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else get_game_service_hourly_price(db)
    rate = participant.applied_hourly_rate if (participant.applied_hourly_rate is not None and participant.applied_hourly_rate >= 0) else eff_rate
    
    b_min, b_hrs, cost = calculate_participant_cost(dur_min, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)
    game_fee = float(custom_fee) if custom_fee is not None else cost

    participant.actual_minutes = round(dur_min, 1)
    participant.billable_minutes = b_min
    participant.total_charge = game_fee
    participant.notes = notes

    # Check for dedicated order items allocated to this participant
    allocated_orders_fee = 0.0
    allocated_entries = []
    if include_orders:
        from app.services.order_grouping_service import resolve_and_apply_partial_order_settlement
        allocated_items_query = db.query(OrderItem).join(Order, OrderItem.order_id == Order.id).filter(
            OrderItem.participant_id == participant.id,
            OrderItem.is_paid == False,
            Order.status != "cancelled"
        )
        candidate_items = allocated_items_query.all()
        candidate_orders = list({it.order for it in candidate_items if it.order})
        if candidate_items:
            allocated_entries, allocated_orders_fee, _ = resolve_and_apply_partial_order_settlement(
                db,
                orders=candidate_orders,
                all_unpaid_items=candidate_items,
                selected_order_item_ids=order_item_ids,
                selected_order_item_quantities=order_item_quantities,
                expected_item_versions=expected_item_versions,
            )

    # Check for dedicated session game services (Mafia, events) allocated to this participant
    allocated_services_fee = 0.0
    services_billed = []
    if include_game_services:
        services_query = db.query(SessionGameService).filter(
            SessionGameService.session_id == session_id,
            SessionGameService.is_paid == False
        )
        if game_service_ids:
            services_query = services_query.filter(SessionGameService.id.in_(game_service_ids))
        else:
            services_query = services_query.filter(SessionGameService.participant_id == participant.id)
        services_billed = services_query.all()
        for gs in services_billed:
            allocated_services_fee += float(gs.total_price)
            gs.is_paid = True

    total_game_fee = game_fee + allocated_services_fee
    total_subtotal = total_game_fee + allocated_orders_fee

    # Loyalty points & Membership discount: ONLY on game fee for Club Members!
    is_member = participant.is_club_member
    disc_amount = 0.0
    if is_member and participant.customer and participant.customer.membership_level:
        disc_pct = participant.customer.membership_level.discount_percent
        disc_amount = round((game_fee * disc_pct) / 100.0, 2)

    taxable_base = max(0.0, total_subtotal - disc_amount)
    tax_available, tax_rate, tax_label = get_tax_settings(db)
    apply_tax = tax_available
    inv_tax_rate = tax_rate if apply_tax else 0.0
    inv_tax_label = tax_label if apply_tax else None
    inv_tax_amount = round(taxable_base * (inv_tax_rate / 100.0)) if apply_tax else 0.0
    final_amount = max(0.0, taxable_base + inv_tax_amount)
    pts = 0
    if is_member and participant.customer_id:
        award_rate = get_points_award_rate(db)
        pts = int(taxable_base * award_rate / 100)
        participant.points_earned = pts
        
        c = participant.customer
        if c:
            if pts > 0:
                award_customer_points(
                    db=db,
                    customer=c,
                    points_change=pts,
                    reason=f"تسویه اختصاصی روی میز {participant.session.table.table_number if participant.session and participant.session.table else ''}",
                    session_id=session_id
                )
            _ensure_boardgame_visit_and_recalc_membership(db, c, participant.session, now)
            recalculate_customer_stats(db, c.id)

    # Create individual paid Invoice for this participant
    inv_num = f"INV-INDIV-{session_id}-{participant.id}-{int(now.timestamp())}"
    indiv_invoice = Invoice(
        invoice_number=inv_num,
        session_id=session_id,
        table_id=participant.session.table_id if participant.session else None,
        customer_id=participant.customer_id,
        participant_id=participant.id,
        is_non_boardgame=False,
        created_by_id=staff_user_id,
        status="PAID",
        payment_status="paid",
        payment_method=payment_method,
        subtotal=total_subtotal,
        game_service_fee=total_game_fee,
        orders_fee=allocated_orders_fee,
        discount_amount=disc_amount,
        tax_enabled=apply_tax,
        tax_rate=inv_tax_rate,
        taxable_base=taxable_base,
        tax_amount=inv_tax_amount,
        tax_label=inv_tax_label,
        final_amount=final_amount,
        points_earned=pts,
        created_at=now,
        notes=f"تسویه اختصاصی بازیکن {participant.name}"
    )
    db.add(indiv_invoice)
    db.flush()

    # Add game service invoice item
    inv_item = InvoiceItem(
        invoice_id=indiv_invoice.id,
        item_type="game_service",
        participant_id=participant.id,
        title=f"خدمات بازی ({participant.name} - {participant.session.boardgame.persian_name if participant.session and participant.session.boardgame else ''})",
        quantity=1.0,
        unit_price=game_fee,
        total_price=game_fee,
        actual_minutes=round(dur_min, 1),
        billable_minutes=b_min
    )
    db.add(inv_item)

    # Add allocated game services (Mafia, events) to invoice
    for gs in services_billed:
        item_title = gs.service_item.name if gs.service_item else "خدمت رویداد/بازی"
        db.add(InvoiceItem(
            invoice_id=indiv_invoice.id,
            item_type="game_service",
            participant_id=participant.id,
            title=item_title,
            quantity=float(gs.quantity),
            unit_price=gs.unit_price,
            total_price=gs.total_price
        ))

    # Add allocated order items to invoice (one grouped line per settled entry)
    for entry in allocated_entries:
        db.add(InvoiceItem(
            invoice_id=indiv_invoice.id,
            item_type="product",
            product_id=entry["product_id"],
            order_item_id=entry["order_item_id"],
            participant_id=participant.id,
            title=entry["title"],
            quantity=float(entry["quantity"]),
            unit_price=entry["unit_price"],
            price_at_time_of_invoice=entry["price_at_time_of_invoice"],
            total_price=entry["total_price"],
            notes=entry.get("notes"),
        ))
    db.flush()

    # Add payment record
    db.add(Payment(
        invoice_id=indiv_invoice.id,
        amount=final_amount,
        payment_method=payment_method,
        status="success",
        staff_user_id=staff_user_id,
        created_at=now
    ))

    session = participant.session
    if session and session.number_of_players > 1:
        session.number_of_players -= 1

    # Check remaining unsettled (active or paused) participants in the session
    remaining_active = db.query(SessionParticipant).filter(
        SessionParticipant.session_id == session_id,
        SessionParticipant.status.in_(["active", "paused"]),
        SessionParticipant.id != participant.id
    ).count()

    is_session_closed = False
    if remaining_active == 0 and session:
        # Last participant checked out! Close session and release all associated tables/boardgames
        session.status = "completed"
        session.end_time = now
        calc_dur = max(0.0, (to_utc_naive(now) - to_utc_naive(session.start_time)).total_seconds() / 60.0)
        max_p_dur = 0.0
        for p in session.participants:
            max_p_dur = max(max_p_dur, float(p.actual_minutes or 0.0), float(p.billable_minutes or 0.0))
        if max_p_dur > calc_dur:
            calc_dur = max_p_dur
        session.duration_minutes = round(calc_dur, 1)
        
        # Close open segment
        for seg in session.segments:
            if seg.end_time is None:
                seg.end_time = now

        tables_to_free = db.query(CafeTable).filter(
            (CafeTable.current_session_id == session.id) | (CafeTable.id == session.table_id)
        ).all()
        for tbl in tables_to_free:
            tbl.status = "Available"
            tbl.current_session_id = None
        if session.table:
            session.table.status = "Available"
            session.table.current_session_id = None
        if session.boardgame:
            session.boardgame.status = "Available"
            
        is_session_closed = True

    from app.services.inventory_service import deduct_inventory_for_invoice
    deduct_inventory_for_invoice(db, indiv_invoice, user_id=staff_user_id)

    db.commit()
    db.refresh(participant)

    staff_username = "پرسنل"
    if staff_user_id:
        from app.models.user import User
        u = db.query(User).filter(User.id == staff_user_id).first()
        if u:
            staff_username = u.username

    log_action(
        db,
        username=staff_username,
        action="PARTIAL_CHECKOUT",
        entity="SessionParticipant",
        entity_id=str(participant.id),
        details=f"تسویه اختصاصی '{participant.name}' به مبلغ {int(final_amount):,} تومان (فاکتور {indiv_invoice.invoice_number})",
        user_id=staff_user_id
    )

    return {
        "participant_id": participant.id,
        "player_id": participant.id,
        "name": participant.name,
        "player_name": participant.name,
        "invoice_id": indiv_invoice.id,
        "invoice_number": indiv_invoice.invoice_number,
        "actual_minutes": round(dur_min, 1),
        "billable_minutes": b_min,
        "billable_hours": b_hrs,
        "game_service_charge": total_game_fee,
        "hourly_game_fee": game_fee,
        "extra_game_services_fee": allocated_services_fee,
        "orders_charge": allocated_orders_fee,
        "total_charge": final_amount,
        "settled_fee": final_amount,
        "points_earned": pts,
        "is_session_closed": is_session_closed,
        "message": f"بازیکن '{participant.name}' با موفقیت تسویه شد و فاکتور مستقل صادر گردید."
    }

settle_individual_player = settle_individual_participant

def update_participant_times(
    db: Session,
    session_id: int,
    participant_id: int,
    join_time: datetime,
    leave_time: Optional[datetime],
    name: Optional[str] = None,
    phone: Optional[str] = None,
    customer_id: Optional[int] = None,
    staff_user_id: Optional[int] = None
) -> SessionParticipant:
    participant = db.query(SessionParticipant).filter(
        SessionParticipant.id == participant_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="شرکت‌کننده یافت نشد")

    join_time = to_utc_naive(join_time)
    if not join_time:
        join_time = to_utc_naive(participant.join_time) or (to_utc_naive(participant.session.start_time) if participant.session else datetime.utcnow())
    leave_time = to_utc_naive(leave_time)

    if leave_time and join_time > leave_time:
        raise HTTPException(
            status_code=400,
            detail="زمان ورود نمی‌تواند پس از زمان خروج باشد"
        )

    old_join = participant.join_time
    old_leave = participant.leave_time

    participant.join_time = join_time
    participant.leave_time = leave_time
    # Setting leave_time only determines the player's billable interval and stops timer.
    # It does NOT assume them to be settled (status remains active unless already completed via invoice).
    if participant.status != "completed":
        participant.status = "active"

    if name:
        participant.name = name
    if phone is not None:
        participant.phone = phone
    if customer_id is not None:
        participant.customer_id = customer_id
        c_obj = db.query(Customer).filter(Customer.id == customer_id).first()
        if c_obj:
            participant.name = c_obj.name
            participant.phone = c_obj.phone

    interval_minutes = get_billing_interval_minutes(db)
    grace_minutes = get_billing_grace_period_minutes(db)
    ref_end = leave_time or datetime.utcnow()
    act_dur = max(0.0, (to_utc_naive(ref_end) - to_utc_naive(join_time)).total_seconds() / 60.0)
    max_hours = get_max_billable_hours(db)
    rate = float(participant.applied_hourly_rate) if (participant.applied_hourly_rate is not None and participant.applied_hourly_rate >= 0) else get_game_service_hourly_price(db)
    b_min, b_hrs, cost = calculate_participant_cost(act_dur, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)

    participant.actual_minutes = round(act_dur, 1) if leave_time is not None else 0.0
    participant.billable_minutes = b_min
    participant.total_charge = cost

    db.commit()
    db.refresh(participant)

    if participant.customer_id:
        try:
            recalculate_customer_stats(db, participant.customer_id)
            db.commit()
        except Exception:
            db.rollback()

    staff_username = "پرسنل"
    if staff_user_id:
        from app.models.user import User
        u = db.query(User).filter(User.id == staff_user_id).first()
        if u:
            staff_username = u.username

    log_action(
        db,
        username=staff_username,
        action="EDIT_PLAYER_TIME",
        entity="SessionParticipant",
        entity_id=str(participant.id),
        details=f"ویرایش زمان‌های بازیکن '{participant.name}': ورود قبلی {old_join} ← جدید {join_time} | خروج قبلی {old_leave} ← جدید {leave_time}",
        user_id=staff_user_id
    )

    return participant

def complete_session_checkout(
    db: Session,
    session_id: int,
    staff_user_id: Optional[int] = None,
    payment_method: str = "card",
    payment_allocations: Optional[List[Any]] = None,
    staff_employee_id: Optional[int] = None,
    custom_discount_amount: float = 0.0,
    discount_target: Optional[str] = "invoice",
    discount_type: Optional[str] = "fixed",
    discount_value: Optional[float] = None,
    customer_id: Optional[int] = None,
    customer_ids: Optional[List[int]] = None,
    notes: Optional[str] = None,
    selected_participant_ids: Optional[List[int]] = None,
    selected_order_item_ids: Optional[List[int]] = None,
    selected_order_item_quantities: Optional[Dict[int, int]] = None,
    expected_item_versions: Optional[Dict[int, int]] = None,
    selected_game_service_ids: Optional[List[int]] = None,
    is_early_settlement: bool = False,
    checkout_data: Optional[Any] = None,
    tax_enabled: Optional[bool] = None
) -> Dict[str, Any]:
    if checkout_data is not None:
        if hasattr(checkout_data, "payment_method"):
            payment_method = checkout_data.payment_method
            payment_allocations = getattr(checkout_data, "payment_allocations", payment_allocations)
            staff_employee_id = getattr(checkout_data, "staff_employee_id", staff_employee_id)
            custom_discount_amount = getattr(checkout_data, "custom_discount_amount", custom_discount_amount)
            discount_target = getattr(checkout_data, "discount_target", discount_target)
            discount_type = getattr(checkout_data, "discount_type", discount_type)
            discount_value = getattr(checkout_data, "discount_value", discount_value)
            customer_id = getattr(checkout_data, "customer_id", customer_id)
            customer_ids = getattr(checkout_data, "customer_ids", customer_ids)
            notes = getattr(checkout_data, "notes", notes)
            selected_participant_ids = getattr(checkout_data, "selected_participant_ids", selected_participant_ids)
            selected_order_item_ids = getattr(checkout_data, "selected_order_item_ids", selected_order_item_ids)
            selected_order_item_quantities = getattr(checkout_data, "selected_order_item_quantities", selected_order_item_quantities)
            expected_item_versions = getattr(checkout_data, "expected_item_versions", expected_item_versions)
            selected_game_service_ids = getattr(checkout_data, "selected_game_service_ids", selected_game_service_ids)
            is_early_settlement = getattr(checkout_data, "is_early_settlement", is_early_settlement)
            if hasattr(checkout_data, "tax_enabled") and checkout_data.tax_enabled is not None:
                tax_enabled = checkout_data.tax_enabled
    """
    Checkout operation (supports both full session checkout and early/partial checkout):
    - Requirement 1: In dashboard checkout, any cafe item and any player entry can be selected for early settlement.
      When settled, those items are removed from the table and a separate invoice is issued.
      The settled player is decremented from the table's active player count.
      This partial invoice is NOT a new session and does NOT count as a table session in table occupancy calculations.
    - Requirement 2: If a player has a specific customer club membership level, their discount applies ONLY
      to their own boardgame service fee, NOT the whole table's boardgame service fee.
    """
    session = db.query(GameSession).filter(GameSession.id == session_id).with_for_update().first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    if session.status != "active":
        raise HTTPException(status_code=400, detail="این نشست بازی قبلاً تسویه یا لغو شده است")

    # Ensure session.table_id is synced with the actual table holding current_session_id (in case of table transfer)
    holder_table = db.query(CafeTable).filter(CafeTable.current_session_id == session.id).first()
    if holder_table and session.table_id != holder_table.id:
        session.table_id = holder_table.id
        session.table = holder_table
        db.flush()
    effective_table = holder_table or session.table or db.query(CafeTable).filter(CafeTable.id == session.table_id).first()
    effective_table_id = effective_table.id if effective_table else session.table_id
    effective_table_number = effective_table.table_number if effective_table else 0

    now = datetime.utcnow()
    interval_minutes = get_billing_interval_minutes(db)
    grace_minutes = get_billing_grace_period_minutes(db)
    current_hourly_rate = get_game_service_hourly_price(db)
    max_hours = get_max_billable_hours(db)
    tbl_rate = getattr(effective_table, 'custom_hourly_rate', None) if effective_table else None
    table_effective_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate

    # 1. Identify which participants to bill
    all_unsettled_participants = []
    for p in session.participants:
        indiv_inv = db.query(Invoice).filter(
            Invoice.session_id == session.id,
            Invoice.participant_id == p.id,
            Invoice.is_deleted == False,
            Invoice.status.in_(["PAID", "paid"])
        ).first()
        if not indiv_inv and p.status not in ("completed", "cancelled"):
            all_unsettled_participants.append(p)

    if selected_participant_ids is not None:
        active_participants_billed = [p for p in all_unsettled_participants if p.id in selected_participant_ids]
        # When game was paused (stop_game_session), participants have status='paused'.
        # If full settlement is requested (not is_early_settlement) and selected_participant_ids was empty,
        # include all unsettled participants so paused players are properly billed and closed.
        if not active_participants_billed and not is_early_settlement and all_unsettled_participants:
            active_participants_billed = [
                p for p in all_unsettled_participants
                if p.status in ("active", "paused") or (p.leave_time is not None and p.status not in ("completed", "cancelled"))
            ]
    else:
        active_participants_billed = [
            p for p in all_unsettled_participants
            if p.status in ("active", "paused") or (p.leave_time is not None and p.status not in ("completed", "cancelled"))
        ]

    # 2. Identify and lock open orders/items for counter-based partial or full settlement
    from app.services.order_grouping_service import resolve_and_apply_partial_order_settlement
    orders = db.query(Order).filter(
        Order.status != "cancelled",
        (Order.session_id == session.id) |
        ((Order.table_id == session.table_id) & (Order.payment_status.in_(["unpaid", "partial"])))
    ).with_for_update().all()

    all_unpaid_items = []
    for order in orders:
        ord_items = db.query(OrderItem).filter(
            OrderItem.order_id == order.id,
            OrderItem.is_paid == False
        ).with_for_update().all()
        for it in ord_items:
            if int(it.quantity or 0) > 0:
                all_unpaid_items.append(it)

    unpaid_game_services_check = db.query(SessionGameService).filter(
        SessionGameService.session_id == session.id,
        SessionGameService.is_paid == False
    ).all()
    if selected_game_service_ids is not None:
        services_preview = [gs for gs in unpaid_game_services_check if gs.id in selected_game_service_ids]
    elif is_early_settlement and selected_participant_ids:
        services_preview = [gs for gs in unpaid_game_services_check if gs.participant_id in selected_participant_ids]
    else:
        services_preview = unpaid_game_services_check

    settled_order_entries, orders_fee, remaining_unpaid_items = resolve_and_apply_partial_order_settlement(
        db,
        orders=orders,
        all_unpaid_items=all_unpaid_items,
        selected_order_item_ids=selected_order_item_ids,
        selected_order_item_quantities=selected_order_item_quantities,
        expected_item_versions=expected_item_versions,
    )

    if not active_participants_billed and not settled_order_entries and not services_preview:
        raise HTTPException(status_code=400, detail="هیچ بازیکن یا آیتم سفارشی برای تسویه انتخاب نشده است")

    # 3. Calculate game fee and club discount per player (Requirement 2)
    total_game_fee = 0.0
    total_membership_discount = 0.0
    all_club_members: List[Customer] = []

    for p in active_participants_billed:
        if p.status == "paused" or (p.leave_time is not None and p.status != "active"):
            act_dur = float(p.actual_minutes or 0.0)
        else:
            running_min = max(0.0, (to_utc_naive(now) - to_utc_naive(p.join_time)).total_seconds() / 60.0)
            act_dur = float(p.actual_minutes or 0.0) + running_min
        rate = p.applied_hourly_rate if (p.applied_hourly_rate is not None and p.applied_hourly_rate >= 0) else table_effective_rate
        b_min, b_hrs, cost = calculate_participant_cost(act_dur, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)
        p.actual_minutes = round(act_dur, 1)
        p.billable_minutes = b_min
        p.total_charge = cost
        if p.leave_time is None:
            p.leave_time = now
        p.status = "completed"
        total_game_fee += cost

        # Requirement 2: discount ONLY on player's own fee
        p_disc = 0.0
        if p.customer and p.is_club_member:
            c = p.customer
            all_club_members.append(c)
            if c.membership_level and c.membership_level.discount_percent > 0:
                p_disc = round((cost * float(c.membership_level.discount_percent)) / 100.0, 2)
        total_membership_discount += p_disc

    # 4. Orders fee and item quantities were already validated and applied atomically above.

    # 4.5 Include unpaid session game services (e.g. Mafia, event admission)
    unpaid_game_services = db.query(SessionGameService).filter(
        SessionGameService.session_id == session.id,
        SessionGameService.is_paid == False
    ).all()
    if selected_game_service_ids is not None:
        services_to_bill = [gs for gs in unpaid_game_services if gs.id in selected_game_service_ids]
    elif is_early_settlement and selected_participant_ids:
        services_to_bill = [gs for gs in unpaid_game_services if gs.participant_id in selected_participant_ids]
    else:
        services_to_bill = unpaid_game_services

    extra_services_fee = sum(float(gs.total_price) for gs in services_to_bill)
    total_game_fee += extra_services_fee

    # 5. Financial totals & Tax calculation (targeted settlement discounts)
    from app.services.discount_service import calculate_settlement_discount
    subtotal = total_game_fee + orders_fee
    try:
        disc_calc = calculate_settlement_discount(
            boardgame_fee=total_game_fee,
            cafe_fee=orders_fee,
            membership_discount=total_membership_discount,
            discount_target=discount_target,
            discount_type=discount_type,
            discount_value=discount_value,
            legacy_custom_discount_amount=custom_discount_amount,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    total_discount = disc_calc["total_discount"]
    taxable_base = disc_calc["taxable_base"]

    tax_available, tax_rate, tax_label = get_tax_settings(db)
    if tax_enabled is not None:
        apply_tax = bool(tax_enabled) and tax_available
    elif checkout_data and getattr(checkout_data, "tax_enabled", None) is not None:
        apply_tax = bool(checkout_data.tax_enabled) and tax_available
    else:
        apply_tax = tax_available

    inv_tax_rate = tax_rate if apply_tax else 0.0
    inv_tax_label = tax_label if apply_tax else None
    inv_tax_amount = round(taxable_base * (inv_tax_rate / 100.0)) if apply_tax else 0.0
    final_amount = max(0.0, taxable_base + inv_tax_amount)

    from app.services.payment_allocation_service import (
        resolve_and_validate_payment_allocations,
        record_invoice_payments_and_staff_account,
    )
    summary_pm_code, validated_allocations, staff_emp = resolve_and_validate_payment_allocations(
        db,
        final_amount=final_amount,
        payment_method=payment_method,
        payment_allocations=payment_allocations,
        staff_employee_id=staff_employee_id,
        actor_user_id=staff_user_id,
    )
    payment_method = summary_pm_code

    award_rate = get_points_award_rate(db)
    points_earned = int(taxable_base * award_rate / 100) if all_club_members else 0

    club_member_ids = [c.id for c in all_club_members]
    points_distribution = distribute_loyalty_points(points_earned, club_member_ids, db=db)
    for p in active_participants_billed:
        if p.customer_id and p.customer_id in points_distribution:
            p.points_earned = points_distribution[p.customer_id]

    # 6. Check if this is full checkout closing the table or partial early checkout
    remaining_active_p = [
        p for p in all_unsettled_participants
        if p not in active_participants_billed and p.status in ("active", "paused")
    ]
    # remaining_unpaid_items already reflects post-partial-settlement unpaid quantities
    remaining_unpaid_services = [gs for gs in unpaid_game_services if gs not in services_to_bill]

    is_full_close = (not remaining_active_p and not remaining_unpaid_items and not remaining_unpaid_services) and not is_early_settlement

    if is_full_close:
        # Full close: close session and release all associated tables and boardgames
        session.status = "completed"
        session.end_time = now
        total_dur = max(0.0, (to_utc_naive(now) - to_utc_naive(session.start_time)).total_seconds() / 60.0)
        max_p_dur = max([float(p.actual_minutes or 0.0) for p in session.participants if p.actual_minutes] + [total_dur])
        session.duration_minutes = round(max_p_dur, 1)

        for p in session.participants:
            if p.status == "paused":
                p.status = "completed"
                if p.leave_time is None:
                    p.leave_time = now

        # Close all open segments and free boardgames
        for seg in session.segments:
            if seg.end_time is None:
                seg.end_time = now
                bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
                if bg:
                    seg_dur = max(0.0, (to_utc_naive(now) - to_utc_naive(seg.start_time)).total_seconds() / 60.0)
                    bg.times_played += 1
                    bg.total_play_minutes += seg_dur

        tables_to_free = db.query(CafeTable).filter(
            (CafeTable.current_session_id == session.id) | (CafeTable.id == session.table_id) | (CafeTable.id == effective_table_id)
        ).all()
        freed_t_ids = [tbl.id for tbl in tables_to_free]
        for tbl in tables_to_free:
            tbl.status = "Available"
            tbl.current_session_id = None
        if session.table:
            session.table.status = "Available"
            session.table.current_session_id = None

        if freed_t_ids:
            open_visits = db.query(CustomerVisit).filter(
                CustomerVisit.table_id.in_(freed_t_ids),
                CustomerVisit.departure_time.is_(None)
            ).all()
            for v in open_visits:
                v.departure_time = now

        for seg in session.segments:
            bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
            if bg:
                bg.status = "Available"
        if session.boardgame:
            session.boardgame.status = "Available"

        inv_num = f"INV-FINAL-{session.id}-{int(now.timestamp())}"
        inv_part_id = None
        inv_cust_id = customer_id or session.customer_id
        inv_notes = notes or "تسویه کامل و بستن میز"
    else:
        # Partial / Early settlement: table remains occupied, session remains active!
        # Decrement active players count on session
        session.number_of_players = max(1, len(remaining_active_p))

        if len(active_participants_billed) == 1:
            inv_num = f"INV-PART-{session.id}-{active_participants_billed[0].id}-{int(now.timestamp())}"
            inv_part_id = active_participants_billed[0].id
            inv_cust_id = active_participants_billed[0].customer_id or session.customer_id
        else:
            inv_num = f"INV-EARLY-{session.id}-{int(now.timestamp())}"
            inv_part_id = None
            inv_cust_id = customer_id or session.customer_id
        inv_notes = notes or "تسویه زودهنگام اقلام و ورودی‌های انتخابی میز"

    # 7. Create separate Invoice
    inv = Invoice(
        invoice_number=inv_num,
        session_id=session.id,
        table_id=effective_table_id,
        customer_id=inv_cust_id,
        participant_id=inv_part_id,
        is_non_boardgame=False,
        created_by_id=staff_user_id,
        created_at=now,
        status="PAID",
        payment_status="paid",
        payment_method=payment_method,
        game_service_fee=total_game_fee,
        orders_fee=orders_fee,
        subtotal=subtotal,
        discount_amount=total_discount,
        discount_target=disc_calc["discount_target"],
        discount_type=disc_calc["discount_type"],
        discount_value=disc_calc["discount_value"],
        custom_discount_amount=disc_calc["custom_discount_amount"],
        membership_discount_amount=disc_calc["membership_discount_amount"],
        discount_breakdown_json=disc_calc["breakdown_json"],
        tax_enabled=apply_tax,
        tax_rate=inv_tax_rate,
        taxable_base=taxable_base,
        tax_amount=inv_tax_amount,
        tax_label=inv_tax_label,
        final_amount=final_amount,
        points_earned=points_earned,
        notes=inv_notes
    )
    db.add(inv)
    db.flush()

    # Add game service invoice items
    for p in active_participants_billed:
        db.add(InvoiceItem(
            invoice_id=inv.id,
            item_type="game_service",
            participant_id=p.id,
            title=f"سرویس بازی ({p.name})",
            quantity=1.0,
            unit_price=p.total_charge,
            total_price=p.total_charge,
            actual_minutes=p.actual_minutes,
            billable_minutes=p.billable_minutes
        ))

    # Add extra game services (Mafia, event admission) to invoice
    for gs in services_to_bill:
        item_title = gs.service_item.name if gs.service_item else "خدمت رویداد/بازی"
        db.add(InvoiceItem(
            invoice_id=inv.id,
            item_type="game_service",
            participant_id=gs.participant_id,
            title=item_title,
            quantity=float(gs.quantity),
            unit_price=gs.unit_price,
            total_price=gs.total_price
        ))
        gs.is_paid = True

    # Add product invoice items (one grouped line per settled item)
    for entry in settled_order_entries:
        db.add(InvoiceItem(
            invoice_id=inv.id,
            item_type="product",
            product_id=entry["product_id"],
            order_item_id=entry["order_item_id"],
            participant_id=entry["participant_id"],
            title=entry["title"],
            quantity=float(entry["quantity"]),
            unit_price=entry["unit_price"],
            price_at_time_of_invoice=entry["price_at_time_of_invoice"],
            total_price=entry["total_price"],
            notes=entry.get("notes"),
        ))
    db.flush()

    # Add payment allocation(s) and staff account ledger posting atomically
    from app.models.user import User as _ActorUser
    actor_obj = db.query(_ActorUser).filter(_ActorUser.id == staff_user_id).first() if staff_user_id else None
    record_invoice_payments_and_staff_account(
        db,
        invoice=inv,
        allocations=validated_allocations,
        staff_employee=staff_emp,
        actor_user_id=staff_user_id,
        actor_username=actor_obj.username if actor_obj else "system",
        source="table_settlement",
        now=now,
    )

    # Recalculate customer points, attendance-based membership, and stats for ALL club customers in this boardgame settlement
    settled_cids = set(points_distribution.keys())
    if customer_id:
        settled_cids.add(customer_id)
    if session.customer_id:
        settled_cids.add(session.customer_id)
    for p in (session.participants or []):
        if p.customer_id and p.is_club_member:
            settled_cids.add(p.customer_id)

    for cid in settled_cids:
        c_obj = db.query(Customer).filter(Customer.id == cid).first()
        if not c_obj:
            continue
        pts = points_distribution.get(cid, 0)
        if pts > 0:
            award_customer_points(
                db=db,
                customer=c_obj,
                points_change=pts,
                reason=f"تسویه فاکتور {inv.invoice_number} میز {session.table.table_number if session.table else ''}",
                session_id=session.id
            )
        _ensure_boardgame_visit_and_recalc_membership(db, c_obj, session, now)
        recalculate_customer_stats(db, cid)

    # If full close, also record Checkout record for backward compatibility
    if is_full_close:
        co = db.query(Checkout).filter(Checkout.session_id == session.id).first()
        if not co:
            co = Checkout(
                session_id=session.id,
                table_id=effective_table_id,
                customer_id=customer_id or session.customer_id,
                start_time=session.start_time,
                end_time=now,
                duration_minutes=session.duration_minutes,
                game_fee=total_game_fee,
                orders_fee=orders_fee,
                total_amount=subtotal,
                discount_amount=total_discount,
                final_amount=final_amount,
                points_earned=points_earned,
                payment_method=payment_method,
                staff_user_id=staff_user_id,
                notes=notes,
                created_at=now
            )
            db.add(co)

    from app.services.inventory_service import deduct_inventory_for_invoice
    deduct_inventory_for_invoice(db, inv, user_id=staff_user_id)

    db.commit()
    db.refresh(session)
    if is_full_close:
        synced_bg_ids = set()
        if session.boardgame_id:
            synced_bg_ids.add(session.boardgame_id)
        for seg in (session.segments or []):
            if seg.boardgame_id:
                synced_bg_ids.add(seg.boardgame_id)
        for bg_id in synced_bg_ids:
            sheet_sync_manager.enqueue_boardgame_sync(db, bg_id)

    staff_username = "پرسنل"
    if staff_user_id:
        from app.models.user import User
        u = db.query(User).filter(User.id == staff_user_id).first()
        if u:
            staff_username = u.username

    action_name = "FINAL_CHECKOUT" if is_full_close else "EARLY_CHECKOUT"
    log_action(
        db,
        username=staff_username,
        action=action_name,
        entity="GameSession",
        entity_id=str(session.id),
        details=f"تسویه {'نهایی' if is_full_close else 'زودهنگام'} میز {effective_table_number or (session.table.table_number if session.table else '')} به مبلغ {int(final_amount):,} تومان (فاکتور {inv.invoice_number})",
        user_id=staff_user_id
    )

    return {
        "session_id": session.id,
        "table_id": session.table_id,
        "invoice_id": inv.id,
        "invoice_number": inv.invoice_number,
        "id": inv.id,
        "game_fee": total_game_fee,
        "hourly_game_fee": total_game_fee - extra_services_fee,
        "game_services_fee": extra_services_fee,
        "orders_fee": orders_fee,
        "subtotal": subtotal,
        "discount_amount": total_discount,
        "discount_target": disc_calc["discount_target"],
        "discount_target_label_fa": disc_calc["discount_target_label_fa"],
        "discount_type": disc_calc["discount_type"],
        "discount_value": disc_calc["discount_value"],
        "custom_discount_amount": disc_calc["custom_discount_amount"],
        "membership_discount_amount": disc_calc["membership_discount_amount"],
        "discount_summary_fa": disc_calc["summary_fa"],
        "membership_discount": total_membership_discount,
        "taxable_base": taxable_base,
        "tax_rate": inv_tax_rate,
        "tax_amount": inv_tax_amount,
        "tax_label": inv_tax_label,
        "final_amount": final_amount,
        "points_earned": points_earned,
        "payment_method": payment_method,
        "is_early_settlement": not is_full_close,
        "is_session_closed": is_full_close,
        "settled_participants": [
            {
                "id": p.id,
                "name": p.name,
                "total_charge": p.total_charge,
                "billable_minutes": p.billable_minutes,
                "actual_minutes": p.actual_minutes
            } for p in active_participants_billed
        ],
        "settled_orders": [
            {
                "id": entry["order_item_id"],
                "product_id": entry["product_id"],
                "title": entry["title"],
                "product_name": entry["title"],
                "quantity": entry["quantity"],
                "unit_price": entry["unit_price"],
                "total_price": entry["total_price"],
                "notes": entry.get("notes"),
            } for entry in settled_order_entries
        ],
        "message": "تسویه حساب نهایی میز و بستن نشست با موفقیت انجام شد." if is_full_close else "تسویه زودهنگام اقلام انتخابی انجام شد و فاکتور تفکیکی صادر گردید."
    }

def stop_game_session(
    db: Session,
    session_id: int,
    staff_user_id: Optional[int] = None
) -> GameSession:
    """
    Requirement 5:
    Stops the active game on a table/session:
    - Sets leave_time for all active participants so player timers stop
    - Calculates and freezes actual_minutes, billable_minutes, and total_charge
    - Closes any active game segments
    - Increments times_played and total_play_minutes on the boardgame(s)
    - Returns boardgame to 'Available'
    - Preserves session.status = 'active' and table.status = 'Occupied' so invoice and table remain open until checkout
    """
    session = db.query(GameSession).filter(GameSession.id == session_id).with_for_update().first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    if session.status != "active":
        raise HTTPException(status_code=400, detail="این نشست دیگر فعال نیست")

    now = datetime.utcnow()
    interval_minutes = get_billing_interval_minutes(db)
    current_hourly_rate = get_game_service_hourly_price(db)
    max_hours = get_max_billable_hours(db)
    tbl_rate = getattr(session.table, 'custom_hourly_rate', None) if session.table else None
    table_effective_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate
    max_hours = get_max_billable_hours(db)
    tbl_rate = getattr(session.table, 'custom_hourly_rate', None) if session.table else None
    table_effective_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate

    # 1. Close any open game segments and release boardgame to Available
    for seg in session.segments:
        if seg.end_time is None:
            seg.end_time = now
            bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
            if bg:
                seg_dur = max(0.0, (to_utc_naive(now) - to_utc_naive(seg.start_time)).total_seconds() / 60.0)
                bg.times_played += 1
                bg.total_play_minutes += seg_dur
                bg.status = "Available"

    if session.boardgame:
        session.boardgame.status = "Available"

    # 2. Record leave_time and accumulate duration for all active participants
    for p in session.participants:
        if p.status == "active":
            part_dur = max(0.0, (to_utc_naive(now) - to_utc_naive(p.join_time)).total_seconds() / 60.0)
            p.actual_minutes = round(float(p.actual_minutes or 0.0) + part_dur, 1)
            max_hours = get_max_billable_hours(db)
            grace_minutes = get_billing_grace_period_minutes(db)
            tbl_rate = getattr(session.table, "custom_hourly_rate", None) if session.table else None
            eff_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate
            rate = float(p.applied_hourly_rate) if (p.applied_hourly_rate is not None and p.applied_hourly_rate >= 0) else eff_rate
            b_min, b_hrs, cost = calculate_participant_cost(p.actual_minutes, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)
            p.billable_minutes = b_min
            p.total_charge = cost
            p.leave_time = now
            p.status = "paused"

    session.end_time = now
    db.commit()
    db.refresh(session)
    if session.boardgame_id:
        sheet_sync_manager.enqueue_boardgame_sync(db, session.boardgame_id)
    return session


def resume_game_session(
    db: Session,
    session_id: int,
    boardgame_id: Optional[int] = None,
    staff_user_id: Optional[int] = None
) -> GameSession:
    """
    Resumes a paused table game session:
    - Sets session.end_time = None
    - Opens a new GameSessionSegment for the boardgame
    - Sets boardgame.status = 'In Use'
    - Resumes all paused participants (p.status = 'active', p.join_time = now, p.leave_time = None)
    """
    session = db.query(GameSession).filter(GameSession.id == session_id).with_for_update().first()
    if not session:
        raise HTTPException(status_code=404, detail="نشست بازی یافت نشد")
    if session.status != "active":
        raise HTTPException(status_code=400, detail="این نشست دیگر فعال نیست")

    now = datetime.utcnow()

    # If specific boardgame provided for resume
    if boardgame_id:
        target_bg = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
        if target_bg:
            session.boardgame_id = target_bg.id
            session.boardgame = target_bg

    # Re-occupy boardgame
    if session.boardgame:
        session.boardgame.status = "In Use"

    # Close any lingering open segment if target boardgame is different
    open_seg = db.query(GameSessionSegment).filter(
        GameSessionSegment.session_id == session.id,
        GameSessionSegment.end_time.is_(None)
    ).first()
    if open_seg and boardgame_id and open_seg.boardgame_id != boardgame_id:
        open_seg.end_time = now

    if not open_seg or (open_seg and open_seg.end_time is not None):
        new_seg = GameSessionSegment(
            session_id=session.id,
            boardgame_id=session.boardgame_id,
            start_time=now,
            end_time=None,
            created_by_id=staff_user_id,
            notes="ادامه بازی پس از توقف موقت"
        )
        db.add(new_seg)

    # Resume paused participants
    for p in session.participants:
        if p.status == "paused" or (p.status == "active" and p.leave_time is not None):
            p.status = "active"
            p.join_time = now
            p.leave_time = None

    session.end_time = None
    db.commit()
    db.refresh(session)
    if session.boardgame_id:
        sheet_sync_manager.enqueue_boardgame_sync(db, session.boardgame_id)
    return session


def pause_individual_player(
    db: Session,
    session_id: int,
    participant_id: int,
    staff_user_id: Optional[int] = None
) -> SessionParticipant:
    p = db.query(SessionParticipant).filter(
        SessionParticipant.id == participant_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not p:
        raise HTTPException(status_code=404, detail="شرکت‌کننده یافت نشد")
    if p.status != "active":
        return p

    session = p.session or db.query(GameSession).filter(GameSession.id == session_id).first()
    now = datetime.utcnow()
    interval_minutes = get_billing_interval_minutes(db)
    current_hourly_rate = get_game_service_hourly_price(db)
    max_hours = get_max_billable_hours(db)
    tbl_rate = getattr(session.table, 'custom_hourly_rate', None) if session and session.table else None
    table_effective_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_hourly_rate
    rate = p.applied_hourly_rate if (p.applied_hourly_rate is not None and p.applied_hourly_rate >= 0) else table_effective_rate

    grace_minutes = get_billing_grace_period_minutes(db)
    part_dur = max(0.0, (to_utc_naive(now) - to_utc_naive(p.join_time)).total_seconds() / 60.0)
    p.actual_minutes = round(float(p.actual_minutes or 0.0) + part_dur, 1)
    b_min, b_hrs, cost = calculate_participant_cost(p.actual_minutes, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)
    p.billable_minutes = b_min
    p.total_charge = cost
    p.leave_time = now
    p.status = "paused"

    # If all participants in session are now paused/left, also mark table game stopped
    active_count = db.query(SessionParticipant).filter(
        SessionParticipant.session_id == session_id,
        SessionParticipant.status == "active",
        SessionParticipant.id != p.id
    ).count()
    if active_count == 0:
        session = p.session
        if session:
            session.end_time = now
            if session.boardgame:
                session.boardgame.status = "Available"
            for seg in session.segments:
                if seg.end_time is None:
                    seg.end_time = now

    db.commit()
    db.refresh(p)
    return p


def resume_individual_player(
    db: Session,
    session_id: int,
    participant_id: int,
    staff_user_id: Optional[int] = None
) -> SessionParticipant:
    p = db.query(SessionParticipant).filter(
        SessionParticipant.id == participant_id,
        SessionParticipant.session_id == session_id
    ).first()
    if not p:
        raise HTTPException(status_code=404, detail="شرکت‌کننده یافت نشد")
    if p.status == "completed":
        raise HTTPException(status_code=400, detail="این بازیکن قبلاً تسویه شده است")

    now = datetime.utcnow()
    p.status = "active"
    p.join_time = now
    p.leave_time = None

    session = p.session
    if session:
        session.end_time = None
        if session.boardgame:
            session.boardgame.status = "In Use"
        # Ensure open segment exists
        open_seg = db.query(GameSessionSegment).filter(
            GameSessionSegment.session_id == session.id,
            GameSessionSegment.end_time.is_(None)
        ).first()
        if not open_seg:
            db.add(GameSessionSegment(
                session_id=session.id,
                boardgame_id=session.boardgame_id,
                start_time=now,
                end_time=None,
                created_by_id=staff_user_id,
                notes="ادامه بازی با بازگشت بازیکن"
            ))

    db.commit()
    db.refresh(p)
    return p
