from app.services.cafe_mode_service import is_normal_cafe_mode
from app.services.session_service import validate_payment_method
from collections import defaultdict
from typing import List, Optional, Dict, Any
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import or_

from app.api.deps import get_db, get_current_user, require_manager_or_admin, require_staff_or_above, require_salon_or_above
from app.models.user import User
from app.models.table import CafeTable
from app.models.boardgame import Boardgame
from app.models.session import GameSession, SessionParticipant, GameSessionSegment, Checkout
from app.models.order import Order, OrderItem
from app.models.reservation import Reservation
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.models.customer import CustomerVisit
from app.schemas.table import TableOut, TableCreate, TableUpdate, TableVisualOut, TableVisualParticipant, TableVisualSegment, TableSummaryOut, TableSummaryParticipant, TableTransferRequest, TableHourlyRateUpdate, NonBoardgameCustomerRequest
from app.schemas.session import ChangeGameRequest, SessionOut, CheckoutCreate, CheckoutPreview, GameSessionSegmentOut, ResumeGameRequest
from app.services.session_service import (
    change_boardgame_during_session,
    add_boardgame_to_session,
    stop_session_segment,
    stop_game_session,
    resume_game_session,
    to_utc_naive
)
from app.models.game_service import SessionGameService
from app.services.billing_service import calculate_participant_cost, get_game_service_hourly_price, get_billing_interval_minutes, get_billing_grace_period_minutes, get_tax_settings, get_points_award_rate, recalculate_customer_stats, get_max_billable_hours, get_currency_mode, load_billing_config
from app.services.audit_service import log_action

def to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        from datetime import timezone
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt

router = APIRouter()

