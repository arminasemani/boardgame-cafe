from app.core.jalali import gregorian_to_jalali, get_jalali_month_date_range, JALALI_MONTH_NAMES
from app.services.session_service import to_utc_naive
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, date
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
import io
from app.services.excel_export_service import (
    build_boardgames_report_excel,
    build_popular_cafe_items_excel,
    build_tables_report_excel
)
from app.services.billing_service import get_currency_mode
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_

from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.table import CafeTable
from app.models.session import GameSession, Checkout, SessionParticipant
from app.models.customer import Customer, CustomerVisit, MembershipLevel
from app.models.boardgame import Boardgame
from app.models.reservation import Reservation
from app.models.employee import Employee, EmployeeShift
from app.models.order import Order, OrderItem, Product
from app.models.invoice import Invoice
from app.schemas.report import (
    DashboardStats, CustomerReports, BoardgameReports,
    TableReports, EmployeeReports, FinancialReports, PopularCafeReports
)

router = APIRouter()

@router.get("/dashboard", response_model=DashboardStats)
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    total_tables = db.query(CafeTable).count()
    active_tables = db.query(CafeTable).filter(CafeTable.status == "Occupied").count()
    available_tables = db.query(CafeTable).filter(CafeTable.status == "Available").count()

    active_sessions = db.query(GameSession).filter(GameSession.status == "active").count()

    # 1. Paid Invoices today (strictly excluding voided/cancelled/deleted invoices)
    paid_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.created_at >= today_start,
            Invoice.is_voided == False,
            Invoice.is_deleted == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"])
        )
        .all()
    )

    seen_participant_ids = set()
    today_participants = []
    club_members_today = 0
    guests_today = 0
    healed_any = False

    # Extract visitors directly from today's paid invoices
    for inv in paid_invoices:
        if inv.session and inv.session.status == "cancelled":
            inv.session.status = "completed"
            healed_any = True
            try:
                db.add(inv.session)
            except Exception:
                pass

        has_game_items = False
        for it in inv.items:
            if it.item_type == "game_service":
                has_game_items = True
                if it.participant_id:
                    if it.participant_id not in seen_participant_ids:
                        seen_participant_ids.add(it.participant_id)
                        p = it.participant or db.query(SessionParticipant).filter(SessionParticipant.id == it.participant_id).first()
                        if p:
                            if p.status == "cancelled":
                                p.status = "completed"
                                healed_any = True
                                try:
                                    db.add(p)
                                except Exception:
                                    pass
                            today_participants.append(p)
                            if p.customer and getattr(p.customer, "is_club_member", True):
                                club_members_today += 1
                            else:
                                guests_today += 1
                        else:
                            guests_today += 1
                # Note: Shared game services on the table (it.participant_id is None) must NOT add phantom customers!

        # Ensure session participants are counted once
        if inv.session:
            for p in inv.session.participants:
                if p.id not in seen_participant_ids and p.status != "cancelled":
                    seen_participant_ids.add(p.id)
                    today_participants.append(p)
                    if p.customer and getattr(p.customer, "is_club_member", True):
                        club_members_today += 1
                    else:
                        guests_today += 1
        elif inv.participant_id and inv.participant_id not in seen_participant_ids:
            seen_participant_ids.add(inv.participant_id)
            p = inv.participant or db.query(SessionParticipant).filter(SessionParticipant.id == inv.participant_id).first()
            if p:
                if p.status == "cancelled":
                    p.status = "completed"
                    healed_any = True
                    try:
                        db.add(p)
                    except Exception:
                        pass
                today_participants.append(p)
                if p.customer and getattr(p.customer, "is_club_member", True):
                    club_members_today += 1
                else:
                    guests_today += 1
            else:
                guests_today += 1
        elif not has_game_items and not inv.session and not inv.participant_id:
            guests_today += 1

    # 2. Add currently active participants on active game sessions right now
    active_participants = (
        db.query(SessionParticipant)
        .join(GameSession, SessionParticipant.session_id == GameSession.id)
        .filter(
            GameSession.status == "active",
            SessionParticipant.status != "cancelled",
            SessionParticipant.join_time >= today_start
        )
        .all()
    )
    for p in active_participants:
        if p.id not in seen_participant_ids:
            seen_participant_ids.add(p.id)
            today_participants.append(p)
            if p.customer and getattr(p.customer, "is_club_member", True):
                club_members_today += 1
            else:
                guests_today += 1

    # Standalone customer visits today
    standalone_visits = db.query(CustomerVisit).filter(
        CustomerVisit.arrival_time >= today_start
    ).count()

    total_today_visitors = club_members_today + guests_today
    if total_today_visitors == 0 and standalone_visits > 0:
        total_today_visitors = standalone_visits
        club_members_today = standalone_visits

    if healed_any:
        try:
            db.commit()
        except Exception:
            db.rollback()

    # Ensure any invoice with game service items (Mafia, event admission, etc.) reflects the full sum in financial stats
    for inv in paid_invoices:
        item_game_fee = sum(float(it.total_price or 0.0) for it in inv.items if it.item_type == "game_service")
        if item_game_fee > float(inv.game_service_fee or 0.0):
            diff = item_game_fee - float(inv.game_service_fee or 0.0)
            inv.game_service_fee = item_game_fee
            inv.subtotal = float(inv.subtotal or 0.0) + diff
            inv.final_amount = max(0.0, float(inv.final_amount or 0.0) + diff)
            try:
                db.add(inv)
                db.commit()
            except Exception:
                db.rollback()

    today_game_sales = sum(float(inv.game_service_fee or 0.0) for inv in paid_invoices)
    today_cafe_sales = sum(float(inv.orders_fee or 0.0) for inv in paid_invoices)
    invoices_total = sum(float(inv.taxable_base if (getattr(inv, "taxable_base", None) is not None and float(inv.taxable_base) > 0) else (float(inv.final_amount or 0.0) - float(getattr(inv, "tax_amount", 0.0) or 0.0))) for inv in paid_invoices)

    # Legacy checkouts fallback: only if no invoices exist at all and session is not cancelled
    checkouts_total = 0.0
    if not paid_invoices and db.query(Invoice).filter(Invoice.created_at >= today_start).count() == 0:
        today_checkouts = (
            db.query(Checkout)
            .join(GameSession, Checkout.session_id == GameSession.id)
            .filter(Checkout.created_at >= today_start, GameSession.status != "cancelled")
            .all()
        )
        if today_checkouts:
            today_game_sales += sum(float(c.game_fee or 0.0) for c in today_checkouts)
            today_cafe_sales += sum(float(c.orders_fee or 0.0) for c in today_checkouts)
            checkouts_total = sum(float(c.final_amount or 0.0) for c in today_checkouts)

    standalone_orders = (
        db.query(Order)
        .filter(
            Order.created_at >= today_start,
            Order.payment_status == "paid",
            Order.status != "cancelled",
            Order.session_id.is_(None),
            Order.table_id.is_(None)
        )
        .all()
    )
    standalone_orders_sum = sum(float(o.total_price or 0.0) for o in standalone_orders)
    today_cafe_sales += standalone_orders_sum

    # Total revenue strictly deducts any voided/cancelled invoices
    today_rev = float(invoices_total) + float(checkouts_total) + float(standalone_orders_sum)

    # Fetch boardgame team share coefficients from settings
    from app.services.billing_service import (
        get_boardgame_team_cafe_share_rate,
        get_boardgame_team_game_share_rate
    )
    cafe_share_rate = get_boardgame_team_cafe_share_rate(db)
    game_share_rate = get_boardgame_team_game_share_rate(db)

    # Separate boardgame cafe sales from non-boardgame cafe sales
    boardgame_cafe_sales = 0.0
    non_boardgame_cafe_sales = 0.0
    for inv in paid_invoices:
        if getattr(inv, "is_non_boardgame", False) or inv.session_id is None or (inv.notes and ("غیر بردگیم" in inv.notes or "non_boardgame" in inv.notes)):
            non_boardgame_cafe_sales += float(inv.orders_fee or 0.0)
        else:
            boardgame_cafe_sales += float(inv.orders_fee or 0.0)

    non_boardgame_cafe_sales += standalone_orders_sum

    # 15% cafe share strictly applies to boardgame tables! Non-boardgame cafe sales are excluded!
    boardgame_team_share = round((boardgame_cafe_sales * cafe_share_rate) + (today_game_sales * game_share_rate))
    non_boardgame_tables = db.query(CafeTable).filter(CafeTable.status.in_(["Non-boardgame", "غیر بردگیم"])).count()

    # Active/confirmed reservations for today (in Tehran GMT+03:30)
    from app.services.reservation_service import now_tehran_naive
    tehran_today = now_tehran_naive().date()
    today_reservations = (
        db.query(Reservation)
        .filter(
            Reservation.reservation_date == tehran_today,
            Reservation.status.in_(["Confirmed", "Active", "Pending"])
        )
        .count()
    )

    # Employees currently clocked in
    on_duty_employees = (
        db.query(EmployeeShift)
        .filter(EmployeeShift.end_time.is_(None))
        .count()
    )

    from app.services.cafe_mode_service import is_normal_cafe_mode
    normal_mode = is_normal_cafe_mode(db)
    is_salon = getattr(current_user, "role", None) == "salon"
    is_admin = getattr(current_user, "role", None) == "admin"
    eff_active_tables = non_boardgame_tables if normal_mode else active_tables
    eff_today_rev = today_cafe_sales if normal_mode else today_rev
    return DashboardStats(
        active_tables_count=eff_active_tables,
        available_tables_count=available_tables,
        total_tables_count=total_tables,
        active_game_sessions_count=0 if normal_mode else active_sessions,
        today_visits_count=total_today_visitors,
        today_club_members_count=club_members_today,
        today_guests_count=guests_today,
        today_revenue=0.0 if is_salon else eff_today_rev,
        today_cafe_sales=0.0 if is_salon else today_cafe_sales,
        today_game_sales=0.0 if (is_salon or normal_mode) else today_game_sales,
        boardgame_team_share=(float(boardgame_team_share) if (is_admin and not normal_mode) else 0.0),
        boardgame_team_cafe_share_rate=(cafe_share_rate if (is_admin and not normal_mode) else 0.0),
        boardgame_team_game_share_rate=(game_share_rate if (is_admin and not normal_mode) else 0.0),
        today_non_boardgame_cafe_sales=0.0 if is_salon else float(non_boardgame_cafe_sales),
        non_boardgame_tables_count=non_boardgame_tables,
        active_reservations_count=today_reservations,
        on_duty_employees_count=on_duty_employees
    )

