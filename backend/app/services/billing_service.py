import math
from datetime import datetime
from typing import Optional, Tuple, Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.setting import AppSetting
from app.models.customer import Customer, CustomerPointsTransaction, CustomerVisit, MembershipLevel
from app.models.invoice import Invoice, InvoiceItem
from app.core.config import settings, DEFAULT_POINTS_AWARD_RATE

def get_game_service_hourly_price(db: Session) -> float:
    for key in ["game_service_hourly_price_per_person", "hourly_rate_per_person", "non_member_hourly_rate"]:
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row and row.value:
            try:
                return float(row.value)
            except ValueError:
                pass
    return float(getattr(settings, "DEFAULT_HOURLY_RATE_PER_PERSON", 80000.0))


def get_currency_mode(db: Session) -> str:
    """
    Returns the active UI currency unit for displaying/entering money values.
    The database always stores Toman; this only controls how the front-end
    formats (and parses) amounts. Returns "toman" or "rial".
    """
    row = db.query(AppSetting).filter(AppSetting.key == "currency_mode").first()
    if row and row.value:
        val = str(row.value).strip().lower()
        if val in ("rial", "toman"):
            return val
    return str(getattr(settings, "DEFAULT_CURRENCY_MODE", "toman") or "toman").strip().lower()

def get_member_hourly_rate(db: Session) -> float:
    row = db.query(AppSetting).filter(AppSetting.key == "member_hourly_rate").first()
    if row and row.value:
        try:
            return float(row.value)
        except ValueError:
            pass
    return get_game_service_hourly_price(db)

def get_non_member_hourly_rate(db: Session) -> float:
    row = db.query(AppSetting).filter(AppSetting.key == "non_member_hourly_rate").first()
    if row and row.value:
        try:
            return float(row.value)
        except ValueError:
            pass
    return get_game_service_hourly_price(db)

def get_membership_discount_percent(db: Session) -> float:
    row = db.query(AppSetting).filter(AppSetting.key == "membership_discount_percent").first()
    if row and row.value:
        try:
            return max(0.0, min(100.0, float(row.value)))
        except ValueError:
            pass
    return 0.0

def calculate_single_player_entry(
    duration: float,
    duration_unit: str,
    hourly_rate: float,
    discount_type: str = "percent",
    discount: float = 0.0
) -> Dict[str, float]:
    dur_val = max(0.0, float(duration or 0.0))
    if duration_unit == "hours":
        duration_minutes = round(dur_val * 60.0, 2)
        duration_hours = dur_val
    else:
        duration_minutes = dur_val
        duration_hours = dur_val / 60.0

    rate_val = max(0.0, float(hourly_rate or 0.0))
    gross_amount = round(duration_hours * rate_val)
    disc_val = max(0.0, float(discount or 0.0))
    if discount_type == "percent":
        disc_pct = min(100.0, disc_val)
        discount_amount = round(gross_amount * (disc_pct / 100.0))
    else:
        discount_amount = round(disc_val)

    final_amount = float(max(0, gross_amount - discount_amount))
    return {
        "duration_minutes": float(duration_minutes),
        "duration_hours": float(duration_hours),
        "gross_amount": float(gross_amount),
        "discount_amount": float(discount_amount),
        "final_amount": final_amount,
    }

def get_billing_interval_minutes(db: Session) -> int:
    for key in ["billing_interval_minutes", "rounding_minutes"]:
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row and row.value:
            try:
                return int(row.value)
            except ValueError:
                pass
    return 30

def get_points_award_rate(db: Session) -> float:
    row = db.query(AppSetting).filter(AppSetting.key == "points_award_rate").first()
    if row and row.value:
        try:
            return float(row.value)
        except ValueError:
            pass
    return float(getattr(settings, "POINTS_AWARD_RATE", DEFAULT_POINTS_AWARD_RATE))

def get_boardgame_team_cafe_share_rate(db: Session) -> float:
    for key in ["boardgame_team_cafe_share_rate", "cafe_share_rate"]:
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row and row.value:
            try:
                return float(row.value)
            except ValueError:
                pass
    return 0.15

def get_boardgame_team_game_share_rate(db: Session) -> float:
    for key in ["boardgame_team_game_share_rate", "game_share_rate"]:
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row and row.value:
            try:
                return float(row.value)
            except ValueError:
                pass
    return 0.80