@router.get("", response_model=List[TableOut])
def list_tables(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(CafeTable)
    if status_filter:
        query = query.filter(CafeTable.status == status_filter)
    return query.order_by(CafeTable.table_number).all()

@router.get("/visual", response_model=List[TableVisualOut])
def get_visual_tables(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Read-only, bulk-loaded visual table payload for the table/order screens.

    This handler must never write: it is polled every 20s. Stale-state cleanup
    lives in ``app.services.maintenance_service`` (admin maintenance endpoint).
    """
    return _build_visual_tables(db)


@router.get("/summary", response_model=List[TableSummaryOut])
def get_tables_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Compact table payload for frequent dashboard polling (no billing math)."""
    return _build_tables_summary(db)


@router.post("/maintenance/cleanup")
def run_table_maintenance(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    """Delete orphaned/cancelled orders and repair stale table/session pointers.

    This replaces the write work that used to run inside ``GET /tables/visual``.
    """
    from app.services.maintenance_service import cleanup_stale_table_state, reconcile_dashboard_state
    result = cleanup_stale_table_state(db)
    # Dashboard self-healing used to run on every poll; it now lives here.
    result["dashboard_reconcile"] = reconcile_dashboard_state(db)
    log_action(
        db,
        username=current_user.username,
        action="TABLE_MAINTENANCE_CLEANUP",
        entity="CafeTable",
        entity_id="maintenance",
        details=f"پاک‌سازی داده‌های میز/سفارش: {result}",
        user_id=current_user.id,
    )
    return result


def _build_reservation_map(db: Session, now_tehran: datetime, horizon: datetime) -> Dict[int, Reservation]:
    rows = (
        db.query(Reservation)
        .filter(
            Reservation.status.in_(["Pending", "Confirmed"]),
            Reservation.end_time >= now_tehran,
            Reservation.start_time <= horizon,
        )
        .order_by(Reservation.start_time.asc())
        .all()
    )
    res_by_table: Dict[int, Reservation] = {}
    for res in rows:
        res_by_table.setdefault(res.table_id, res)
    return res_by_table


def _reservation_payload(res: Reservation, now_tehran: datetime):
    mins_until = round((res.start_time - now_tehran).total_seconds() / 60.0, 1)
    in_alert_window = mins_until <= 30.0
    payload = {
        "id": res.id,
        "customer_name": res.customer_name,
        "customer_phone": res.customer_phone,
        "start_time": res.start_time.isoformat(),
        "end_time": res.end_time.isoformat(),
        "status": res.status,
        "number_of_people": res.number_of_people,
        "minutes_until_start": mins_until,
        "is_within_alert_window": in_alert_window,
    }
    return payload, in_alert_window


def _apply_reservation_alert(table_status: str, res: Optional[Reservation], now_tehran: datetime):
    """Return (adjusted_status, upcoming_payload, alert_state)."""
    if res is None:
        return table_status, None, None
    payload, in_alert_window = _reservation_payload(res, now_tehran)
    alert_state = None
    if in_alert_window:
        if table_status in ("Occupied", "Non-boardgame", "غیر بردگیم"):
            alert_state = "occupied_warning"
        elif table_status in ("Available", "Reserved"):
            alert_state = "empty_reserved"
            table_status = "Reserved"
    return table_status, payload, alert_state


def _build_visual_tables(db: Session) -> List[TableVisualOut]:
    from datetime import timedelta as _td
    from app.services.reservation_service import now_tehran_naive

    now = datetime.utcnow()
    now_tehran = now_tehran_naive()
    horizon = now_tehran + _td(hours=6)

    tables = (
        db.query(CafeTable)
        .options(joinedload(CafeTable.group))
        .order_by(CafeTable.table_number)
        .all()
    )

    billing = load_billing_config(db)
    interval_minutes = billing["interval_minutes"]
    current_rate = billing["hourly_rate"]
    max_hours = billing["max_hours"]
    grace_minutes = billing["grace_minutes"]
    normal_cafe_mode = is_normal_cafe_mode(db)

    res_by_table = _build_reservation_map(db, now_tehran, horizon)

    session_ids = [t.current_session_id for t in tables if t.current_session_id]
    sessions: Dict[int, GameSession] = {}
    if session_ids:
        session_rows = (
            db.query(GameSession)
            .options(
                joinedload(GameSession.customer),
                joinedload(GameSession.boardgame),
                selectinload(GameSession.segments).joinedload(GameSessionSegment.boardgame),
                selectinload(GameSession.participants).joinedload(SessionParticipant.customer),
            )
            .filter(GameSession.id.in_(session_ids))
            .all()
        )
        sessions = {s.id: s for s in session_rows}

    nbg_table_ids = [t.id for t in tables if t.status in ("Non-boardgame", "غیر بردگیم")]

    orders_by_session: Dict[int, List[Order]] = defaultdict(list)
    orders_by_table: Dict[int, List[Order]] = defaultdict(list)
    if session_ids or nbg_table_ids:
        order_conditions = []
        if session_ids:
            order_conditions.append(Order.session_id.in_(session_ids))
        if nbg_table_ids:
            order_conditions.append(Order.table_id.in_(nbg_table_ids))
        order_rows = (
            db.query(Order)
            .options(selectinload(Order.items).joinedload(OrderItem.product))
            .filter(
                Order.status != "cancelled",
                Order.payment_status.in_(["unpaid", "partial"]),
                or_(*order_conditions),
            )
            .all()
        )
        for order in order_rows:
            if order.session_id:
                orders_by_session[order.session_id].append(order)
            if order.table_id:
                orders_by_table[order.table_id].append(order)

    services_by_session: Dict[int, List[SessionGameService]] = defaultdict(list)
    if session_ids:
        service_rows = (
            db.query(SessionGameService)
            .options(joinedload(SessionGameService.service_item))
            .filter(
                SessionGameService.session_id.in_(session_ids),
                SessionGameService.is_paid == False,
            )
            .all()
        )
        for service in service_rows:
            services_by_session[service.session_id].append(service)

    nbg_customer_ids = [
        t.non_boardgame_customer_id
        for t in tables
        if t.status in ("Non-boardgame", "غیر بردگیم") and t.non_boardgame_customer_id
    ]
    nbg_customers: Dict[int, Any] = {}
    if nbg_customer_ids:
        from app.models.customer import Customer as _Cust
        nbg_customers = {
            c.id: c for c in db.query(_Cust).filter(_Cust.id.in_(nbg_customer_ids)).all()
        }

    results: List[TableVisualOut] = []
    for t in tables:
        table_status, upcoming_res_payload, reservation_alert_state = _apply_reservation_alert(
            t.status, res_by_table.get(t.id), now_tehran
        )

        session = sessions.get(t.current_session_id) if t.current_session_id else None

        card = TableVisualOut(
            id=t.id,
            table_number=t.table_number,
            name=getattr(t, "name", None),
            group_id=getattr(t, "group_id", None),
            group_name=t.group.name if getattr(t, "group", None) else None,
            display_name=t.display_name,
            capacity=t.capacity,
            status=table_status,
            custom_hourly_rate=getattr(t, "custom_hourly_rate", None),
            current_session_id=t.current_session_id,
            notes=t.notes,
            created_at=t.created_at,
            participants=[],
            game_segments=[],
            upcoming_reservation=upcoming_res_payload,
            reservation_alert_state=reservation_alert_state,
        )

        if t.current_session_id and (session is None or session.status != "active"):
            # Stale pointer: report the table as free WITHOUT writing. The
            # persisted repair happens in the maintenance job.
            if table_status == "Occupied":
                table_status = "Available"
            card.status = table_status
            card.current_session_id = None
        elif session is not None and session.status == "active":
            active_segs = [s for s in session.segments if s.end_time is None]
            if active_segs:
                active_names = [
                    s.boardgame.persian_name for s in active_segs if s.boardgame and s.boardgame.persian_name
                ]
                card.current_boardgame_name = (
                    " + ".join(active_names)
                    if active_names
                    else (session.boardgame.persian_name if session.boardgame else "")
                )
                card.current_boardgame_id = active_segs[0].boardgame_id
            else:
                card.current_boardgame_id = session.boardgame_id
                card.current_boardgame_name = session.boardgame.persian_name if session.boardgame else ""

            is_stopped = bool(
                session.end_time is not None
                or (session.participants and all(p.leave_time is not None for p in session.participants))
            )
            card.is_game_stopped = is_stopped
            if is_stopped:
                card.current_players = len(session.participants) or session.number_of_players
                diff_sec = max(0, ((session.end_time or now) - session.start_time).total_seconds())
            else:
                card.current_players = (
                    len([p for p in session.participants if p.leave_time is None]) or session.number_of_players
                )
                diff_sec = max(0, (now - session.start_time).total_seconds())
            card.session_start_time = session.start_time
            card.current_duration_minutes = round(diff_sec / 60.0, 1)
            if session.customer:
                card.current_customer_name = session.customer.name
                card.current_customer_phone = session.customer.phone

            orders = orders_by_session.get(session.id, [])
            unpaid_count = 0
            unpaid_sum = 0.0
            for order in orders:
                for item in order.items:
                    if not getattr(item, "is_paid", False):
                        unpaid_count += int(item.quantity or 1)
                        unpaid_sum += float(item.total_price or 0.0)
            card.unpaid_orders_count = unpaid_count
            card.unpaid_orders_total = unpaid_sum

            session_services = services_by_session.get(session.id, [])
            card.game_services_count = sum(int(gs.quantity) for gs in session_services)
            card.game_services_total = sum(float(gs.total_price) for gs in session_services)

            part_list: List[TableVisualParticipant] = []
            for p in session.participants:
                if p.status == "completed":
                    continue
                if p.status == "paused" or (p.leave_time is not None and p.status != "active"):
                    p_dur = float(p.actual_minutes or 0.0)
                else:
                    p_join = to_utc_naive(p.join_time) or to_utc_naive(session.start_time) or to_utc_naive(now)
                    running = max(0.0, (to_utc_naive(now) - p_join).total_seconds() / 60.0)
                    p_dur = float(p.actual_minutes or 0.0) + running
                tbl_rate = getattr(t, "custom_hourly_rate", None)
                eff_rate = float(tbl_rate) if (tbl_rate is not None and tbl_rate >= 0) else current_rate
                rate = (
                    float(p.applied_hourly_rate)
                    if (p.applied_hourly_rate is not None and p.applied_hourly_rate >= 0)
                    else eff_rate
                )
                b_min, b_hrs, cost = calculate_participant_cost(
                    p_dur, rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours
                )

                p_orders = [
                    item
                    for order in orders
                    for item in order.items
                    if getattr(item, "participant_id", None) == p.id and not getattr(item, "is_paid", False)
                ]
                p_orders_fee = sum(float(item.total_price) for item in p_orders)
                p_orders_summary = [
                    {
                        "id": item.id,
                        "product_name": item.product.persian_name if item.product else "کالا",
                        "quantity": item.quantity,
                        "unit_price": item.unit_price,
                        "total_price": item.total_price,
                    }
                    for item in p_orders
                ]

                p_services = [
                    gs
                    for gs in session_services
                    if getattr(gs, "participant_id", None) == p.id and not getattr(gs, "is_paid", False)
                ]
                p_services_fee = sum(float(gs.total_price) for gs in p_services)
                p_services_summary = [
                    {
                        "id": gs.id,
                        "name": gs.service_item.name if gs.service_item else "خدمت بازی",
                        "quantity": gs.quantity,
                        "unit_price": gs.unit_price,
                        "total_price": gs.total_price,
                    }
                    for gs in p_services
                ]

                p_total_with_all = cost + p_orders_fee + p_services_fee

                part_list.append(
                    TableVisualParticipant(
                        id=p.id,
                        session_id=session.id,
                        name=p.name,
                        phone=p.phone,
                        customer_id=p.customer_id,
                        is_club_member=p.is_club_member,
                        join_time=p.join_time,
                        leave_time=p.leave_time,
                        status=p.status,
                        is_active=(p.leave_time is None and p.status == "active"),
                        is_paused=(p.status == "paused"),
                        actual_minutes=round(p_dur, 1),
                        billable_minutes=b_min,
                        game_fee=cost,
                        orders_fee=p_orders_fee,
                        allocated_order_items=p_orders_summary,
                        game_services_fee=p_services_fee,
                        allocated_game_services=p_services_summary,
                        total_with_orders=p_total_with_all,
                        total_charge=p_total_with_all,
                    )
                )
            card.participants = part_list
            card.current_players = len(part_list)

            card.game_segments = [
                TableVisualSegment(
                    id=seg.id,
                    boardgame_id=seg.boardgame_id,
                    boardgame_name=seg.boardgame.persian_name if seg.boardgame else "",
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    is_active=seg.end_time is None,
                )
                for seg in session.segments
            ]
        elif t.status in ["Non-boardgame", "غیر بردگیم"]:
            orders = orders_by_table.get(t.id, [])
            unpaid_count = 0
            unpaid_sum = 0.0
            for order in orders:
                for item in order.items:
                    if not getattr(item, "is_paid", False):
                        unpaid_count += int(item.quantity or 1)
                        unpaid_sum += float(item.total_price or 0.0)
            card.unpaid_orders_count = unpaid_count
            card.unpaid_orders_total = unpaid_sum
            card.current_boardgame_name = "میز فعال کافه" if normal_cafe_mode else "غیر بردگیم (کافه)"
            card.current_players = 0
            nbg_cid = getattr(t, "non_boardgame_customer_id", None)
            if nbg_cid:
                nbg_cust = nbg_customers.get(nbg_cid)
                if nbg_cust:
                    card.non_boardgame_customer_id = nbg_cust.id
                    card.current_customer_name = nbg_cust.name
                    card.current_customer_phone = nbg_cust.phone

        results.append(card)
    return results


def _build_tables_summary(db: Session) -> List[TableSummaryOut]:
    from datetime import timedelta as _td
    from sqlalchemy import func
    from app.services.reservation_service import now_tehran_naive

    now = datetime.utcnow()
    now_tehran = now_tehran_naive()
    horizon = now_tehran + _td(hours=6)

    tables = (
        db.query(CafeTable)
        .options(joinedload(CafeTable.group))
        .order_by(CafeTable.table_number)
        .all()
    )
    normal_cafe_mode = is_normal_cafe_mode(db)
    res_by_table = _build_reservation_map(db, now_tehran, horizon)

    session_ids = [t.current_session_id for t in tables if t.current_session_id]
    sessions: Dict[int, GameSession] = {}
    if session_ids:
        session_rows = (
            db.query(GameSession)
            .options(
                joinedload(GameSession.customer),
                joinedload(GameSession.boardgame),
                selectinload(GameSession.segments).joinedload(GameSessionSegment.boardgame),
                selectinload(GameSession.participants),
            )
            .filter(GameSession.id.in_(session_ids))
            .all()
        )
        sessions = {s.id: s for s in session_rows}

    nbg_table_ids = [t.id for t in tables if t.status in ("Non-boardgame", "غیر بردگیم")]

    # Unpaid order totals per session / per table, aggregated in SQL.
    unpaid_by_session: Dict[int, Dict[str, float]] = {}
    unpaid_by_table: Dict[int, Dict[str, float]] = {}
    if session_ids or nbg_table_ids:
        order_conditions = []
        if session_ids:
            order_conditions.append(Order.session_id.in_(session_ids))
        if nbg_table_ids:
            order_conditions.append(Order.table_id.in_(nbg_table_ids))
        agg_rows = (
            db.query(
                Order.session_id,
                Order.table_id,
                func.coalesce(func.sum(OrderItem.quantity), 0),
                func.coalesce(func.sum(OrderItem.total_price), 0.0),
            )
            .join(OrderItem, OrderItem.order_id == Order.id)
            .filter(
                Order.status != "cancelled",
                Order.payment_status.in_(["unpaid", "partial"]),
                OrderItem.is_paid == False,
                or_(*order_conditions),
            )
            .group_by(Order.session_id, Order.table_id)
            .all()
        )
        for sess_id, table_id, qty, total in agg_rows:
            if sess_id:
                bucket = unpaid_by_session.setdefault(sess_id, {"count": 0, "total": 0.0})
                bucket["count"] += int(qty or 0)
                bucket["total"] += float(total or 0.0)
            if table_id:
                bucket = unpaid_by_table.setdefault(table_id, {"count": 0, "total": 0.0})
                bucket["count"] += int(qty or 0)
                bucket["total"] += float(total or 0.0)

    services_by_session: Dict[int, Dict[str, float]] = {}
    if session_ids:
        service_rows = (
            db.query(
                SessionGameService.session_id,
                func.coalesce(func.sum(SessionGameService.quantity), 0),
                func.coalesce(func.sum(SessionGameService.total_price), 0.0),
            )
            .filter(
                SessionGameService.session_id.in_(session_ids),
                SessionGameService.is_paid == False,
            )
            .group_by(SessionGameService.session_id)
            .all()
        )
        for sess_id, qty, total in service_rows:
            services_by_session[sess_id] = {"count": int(qty or 0), "total": float(total or 0.0)}

    nbg_customer_ids = [
        t.non_boardgame_customer_id
        for t in tables
        if t.status in ("Non-boardgame", "غیر بردگیم") and t.non_boardgame_customer_id
    ]
    nbg_customers: Dict[int, Any] = {}
    if nbg_customer_ids:
        from app.models.customer import Customer as _Cust
        nbg_customers = {
            c.id: c for c in db.query(_Cust).filter(_Cust.id.in_(nbg_customer_ids)).all()
        }

    results: List[TableSummaryOut] = []
    for t in tables:
        table_status, upcoming_res_payload, reservation_alert_state = _apply_reservation_alert(
            t.status, res_by_table.get(t.id), now_tehran
        )
        session = sessions.get(t.current_session_id) if t.current_session_id else None

        summary = TableSummaryOut(
            id=t.id,
            table_number=t.table_number,
            name=getattr(t, "name", None),
            group_id=getattr(t, "group_id", None),
            group_name=t.group.name if getattr(t, "group", None) else None,
            display_name=t.display_name,
            capacity=t.capacity,
            status=table_status,
            custom_hourly_rate=getattr(t, "custom_hourly_rate", None),
            current_session_id=t.current_session_id,
            notes=t.notes,
            upcoming_reservation=upcoming_res_payload,
            reservation_alert_state=reservation_alert_state,
        )

        if t.current_session_id and (session is None or session.status != "active"):
            if table_status == "Occupied":
                table_status = "Available"
            summary.status = table_status
            summary.current_session_id = None
        elif session is not None and session.status == "active":
            active_segs = [s for s in session.segments if s.end_time is None]
            if active_segs:
                active_names = [
                    s.boardgame.persian_name for s in active_segs if s.boardgame and s.boardgame.persian_name
                ]
                summary.current_boardgame_name = (
                    " + ".join(active_names)
                    if active_names
                    else (session.boardgame.persian_name if session.boardgame else "")
                )
                summary.current_boardgame_id = active_segs[0].boardgame_id
            else:
                summary.current_boardgame_id = session.boardgame_id
                summary.current_boardgame_name = session.boardgame.persian_name if session.boardgame else ""

            is_stopped = bool(
                session.end_time is not None
                or (session.participants and all(p.leave_time is not None for p in session.participants))
            )
            summary.is_game_stopped = is_stopped
            if is_stopped:
                summary.current_players = len(session.participants) or session.number_of_players
                diff_sec = max(0, ((session.end_time or now) - session.start_time).total_seconds())
            else:
                summary.current_players = (
                    len([p for p in session.participants if p.leave_time is None]) or session.number_of_players
                )
                diff_sec = max(0, (now - session.start_time).total_seconds())
            summary.session_start_time = session.start_time
            summary.current_duration_minutes = round(diff_sec / 60.0, 1)
            if session.customer:
                summary.current_customer_name = session.customer.name
                summary.current_customer_phone = session.customer.phone

            unpaid = unpaid_by_session.get(session.id)
            if unpaid:
                summary.unpaid_orders_count = unpaid["count"]
                summary.unpaid_orders_total = unpaid["total"]
            services = services_by_session.get(session.id)
            if services:
                summary.game_services_count = services["count"]
                summary.game_services_total = services["total"]

            active_participants = [p for p in session.participants if p.status != "completed"]
            summary.participants = [
                TableSummaryParticipant(
                    id=p.id,
                    name=p.name,
                    status=p.status,
                    is_active=(p.leave_time is None and p.status == "active"),
                    is_paused=(p.status == "paused"),
                    is_settled=(p.status == "completed"),
                )
                for p in active_participants
            ]
            summary.current_players = len(active_participants)
        elif t.status in ["Non-boardgame", "غیر بردگیم"]:
            unpaid = unpaid_by_table.get(t.id)
            if unpaid:
                summary.unpaid_orders_count = unpaid["count"]
                summary.unpaid_orders_total = unpaid["total"]
            summary.current_boardgame_name = "میز فعال کافه" if normal_cafe_mode else "غیر بردگیم (کافه)"
            summary.current_players = 0
            nbg_cid = getattr(t, "non_boardgame_customer_id", None)
            if nbg_cid:
                nbg_cust = nbg_customers.get(nbg_cid)
                if nbg_cust:
                    summary.non_boardgame_customer_id = nbg_cust.id
                    summary.current_customer_name = nbg_cust.name
                    summary.current_customer_phone = nbg_cust.phone

        results.append(summary)
    return results

@router.post("/{table_id}/change-game", response_model=SessionOut)
def change_table_game(
    table_id: int,
    payload: ChangeGameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if not table.current_session_id:
        raise HTTPException(status_code=400, detail="این میز در حال حاضر نشست فعالی ندارد")

    target_bg_id = payload.new_boardgame_id or payload.boardgame_id or payload.game_id
    if not target_bg_id:
        raise HTTPException(status_code=400, detail="شناسه بردگیم جدید الزامی است")

    eff_mode = payload.mode or ("add" if getattr(payload, 'add_simultaneous', False) else "replace")
    return change_boardgame_during_session(
        db=db,
        session_id=table.current_session_id,
        new_boardgame_id=target_bg_id,
        staff_user_id=current_user.id,
        notes=payload.notes,
        mode=eff_mode
    )

@router.post("/{table_id}/add-game", response_model=SessionOut)
def add_table_game(
    table_id: int,
    payload: ChangeGameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if not table.current_session_id:
        raise HTTPException(status_code=400, detail="این میز در حال حاضر نشست فعالی ندارد")

    target_bg_id = payload.new_boardgame_id or payload.boardgame_id or payload.game_id
    if not target_bg_id:
        raise HTTPException(status_code=400, detail="شناسه بردگیم الزامی است")

    add_boardgame_to_session(
        db=db,
        session_id=table.current_session_id,
        boardgame_id=target_bg_id,
        staff_user_id=current_user.id,
        notes=payload.notes
    )
    return db.query(GameSession).filter(GameSession.id == table.current_session_id).first()

@router.post("/{table_id}/segments/{segment_id}/stop", response_model=GameSessionSegmentOut)
def stop_table_segment(
    table_id: int,
    segment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if not table.current_session_id:
        raise HTTPException(status_code=400, detail="این میز در حال حاضر نشست فعالی ندارد")

    return stop_session_segment(
        db=db,
        session_id=table.current_session_id,
        segment_id=segment_id,
        staff_user_id=current_user.id
    )

@router.post("/{table_id}/stop-game")
def stop_table_game(
    table_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    if not table.current_session_id:
        raise HTTPException(status_code=400, detail="این میز دارای نشست بازی فعال نیست")
    stop_game_session(db=db, session_id=table.current_session_id, staff_user_id=current_user.id)
    log_action(
        db,
        username=current_user.username,
        action="STOP_TABLE_GAME",
        entity="CafeTable",
        entity_id=str(table.id),
        details=f"توقف بازی میز شماره {table.table_number} و بازگشت بردگیم به قفسه",
        user_id=current_user.id
    )
    return {"message": f"بازی میز شماره {table.table_number} با موفقیت متوقف شد و بردگیم به قفسه بازگشت. میز تا زمان تسویه باز می‌ماند."}

@router.post("/{table_id}/resume-game")
def resume_table_game(
    table_id: int,
    payload: Optional[ResumeGameRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    if not table.current_session_id:
        raise HTTPException(status_code=400, detail="این میز دارای نشست بازی فعال نیست")
    bg_id = getattr(payload, 'boardgame_id', None) if payload else None
    resume_game_session(db=db, session_id=table.current_session_id, boardgame_id=bg_id, staff_user_id=current_user.id)
    log_action(
        db,
        username=current_user.username,
        action="RESUME_TABLE_GAME",
        entity="CafeTable",
        entity_id=str(table.id),
        details=f"ادامه بازی میز شماره {table.table_number} و از سرگیری تایمر",
        user_id=current_user.id
    )
    return {"message": f"بازی میز شماره {table.table_number} با موفقیت ادامه یافت و تایمر از سر گرفته شد."}


@router.post("/{table_id}/cancel")
def cancel_table_session(
    table_id: int,
    notify_kitchen: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    
    sess_id = table.current_session_id
    if sess_id:
        sess = db.query(GameSession).filter(GameSession.id == sess_id).first()
        if sess:
            if sess.boardgame and sess.boardgame.status == "In Use":
                sess.boardgame.status = "Available"
            for seg in sess.segments:
                bg = db.query(Boardgame).filter(Boardgame.id == seg.boardgame_id).first()
                if bg and bg.status == "In Use":
                    bg.status = "Available"

            # Free any tables pointing to this session (including previously transferred tables)
            tables_to_free = db.query(CafeTable).filter(
                (CafeTable.current_session_id == sess.id) | (CafeTable.id == sess.table_id) | (CafeTable.id == table.id)
            ).all()
            for tbl in tables_to_free:
                tbl.status = "Available"
                tbl.current_session_id = None

            has_paid_inv = any(
                not inv.is_deleted and not inv.is_voided and inv.status not in ["VOID", "CANCELLED"] and inv.payment_status in ["paid", "PAID"]
                for inv in sess.invoices
            )
            if not (sess.status == "completed" and has_paid_inv):
                if sess.checkout:
                    db.delete(sess.checkout)
                db.query(Checkout).filter(Checkout.session_id == sess.id).delete(synchronize_session=False)
                db.query(SessionGameService).filter(SessionGameService.session_id == sess.id).delete(synchronize_session=False)
                for inv in list(sess.invoices):
                    db.delete(inv)
                db.flush()
                db.delete(sess)

    # ALWAYS delete any unpaid/cancelled/pending orders for this table (even if there was no session)
    orders_to_del = db.query(Order).filter(
        (Order.table_id == table.id) & (Order.payment_status.in_(["unpaid", "cancelled", "pending"]))
    ).all()
    if sess_id:
        sess_orders = db.query(Order).filter(
            (Order.session_id == sess_id) & (Order.payment_status.in_(["unpaid", "cancelled", "pending"]))
        ).all()
        for o in sess_orders:
            if o not in orders_to_del:
                orders_to_del.append(o)
    cancel_items_snapshot = []
    cancel_order_id = None
    for o in orders_to_del:
        if cancel_order_id is None:
            cancel_order_id = o.id
        for it in (o.items or []):
            if not getattr(it, "is_paid", False) and int(it.quantity or 0) > 0:
                cancel_items_snapshot.append({
                    "product_id": it.product_id,
                    "title": (it.product.persian_name if getattr(it, "product", None) and it.product else getattr(it, "title", None)) or f"آیتم #{it.product_id}",
                    "quantity": int(it.quantity or 1),
                    "notes": getattr(it, "notes", None),
                })
        db.delete(o)

    visits = db.query(CustomerVisit).filter(
        (CustomerVisit.table_id == table.id) & (CustomerVisit.departure_time.is_(None))
    ).all()
    for v in visits:
        db.delete(v)

    table.status = "Available"
    table.current_session_id = None
    db.commit()
    log_action(
        db,
        username=current_user.username,
        action="CANCEL_TABLE",
        entity="CafeTable",
        entity_id=str(table.id),
        details=f"لغو و حذف کامل نشست و آزادسازی میز شماره {table.table_number}",
        user_id=current_user.id
    )
    kitchen_dispatch = None
    if notify_kitchen and cancel_items_snapshot:
        try:
            from app.services.kitchen_printer_service import dispatch_cancel_or_transfer_kitchen_receipt
            kitchen_dispatch = dispatch_cancel_or_transfer_kitchen_receipt(
                db,
                event_type="cancel",
                table_label=table.display_name,
                items=cancel_items_snapshot,
                actor_name=current_user.full_name or current_user.username,
                actor_id=current_user.id,
                table_id=table.id,
                order_id=None,
                reference_number=f"ORD-{cancel_order_id}" if cancel_order_id else f"TBL-{table.table_number}",
                reason_note="لغو کامل میز و سفارشات باز",
            )
        except Exception:
            kitchen_dispatch = {
                "printers_attempted": 0,
                "printers_succeeded": 0,
                "printers_failed": 1,
                "errors": ["خطا در ارسال فیش لغو سفارش به چاپگر آشپزخانه"],
                "message": "لغو میز انجام شد، اما ارسال فیش به آشپزخانه ناموفق بود.",
            }
    return {"message": f"میز شماره {table.table_number} با موفقیت لغو و آزاد شد", "kitchen_dispatch": kitchen_dispatch}

@router.post("", response_model=TableOut)
def create_table(
    table_in: TableCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    existing = db.query(CafeTable).filter(CafeTable.table_number == table_in.table_number).first()
    if existing:
        raise HTTPException(status_code=400, detail="میز با این شماره قبلاً ثبت شده است")
    t = CafeTable(
        table_number=table_in.table_number,
        name=table_in.name.strip() if table_in.name else None,
        group_id=table_in.group_id,
        capacity=table_in.capacity,
        status=table_in.status,
        custom_hourly_rate=table_in.custom_hourly_rate,
        notes=table_in.notes
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    log_action(
        db,
        username=manager.username,
        action="CREATE_TABLE",
        entity="CafeTable",
        entity_id=str(t.id),
        details=f"افزودن میز شماره {t.table_number} (ظرفیت {t.capacity} نفر)",
        user_id=manager.id
    )
    return t

def _apply_table_rate_change(db: Session, table: CafeTable, username: str, user_id: int):
    default_rate = get_game_service_hourly_price(db)
    new_rate = table.custom_hourly_rate
    eff_rate = float(new_rate) if (new_rate is not None and new_rate >= 0) else default_rate

    session = None
    if table.current_session_id:
        session = db.query(GameSession).filter(GameSession.id == table.current_session_id).first()
    if not session:
        session = db.query(GameSession).filter(GameSession.table_id == table.id, GameSession.status == "active").first()

    if session and session.participants:
        now = datetime.utcnow()
        interval_minutes = get_billing_interval_minutes(db)
        max_hours = get_max_billable_hours(db)

        for p in session.participants:
            if p.status != "completed":
                p.applied_hourly_rate = eff_rate
                if p.status == "paused" or (p.leave_time is not None and p.status != "active"):
                    p_dur = float(p.actual_minutes or 0.0)
                else:
                    running = max(0.0, (to_utc_naive(now) - to_utc_naive(p.join_time)).total_seconds() / 60.0)
                    p_dur = float(p.actual_minutes or 0.0) + running
                grace_minutes = get_billing_grace_period_minutes(db)
                b_min, b_hrs, cost = calculate_participant_cost(p_dur, eff_rate, interval_minutes, grace_minutes=grace_minutes, max_hours=max_hours)
                p.billable_minutes = b_min
                p.total_charge = cost

    log_action(
        db,
        username=username,
        action="UPDATE_TABLE_RATE",
        entity="CafeTable",
        entity_id=str(table.id),
        details=f"تغییر نرخ ساعتی خدمات بردگیم میز {table.table_number} به {int(eff_rate):,} تومان و به‌روزرسانی محاسبات بازیکنان",
        user_id=user_id
    )

@router.put("/{table_id}", response_model=TableOut)
def update_table(
    table_id: int,
    table_in: TableUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    t = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")

    update_data = table_in.dict(exclude_unset=True)
    rate_changed = ("custom_hourly_rate" in update_data)
    for field, val in update_data.items():
        setattr(t, field, val)

    if rate_changed:
        _apply_table_rate_change(db, t, manager.username, manager.id)

    db.commit()
    db.refresh(t)
    log_action(
        db,
        username=manager.username,
        action="UPDATE_TABLE",
        entity="CafeTable",
        entity_id=str(t.id),
        details=f"ویرایش میز شماره {t.table_number}",
        user_id=manager.id
    )
    return t

@router.put("/{table_id}/hourly-rate")
def update_table_hourly_rate(
    table_id: int,
    payload: TableHourlyRateUpdate, NonBoardgameCustomerRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    t = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")

    t.custom_hourly_rate = payload.custom_hourly_rate
    _apply_table_rate_change(db, t, current_user.username, current_user.id)
    db.commit()
    db.refresh(t)
    return {"message": "نرخ ساعتی میز با موفقیت بروزرسانی شد", "table": t}

@router.delete("/{table_id}")
def delete_table(
    table_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    t = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if t.status == "Occupied":
        raise HTTPException(status_code=400, detail="نمی‌توان میز در حال بازی را حذف نمود")

    num = t.table_number
    db.delete(t)
    db.commit()
    log_action(
        db,
        username=manager.username,
        action="DELETE_TABLE",
        entity="CafeTable",
        entity_id=str(table_id),
        details=f"حذف میز شماره {num}",
        user_id=manager.id
    )
    return {"message": f"میز شماره {num} با موفقیت حذف شد"}


@router.post("/{table_id}/transfer")
def transfer_table(
    table_id: int,
    req: TableTransferRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    source_table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not source_table:
        raise HTTPException(status_code=404, detail="میز مبدأ یافت نشد")

    if source_table.id == req.target_table_id:
        raise HTTPException(status_code=400, detail="میز مبدأ و مقصد نمی‌توانند یکسان باشند")

    target_table = db.query(CafeTable).filter(CafeTable.id == req.target_table_id).first()
    if not target_table:
        raise HTTPException(status_code=404, detail="میز مقصد یافت نشد")

    if target_table.status != "Available" or target_table.current_session_id is not None:
        raise HTTPException(
            status_code=400,
            detail=f"میز مقصد (میز شماره {target_table.table_number}) آماده یا آزاد نیست (وضعیت فعلی: {target_table.status})"
        )

    is_non_bg = source_table.status in ["Non-boardgame", "غیر بردگیم"]
    if not source_table.current_session_id and not is_non_bg:
        raise HTTPException(status_code=400, detail="این میز دارای نشست فعال یا اشغال غیر بردگیمی جهت انتقال نمی‌باشد")

    sess_id_result = None
    if source_table.current_session_id:
        session = db.query(GameSession).filter(GameSession.id == source_table.current_session_id).first()
        if not session or session.status != "active":
            raise HTTPException(status_code=400, detail="نشست فعال برای این میز یافت نشد")

        sess_id_result = session.id
        session.table_id = target_table.id
        transfer_note = f"انتقال از میز {source_table.table_number} به میز {target_table.table_number}"
        if req.notes:
            transfer_note += f": {req.notes.strip()}"
        session.notes = f"{(session.notes + ' | ') if session.notes else ''}{transfer_note}"

        source_table.status = "Available"
        source_table.current_session_id = None

        target_table.status = "Occupied"
        target_table.current_session_id = session.id

        orders = db.query(Order).filter(
            (Order.session_id == session.id) |
            ((Order.table_id == source_table.id) & (Order.payment_status.in_(["unpaid", "pending", "partial"])))
        ).all()
        for o in orders:
            o.table_id = target_table.id

        game_services = db.query(SessionGameService).filter(
            SessionGameService.session_id == session.id
        ).all()
        for gs in game_services:
            gs.table_id = target_table.id

        invoices = db.query(Invoice).filter(
            (Invoice.session_id == session.id) & (Invoice.is_deleted == False)
        ).all()
        for inv in invoices:
            inv.table_id = target_table.id

        if session.checkout:
            session.checkout.table_id = target_table.id
    else:
        # Non-boardgame table transfer!
        source_table.status = "Available"
        source_table.current_session_id = None

        target_table.status = "Non-boardgame"
        target_table.current_session_id = None

        orders = db.query(Order).filter(
            (Order.table_id == source_table.id) & (Order.payment_status.in_(["unpaid", "pending", "partial"]))
        ).all()
        for o in orders:
            o.table_id = target_table.id

    visits = db.query(CustomerVisit).filter(
        CustomerVisit.table_id == source_table.id,
        CustomerVisit.departure_time.is_(None)
    ).all()
    for v in visits:
        v.table_id = target_table.id

    transfer_items_snapshot = []
    first_order_id = None
    for o in orders:
        if first_order_id is None:
            first_order_id = o.id
        for it in (o.items or []):
            if not getattr(it, "is_paid", False) and int(it.quantity or 0) > 0:
                transfer_items_snapshot.append({
                    "product_id": it.product_id,
                    "title": (it.product.persian_name if getattr(it, "product", None) and it.product else getattr(it, "title", None)) or f"آیتم #{it.product_id}",
                    "quantity": int(it.quantity or 1),
                    "notes": getattr(it, "notes", None),
                })

    db.commit()
    if sess_id_result:
        db.refresh(session)
    db.refresh(source_table)
    db.refresh(target_table)

    log_action(
        db,
        username=current_user.username,
        action="TRANSFER_TABLE",
        entity="CafeTable",
        entity_id=str(source_table.id),
        details=f"انتقال میز شماره {source_table.table_number} به میز شماره {target_table.table_number}" + (" (غیر بردگیم)" if is_non_bg else f" (نشست #{sess_id_result})"),
        user_id=current_user.id
    )

    kitchen_dispatch = None
    if getattr(req, "notify_kitchen", False):
        try:
            from app.services.kitchen_printer_service import dispatch_cancel_or_transfer_kitchen_receipt
            kitchen_dispatch = dispatch_cancel_or_transfer_kitchen_receipt(
                db,
                event_type="transfer",
                table_label=target_table.display_name,
                items=transfer_items_snapshot,
                actor_name=current_user.full_name or current_user.username,
                actor_id=current_user.id,
                table_id=target_table.id,
                order_id=first_order_id,
                source_table_label=source_table.display_name,
                target_table_label=target_table.display_name,
                reference_number=f"ORD-{first_order_id}" if first_order_id else f"TBL-{source_table.table_number}",
                reason_note=req.notes,
            )
        except Exception:
            kitchen_dispatch = {
                "printers_attempted": 0,
                "printers_succeeded": 0,
                "printers_failed": 1,
                "errors": ["خطا در ارسال فیش انتقال میز به چاپگر آشپزخانه"],
                "message": "انتقال میز انجام شد، اما ارسال فیش به آشپزخانه ناموفق بود.",
            }

    return {
        "message": f"میز {'غیر بردگیم ' if (is_non_bg and not is_normal_cafe_mode(db)) else ''}شماره {source_table.table_number} با موفقیت به میز شماره {target_table.table_number} منتقل شد",
        "session_id": sess_id_result,
        "source_table_number": source_table.table_number,
        "target_table_number": target_table.table_number,
        "source_table_id": source_table.id,
        "target_table_id": target_table.id,
        "status": target_table.status,
        "kitchen_dispatch": kitchen_dispatch,
    }


@router.post("/{table_id}/occupy-non-boardgame")
def occupy_table_non_boardgame(
    table_id: int,
    payload: Optional[NonBoardgameCustomerRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if table.status == "Occupied":
        raise HTTPException(status_code=400, detail="این میز در حال حاضر دارای نشست بازی فعال است")
    if table.status == "Out of service":
        raise HTTPException(status_code=400, detail="میز خارج از سرویس است")

    # Clean up any leftover unpaid orders on this table from previously abandoned sessions
    leftover_orders = db.query(Order).filter(
        Order.table_id == table.id,
        Order.session_id.is_(None),
        Order.payment_status.in_(["unpaid", "cancelled", "pending"])
    ).all()
    for o in leftover_orders:
        db.delete(o)

    table.status = "Non-boardgame"
    table.current_session_id = None
    table.non_boardgame_customer_id = payload.customer_id if (payload and payload.customer_id) else None
    db.commit()
    db.refresh(table)
    log_action(
        db,
        username=current_user.username,
        action="OCCUPY_TABLE_NON_BOARDGAME",
        entity="CafeTable",
        entity_id=str(table.id),
        details=(f"باز کردن میز شماره {table.table_number} (پذیرش کافه)" if is_normal_cafe_mode(db) else f"تغییر وضعیت میز شماره {table.table_number} به حالت غیر بردگیم (پذیرش کافه)"),
        user_id=current_user.id
    )
    return {"message": (f"میز شماره {table.table_number} با موفقیت باز شد" if is_normal_cafe_mode(db) else f"میز شماره {table.table_number} به حالت غیر بردگیم تغییر یافت"), "table": table}




@router.put("/{table_id}/non-boardgame-customer")
def set_non_boardgame_table_customer(
    table_id: int,
    payload: NonBoardgameCustomerRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if table.status not in ["Non-boardgame", "غیر بردگیم"]:
        raise HTTPException(status_code=400, detail=("این میز در حال حاضر فعال نیست" if is_normal_cafe_mode(db) else "این میز در حالت غیر بردگیم قرار ندارد"))
    cust_name = None
    if payload.customer_id:
        from app.models.customer import Customer as _Cust
        c = db.query(_Cust).filter(_Cust.id == payload.customer_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="مشتری انتخاب‌شده یافت نشد")
        table.non_boardgame_customer_id = c.id
        cust_name = c.name
    else:
        table.non_boardgame_customer_id = None
    db.commit()
    db.refresh(table)
    log_action(
        db,
        username=current_user.username,
        action="SET_NON_BOARDGAME_CUSTOMER",
        entity="CafeTable",
        entity_id=str(table.id),
        details=(f"تنظیم مشتری میز شماره {table.table_number}: {cust_name or 'حذف مشتری'}" if is_normal_cafe_mode(db) else f"تنظیم مشتری میز غیربردگیم شماره {table.table_number}: {cust_name or 'حذف مشتری'}"),
        user_id=current_user.id
    )
    return {
        "message": (f"مشتری میز شماره {table.table_number} به‌روزرسانی شد" if is_normal_cafe_mode(db) else f"مشتری میز غیربردگیم شماره {table.table_number} به‌روزرسانی شد"),
        "table_id": table.id,
        "customer_id": table.non_boardgame_customer_id,
        "customer_name": cust_name,
    }


def get_table_checkout_preview(db: Session, table_id: int) -> Dict[str, Any]:
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")

    if table.current_session_id:
        from app.services.session_service import calculate_checkout_preview
        return calculate_checkout_preview(db=db, session_id=table.current_session_id)

    from app.services.order_grouping_service import normalize_open_orders
    normalize_open_orders(db, table_id=table.id, commit=True)

    orders = db.query(Order).filter(
        Order.table_id == table.id,
        Order.status != "cancelled",
        Order.payment_status.in_(["unpaid", "partial"])
    ).all()

    orders_items = []
    orders_fee = 0.0
    for o in orders:
        for it in o.items:
            if not getattr(it, "is_paid", False):
                prod_title = (it.product.persian_name if getattr(it, "product", None) and it.product else getattr(it, "title", None)) or f"آیتم #{it.product_id}"
                orders_items.append({
                    "id": it.id,
                    "order_id": o.id,
                    "product_id": it.product_id,
                    "title": prod_title,
                    "product_name": prod_title,
                    "quantity": int(it.quantity or 1),
                    "unit_price": float(it.unit_price or 0.0),
                    "total_price": float(it.total_price or 0.0),
                    "is_shared": bool(getattr(it, "is_shared", True)),
                    "is_paid": False,
                    "notes": getattr(it, "notes", None),
                    "version": int(getattr(it, "version", 1) or 1),
                })
                orders_fee += float(it.total_price or 0.0)

    tax_enabled, tax_rate, tax_label = get_tax_settings(db)
    taxable_base = max(0.0, orders_fee)
    tax_amount = round(taxable_base * (tax_rate / 100.0)) if tax_enabled else 0.0
    final_amount = max(0.0, taxable_base + tax_amount)
    nbg_cust_id = getattr(table, "non_boardgame_customer_id", None)
    nbg_cust_name = None
    nbg_cust_phone = None
    if nbg_cust_id:
        from app.models.customer import Customer as _Cust
        _c = db.query(_Cust).filter(_Cust.id == nbg_cust_id).first()
        if _c:
            nbg_cust_name = _c.name
            nbg_cust_phone = _c.phone
    now_iso = datetime.utcnow().isoformat()
    return {
        "session_id": 0,
        "customer_id": nbg_cust_id,
        "customer_name": nbg_cust_name,
        "customer_phone": nbg_cust_phone,
        "table_id": table.id,
        "table_number": table.table_number,
        "boardgame_name": ("میز فعال کافه" if is_normal_cafe_mode(db) else "غیر بردگیم (کافه)"),
        "number_of_players": 0,
        "start_time": table.created_at.isoformat() if table.created_at else now_iso,
        "end_time": now_iso,
        "duration_minutes": 0,
        "formatted_duration": "۰ دقیقه",
        "game_hourly_rate": 0,
        "game_fee": 0.0,
        "total_historical_game_fee": 0.0,
        "orders_fee": orders_fee,
        "subtotal": orders_fee,
        "membership_discount_percent": 0,
        "discount_amount": 0.0,
        "taxable_base": taxable_base,
        "tax_enabled": tax_enabled,
        "tax_rate": tax_rate if tax_enabled else 0.0,
        "tax_label": tax_label if tax_enabled else "مالیات ارزش افزوده",
        "tax_amount": tax_amount,
        "final_amount": final_amount,
        "points_to_earn": 0,
        "points_per_customer": 0,
        "orders_items": orders_items,
        "customers": [],
        "participants": [],
        "game_segments": [],
        "is_non_boardgame": True
    }


@router.get("/{table_id}/checkout-preview")
def get_table_checkout_preview_endpoint(
    table_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_table_checkout_preview(db=db, table_id=table_id)


def checkout_table_logic(
    db: Session,
    table_id: int,
    payload: CheckoutCreate,
    current_user_id: Optional[int] = None
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")

    if table.current_session_id:
        from app.services.session_service import complete_session_checkout
        return complete_session_checkout(
            db=db,
            session_id=table.current_session_id,
            checkout_data=payload,
            staff_user_id=current_user_id
        )

    from app.services.order_grouping_service import resolve_and_apply_partial_order_settlement

    orders = db.query(Order).filter(
        Order.table_id == table.id,
        Order.status != "cancelled",
        Order.payment_status.in_(["unpaid", "partial"])
    ).with_for_update().all()

    all_unpaid_items = []
    for o in orders:
        ord_items = db.query(OrderItem).filter(
            OrderItem.order_id == o.id,
            OrderItem.is_paid == False
        ).with_for_update().all()
        for it in ord_items:
            if int(it.quantity or 0) > 0:
                all_unpaid_items.append(it)

    if not all_unpaid_items:
        req_qty_map = getattr(payload, "selected_order_item_quantities", None)
        if req_qty_map and any(int(v or 0) > 0 for v in req_qty_map.values()):
            raise HTTPException(
                status_code=409,
                detail="اقلام انتخاب‌شده قبلاً تسویه شده‌اند؛ لطفاً صفحه را تازه‌سازی کنید",
            )
        table.status = "Available"
        table.current_session_id = None
        db.commit()
        return {
            "id": 0,
            "invoice_number": f"INV-FREE-{table.table_number}",
            "message": "میز بدون سفارش بود و آزاد شد",
            "final_amount": 0.0,
            "game_service_fee": 0.0,
            "orders_fee": 0.0,
            "discount_amount": 0.0,
            "is_non_boardgame": True
        }

    settled_entries, orders_fee, remaining_unpaid = resolve_and_apply_partial_order_settlement(
        db,
        orders=orders,
        all_unpaid_items=all_unpaid_items,
        selected_order_item_ids=payload.selected_order_item_ids,
        selected_order_item_quantities=getattr(payload, "selected_order_item_quantities", None),
        expected_item_versions=getattr(payload, "expected_item_versions", None),
    )

    if not settled_entries:
        raise HTTPException(status_code=400, detail="هیچ آیتم سفارشی برای تسویه انتخاب نشده است")

    clean_pm = (payload.payment_method or "card").strip()
    from app.services.discount_service import calculate_settlement_discount
    try:
        disc_calc = calculate_settlement_discount(
            boardgame_fee=0.0,
            cafe_fee=orders_fee,
            membership_discount=0.0,
            discount_target=getattr(payload, "discount_target", "invoice"),
            discount_type=getattr(payload, "discount_type", "fixed"),
            discount_value=getattr(payload, "discount_value", None),
            legacy_custom_discount_amount=payload.custom_discount_amount,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    discount = disc_calc["total_discount"]
    taxable_base = disc_calc["taxable_base"]

    tax_available, cfg_tax_rate, cfg_tax_label = get_tax_settings(db)
    if getattr(payload, "tax_enabled", None) is not None:
        apply_tax = bool(payload.tax_enabled) and tax_available
    else:
        apply_tax = tax_available
    inv_tax_rate = cfg_tax_rate if apply_tax else 0.0
    inv_tax_label = cfg_tax_label if apply_tax else None
    inv_tax_amount = round(taxable_base * (inv_tax_rate / 100.0)) if apply_tax else 0.0
    final_amount = max(0.0, taxable_base + inv_tax_amount)

    from app.services.payment_allocation_service import (
        resolve_and_validate_payment_allocations,
        record_invoice_payments_and_staff_account,
    )
    clean_pm, validated_allocations, staff_emp = resolve_and_validate_payment_allocations(
        db,
        final_amount=final_amount,
        payment_method=payload.payment_method or "card",
        payment_allocations=getattr(payload, "payment_allocations", None),
        staff_employee_id=getattr(payload, "staff_employee_id", None),
        actor_user_id=current_user_id,
    )

    now = datetime.utcnow()
    timestamp_str = now.strftime("%Y%m%d%H%M%S%f")[:18]
    inv_num = f"INV-CAFE-{timestamp_str}-{table.table_number}"

    c_id = payload.customer_id
    if not c_id and payload.customer_ids:
        c_id = payload.customer_ids[0]
    if not c_id and getattr(table, "non_boardgame_customer_id", None):
        c_id = table.non_boardgame_customer_id

    cust_obj = None
    pts = 0
    if c_id:
        from app.models.customer import Customer
        cust_obj = db.query(Customer).filter(Customer.id == c_id).first()
        if cust_obj and taxable_base > 0:
            pts_rate = get_points_award_rate(db)
            pts = int(taxable_base * (pts_rate / 100.0))

    invoice = Invoice(
        invoice_number=inv_num,
        session_id=None,
        table_id=table.id,
        customer_id=cust_obj.id if cust_obj else None,
        created_by_id=current_user_id,
        status="PAID",
        payment_status="paid",
        payment_method=clean_pm,
        subtotal=orders_fee,
        game_service_fee=0.0,
        orders_fee=orders_fee,
        is_non_boardgame=True,
        discount_amount=discount,
        discount_target=disc_calc["discount_target"],
        discount_type=disc_calc["discount_type"],
        discount_value=disc_calc["discount_value"],
        custom_discount_amount=disc_calc["custom_discount_amount"],
        membership_discount_amount=0.0,
        discount_breakdown_json=disc_calc["breakdown_json"],
        tax_rate=inv_tax_rate,
        tax_amount=inv_tax_amount,
        tax_label=inv_tax_label,
        final_amount=final_amount,
        points_earned=pts,
        notes=(f"تسویه میز شماره {table.table_number}" if is_normal_cafe_mode(db) else f"تسویه میز غیر بردگیم شماره {table.table_number}") + (f" | {payload.notes}" if payload.notes else ""),
        created_at=now
    )
    db.add(invoice)
    db.flush()

    for entry in settled_entries:
        inv_item = InvoiceItem(
            invoice_id=invoice.id,
            item_type="product",
            product_id=entry["product_id"],
            order_item_id=entry["order_item_id"],
            title=entry["title"],
            quantity=float(entry["quantity"]),
            unit_price=entry["unit_price"],
            price_at_time_of_invoice=entry["price_at_time_of_invoice"],
            total_price=entry["total_price"],
            notes=entry.get("notes"),
        )
        db.add(inv_item)
    db.flush()

    from app.models.user import User as _ActorUser
    actor_obj = db.query(_ActorUser).filter(_ActorUser.id == current_user_id).first() if current_user_id else None
    if final_amount > 0 or staff_emp is not None:
        record_invoice_payments_and_staff_account(
            db,
            invoice=invoice,
            allocations=validated_allocations,
            staff_employee=staff_emp,
            actor_user_id=current_user_id,
            actor_username=actor_obj.username if actor_obj else "system",
            source="non_boardgame_settlement",
            now=now,
        )

    if cust_obj and pts > 0:
        from app.services.customer_service import award_customer_points
        award_customer_points(db, cust_obj, pts, reason=f"امتیاز تسویه کافه فاکتور {inv_num}", session_id=None)

    if not remaining_unpaid:
        table.status = "Available"
        table.current_session_id = None
        table.non_boardgame_customer_id = None

    from app.services.inventory_service import deduct_inventory_for_invoice
    deduct_inventory_for_invoice(db, invoice, user_id=current_user_id)

    db.commit()
    if cust_obj:
        try:
            recalculate_customer_stats(db, cust_obj.id)
            db.commit()
        except Exception:
            db.rollback()
    db.refresh(invoice)

    return invoice


@router.post("/{table_id}/checkout")
def checkout_table_endpoint(
    table_id: int,
    payload: CheckoutCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    inv = checkout_table_logic(
        db=db,
        table_id=table_id,
        payload=payload,
        current_user_id=current_user.id
    )
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    t_num = table.table_number if table else table_id
    final_amt = getattr(inv, "final_amount", None)
    if final_amt is None and isinstance(inv, dict):
        final_amt = inv.get("final_amount", 0)
    final_amt = final_amt or 0
    log_action(
        db,
        username=current_user.username,
        action="CHECKOUT_TABLE",
        entity="CafeTable",
        entity_id=str(table_id),
        details=f"تسویه میز شماره {t_num} (مبلغ نهایی: {final_amt} تومان)",
        user_id=current_user.id
    )
    return inv


@router.get("/{table_id}/players")
@router.get("/{table_id}/participants")
def list_table_participants_endpoint(
    table_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    sess_id = table.current_session_id
    if not sess_id:
        # Check active session
        s = db.query(GameSession).filter(GameSession.table_id == table.id, GameSession.status == "active").order_by(GameSession.start_time.desc()).first()
        if s:
            sess_id = s.id
    if not sess_id:
        return []
    from app.api.v1.sessions import list_session_participants
    return list_session_participants(session_id=sess_id, db=db, current_user=current_user)


@router.put("/{table_id}/players/{player_id}")
@router.put("/{table_id}/participants/{player_id}")
def update_table_participant_endpoint(
    table_id: int,
    player_id: int,
    payload: Any,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    part = db.query(SessionParticipant).filter(SessionParticipant.id == player_id).first()
    if not part:
        raise HTTPException(status_code=404, detail="بازیکن یافت نشد")
    from app.api.v1.sessions import update_session_participant_details
    from app.schemas.session import SessionPlayerUpdate
    if not isinstance(payload, SessionPlayerUpdate):
        payload = SessionPlayerUpdate(**(payload if isinstance(payload, dict) else payload.dict()))
    return update_session_participant_details(session_id=part.session_id, player_id=player_id, player_in=payload, db=db, current_user=current_user)


def _build_provisional_preview_for_table(db: Session, table_id: int) -> Dict[str, Any]:
    """Read-only helper returning provisional invoice preview for an active boardgame or non-boardgame table."""
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    st_norm = (table.status or "").strip().lower()
    if st_norm in ("available", "cleaning", "out of service"):
        raise HTTPException(status_code=400, detail="این میز در حال حاضر فعال نیست و پیش‌فاکتوری برای آن وجود ندارد")

    if table.current_session_id:
        from app.services.session_service import calculate_checkout_preview as _get_sess_preview
        preview = _get_sess_preview(db, table.current_session_id)
        if not preview:
            raise HTTPException(status_code=404, detail="نشست فعال میز یافت نشد")
        preview.setdefault("table_id", table.id)
        preview.setdefault("table_number", table.table_number)
        preview.setdefault("table_name", table.name or f"میز {table.table_number}")
        return preview

    return get_table_checkout_preview(db, table_id)


@router.get("/{table_id}/provisional-invoice/print")
def print_provisional_table_invoice_html(
    table_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above),
):
    """
    چاپ پیش‌فاکتور موقت (قبل از تسویه) برای میز فعال بردگیم یا غیربردگیم.
    از همان قالب واحد فاکتور نهایی (render_unified_invoice_html) استفاده می‌کند تا چیدمان،
    فونت، اعداد، محاسبات و RTL دقیقاً یکسان باشند. کاملاً فقط-خواندنی است.
    """
    from fastapi.responses import HTMLResponse
    from app.models.setting import AppSetting
    from app.services.print_template_service import get_print_template_settings
    from app.services.invoice_renderer import render_unified_invoice_html
    from app.core.jalali import format_datetime_shamsi

    preview = _build_provisional_preview_for_table(db, table_id)
    cafe_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = (cafe_row.value.strip() if (cafe_row and cafe_row.value) else "") or ("کافه" if is_normal_cafe_mode(db) else "کافه بردگیم")
    tpl_cfg = get_print_template_settings(db)

    customers_list = preview.get("customers") or []
    cust_name = "، ".join(c.get("name", "") for c in customers_list if c.get("name")) or "مشتری مهمان"
    cust_phone = customers_list[0].get("phone", "") if customers_list else ""

    players_payload = []
    for p in (preview.get("participants") or []):
        if p.get("is_settled"):
            continue
        players_payload.append({
            "name": p.get("name") or "بازیکن",
            "membershipStatus": "member" if p.get("is_club_member") else "guest",
            "duration": p.get("billable_minutes") or p.get("actual_minutes") or 0,
            "durationUnit": "minutes",
            "finalAmount": float(p.get("total_charge") or p.get("fee") or 0.0),
        })

    items_payload = []
    for gs in (preview.get("game_services_items") or []):
        if gs.get("is_paid"):
            continue
        items_payload.append({
            "title": gs.get("title") or gs.get("name") or "خدمت بازی",
            "quantity": gs.get("quantity") or 1,
            "unit_price": gs.get("unit_price") or gs.get("total_price") or 0,
            "total_price": gs.get("total_price") or 0,
        })
    from app.services.order_grouping_service import group_invoice_items_for_display
    raw_order_payload = []
    for it in (preview.get("orders_items") or preview.get("orders") or []):
        if it.get("is_paid"):
            continue
        raw_order_payload.append({
            "item_type": "product",
            "product_id": it.get("product_id"),
            "title": it.get("product_name") or it.get("persian_name") or it.get("title") or "آیتم کافه",
            "quantity": it.get("quantity") or 1,
            "unit_price": it.get("unit_price") or it.get("total_price") or 0,
            "total_price": it.get("total_price") or 0,
            "notes": it.get("notes"),
        })
    items_payload.extend(group_invoice_items_for_display(raw_order_payload))

    invoice_data = {
        "cafe_name": cafe_name,
        "invoice_number": "",
        "table_display": preview.get("table_name") or f"میز {preview.get('table_number', table_id)}",
        "customer_name": cust_name,
        "customer_phone": cust_phone,
        "date_fa": format_datetime_shamsi(datetime.now()),
        "payment_method_display": "",
        "is_voided": False,
        "normal_cafe_mode": __import__("app.services.cafe_mode_service", fromlist=["is_normal_cafe_mode"]).is_normal_cafe_mode(db),
        "is_provisional": True,
        "players": players_payload,
        "game_service_fee": float(preview.get("game_fee") or 0.0),
        "items": items_payload,
        "subtotal": float(preview.get("subtotal") or 0.0),
        "discount_amount": float(preview.get("discount_amount") or 0.0),
        "membership_discount_amount": float(preview.get("discount_amount") or 0.0),
        "custom_discount_amount": 0.0,
        "tax_enabled": bool(preview.get("tax_enabled")),
        "tax_rate": float(preview.get("tax_rate") or 0.0),
        "tax_amount": float(preview.get("tax_amount") or 0.0),
        "tax_label": preview.get("tax_label") or "مالیات ارزش افزوده",
        "final_amount": float(preview.get("final_amount") or 0.0),
        "show_print_button": True,
    }
    html_doc = render_unified_invoice_html(
        invoice_data,
        font_family=tpl_cfg["invoice_font_family"],
        font_size=tpl_cfg["invoice_font_size"],
        paper_width="80mm",
        currency_mode=get_currency_mode(db),
    )
    return HTMLResponse(content=html_doc)


@router.post("/{table_id}/provisional-invoice/print-default")
def print_provisional_table_invoice_default_printer(
    table_id: int,
    printer_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above),
):
    """ارسال پیش‌فاکتور موقت (قبل از تسویه) به چاپگر انتخاب‌شده یا پیش‌فرض فاکتور بدون بستن یا تغییر میز."""
    from app.services.kitchen_printer_service import dispatch_provisional_invoice_to_default_printer
    preview = _build_provisional_preview_for_table(db, table_id)
    return dispatch_provisional_invoice_to_default_printer(db, preview, printer_id=printer_id)
