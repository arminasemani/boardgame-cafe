from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.models.customer import Customer, MembershipLevel, CustomerPointsTransaction
from typing import Optional

def is_subscription_membership_level(lvl: Optional[MembershipLevel]) -> bool:
    if not lvl:
        return False
    # Configurable tier_type: "purchase"
    if getattr(lvl, "tier_type", None) == "purchase":
        return True
    # Backward compatibility with legacy tier names
    name_l = (lvl.name or "").strip().lower()
    pname = (lvl.persian_name or "").strip()
    return name_l in ["gold", "platinum"] or pname in ["طلایی", "پلاتینیومی"]

def recalculate_customer_membership(db: Session, customer: Customer) -> Optional[MembershipLevel]:
    """
    Dynamically determines and assigns membership tier based on customer's total points.
    Purchase-based tiers (tier_type == 'purchase') are subscription-based and NOT accessible via points.
    If a customer currently holds a purchase-based tier, their tier is protected and not demoted by points.
    Points can only promote customers through active points-based tiers (tier_type == 'points').
    If zero points-based tiers exist, customer membership is not altered.
    """
    if not customer.is_club_member:
        customer.membership_level_id = None
        return None

    # Protect existing subscription/purchase-based levels
    if customer.membership_level_id:
        current_lvl = db.query(MembershipLevel).filter(MembershipLevel.id == customer.membership_level_id).first()
        if current_lvl and is_subscription_membership_level(current_lvl):
            return current_lvl

    # Points-based tiers only
    levels = (
        db.query(MembershipLevel)
        .filter(MembershipLevel.is_active == True)
        .all()
    )
    points_levels = [lvl for lvl in levels if not is_subscription_membership_level(lvl)]
    if not points_levels:
        # Zero points-based tiers configured: do nothing
        return None

    points_levels.sort(key=lambda x: x.min_points, reverse=True)

    target_level = None
    for lvl in points_levels:
        if customer.points >= lvl.min_points:
            target_level = lvl
            break

    if target_level and customer.membership_level_id != target_level.id:
        customer.membership_level_id = target_level.id
        db.add(customer)
        db.commit()
        db.refresh(customer)

    return target_level

def award_customer_points(
    db: Session,
    customer: Customer,
    points_change: int,
    reason: str,
    session_id: Optional[int] = None,
    order_id: Optional[int] = None
) -> CustomerPointsTransaction:
    customer.points = max(0, customer.points + points_change)
    tx = CustomerPointsTransaction(
        customer_id=customer.id,
        points_change=points_change,
        reason=reason,
        session_id=session_id,
        order_id=order_id
    )
    db.add(tx)
    recalculate_customer_membership(db, customer)
    db.commit()
    db.refresh(customer)
    return tx