def get_max_billable_hours(db: Session) -> Optional[float]:
    for key in ["max_billable_hours_per_person", "max_game_service_hours", "max_game_hours_cap"]:
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row and row.value:
            try:
                val = float(row.value)
                if val > 0:
                    return val
            except ValueError:
                pass
    return None

def get_billing_grace_period_minutes(db: Session) -> int:
    for key in ["billing_grace_period_minutes", "grace_period_minutes"]:
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row and row.value:
            try:
                val = int(float(row.value))
                if val >= 0:
                    return val
            except ValueError:
                pass
    return 0


def load_billing_config(db: Session) -> Dict[str, Any]:
    """Load every billing setting the visual table payload needs in ONE query.

    The individual ``get_*`` helpers above each issue their own query (and the
    grace-period helper was being called once per participant). This loader
    resolves the same values from a single ``app_settings`` ``IN`` query so the
    hot ``/tables/visual`` handler can compute billing in memory.
    """
    keys = [
        "billing_interval_minutes",
        "rounding_minutes",
        "game_service_hourly_price_per_person",
        "hourly_rate_per_person",
        "non_member_hourly_rate",
        "max_billable_hours_per_person",
        "max_game_service_hours",
        "max_game_hours_cap",
        "billing_grace_period_minutes",
        "grace_period_minutes",
    ]
    rows = db.query(AppSetting).filter(AppSetting.key.in_(keys)).all()
    values = {r.key: r.value for r in rows if r.value not in (None, "")}

    interval_minutes = 30
    for key in ("billing_interval_minutes", "rounding_minutes"):
        if key in values:
            try:
                interval_minutes = int(values[key])
                break
            except (ValueError, TypeError):
                pass

    hourly_rate = float(getattr(settings, "DEFAULT_HOURLY_RATE_PER_PERSON", 80000.0))
    for key in ("game_service_hourly_price_per_person", "hourly_rate_per_person", "non_member_hourly_rate"):
        if key in values:
            try:
                hourly_rate = float(values[key])
                break
            except (ValueError, TypeError):
                pass

    max_hours: Optional[float] = None
    for key in ("max_billable_hours_per_person", "max_game_service_hours", "max_game_hours_cap"):
        if key in values:
            try:
                val = float(values[key])
                if val > 0:
                    max_hours = val
                    break
            except (ValueError, TypeError):
                pass

    grace_minutes = 0
    for key in ("billing_grace_period_minutes", "grace_period_minutes"):
        if key in values:
            try:
                val = int(float(values[key]))
                if val >= 0:
                    grace_minutes = val
                    break
            except (ValueError, TypeError):
                pass

    return {
        "interval_minutes": interval_minutes,
        "hourly_rate": hourly_rate,
        "max_hours": max_hours,
        "grace_minutes": grace_minutes,
    }

def get_tax_settings(db: Session) -> Tuple[bool, float, str]:
    enabled_row = db.query(AppSetting).filter(AppSetting.key == "tax_enabled").first()
    rate_row = db.query(AppSetting).filter(AppSetting.key.in_(["tax_percent", "tax_rate"])).first()
    label_row = db.query(AppSetting).filter(AppSetting.key == "tax_label").first()

    enabled = (enabled_row.value.strip().lower() in ("true", "1", "yes", "t")) if (enabled_row and enabled_row.value) else False
    rate = 0.0
    if rate_row and rate_row.value:
        try:
            rate = max(0.0, min(100.0, float(rate_row.value)))
        except ValueError:
            rate = 0.0
    label = (label_row.value.strip() if label_row and label_row.value else "") or "مالیات ارزش افزوده"
    return enabled, rate, label

def calculate_billable_minutes(actual_minutes: float, interval_minutes: int = 30, grace_minutes: int = 0) -> float:
    if actual_minutes <= 0:
        return 0.0
    step = float(interval_minutes) if interval_minutes > 0 else 30.0
    grace = float(grace_minutes) if grace_minutes > 0 else 0.0

    lower_boundary = math.floor(actual_minutes / step) * step
    remainder = actual_minutes - lower_boundary

    if remainder == 0:
        billable_minutes = float(actual_minutes)
    elif lower_boundary > 0 and remainder <= grace:
        billable_minutes = float(lower_boundary)
    else:
        billable_minutes = float((math.floor(actual_minutes / step) + 1) * step)

    if billable_minutes == 0:
        billable_minutes = float(step)

    return billable_minutes