@router.get("/customers", response_model=CustomerReports)
def get_customer_reports(
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    total_cust = db.query(Customer).count()
    club_members_count = db.query(Customer).filter(Customer.is_club_member == True).count()
    non_members_count = total_cust - club_members_count
    
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    new_cust = db.query(Customer).filter(Customer.registration_date >= thirty_days_ago).count()
    returning_cust = db.query(Customer).filter(Customer.total_visits > 1).count()

    # Membership distribution
    levels = db.query(MembershipLevel).all()
    distribution = []
    for lvl in levels:
        count = db.query(Customer).filter(Customer.membership_level_id == lvl.id, Customer.is_club_member == True).count()
        distribution.append({
            "name": lvl.name,
            "persian_name": lvl.persian_name,
            "count": count
        })

    return CustomerReports(
        total_customers=total_cust,
        total_club_members=club_members_count,
        total_guests=non_members_count,
        new_customers_30d=new_cust,
        returning_customers_count=returning_cust,
        membership_distribution=distribution
    )


def get_longest_player_presence_in_paid_invoices(session: GameSession) -> float:
    """
    Finds the maximum presence duration (in minutes) among all players
    in the paid, non-voided, non-deleted invoices belonging to this session.
    """
    paid_invoices = [
        inv for inv in session.invoices
        if not inv.is_deleted
        and not inv.is_voided
        and inv.status not in ["VOID", "CANCELLED"]
        and (inv.payment_status in ["paid", "PAID"] or inv.status in ["paid", "PAID"])
    ]
    if not paid_invoices:
        return 0.0

    longest_minutes = 0.0

    for inv in paid_invoices:
        found_item = False
        for it in inv.items:
            if it.item_type == "game_service":
                found_item = True
                dur = max(float(it.actual_minutes or 0.0), float(it.billable_minutes or 0.0))
                if it.participant:
                    p = it.participant
                    p_dur = max(float(p.actual_minutes or 0.0), float(p.billable_minutes or 0.0))
                    if p.join_time and p.leave_time:
                        time_diff = max(0.0, (p.leave_time - p.join_time).total_seconds() / 60.0)
                        p_dur = max(p_dur, time_diff)
                    dur = max(dur, p_dur)
                if dur > longest_minutes:
                    longest_minutes = dur

        if inv.participant:
            p = inv.participant
            p_dur = max(float(p.actual_minutes or 0.0), float(p.billable_minutes or 0.0))
            if p.join_time and p.leave_time:
                time_diff = max(0.0, (p.leave_time - p.join_time).total_seconds() / 60.0)
                p_dur = max(p_dur, time_diff)
            if p_dur > longest_minutes:
                longest_minutes = p_dur

        # Fallback if invoice was created without game_service items
        if not found_item and not inv.participant and session.participants:
            for p in session.participants:
                p_dur = max(float(p.actual_minutes or 0.0), float(p.billable_minutes or 0.0))
                if p.join_time and p.leave_time:
                    time_diff = max(0.0, (p.leave_time - p.join_time).total_seconds() / 60.0)
                    p_dur = max(p_dur, time_diff)
                if p_dur > longest_minutes:
                    longest_minutes = p_dur

    return longest_minutes


def get_effective_session_duration(session: GameSession, db: Optional[Session] = None) -> float:
    """
    Returns the table occupancy duration in minutes for a session.
    Rule: Table occupancy time must not be less than the longest presence of a player
    in the paid invoice related to that game's session. If less, set equal to that longest presence.
    """
    base_dur = float(session.duration_minutes or 0.0)
    if session.checkout:
        base_dur = max(base_dur, float(session.checkout.duration_minutes or 0.0))
    if base_dur <= 0.0 and session.start_time:
        ref_end = session.end_time or datetime.utcnow()
        base_dur = max(0.0, (ref_end - session.start_time).total_seconds() / 60.0)

    longest_player = get_longest_player_presence_in_paid_invoices(session)
    if longest_player > 0.0 and base_dur < longest_player:
        effective_dur = longest_player
    else:
        effective_dur = base_dur

    if db and effective_dur > (session.duration_minutes or 0.0):
        try:
            session.duration_minutes = round(effective_dur, 1)
            db.add(session)
        except Exception:
            pass

    return effective_dur


def get_valid_completed_sessions(
    db: Session,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None
) -> List[GameSession]:
    """
    Returns all valid completed game sessions, optionally filtered by date range.
    """
    # 1. Fetch all paid, active, non-voided invoices
    inv_query = db.query(Invoice).filter(
        Invoice.is_voided == False,
        Invoice.is_deleted == False,
        Invoice.status.notin_(["VOID", "CANCELLED"]),
        Invoice.payment_status.in_(["paid", "PAID"])
    )
    if start_date:
        inv_query = inv_query.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        inv_query = inv_query.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
    paid_invoices = inv_query.all()

    valid_sessions_map: Dict[int, GameSession] = {}
    healed_any = False

    for inv in paid_invoices:
        if inv.session_id:
            sess = inv.session or db.query(GameSession).filter(GameSession.id == inv.session_id).first()
            if sess:
                if sess.id not in valid_sessions_map:
                    if sess.status == "cancelled":
                        sess.status = "completed"
                        healed_any = True
                        try:
                            db.add(sess)
                        except Exception:
                            pass
                    for it in inv.items:
                        if it.item_type == "game_service" and it.participant_id:
                            p = it.participant or db.query(SessionParticipant).filter(SessionParticipant.id == it.participant_id).first()
                            if p and p.status == "cancelled":
                                p.status = "completed"
                                healed_any = True
                                try:
                                    db.add(p)
                                except Exception:
                                    pass
                    valid_sessions_map[sess.id] = sess

    sess_query = db.query(GameSession).filter(GameSession.status == "completed")
    if start_date:
        sess_query = sess_query.filter(GameSession.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        sess_query = sess_query.filter(GameSession.created_at <= datetime.combine(end_date, datetime.max.time()))
    completed_without_inv = sess_query.all()
    for sess in completed_without_inv:
        if sess.id not in valid_sessions_map:
            has_void = any(inv.is_voided or inv.status in ["VOID", "CANCELLED"] for inv in sess.invoices)
            if not has_void:
                valid_sessions_map[sess.id] = sess

    if healed_any:
        try:
            db.commit()
        except Exception:
            db.rollback()

    return list(valid_sessions_map.values())


@router.get("/boardgames", response_model=BoardgameReports)
def get_boardgame_reports(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    valid_sessions = get_valid_completed_sessions(db, start_date=start_date, end_date=end_date)

    bg_plays = {}
    bg_minutes = {}

    for s in valid_sessions:
        effective_dur = get_effective_session_duration(s, db=db)
        if s.segments:
            seg_durs = []
            for seg in s.segments:
                dur = max(0.0, ((seg.end_time or s.end_time or s.created_at) - seg.start_time).total_seconds() / 60.0)
                seg_durs.append(dur)
            
            total_seg_dur = sum(seg_durs)
            if total_seg_dur < effective_dur:
                if total_seg_dur > 0.0:
                    scale = effective_dur / total_seg_dur
                    seg_durs = [d * scale for d in seg_durs]
                else:
                    seg_durs = [effective_dur / len(s.segments)] * len(s.segments)
            
            for seg, dur in zip(s.segments, seg_durs):
                bg_plays[seg.boardgame_id] = bg_plays.get(seg.boardgame_id, 0) + 1
                bg_minutes[seg.boardgame_id] = bg_minutes.get(seg.boardgame_id, 0.0) + dur
        elif s.boardgame_id:
            bg_plays[s.boardgame_id] = bg_plays.get(s.boardgame_id, 0) + 1
            bg_minutes[s.boardgame_id] = bg_minutes.get(s.boardgame_id, 0.0) + effective_dur

    all_boardgames = db.query(Boardgame).all()
    game_stats = []
    for g in all_boardgames:
        plays = bg_plays.get(g.id, 0)
        mins = bg_minutes.get(g.id, 0.0)
        game_stats.append({
            "id": g.id,
            "persian_name": g.persian_name,
            "category": g.category,
            "times_played": plays,
            "play_hours": round(mins / 60.0, 1),
            "status": g.status
        })

    game_stats.sort(key=lambda x: (x["times_played"], x["play_hours"]), reverse=True)
    top_list = game_stats[:10]

    total_sessions_count = len(valid_sessions)
    total_minutes = sum(get_effective_session_duration(s, db=db) for s in valid_sessions)
    currently_in_use = db.query(Boardgame).filter(Boardgame.status == "In Use").count()

    return BoardgameReports(
        top_played_games=top_list,
        total_sessions=total_sessions_count,
        total_play_hours=round(float(total_minutes) / 60.0, 1),
        currently_in_use=currently_in_use
    )


@router.get("/boardgames/export/excel")
def export_boardgames_report_excel(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    valid_sessions = get_valid_completed_sessions(db, start_date=start_date, end_date=end_date)

    bg_plays = {}
    bg_minutes = {}

    for s in valid_sessions:
        effective_dur = get_effective_session_duration(s, db=db)
        if s.segments:
            seg_durs = []
            for seg in s.segments:
                dur = max(0.0, ((seg.end_time or s.end_time or s.created_at) - seg.start_time).total_seconds() / 60.0)
                seg_durs.append(dur)
            
            total_seg_dur = sum(seg_durs)
            if total_seg_dur < effective_dur:
                if total_seg_dur > 0.0:
                    scale = effective_dur / total_seg_dur
                    seg_durs = [d * scale for d in seg_durs]
                else:
                    seg_durs = [effective_dur / len(s.segments)] * len(s.segments)
            
            for seg, dur in zip(s.segments, seg_durs):
                bg_plays[seg.boardgame_id] = bg_plays.get(seg.boardgame_id, 0) + 1
                bg_minutes[seg.boardgame_id] = bg_minutes.get(seg.boardgame_id, 0.0) + dur
        elif s.boardgame_id:
            bg_plays[s.boardgame_id] = bg_plays.get(s.boardgame_id, 0) + 1
            bg_minutes[s.boardgame_id] = bg_minutes.get(s.boardgame_id, 0.0) + effective_dur

    all_boardgames = db.query(Boardgame).all()
    game_stats = []
    for g in all_boardgames:
        plays = bg_plays.get(g.id, 0)
        mins = bg_minutes.get(g.id, 0.0)
        game_stats.append({
            "id": g.id,
            "name": g.name,
            "persian_name": g.persian_name,
            "category": g.category,
            "times_played": plays,
            "play_hours": round(mins / 60.0, 1),
            "status": g.status
        })

    game_stats.sort(key=lambda x: (x["times_played"], x["play_hours"]), reverse=True)

    sessions_data = []
    for s in valid_sessions:
        dur_mins = round(get_effective_session_duration(s, db=db), 1)
        dur_hours = round(dur_mins / 60.0, 1)

        bg_name = ""
        if s.segments:
            seg_names = [seg.boardgame.persian_name or seg.boardgame.name for seg in s.segments if seg.boardgame]
            bg_name = "، ".join(seg_names) if seg_names else (s.boardgame.persian_name if s.boardgame else "—")
        elif s.boardgame:
            bg_name = s.boardgame.persian_name or s.boardgame.name
        else:
            bg_name = "—"

        t_num = f"میز {s.table.table_number}" if s.table else (f"میز {s.table_id}" if s.table_id else "—")
        start_str = s.start_time.strftime("%Y-%m-%d %H:%M") if s.start_time else "—"
        end_str = s.end_time.strftime("%Y-%m-%d %H:%M") if s.end_time else "—"

        sessions_data.append({
            "session_id": s.id,
            "boardgame_name": bg_name,
            "table_number": t_num,
            "players_count": s.number_of_players or (len(s.participants) if s.participants else 0),
            "start_time": start_str,
            "end_time": end_str,
            "duration_minutes": dur_mins,
            "duration_hours": dur_hours,
            "status": "تکمیل‌شده"
        })
    sessions_data.sort(key=lambda x: x["session_id"], reverse=True)

    excel_bytes = build_boardgames_report_excel(game_stats, sessions_data)
    filename = f"boardgames_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(excel_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("/tables", response_model=TableReports)
def get_table_reports(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    from app.services.cafe_mode_service import is_normal_cafe_mode
    normal_mode = is_normal_cafe_mode(db)

    total_tables = db.query(CafeTable).count() or 1
    if normal_mode:
        active_tables = db.query(CafeTable).filter(CafeTable.status.in_(["Non-boardgame", "غیر بردگیم", "Occupied"])).count()
    else:
        active_tables = db.query(CafeTable).filter(CafeTable.status == "Occupied").count()
    utilization = round((active_tables / total_tables) * 100, 1)

    tables = db.query(CafeTable).order_by(CafeTable.table_number).all()
    sessions_per_table = []

    if normal_mode:
        inv_q = db.query(Invoice).filter(
            Invoice.is_voided == False,
            Invoice.is_deleted == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"]),
            Invoice.table_id.isnot(None),
        )
        if start_date:
            inv_q = inv_q.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
        if end_date:
            inv_q = inv_q.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
        paid_invs = inv_q.all()
        total_cafe_rev_all = 0.0
        total_invs_all = 0
        for t in tables:
            t_invs = [inv for inv in paid_invs if inv.table_id == t.id]
            t_rev = sum(float(inv.orders_fee or 0.0) for inv in t_invs)
            total_cafe_rev_all += t_rev
            total_invs_all += len(t_invs)
            sessions_per_table.append({
                "table_number": t.table_number,
                "sessions_count": len(t_invs),
                "total_hours": 0.0,
                "total_revenue": round(t_rev, 2),
            })
        avg_bill = round(total_cafe_rev_all / total_invs_all, 0) if total_invs_all > 0 else 0.0
        return TableReports(
            overall_utilization_percentage=utilization,
            sessions_per_table=sessions_per_table,
            average_session_duration_minutes=float(avg_bill),
        )

    valid_sessions = get_valid_completed_sessions(db, start_date=start_date, end_date=end_date)

    for t in tables:
        valid_t_sessions = [
            s for s in valid_sessions
            if s.table_id == t.id or any(inv.table_id == t.id for inv in s.invoices if not inv.is_deleted and not inv.is_voided and inv.payment_status in ["paid", "PAID"])
        ]
        sess_count = len(valid_t_sessions)
        total_dur = sum(get_effective_session_duration(s, db=db) for s in valid_t_sessions)
        sessions_per_table.append({
            "table_number": t.table_number,
            "sessions_count": sess_count,
            "total_hours": round(float(total_dur) / 60.0, 1)
        })

    if valid_sessions:
        avg_duration = sum(get_effective_session_duration(s, db=db) for s in valid_sessions) / len(valid_sessions)
    else:
        avg_duration = 0.0

    return TableReports(
        overall_utilization_percentage=utilization,
        sessions_per_table=sessions_per_table,
        average_session_duration_minutes=round(float(avg_duration), 1)
    )


@router.get("/tables/export/excel")
def export_tables_report_excel(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    from app.services.cafe_mode_service import is_normal_cafe_mode
    normal_mode = is_normal_cafe_mode(db)
    tables = db.query(CafeTable).order_by(CafeTable.table_number).all()
    sessions_per_table = []
    detailed_table_sessions = []

    if normal_mode:
        inv_q = db.query(Invoice).filter(
            Invoice.is_voided == False,
            Invoice.is_deleted == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"]),
            Invoice.table_id.isnot(None),
        )
        if start_date:
            inv_q = inv_q.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
        if end_date:
            inv_q = inv_q.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
        paid_invs = inv_q.all()
        for t in tables:
            t_invs = [inv for inv in paid_invs if inv.table_id == t.id]
            t_rev = sum(float(inv.orders_fee or 0.0) for inv in t_invs)
            avg_rev = round(t_rev / len(t_invs), 0) if t_invs else 0.0
            sessions_per_table.append({
                "table_number": t.table_number,
                "capacity": t.capacity,
                "status": t.status,
                "sessions_count": len(t_invs),
                "total_revenue": round(t_rev, 2),
                "avg_revenue": avg_rev,
            })
            for inv in t_invs:
                detailed_table_sessions.append({
                    "table_number": t.table_number,
                    "invoice_id": inv.id,
                    "customer_name": (inv.customer.name if getattr(inv, "customer", None) else None) or "مهمان کافه",
                    "created_at": inv.created_at.strftime("%Y-%m-%d %H:%M") if inv.created_at else "—",
                    "cafe_revenue": round(float(inv.orders_fee or 0.0), 2),
                    "final_amount": round(float(inv.final_amount or 0.0), 2),
                })
        detailed_table_sessions.sort(key=lambda x: (x["table_number"], -x["invoice_id"]))
        excel_bytes = build_tables_report_excel(sessions_per_table, detailed_table_sessions, normal_cafe_mode=True, currency_mode=get_currency_mode(db))
        filename = f"cafe_tables_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.xlsx"
        return StreamingResponse(
            io.BytesIO(excel_bytes),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )

    valid_sessions = get_valid_completed_sessions(db, start_date=start_date, end_date=end_date)

    for t in tables:
        valid_t_sessions = [
            s for s in valid_sessions
            if s.table_id == t.id or any(inv.table_id == t.id for inv in s.invoices if not inv.is_deleted and not inv.is_voided and inv.payment_status in ["paid", "PAID"])
        ]
        sess_count = len(valid_t_sessions)
        total_dur = sum(get_effective_session_duration(s, db=db) for s in valid_t_sessions)
        avg_dur = round(total_dur / sess_count, 1) if sess_count > 0 else 0.0

        sessions_per_table.append({
            "table_number": t.table_number,
            "capacity": t.capacity,
            "status": t.status,
            "sessions_count": sess_count,
            "total_hours": round(float(total_dur) / 60.0, 1),
            "avg_session_minutes": avg_dur
        })

        for s in valid_t_sessions:
            dur_mins = round(get_effective_session_duration(s, db=db), 1)
            dur_hours = round(dur_mins / 60.0, 1)
            bg_name = s.boardgame.persian_name if s.boardgame else "—"
            if s.segments:
                seg_names = [seg.boardgame.persian_name for seg in s.segments if seg.boardgame and seg.boardgame.persian_name]
                if seg_names:
                    bg_name = "، ".join(seg_names)

            players_count = s.number_of_players or (len(s.participants) if s.participants else 0)
            if players_count == 0:
                paid_invs = [inv for inv in s.invoices if not inv.is_deleted and not inv.is_voided and inv.payment_status in ["paid", "PAID"]]
                for pinv in paid_invs:
                    gs_items = [it for it in pinv.items if it.item_type == "game_service" and it.participant_id]
                    if gs_items:
                        players_count = max(players_count, len(set(it.participant_id for it in gs_items)))

            detailed_table_sessions.append({
                "table_number": t.table_number,
                "session_id": s.id,
                "boardgame_name": bg_name,
                "players_count": players_count,
                "start_time": s.start_time.strftime("%Y-%m-%d %H:%M") if s.start_time else "—",
                "end_time": s.end_time.strftime("%Y-%m-%d %H:%M") if s.end_time else "—",
                "duration_minutes": dur_mins,
                "duration_hours": dur_hours
            })

    detailed_table_sessions.sort(key=lambda x: (x["table_number"], -x["session_id"]))

    excel_bytes = build_tables_report_excel(sessions_per_table, detailed_table_sessions, currency_mode=get_currency_mode(db))
    filename = f"tables_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(excel_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

def _compute_period_revenue(db: Session, start_dt: datetime, end_dt: datetime) -> dict:
    valid_invs = db.query(Invoice).filter(
        Invoice.created_at >= start_dt,
        Invoice.created_at <= end_dt,
        Invoice.is_voided == False,
        Invoice.is_deleted == False,
        Invoice.status.notin_(["VOID", "CANCELLED"]),
        Invoice.payment_status.in_(["paid", "PAID"])
    ).all()
    inv_rev = sum(float(inv.final_amount or 0.0) - float(getattr(inv, "tax_amount", 0.0) or 0.0) for inv in valid_invs)
    game_rev = sum(float(inv.game_service_fee or 0.0) for inv in valid_invs)
    cafe_inv_rev = sum(float(inv.orders_fee or 0.0) for inv in valid_invs)
    invoiced_oi_ids = {it.order_item_id for inv in valid_invs for it in (inv.items or []) if it.order_item_id}
    day_ords = db.query(Order).filter(
        Order.created_at >= start_dt,
        Order.created_at <= end_dt,
        Order.payment_status == "paid",
        Order.status != "cancelled",
        Order.session_id.is_(None)
    ).all()
    ord_rev = sum(
        float(o.total_price or 0.0)
        for o in day_ords
        if not any(it.id in invoiced_oi_ids for it in (o.items or []))
    )
    return {
        "revenue": round(float(inv_rev) + float(ord_rev), 2),
        "game_revenue": round(float(game_rev), 2),
        "cafe_revenue": round(float(cafe_inv_rev) + float(ord_rev), 2),
        "invoice_count": len(valid_invs),
    }


@router.get("/financial", response_model=FinancialReports)
def get_financial_reports(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    days: int = Query(7, ge=1, le=90),
    jalali_year: Optional[int] = Query(None, ge=1300, le=1500),
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    now = datetime.utcnow()
    cur_jy, _, _ = gregorian_to_jalali(now.year, now.month, now.day)
    target_jy = jalali_year or cur_jy

    from app.services.cafe_mode_service import is_normal_cafe_mode
    normal_mode = is_normal_cafe_mode(db)

    # Compute last 30 days once and slice for 7-day and requested `days`
    max_days = max(30, days)
    all_daily = []
    for i in range(max_days - 1, -1, -1):
        target_day = (now - timedelta(days=i)).date()
        start = datetime.combine(target_day, datetime.min.time())
        end = datetime.combine(target_day, datetime.max.time())
        rev_info = _compute_period_revenue(db, start, end)
        jy, jm, jd = gregorian_to_jalali(target_day.year, target_day.month, target_day.day)
        all_daily.append({
            "date": target_day.isoformat(),
            "jalali_date": f"{jy:04d}/{jm:02d}/{jd:02d}",
            "day_name": target_day.strftime("%A"),
            "revenue": rev_info["cafe_revenue"] if normal_mode else rev_info["revenue"],
            "invoice_count": rev_info["invoice_count"],
        })

    daily_revenue_7 = all_daily[-7:]
    daily_revenue_30 = all_daily[-30:]
    daily_revenue = all_daily[-days:]

    # 12-month Jalali income report for target_jy (always includes all 12 months including 0-income months)
    monthly_revenue_jalali = []
    for jm in range(1, 13):
        m_start, m_end = get_jalali_month_date_range(target_jy, jm)
        m_info = _compute_period_revenue(db, m_start, m_end)
        monthly_revenue_jalali.append({
            "month_number": jm,
            "month": JALALI_MONTH_NAMES[jm - 1],
            "jalali_year": target_jy,
            "revenue": m_info["cafe_revenue"] if normal_mode else m_info["revenue"],
            "game_revenue": 0.0 if normal_mode else m_info["game_revenue"],
            "cafe_revenue": m_info["cafe_revenue"],
            "invoice_count": m_info["invoice_count"],
        })

    # Available Jalali years from existing invoices + current year
    min_inv_dt = db.query(func.min(Invoice.created_at)).filter(Invoice.is_deleted == False).scalar()
    min_jy = gregorian_to_jalali(min_inv_dt.year, min_inv_dt.month, min_inv_dt.day)[0] if min_inv_dt else cur_jy
    start_yr = min(min_jy, cur_jy - 2, target_jy)
    end_yr = max(cur_jy, target_jy)
    available_jalali_years = list(range(end_yr, start_yr - 1, -1))

    gf_q = db.query(func.coalesce(func.sum(Invoice.game_service_fee), 0.0)).filter(
        Invoice.is_voided == False, Invoice.is_deleted == False,
        Invoice.status.notin_(["VOID", "CANCELLED"]), Invoice.payment_status.in_(["paid", "PAID"])
    )
    of_q = db.query(func.coalesce(func.sum(Invoice.orders_fee), 0.0)).filter(
        Invoice.is_voided == False, Invoice.is_deleted == False,
        Invoice.status.notin_(["VOID", "CANCELLED"]), Invoice.payment_status.in_(["paid", "PAID"])
    )
    so_q = db.query(func.coalesce(func.sum(Order.total_price), 0.0)).filter(
        Order.payment_status == "paid", Order.status != "cancelled",
        Order.session_id.is_(None), Order.table_id.is_(None)
    )
    if start_date:
        gf_q = gf_q.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
        of_q = of_q.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
        so_q = so_q.filter(Order.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        gf_q = gf_q.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
        of_q = of_q.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
        so_q = so_q.filter(Order.created_at <= datetime.combine(end_date, datetime.max.time()))

    game_fees_total = gf_q.scalar()
    orders_fees_total = of_q.scalar()
    standalone_orders_total = so_q.scalar()
    orders_fees_total = float(orders_fees_total or 0.0) + float(standalone_orders_total or 0.0)
    if normal_mode:
        game_fees_total = 0.0
        category_revenue = [
            {"category": "کافه و خوراکی", "revenue": float(orders_fees_total)}
        ]
    else:
        category_revenue = [
            {"category": "بازی‌های بردگیم", "revenue": float(game_fees_total)},
            {"category": "کافه و خوراکی", "revenue": float(orders_fees_total)}
        ]

    total_revenue_all = float(game_fees_total + orders_fees_total)
    
    # Requirement 1: Average spend per customer must be calculated from total sales and count of paying players from paid invoices
    fin_inv_q = db.query(Invoice).filter(
        Invoice.is_voided == False,
        Invoice.is_deleted == False,
        Invoice.status.notin_(["VOID", "CANCELLED"]),
        Invoice.payment_status.in_(["paid", "PAID"])
    )
    if start_date:
        fin_inv_q = fin_inv_q.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        fin_inv_q = fin_inv_q.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
    paid_invoices = fin_inv_q.all()

    total_sales_paid_invoices = sum(float(inv.taxable_base if (getattr(inv, "taxable_base", None) is not None and float(inv.taxable_base) > 0) else (float(inv.final_amount or 0.0) - float(getattr(inv, "tax_amount", 0.0) or 0.0))) for inv in paid_invoices)

    total_paying_players = 0
    for inv in paid_invoices:
        if inv.participant_id:
            total_paying_players += 1
        elif inv.items:
            game_service_items = [it for it in inv.items if it.item_type == "game_service" and it.participant_id]
            if game_service_items:
                total_paying_players += len(set(it.participant_id for it in game_service_items))
            elif inv.session and inv.session.number_of_players:
                total_paying_players += inv.session.number_of_players
            else:
                total_paying_players += 1
        elif inv.session and inv.session.number_of_players:
            total_paying_players += inv.session.number_of_players
        else:
            total_paying_players += 1

    if normal_mode:
        cafe_inv_count = len(paid_invoices)
        avg_spend = round(float(orders_fees_total) / cafe_inv_count, 2) if cafe_inv_count > 0 else 0.0
    elif total_paying_players > 0:
        avg_spend = round(total_sales_paid_invoices / total_paying_players, 2)
    else:
        avg_spend = 0.0

    return FinancialReports(
        daily_revenue_last_7_days=daily_revenue_7,
        daily_revenue_last_30_days=daily_revenue_30,
        daily_revenue=daily_revenue,
        selected_days=days,
        monthly_revenue_last_6_months=[
            {"month": m["month"], "revenue": m["revenue"]}
            for m in monthly_revenue_jalali
        ],
        monthly_revenue_jalali=monthly_revenue_jalali,
        selected_jalali_year=target_jy,
        available_jalali_years=available_jalali_years,
        revenue_by_category=category_revenue,
        average_spend_per_customer=avg_spend
    )


@router.get("/cafe-items", response_model=PopularCafeReports)
def get_popular_cafe_reports(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    """
    Extracts popular cafe items strictly from confirmed/paid invoices (excluding deleted and voided invoices),
    optionally filtered by date range.
    """
    cafe_inv_q = db.query(Invoice).filter(
        Invoice.is_deleted == False,
        Invoice.is_voided == False,
        Invoice.status.notin_(["VOID", "CANCELLED"]),
        or_(
            Invoice.payment_status.in_(["paid", "PAID"]),
            Invoice.status.in_(["paid", "PAID"])
        )
    )
    if start_date:
        cafe_inv_q = cafe_inv_q.filter(Invoice.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        cafe_inv_q = cafe_inv_q.filter(Invoice.created_at <= datetime.combine(end_date, datetime.max.time()))
    valid_invoices = cafe_inv_q.all()

    all_products = {p.id: p for p in db.query(Product).all()}
    item_stats = {}

    total_cafe_revenue = 0.0
    total_items_sold = 0.0

    for inv in valid_invoices:
        has_product_items = False
        for it in inv.items:
            if it.item_type == "product" or it.product_id is not None:
                has_product_items = True
                qty = float(it.quantity or 1.0)
                tot_p = float(it.total_price or 0.0)

                prod = all_products.get(it.product_id)
                raw_title = (it.title or "").strip()
                import re
                clean_title = re.sub(r"\s*[\(（]\s*\d+\s*عدد\s*[\)）]\s*$", "", raw_title).strip()
                if prod:
                    clean_title = prod.persian_name or prod.name or clean_title
                key = f"prod_{prod.id}" if prod else f"title_{clean_title.lower()}"

                cat = prod.category if prod else "سایر"
                cur_price = prod.price if prod else (tot_p / qty if qty > 0 else 0.0)
                is_avail = prod.is_available if prod else True
                prod_id = prod.id if prod else it.product_id

                if key not in item_stats:
                    item_stats[key] = {
                        "id": prod_id,
                        "title": clean_title,
                        "category": cat,
                        "quantity": 0.0,
                        "revenue": 0.0,
                        "price": cur_price,
                        "is_available": is_avail
                    }
                item_stats[key]["quantity"] += qty
                item_stats[key]["revenue"] += tot_p
                total_cafe_revenue += tot_p
                total_items_sold += qty

        if not has_product_items and (inv.orders_fee or 0.0) > 0 and inv.session_id:
            sess_orders = db.query(Order).filter(
                Order.session_id == inv.session_id,
                Order.status != "cancelled"
            ).all()
            for ord_obj in sess_orders:
                for oi in ord_obj.items:
                    qty = float(oi.quantity or 1.0)
                    tot_p = float(oi.total_price or 0.0)
                    prod = all_products.get(oi.product_id)
                    title = prod.persian_name if prod else (prod.name if prod else f"آیتم #{oi.product_id}")
                    key = title.strip().lower()
                    cat = prod.category if prod else "سایر"
                    cur_price = prod.price if prod else (tot_p / qty if qty > 0 else 0.0)
                    is_avail = prod.is_available if prod else True

                    if key not in item_stats:
                        item_stats[key] = {
                            "id": oi.product_id,
                            "title": title,
                            "category": cat,
                            "quantity": 0.0,
                            "revenue": 0.0,
                            "price": cur_price,
                            "is_available": is_avail
                        }
                    item_stats[key]["quantity"] += qty
                    item_stats[key]["revenue"] += tot_p
                    total_cafe_revenue += tot_p
                    total_items_sold += qty

    items_list = list(item_stats.values())
    cat_breakdown = {}
    for item in items_list:
        pct = round((item["revenue"] / total_cafe_revenue * 100.0), 1) if total_cafe_revenue > 0 else 0.0
        item["percentage_of_cafe_sales"] = pct
        item["revenue"] = round(item["revenue"], 2)
        item["quantity"] = int(item["quantity"]) if item["quantity"].is_integer() else round(item["quantity"], 1)

        c_name = item["category"] or "سایر"
        if c_name not in cat_breakdown:
            cat_breakdown[c_name] = {"category": c_name, "quantity": 0, "revenue": 0.0}
        cat_breakdown[c_name]["quantity"] += item["quantity"]
        cat_breakdown[c_name]["revenue"] += item["revenue"]

    items_list.sort(key=lambda x: (x["quantity"], x["revenue"]), reverse=True)
    categories_list = sorted(list(cat_breakdown.values()), key=lambda x: x["revenue"], reverse=True)
    for c in categories_list:
        c["percentage"] = round((c["revenue"] / total_cafe_revenue * 100.0), 1) if total_cafe_revenue > 0 else 0.0

    return {
        "top_selling_items": items_list,
        "total_items_sold": total_items_sold,
        "total_cafe_revenue": round(total_cafe_revenue, 2),
        "total_distinct_items": len(items_list),
        "top_categories": categories_list
    }



@router.get("/cafe-items/export/excel")
def export_popular_cafe_reports_excel(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    data = get_popular_cafe_reports(start_date=start_date, end_date=end_date, db=db, manager=manager)
    items_list = data["top_selling_items"]
    categories_list = data["top_categories"]

    excel_bytes = build_popular_cafe_items_excel(items_list, categories_list, currency_mode=get_currency_mode(db))
    filename = f"popular_cafe_items_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        io.BytesIO(excel_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
