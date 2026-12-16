"""Dashboard aggregation service.

Computes the dashboard payload from a small, fixed number of SQL aggregate
queries instead of loading every paid invoice as an ORM object and walking its
relationships in Python.

The handler used to be a writer: it "healed" cancelled sessions/participants and
re-synced invoice game-service fees with per-invoice commits on every poll. That
self-healing now lives in :mod:`app.services.maintenance_service`
(``reconcile_dashboard_state``) and runs only from the admin maintenance
endpoint, so polling the dashboard is side-effect free.

A short-lived result cache (default 5s) deduplicates the simultaneous polls from
multiple tablets. Cache entries are keyed by role / cafe-mode / day and validated
against a cheap row-count fingerprint, so a database reset or a burst of new
records invalidates them immediately.
"""
import threading
import time
from datetime import datetime
from typing import Dict, Tuple

from sqlalchemy import and_, case, func, select, union
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.customer import Customer, CustomerVisit
from app.models.employee import EmployeeShift
from app.models.invoice import Invoice, InvoiceItem
from app.models.order import Order
from app.models.reservation import Reservation
from app.models.session import Checkout, GameSession, SessionParticipant
from app.models.setting import AppSetting
from app.models.table import CafeTable
from app.schemas.report import DashboardStats
from app.core.time_utils import now_utc_naive, tehran_date_of, tehran_day_start_utc_naive

_EPOCH = datetime(1970, 1, 1)

_cache: Dict[Tuple, Tuple[tuple, float, DashboardStats]] = {}
_cache_lock = threading.Lock()


def clear_dashboard_cache() -> None:
    """Drop all cached dashboard payloads (used on settings changes / tests)."""
    with _cache_lock:
        _cache.clear()


def _paid_invoice_filter(today_start: datetime):
    return and_(
        Invoice.created_at >= today_start,
        Invoice.is_voided == False,  # noqa: E712
        Invoice.is_deleted == False,  # noqa: E712
        Invoice.status.notin_(["VOID", "CANCELLED"]),
        Invoice.payment_status.in_(["paid", "PAID"]),
    )


def _read_settings(db: Session) -> Tuple[bool, float, float]:
    """Load every dashboard setting in one query."""
    keys = [
        "normal_cafe_mode",
        "boardgame_team_cafe_share_rate",
        "cafe_share_rate",
        "boardgame_team_game_share_rate",
        "game_share_rate",
    ]
    values = dict(
        db.execute(select(AppSetting.key, AppSetting.value).where(AppSetting.key.in_(keys))).all()
    )
    normal_mode = str(values.get("normal_cafe_mode") or "").strip().lower() in ("true", "1", "yes", "on")

    def _rate(primary: str, fallback: str, default: float) -> float:
        for key in (primary, fallback):
            raw = values.get(key)
            if raw:
                try:
                    return float(raw)
                except (TypeError, ValueError):
                    pass
        return default

    cafe_share = _rate("boardgame_team_cafe_share_rate", "cafe_share_rate", 0.15)
    game_share = _rate("boardgame_team_game_share_rate", "game_share_rate", 0.80)
    return normal_mode, cafe_share, game_share


def _fingerprint(db: Session) -> tuple:
    """Cheap row-count/watermark snapshot used to validate cached results."""
    stmt = select(
        select(func.count(Invoice.id)).scalar_subquery(),
        select(func.coalesce(func.max(Invoice.updated_at), _EPOCH)).scalar_subquery(),
        select(func.count(Order.id)).scalar_subquery(),
        select(func.coalesce(func.max(Order.created_at), _EPOCH)).scalar_subquery(),
        select(func.count(SessionParticipant.id)).scalar_subquery(),
        select(func.coalesce(func.max(SessionParticipant.leave_time), _EPOCH)).scalar_subquery(),
        select(func.count(GameSession.id)).scalar_subquery(),
        select(func.count(CafeTable.id)).scalar_subquery(),
        select(func.count(CafeTable.id)).where(CafeTable.is_real.is_(True)).scalar_subquery(),
        select(func.count(Reservation.id)).scalar_subquery(),
    )
    return tuple(db.execute(stmt).one())


