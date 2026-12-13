from typing import List, Optional
from datetime import datetime
import io
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc, func

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_admin, require_manager_or_admin, require_salon_or_above
from app.models.user import User
from app.models.customer import Customer, MembershipLevel, CustomerPointsTransaction, CustomerVisit
from app.models.session import GameSession
from app.models.order import Order
from app.schemas.customer import (
    CustomerOut, CustomerDetailOut, CustomerCreate, CustomerUpdate,
    MembershipLevelCreate, MembershipLevelOut, MembershipLevelUpdate,
    CustomerVisitCreate, CustomerVisitOut, CustomerPointsAdjust,
    UpgradeSubscriptionRequest, RemovePaidLevelRequest
)
from app.services.customer_service import (
    recalculate_customer_membership,
    award_customer_points,
    is_subscription_membership_level,
    remove_customer_paid_level,
)
from app.services.billing_service import get_currency_mode
from app.services.audit_service import log_action

router = APIRouter()

def _sanitize_customer_for_salon(c: Customer) -> dict:
    """برای نقش سالن دار تنها نام، شماره تماس و سطح عضویت برگردانده می‌شود."""
    lvl = getattr(c, "membership_level", None)
    lvl_dict = None
    if lvl is not None:
        lvl_dict = {
            "id": lvl.id,
            "name": lvl.name,
            "persian_name": lvl.persian_name,
            "tier_type": getattr(lvl, "tier_type", "points") or "points",
            "min_points": 0,
            "min_visits": 0,
            "visit_period": None,
            "discount_percent": 0.0,
            "price": 0.0,
            "duration_days": 0,
            "description": None,
            "perk_description": None,
            "display_order": getattr(lvl, "display_order", 0) or 0,
            "is_active": bool(getattr(lvl, "is_active", True)),
        }
    return {
        "id": c.id,
        "name": c.name,
        "phone": c.phone,
        "is_club_member": bool(getattr(c, "is_club_member", True)),
        "notes": None,
        "registration_date": None,
        "membership_level_id": c.membership_level_id,
        "membership_level": lvl_dict,
        "paid_membership_expires_at": None,
        "points": 0,
        "total_visits": 0,
        "total_game_hours": 0.0,
        "total_spending": 0.0,
        "created_at": None,
        "updated_at": None,
    }



