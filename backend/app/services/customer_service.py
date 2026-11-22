import datetime
from typing import Optional
from sqlalchemy.orm import Session
from app.models.customer import Customer, MembershipLevel, CustomerPointsTransaction, CustomerVisit


def is_subscription_membership_level(lvl: Optional[MembershipLevel]) -> bool:
    if not lvl:
        return False
    tier_type = (getattr(lvl, "tier_type", None) or "").strip().lower()
    if tier_type == "purchase":
        return True
    if tier_type in ("attendance", "points"):
        return False
    # Backward compatibility with legacy tier names when tier_type is unset
    name_l = (lvl.name or "").strip().lower()
    pname = (lvl.persian_name or "").strip()
    return name_l in ["gold", "platinum"] or pname in ["طلایی", "پلاتینیومی"]


def is_attendance_membership_level(lvl: Optional[MembershipLevel]) -> bool:
    if not lvl:
        return False
    return (getattr(lvl, "tier_type", None) or "").strip().lower() == "attendance"


def is_points_membership_level(lvl: Optional[MembershipLevel]) -> bool:
    if not lvl:
        return False
    return not is_subscription_membership_level(lvl) and not is_attendance_membership_level(lvl)


def has_active_paid_membership(
    db: Session,
    customer: Customer,
    now: Optional[datetime.datetime] = None,
) -> Optional[MembershipLevel]:
    """
    Returns the customer's active paid/purchasable MembershipLevel if they currently
    hold one that is active and not expired; otherwise returns None.
    """
    if not customer.is_club_member or not customer.membership_level_id:
        return None
    current_lvl = (
        db.query(MembershipLevel)
        .filter(MembershipLevel.id == customer.membership_level_id)
        .first()
    )
    if not current_lvl or not is_subscription_membership_level(current_lvl):
        return None
    if not getattr(current_lvl, "is_active", True):
        return None
    expires_at = getattr(customer, "paid_membership_expires_at", None)
    check_now = now or datetime.datetime.utcnow()
    if expires_at is not None and expires_at <= check_now:
        return None
    return current_lvl


def count_customer_visits_in_period(
    db: Session,
    customer_id: int,
    period: str = "month",
    now: Optional[datetime.datetime] = None,
) -> int:
    """
    Counts CustomerVisit records for a customer within the configured period:
      - 'week': last 7 days
      - 'month': last 30 days
    """
    check_now = now or datetime.datetime.utcnow()
    days = 7 if (period or "month").strip().lower() == "week" else 30
    since = check_now - datetime.timedelta(days=days)
    return (
        db.query(CustomerVisit)
        .filter(
            CustomerVisit.customer_id == customer_id,
            CustomerVisit.arrival_time >= since,
            CustomerVisit.arrival_time <= check_now,
        )
        .count()
    )


def recalculate_customer_membership(
    db: Session,
    customer: Customer,
    now: Optional[datetime.datetime] = None,
) -> Optional[MembershipLevel]:
    """
    Dynamically determines and assigns membership tier respecting strict priority:
      1. Paid / purchasable (`tier_type == 'purchase'`) — highest priority.
         While a customer has an active, non-expired paid level, do NOT alter or
         upgrade them via attendance or points rules.
      2. Attendance-based (`tier_type == 'attendance'`) — evaluated by visit count
         within the configured period ('week' = 7 days, 'month' = 30 days).
      3. Points-based (`tier_type == 'points'`) — evaluated by customer.points >= min_points.
    If paid membership expired or was removed, seamlessly re-evaluates attendance then points.
    """
    if not customer.is_club_member:
        if customer.membership_level_id is not None:
            customer.membership_level_id = None
            db.add(customer)
            db.commit()
            db.refresh(customer)
        return None

    check_now = now or datetime.datetime.utcnow()

    # Priority 1: Active paid / purchasable membership
    active_paid = has_active_paid_membership(db, customer, now=check_now)
    if active_paid is not None:
        return active_paid

    # If customer previously had a paid level that is now expired, clear expiry
    if getattr(customer, "paid_membership_expires_at", None) is not None and customer.paid_membership_expires_at <= check_now:
        customer.paid_membership_expires_at = None

    active_levels = (
        db.query(MembershipLevel)
        .filter(MembershipLevel.is_active == True)
        .all()
    )

    target_level: Optional[MembershipLevel] = None

    # Priority 2: Attendance-based levels
    attendance_levels = [lvl for lvl in active_levels if is_attendance_membership_level(lvl)]
    if attendance_levels:
        # Higher display_order / discount / min_visits wins among qualifying attendance tiers
        attendance_levels.sort(
            key=lambda x: (
                int(getattr(x, "display_order", 0) or 0),
                float(getattr(x, "discount_percent", 0.0) or 0.0),
                int(getattr(x, "min_visits", 0) or 0),
            ),
            reverse=True,
        )
        period_cache = {}
        for lvl in attendance_levels:
            min_v = int(getattr(lvl, "min_visits", 0) or 0)
            if min_v <= 0:
                continue
            period = (getattr(lvl, "visit_period", None) or "month").strip().lower()
            if period not in period_cache:
                period_cache[period] = count_customer_visits_in_period(db, customer.id, period, now=check_now)
            if period_cache[period] >= min_v:
                target_level = lvl
                break

    # Priority 3: Points-based levels (only if no attendance level qualified)
    if target_level is None:
        points_levels = [lvl for lvl in active_levels if is_points_membership_level(lvl)]
        if points_levels:
            points_levels.sort(
                key=lambda x: (
                    int(getattr(x, "min_points", 0) or 0),
                    float(getattr(x, "discount_percent", 0.0) or 0.0),
                    int(getattr(x, "display_order", 0) or 0),
                ),
                reverse=True,
            )
            for lvl in points_levels:
                if (customer.points or 0) >= int(getattr(lvl, "min_points", 0) or 0):
                    target_level = lvl
                    break

    new_level_id = target_level.id if target_level else None
    if customer.membership_level_id != new_level_id:
        customer.membership_level_id = new_level_id
        db.add(customer)
        db.commit()
        db.refresh(customer)

    return target_level


def remove_customer_paid_level(
    db: Session,
    customer: Customer,
    reason: Optional[str] = None,
    now: Optional[datetime.datetime] = None,
) -> Optional[MembershipLevel]:
    """
    Removes a customer from their paid/purchasable membership level and immediately
    re-evaluates them for attendance-based or points-based levels.
    """
    customer.membership_level_id = None
    customer.paid_membership_expires_at = None
    if reason and reason.strip():
        note_entry = f"لغو سطح خریدنی: {reason.strip()}"
        customer.notes = f"{customer.notes} | {note_entry}" if customer.notes else note_entry
    db.add(customer)
    db.flush()
    new_lvl = recalculate_customer_membership(db, customer, now=now)
    db.commit()
    db.refresh(customer)
    return new_lvl


def award_customer_points(
    db: Session,
    customer: Customer,
    points_change: int,
    reason: str,
    session_id: Optional[int] = None,
    order_id: Optional[int] = None,
) -> CustomerPointsTransaction:
    customer.points = max(0, (customer.points or 0) + points_change)
    tx = CustomerPointsTransaction(
        customer_id=customer.id,
        points_change=points_change,
        reason=reason,
        session_id=session_id,
        order_id=order_id,
    )
    db.add(tx)
    recalculate_customer_membership(db, customer)
    db.commit()
    db.refresh(customer)
    return tx