def _table_counts(db: Session) -> Tuple[int, int, int, int]:
    row = db.execute(
        select(
            func.count(CafeTable.id),
            func.coalesce(func.sum(case((CafeTable.status == "Occupied", 1), else_=0)), 0),
            func.coalesce(func.sum(case((CafeTable.status == "Available", 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((CafeTable.status.in_(["Non-boardgame", "غیر بردگیم"]), 1), else_=0)), 0
            ),
        ).where(CafeTable.is_real.is_(True))
    ).one()
    return int(row[0]), int(row[1]), int(row[2]), int(row[3])


def _scalar_counts(db: Session, today_start: datetime, tehran_today) -> Tuple[int, int, int, int, int]:
    """Active sessions, invoices today, reservations today, on-duty staff, visits."""
    stmt = select(
        select(func.count(GameSession.id)).where(GameSession.status == "active").scalar_subquery(),
        select(func.count(Invoice.id)).where(Invoice.created_at >= today_start).scalar_subquery(),
        select(func.count(Reservation.id))
        .where(
            Reservation.reservation_date == tehran_today,
            Reservation.status.in_(["Confirmed", "Active", "Pending"]),
        )
        .scalar_subquery(),
        select(func.count(EmployeeShift.id)).where(EmployeeShift.end_time.is_(None)).scalar_subquery(),
        select(func.count(CustomerVisit.id)).where(CustomerVisit.arrival_time >= today_start).scalar_subquery(),
    )
    row = db.execute(stmt).one()
    return tuple(int(v or 0) for v in row)  # type: ignore[return-value]


def _invoice_totals(db: Session, today_start: datetime) -> Dict[str, float]:
    """Revenue / sales aggregates for today's paid invoices in one query."""
    paid = _paid_invoice_filter(today_start)

    item_sums = (
        select(
            InvoiceItem.invoice_id.label("invoice_id"),
            func.sum(InvoiceItem.total_price).label("game_item_sum"),
        )
        .where(InvoiceItem.item_type == "game_service")
        .group_by(InvoiceItem.invoice_id)
        .subquery()
    )
    game_item_sum = func.coalesce(item_sums.c.game_item_sum, 0.0)
    # Invoices whose stored game_service_fee lags behind the sum of their
    # game_service items (previously "healed" with a commit on every poll).
    diff = case((game_item_sum > Invoice.game_service_fee, game_item_sum - Invoice.game_service_fee), else_=0.0)
    eff_game_fee = Invoice.game_service_fee + diff
    eff_final = Invoice.final_amount + diff
    # Single persisted source of truth. The same predicate filters both the
    # café-share base and the game-share base so an edited invoice can never
    # contribute to one component but not the other.
    non_boardgame = Invoice.is_non_boardgame.is_(True)
    stmt = (
        select(
            func.coalesce(func.sum(case((non_boardgame, 0.0), else_=eff_game_fee)), 0.0),
            func.coalesce(func.sum(Invoice.orders_fee), 0.0),
            func.coalesce(
                func.sum(
                    case(
                        (Invoice.taxable_base > 0.0, Invoice.taxable_base),
                        else_=eff_final - Invoice.tax_amount,
                    )
                ),
                0.0,
            ),
            func.coalesce(func.sum(case((non_boardgame, Invoice.orders_fee), else_=0.0)), 0.0),
            func.count(Invoice.id),
        )
        .select_from(Invoice)
        .outerjoin(item_sums, item_sums.c.invoice_id == Invoice.id)
        .where(paid)
    )
    row = db.execute(stmt).one()
    return {
        "game_sales": float(row[0] or 0.0),
        "cafe_sales": float(row[1] or 0.0),
        "invoices_total": float(row[2] or 0.0),
        "non_boardgame_cafe_sales": float(row[3] or 0.0),
        "invoice_count": int(row[4] or 0),
    }


def _visitor_counts(db: Session, today_start: datetime) -> Tuple[int, int]:
    """Distinct club members and guests counted from today's paid invoices."""
    paid = _paid_invoice_filter(today_start)
    paid_invoice_ids = select(Invoice.id).where(paid)
    paid_session_ids = select(Invoice.session_id).where(
        paid,
        Invoice.session_id.isnot(None),
        Invoice.is_non_boardgame.is_(False),
    )

    participants_from_items = select(InvoiceItem.participant_id).where(
        InvoiceItem.invoice_id.in_(paid_invoice_ids),
        InvoiceItem.item_type == "game_service",
        InvoiceItem.participant_id.isnot(None),
    )
    participants_from_sessions = select(SessionParticipant.id).where(
        SessionParticipant.session_id.in_(paid_session_ids),
        SessionParticipant.status != "cancelled",
    )
    invoice_participants = select(Invoice.participant_id).where(
        paid, Invoice.participant_id.isnot(None)
    )
    active_participants = (
        select(SessionParticipant.id)
        .join(GameSession, SessionParticipant.session_id == GameSession.id)
        .where(
            GameSession.status == "active",
            SessionParticipant.status != "cancelled",
            SessionParticipant.join_time >= today_start,
        )
    )

    participant_ids = [row[0] for row in db.execute(
        union(participants_from_items, participants_from_sessions, invoice_participants, active_participants)
    ).all()]

    members = 0
    guests = 0
    existing_ids = set()
    if participant_ids:
        rows = db.execute(
            select(SessionParticipant.id, SessionParticipant.customer_id, Customer.is_club_member)
            .outerjoin(Customer, SessionParticipant.customer_id == Customer.id)
            .where(SessionParticipant.id.in_(participant_ids))
        ).all()
        for pid, customer_id, is_club_member in rows:
            existing_ids.add(pid)
            if customer_id is not None and bool(is_club_member):
                members += 1
            else:
                guests += 1

    # Referenced participant ids whose row no longer exists count as guests.
    guests += len(set(participant_ids) - existing_ids)

    # Invoices with no session, no participant and no game-service items are
    # standalone café visits.
    phantom_guests = db.execute(
        select(func.count(Invoice.id)).where(
            paid,
            Invoice.session_id.is_(None),
            Invoice.participant_id.is_(None),
            ~Invoice.items.any(InvoiceItem.item_type == "game_service"),
        )
    ).scalar()
    guests += int(phantom_guests or 0)

    return members, guests


def _standalone_orders_total(db: Session, today_start: datetime) -> float:
    total = db.execute(
        select(func.coalesce(func.sum(Order.total_price), 0.0)).where(
            Order.created_at >= today_start,
            Order.payment_status == "paid",
            Order.status != "cancelled",
            Order.session_id.is_(None),
            Order.table_id.is_(None),
        )
    ).scalar()
    return float(total or 0.0)


def _legacy_checkout_totals(db: Session, today_start: datetime) -> Tuple[float, float, float]:
    row = db.execute(
        select(
            func.coalesce(func.sum(Checkout.game_fee), 0.0),
            func.coalesce(func.sum(Checkout.orders_fee), 0.0),
            func.coalesce(func.sum(Checkout.final_amount), 0.0),
        )
        .select_from(Checkout)
        .join(GameSession, Checkout.session_id == GameSession.id)
        .where(Checkout.created_at >= today_start, GameSession.status != "cancelled")
    ).one()
    return float(row[0] or 0.0), float(row[1] or 0.0), float(row[2] or 0.0)


def compute_dashboard_stats(db: Session, current_user) -> DashboardStats:
    now = now_utc_naive()
    # Business day boundaries are Tehran midnight, stored as naive UTC.
    today_start = tehran_day_start_utc_naive(now)
    tehran_today = tehran_date_of(now)

    role = getattr(current_user, "role", None)
    is_salon = role == "salon"
    is_admin = role == "admin"

    normal_mode, cafe_share_rate, game_share_rate = _read_settings(db)

    cache_key = (role, normal_mode, today_start.isoformat())
    ttl = float(getattr(settings, "DASHBOARD_CACHE_TTL_SECONDS", 5.0) or 0.0)
    fingerprint = _fingerprint(db) if ttl > 0 else None
    if ttl > 0:
        with _cache_lock:
            cached = _cache.get(cache_key)
        if cached and cached[0] == fingerprint and cached[1] > time.monotonic():
            return cached[2].model_copy(deep=True)

    total_tables, active_tables, available_tables, non_boardgame_tables = _table_counts(db)
    (
        active_sessions,
        today_invoice_count,
        today_reservations,
        on_duty_employees,
        standalone_visits,
    ) = _scalar_counts(db, today_start, tehran_today)

    totals = _invoice_totals(db, today_start)
    today_game_sales = totals["game_sales"]
    today_cafe_sales = totals["cafe_sales"]
    invoices_total = totals["invoices_total"]
    non_boardgame_cafe_sales = totals["non_boardgame_cafe_sales"]
    boardgame_cafe_sales = today_cafe_sales - non_boardgame_cafe_sales

    checkouts_total = 0.0
    if totals["invoice_count"] == 0 and today_invoice_count == 0:
        game_fee, orders_fee, checkouts_total = _legacy_checkout_totals(db, today_start)
        today_game_sales += game_fee
        today_cafe_sales += orders_fee

    standalone_orders_sum = _standalone_orders_total(db, today_start)
    today_cafe_sales += standalone_orders_sum
    non_boardgame_cafe_sales += standalone_orders_sum

    today_rev = invoices_total + checkouts_total + standalone_orders_sum
    boardgame_team_share = round(
        (boardgame_cafe_sales * cafe_share_rate) + (today_game_sales * game_share_rate)
    )

    club_members_today, guests_today = _visitor_counts(db, today_start)
    total_today_visitors = club_members_today + guests_today
    if total_today_visitors == 0 and standalone_visits > 0:
        total_today_visitors = standalone_visits
        club_members_today = standalone_visits

    eff_active_tables = non_boardgame_tables if normal_mode else active_tables
    eff_today_rev = today_cafe_sales if normal_mode else today_rev
    stats = DashboardStats(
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
        on_duty_employees_count=on_duty_employees,
    )

    if ttl > 0:
        with _cache_lock:
            _cache[cache_key] = (fingerprint, time.monotonic() + ttl, stats.model_copy(deep=True))
    return stats