def calculate_participant_cost(
    actual_minutes: float,
    hourly_rate: float,
    interval_minutes: int = 30,
    grace_minutes: int = 0,
    max_hours: Optional[float] = None
) -> Tuple[float, float, float]:
    billable_minutes = calculate_billable_minutes(actual_minutes, interval_minutes, grace_minutes)
    if max_hours is not None and max_hours > 0:
        max_minutes = float(max_hours) * 60.0
        if billable_minutes > max_minutes:
            billable_minutes = max_minutes
    billable_hours = billable_minutes / 60.0
    cost = round(billable_hours * hourly_rate)
    return billable_minutes, billable_hours, float(cost)

def format_duration_persian(minutes: float) -> str:
    total_min = int(round(minutes))
    hours = total_min // 60
    mins = total_min % 60
    if hours > 0 and mins > 0:
        return f"{hours} ساعت و {mins} دقیقه"
    elif hours > 0:
        return f"{hours} ساعت"
    else:
        return f"{mins} دقیقه"

def distribute_loyalty_points(
    total_points: int,
    registered_customer_ids: List[int],
    db: Optional[Session] = None
) -> Dict[int, int]:
    if not registered_customer_ids or total_points <= 0:
        return {}

    # Filter to only Club Members if db is provided
    eligible_ids = []
    for cid in set(registered_customer_ids):
        if db:
            c = db.query(Customer).filter(Customer.id == cid).first()
            if c and getattr(c, 'is_club_member', True):
                eligible_ids.append(cid)
        else:
            eligible_ids.append(cid)

    if not eligible_ids:
        return {}

    sorted_ids = sorted(eligible_ids)
    count = len(sorted_ids)
    base_points = total_points // count
    remainder = total_points % count

    distribution: Dict[int, int] = {}
    for idx, cid in enumerate(sorted_ids):
        pts = base_points + (1 if idx < remainder else 0)
        distribution[cid] = pts

    return distribution