@router.get("/membership-levels", response_model=List[MembershipLevelOut])
@router.get("/membership-levels/all", response_model=List[MembershipLevelOut])
def list_membership_levels(
    active_only: bool = False,
    tier_type: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    query = db.query(MembershipLevel)
    if active_only:
        query = query.filter(MembershipLevel.is_active == True)
    if tier_type:
        query = query.filter(MembershipLevel.tier_type == tier_type)
    return query.order_by(
        MembershipLevel.display_order.asc(),
        MembershipLevel.min_points.asc(),
        MembershipLevel.discount_percent.asc()
    ).all()


@router.post("/membership-levels", response_model=MembershipLevelOut)
def create_membership_level(
    lvl_in: MembershipLevelCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    clean_name = lvl_in.name.strip()
    existing = db.query(MembershipLevel).filter(
        (func.lower(MembershipLevel.name) == clean_name.lower()) |
        (MembershipLevel.persian_name == lvl_in.persian_name.strip())
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="سطح عضویت با این نام از قبل وجود دارد")

    tier_type = lvl_in.tier_type or "points"
    lvl = MembershipLevel(
        name=clean_name,
        persian_name=lvl_in.persian_name.strip(),
        tier_type=tier_type,
        min_points=lvl_in.min_points or 0 if tier_type == "points" else 0,
        min_visits=lvl_in.min_visits or 0 if tier_type == "attendance" else 0,
        visit_period=(lvl_in.visit_period or "month") if tier_type == "attendance" else None,
        min_spend=lvl_in.min_spend or 0.0 if tier_type == "purchase" else 0.0,
        discount_percent=lvl_in.discount_percent or 0.0,
        description=lvl_in.description.strip() if lvl_in.description else None,
        benefits=lvl_in.benefits.strip() if lvl_in.benefits else None,
        perk_description=lvl_in.perk_description or lvl_in.benefits or lvl_in.description,
        display_order=lvl_in.display_order or 0,
        is_active=lvl_in.is_active if lvl_in.is_active is not None else True
    )
    db.add(lvl)
    db.commit()
    db.refresh(lvl)

    # Re-evaluate customers when an automatic (points or attendance) tier is added
    if lvl.tier_type in ("points", "attendance"):
        for cust in db.query(Customer).all():
            recalculate_customer_membership(db, cust)

    log_action(
        db,
        username=admin.username,
        action="CREATE_MEMBERSHIP_LEVEL",
        entity="MembershipLevel",
        entity_id=str(lvl.id),
        details=f"ایجاد سطح عضویت جدید «{lvl.persian_name}» (نوع: {lvl.tier_type})",
        user_id=admin.id
    )
    return lvl


@router.put("/membership-levels/{level_id}", response_model=MembershipLevelOut)
def update_membership_level(
    level_id: int,
    lvl_in: MembershipLevelUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    lvl = db.query(MembershipLevel).filter(MembershipLevel.id == level_id).first()
    if not lvl:
        raise HTTPException(status_code=404, detail="سطح عضویت یافت نشد")

    update_data = lvl_in.dict(exclude_unset=True)
    if "name" in update_data and update_data["name"]:
        clean_name = update_data["name"].strip()
        conflict = db.query(MembershipLevel).filter(
            func.lower(MembershipLevel.name) == clean_name.lower(),
            MembershipLevel.id != level_id
        ).first()
        if conflict:
            raise HTTPException(status_code=400, detail="سطح عضویت دیگری با این نام انگلیسی وجود دارد")
        lvl.name = clean_name

    if "persian_name" in update_data and update_data["persian_name"]:
        lvl.persian_name = update_data["persian_name"].strip()

    for field in [
        "tier_type", "min_points", "min_visits", "visit_period", "min_spend",
        "discount_percent", "description", "benefits", "perk_description",
        "display_order", "is_active"
    ]:
        if field in update_data and update_data[field] is not None:
            setattr(lvl, field, update_data[field])

    if lvl.tier_type == "attendance" and int(lvl.min_visits or 0) < 1:
        raise HTTPException(status_code=400, detail="برای سطح حضور محور، حداقل تعداد حضور باید حداقل ۱ باشد")

    db.commit()
    db.refresh(lvl)

    # Automatically re-evaluate all customers against updated thresholds (respecting Paid > Attendance > Points)
    for cust in db.query(Customer).all():
        recalculate_customer_membership(db, cust)

    log_action(
        db,
        username=admin.username,
        action="UPDATE_MEMBERSHIP_LEVEL",
        entity="MembershipLevel",
        entity_id=str(lvl.id),
        details=f"ویرایش مشخصات سطح عضویت {lvl.persian_name} (نوع: {lvl.tier_type})",
        user_id=admin.id
    )
    return lvl


@router.delete("/membership-levels/{level_id}")
def delete_membership_level(
    level_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    lvl = db.query(MembershipLevel).filter(MembershipLevel.id == level_id).first()
    if not lvl:
        raise HTTPException(status_code=404, detail="سطح عضویت یافت نشد")

    customer_count = db.query(Customer).filter(Customer.membership_level_id == level_id).count()
    if customer_count > 0:
        raise HTTPException(
            status_code=400,
            detail=f"این سطح عضویت دارای {customer_count} مشتری متصل است و جهت حفظ تاریخچه قابل حذف نیست. می‌توانید آن را غیرفعال (Deactivate) نمایید."
        )

    db.delete(lvl)
    db.commit()

    log_action(
        db,
        username=admin.username,
        action="DELETE_MEMBERSHIP_LEVEL",
        entity="MembershipLevel",
        entity_id=str(level_id),
        details=f"حذف سطح عضویت {lvl.persian_name}",
        user_id=admin.id
    )
    return {"message": f"سطح عضویت «{lvl.persian_name}» با موفقیت حذف شد."}


@router.get("", response_model=List[CustomerOut])
def list_customers(
    search: Optional[str] = None,
    level_id: Optional[int] = None,
    membership_level_id: Optional[int] = None,
    is_club_member: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    is_salon = getattr(current_user, "role", None) == "salon"
    query = db.query(Customer)
    if is_club_member is not None:
        query = query.filter(Customer.is_club_member == is_club_member)
    if search:
        if is_salon:
            query = query.filter(
                or_(
                    Customer.name.ilike(f"%{search}%"),
                    Customer.phone.ilike(f"%{search}%")
                )
            )
        else:
            query = query.filter(
                or_(
                    Customer.name.ilike(f"%{search}%"),
                    Customer.phone.ilike(f"%{search}%"),
                    Customer.notes.ilike(f"%{search}%")
                )
            )
    target_lvl = membership_level_id or level_id
    if target_lvl:
        query = query.filter(Customer.membership_level_id == target_lvl)

    if is_salon:
        rows = query.order_by(Customer.name.asc()).offset(skip).limit(limit).all()
        return [_sanitize_customer_for_salon(c) for c in rows]

    return query.order_by(desc(Customer.total_visits)).offset(skip).limit(limit).all()


@router.post("", response_model=CustomerOut)
def create_customer(
    cust_in: CustomerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    is_salon = getattr(current_user, "role", None) == "salon"
    existing = db.query(Customer).filter(Customer.phone == cust_in.phone).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"مشتری دیگری با شماره تلفن {cust_in.phone} قبلاً ثبت شده است (نام: {existing.name})"
        )

    customer = Customer(
        name=cust_in.name,
        phone=cust_in.phone,
        notes=None if is_salon else cust_in.notes,
        points=0 if is_salon else (cust_in.points or 0)
    )
    db.add(customer)
    db.flush()

    recalculate_customer_membership(db, customer)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_CUSTOMER",
        entity="Customer",
        entity_id=str(customer.id),
        details=f"ثبت‌نام مشتری جدید {customer.name} با شماره {customer.phone}",
        user_id=current_user.id
    )
    if is_salon:
        return _sanitize_customer_for_salon(customer)
    return customer




@router.get("/export/excel")
def export_customers_excel(
    search: Optional[str] = None,
    level_id: Optional[int] = None,
    membership_level_id: Optional[int] = None,
    is_club_member: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    from app.services.excel_export_service import build_customers_excel

    query = db.query(Customer)
    if is_club_member is not None:
        query = query.filter(Customer.is_club_member == is_club_member)
    if search:
        query = query.filter(
            or_(
                Customer.name.ilike(f"%{search}%"),
                Customer.phone.ilike(f"%{search}%"),
                Customer.notes.ilike(f"%{search}%")
            )
        )
    target_lvl = membership_level_id or level_id
    if target_lvl:
        query = query.filter(Customer.membership_level_id == target_lvl)

    customers = query.order_by(desc(Customer.total_visits), Customer.name).all()
    all_levels = (
        db.query(MembershipLevel)
        .order_by(MembershipLevel.display_order.asc(), MembershipLevel.min_points.asc())
        .all()
    )
    lvl_by_id = {l.id: l for l in all_levels}

    cust_rows = []
    for c in customers:
        lvl = lvl_by_id.get(c.membership_level_id) if c.membership_level_id else None
        cust_rows.append({
            "name": c.name,
            "phone": c.phone,
            "is_club_member": c.is_club_member,
            "level_persian_name": lvl.persian_name if lvl else "بدون سطح",
            "tier_type": getattr(lvl, "tier_type", None) if lvl else None,
            "discount_percent": getattr(lvl, "discount_percent", 0.0) if lvl else 0.0,
            "points": c.points,
            "total_visits": c.total_visits,
            "total_game_hours": c.total_game_hours,
            "total_spending": c.total_spending,
            "registration_date": c.registration_date,
            "notes": c.notes,
        })

    lvl_rows = []
    for l in all_levels:
        cnt = db.query(Customer).filter(Customer.membership_level_id == l.id).count()
        lvl_rows.append({
            "name": l.name,
            "persian_name": l.persian_name,
            "tier_type": l.tier_type,
            "min_points": l.min_points,
            "min_visits": getattr(l, "min_visits", 0),
            "visit_period": getattr(l, "visit_period", "month"),
            "min_spend": l.min_spend,
            "discount_percent": l.discount_percent,
            "members_count": cnt,
            "is_active": l.is_active,
            "description": l.description,
            "benefits": l.benefits,
        })

    xlsx_bytes = build_customers_excel(cust_rows, lvl_rows, currency_mode=get_currency_mode(db))
    filename = f"club_customers_{datetime.utcnow().strftime('%Y%m%d_%H%M')}.xlsx"
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/{customer_id}", response_model=CustomerDetailOut)
def get_customer_profile(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    detail = CustomerDetailOut.from_orm(customer)
    detail.visits = db.query(CustomerVisit).filter(CustomerVisit.customer_id == customer_id).order_by(desc(CustomerVisit.arrival_time)).limit(20).all()
    detail.points_transactions = db.query(CustomerPointsTransaction).filter(CustomerPointsTransaction.customer_id == customer_id).order_by(desc(CustomerPointsTransaction.created_at)).limit(20).all()

    sessions = (
        db.query(GameSession)
        .filter(GameSession.customer_id == customer_id)
        .order_by(desc(GameSession.start_time))
        .limit(10)
        .all()
    )
    detail.recent_sessions = [
        {
            "id": s.id,
            "table_number": s.table.table_number if s.table else None,
            "boardgame_name": s.boardgame.persian_name if s.boardgame else "",
            "number_of_players": s.number_of_players,
            "start_time": s.start_time,
            "duration_minutes": s.duration_minutes,
            "status": s.status
        }
        for s in sessions
    ]

    orders = (
        db.query(Order)
        .filter(Order.customer_id == customer_id)
        .order_by(desc(Order.created_at))
        .limit(10)
        .all()
    )
    detail.recent_orders = [
        {
            "id": o.id,
            "created_at": o.created_at,
            "total_price": o.total_price,
            "status": o.status,
            "payment_status": o.payment_status,
            "items_count": len(o.items)
        }
        for o in orders
    ]

    return detail


@router.put("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: int,
    cust_in: CustomerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    update_data = cust_in.dict(exclude_unset=True)
    if "phone" in update_data and update_data["phone"] != customer.phone:
        conflict = db.query(Customer).filter(Customer.phone == update_data["phone"], Customer.id != customer_id).first()
        if conflict:
            raise HTTPException(status_code=400, detail="شماره تلفن وارد شده متعلق به مشتری دیگری است")

    old_points = int(customer.points or 0)
    for field, val in update_data.items():
        setattr(customer, field, val)

    if "points" in update_data and update_data["points"] is not None:
        new_pts = max(0, int(update_data["points"]))
        customer.points = new_pts
        delta = new_pts - old_points
        if delta != 0:
            db.add(CustomerPointsTransaction(
                customer_id=customer.id,
                points_change=delta,
                reason="ویرایش دستی امتیاز در پروفایل مشتری",
                created_at=datetime.utcnow()
            ))
        recalculate_customer_membership(db, customer)

    db.commit()
    db.refresh(customer)
    log_action(
        db,
        username=current_user.username,
        action="UPDATE_CUSTOMER",
        entity="Customer",
        entity_id=str(customer.id),
        details=f"ویرایش مشخصات مشتری {customer.name}",
        user_id=current_user.id
    )
    return customer


@router.delete("/{customer_id}")
def delete_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    name = customer.name
    db.delete(customer)
    db.commit()
    log_action(
        db,
        username=manager.username,
        action="DELETE_CUSTOMER",
        entity="Customer",
        entity_id=str(customer_id),
        details=f"حذف مشتری {name}",
        user_id=manager.id
    )
    return {"message": f"مشتری '{name}' با موفقیت حذف شد"}


@router.post("/{customer_id}/visits", response_model=CustomerVisitOut)
def add_customer_visit(
    customer_id: int,
    visit_in: CustomerVisitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    visit = CustomerVisit(
        customer_id=customer_id,
        arrival_time=visit_in.arrival_time or datetime.utcnow(),
        table_id=visit_in.table_id,
        number_of_people=visit_in.number_of_people,
        notes=visit_in.notes
    )
    db.add(visit)
    customer.total_visits += 1
    db.flush()
    # Re-evaluate attendance/points eligibility (paid level remains protected)
    recalculate_customer_membership(db, customer)
    db.commit()
    db.refresh(visit)
    return visit


@router.post("/{customer_id}/points", response_model=CustomerOut)
def adjust_customer_points(
    customer_id: int,
    payload: CustomerPointsAdjust,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    reason = payload.reason or ("افزایش دستی امتیاز" if payload.points_change > 0 else "کاهش دستی امتیاز")
    award_customer_points(
        db=db,
        customer=customer,
        points_change=payload.points_change,
        reason=reason
    )

    log_action(
        db,
        username=current_user.username,
        action="ADJUST_CUSTOMER_POINTS",
        entity="Customer",
        entity_id=str(customer.id),
        details=f"تغییر دستی امتیاز مشتری {customer.name}: {payload.points_change:+d} امتیاز (دلیل: {reason})",
        user_id=current_user.id
    )
    return customer


@router.post("/{customer_id}/upgrade-subscription", response_model=CustomerOut)
@router.post("/{customer_id}/upgrade-level", response_model=CustomerOut)
def upgrade_customer_subscription(
    customer_id: int,
    req: UpgradeSubscriptionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    level = None
    if req.level_id:
        level = db.query(MembershipLevel).filter(MembershipLevel.id == req.level_id).first()
    elif req.level_name:
        req_name = req.level_name.strip().lower()
        level = db.query(MembershipLevel).filter(
            (func.lower(MembershipLevel.name) == req_name) |
            (MembershipLevel.persian_name == req.level_name.strip())
        ).first()
        if not level:
            if "طلا" in req.level_name:
                level = db.query(MembershipLevel).filter(func.lower(MembershipLevel.name) == "gold").first()
            elif "پلاتین" in req.level_name:
                level = db.query(MembershipLevel).filter(func.lower(MembershipLevel.name) == "platinum").first()

    if not level:
        raise HTTPException(status_code=404, detail="سطح عضویت انتخاب‌شده یافت نشد")

    if not level.is_active:
        raise HTTPException(status_code=400, detail="سطح عضویت انتخاب‌شده غیرفعال است و امکان ارتقا به آن وجود ندارد")

    if not is_subscription_membership_level(level):
        raise HTTPException(
            status_code=400,
            detail="سطح انتخاب‌شده از نوع خریدنی/اشتراکی نیست و ارتقای دستی به آن مجاز نیست."
        )

    customer.is_club_member = True
    customer.membership_level_id = level.id
    customer.paid_membership_expires_at = req.expires_at
    if req.notes:
        customer.notes = f"{(customer.notes + ' | ') if customer.notes else ''}{req.notes}"

    db.commit()
    db.refresh(customer)

    log_action(
        db,
        username=current_user.username,
        action="UPGRADE_SUBSCRIPTION",
        entity="Customer",
        entity_id=str(customer.id),
        details=f"ارتقای دستی اشتراک {customer.name} به سطح {level.persian_name}",
        user_id=current_user.id
    )
    return customer


@router.post("/{customer_id}/remove-paid-level", response_model=CustomerOut)
@router.delete("/{customer_id}/subscription", response_model=CustomerOut)
def remove_paid_membership_level(
    customer_id: int,
    req: Optional[RemovePaidLevelRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    current_lvl = (
        db.query(MembershipLevel).filter(MembershipLevel.id == customer.membership_level_id).first()
        if customer.membership_level_id
        else None
    )
    if not current_lvl or not is_subscription_membership_level(current_lvl):
        raise HTTPException(
            status_code=400,
            detail="مشتری در حال حاضر در یک سطح عضویت خریدنی/اشتراکی نیست."
        )

    old_level_name = current_lvl.persian_name
    reason = req.reason if req else None
    new_lvl = remove_customer_paid_level(db, customer, reason=reason)
    new_level_name = new_lvl.persian_name if new_lvl else "بدون سطح"

    log_action(
        db,
        username=current_user.username,
        action="REMOVE_PAID_MEMBERSHIP",
        entity="Customer",
        entity_id=str(customer.id),
        details=f"حذف سطح خریدنی «{old_level_name}» از {customer.name} و بازگشت به سطح خودکار «{new_level_name}»",
        user_id=current_user.id
    )
    return customer