def recalculate_customer_stats(db: Session, customer_id: int) -> None:
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        return

    from app.models.session import SessionParticipant, GameSession
    from app.models.order import Order, OrderItem

    # 1. Total Visits from valid visits / sessions
    # Sessions with paid invoices are valid even if session.status was marked cancelled by deleting an extra invoice
    all_customer_participants = db.query(SessionParticipant).filter(
        SessionParticipant.customer_id == customer_id
    ).all()

    valid_participations = []
    for p in all_customer_participants:
        sess = p.session
        if not sess:
            continue
        has_paid_inv = any(
            not inv.is_deleted and not inv.is_voided and inv.status not in ["VOID", "CANCELLED"] and inv.payment_status in ["paid", "PAID"]
            for inv in sess.invoices
        )
        if (sess.status != "cancelled" and p.status != "cancelled") or has_paid_inv:
            valid_participations.append(p)

    valid_session_ids = set(p.session_id for p in valid_participations if p.session_id)
    standalone_visits = db.query(CustomerVisit).filter(
        CustomerVisit.customer_id == customer_id
    ).count()

    customer.total_visits = len(valid_session_ids) + int(standalone_visits)

    # 2. Total Game Hours from valid participations
    total_actual_minutes = sum(float(p.actual_minutes or 0.0) for p in valid_participations)
    customer.total_game_hours = round(total_actual_minutes / 60.0, 2)

    # 3. Total Spending:
    # فرمول مشخص‌شده: سهم ورودی + آیتم سفارش داده شخصی + (آیتم‌های جمعی \ تعداد بازیکنان میز)
    participants = valid_participations

    total_spending_accumulated = 0.0

    for p in participants:
        sess = p.session
        if not sess:
            continue

        # Check if the invoice for this session or participant was voided/cancelled
        part_inv = db.query(Invoice).filter(
            Invoice.participant_id == p.id,
            Invoice.is_deleted == False
        ).first()

        sess_inv = db.query(Invoice).filter(
            Invoice.session_id == sess.id,
            Invoice.participant_id.is_(None),
            Invoice.is_deleted == False
        ).first()

        if part_inv:
            if part_inv.is_voided or part_inv.status in ["VOID", "CANCELLED"]:
                continue
        elif sess_inv:
            if sess_inv.is_voided or sess_inv.status in ["VOID", "CANCELLED"]:
                continue

        # A. سهم ورودی (Entrance / Game service fee)
        entry_fee = float(p.total_charge or 0.0)
        if entry_fee <= 0.0:
            dur = p.billable_minutes or p.actual_minutes or 0.0
            rate = p.applied_hourly_rate or 80000.0
            entry_fee = round((dur / 60.0) * rate)

        # B. آیتم سفارش داده شخصی (Personal ordered items)
        personal_orders_fee = db.query(func.coalesce(func.sum(OrderItem.total_price), 0.0)).filter(
            OrderItem.participant_id == p.id
        ).scalar() or 0.0

        # C. آیتم‌های جمعی \ تعداد بازیکنان میز (Shared order items divided by table players count)
        shared_orders_total = db.query(func.coalesce(func.sum(OrderItem.total_price), 0.0)).join(
            Order, OrderItem.order_id == Order.id
        ).filter(
            Order.session_id == sess.id,
            (OrderItem.is_shared == True) | (OrderItem.participant_id.is_(None))
        ).scalar() or 0.0

        table_players_count = max(1, len(sess.participants), sess.number_of_players or 1)
        shared_share = float(shared_orders_total) / float(table_players_count)

        total_spending_accumulated += float(entry_fee) + float(personal_orders_fee) + float(shared_share)

    # D. Standalone direct invoices not tied to a session (excludes tax)
    standalone_invs = db.query(Invoice).filter(
        Invoice.customer_id == customer_id,
        Invoice.session_id.is_(None),
        Invoice.is_voided == False,
        Invoice.is_deleted == False,
        Invoice.status.in_(["paid", "PAID"])
    ).all()
    invoiced_order_item_ids = set()
    for sinv in standalone_invs:
        total_spending_accumulated += max(0.0, float(sinv.final_amount or 0.0) - float(sinv.tax_amount or 0.0))
        for sit in sinv.items:
            if sit.order_item_id:
                invoiced_order_item_ids.add(sit.order_item_id)

    # E. Legacy standalone counter orders that do not have a corresponding Invoice
    standalone_ords = db.query(Order).filter(
        Order.customer_id == customer_id,
        Order.session_id.is_(None),
        Order.status != "cancelled",
        Order.payment_status.in_(["paid", "PAID"])
    ).all()
    for sord in standalone_ords:
        if not any(it.id in invoiced_order_item_ids for it in sord.items):
            total_spending_accumulated += float(sord.total_price or 0.0)

    customer.total_spending = round(total_spending_accumulated, 2)

    # 4. Loyalty points from transactions (only if club member)
    if customer.is_club_member:
        pts_query = db.query(func.sum(CustomerPointsTransaction.points_change)).filter(
            CustomerPointsTransaction.customer_id == customer_id
        ).scalar()
        customer.points = max(0, int(pts_query or 0))

        # 5. Update Membership Level
        # Gold and Platinum tiers are subscription-based (purchased) and NOT accessible via points.
        # If customer already holds Gold or Platinum, protect their tier from being demoted.
        current_lvl = None
        if customer.membership_level_id:
            current_lvl = db.query(MembershipLevel).filter(MembershipLevel.id == customer.membership_level_id).first()

        is_sub = (
            current_lvl is not None and (
                getattr(current_lvl, "tier_type", "points") == "purchase" or
                (current_lvl.name or "").lower() in ["gold", "platinum"] or
                (current_lvl.persian_name or "") in ["طلایی", "پلاتینیومی"]
            )
        )

        if not is_sub:
            levels = db.query(MembershipLevel).filter(MembershipLevel.is_active == True).all()
            points_levels = [
                lvl for lvl in levels
                if getattr(lvl, "tier_type", "points") != "purchase" and
                   (lvl.name or "").lower() not in ["gold", "platinum"] and
                   (lvl.persian_name or "") not in ["طلایی", "پلاتینیومی"]
            ]
            points_levels.sort(key=lambda x: x.min_points, reverse=True)
            for lvl in points_levels:
                if customer.points >= lvl.min_points:
                    customer.membership_level_id = lvl.id
                    break
    else:
        customer.points = 0
        customer.membership_level_id = None

    db.flush()
