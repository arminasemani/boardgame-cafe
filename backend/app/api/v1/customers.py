from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc, func

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_admin, require_manager_or_admin
from app.models.user import User
from app.models.customer import Customer, MembershipLevel, CustomerPointsTransaction, CustomerVisit
from app.models.session import GameSession
from app.models.order import Order
from app.schemas.customer import (
    CustomerOut, CustomerDetailOut, CustomerCreate, CustomerUpdate,
    MembershipLevelOut, MembershipLevelUpdate, CustomerVisitCreate, CustomerVisitOut, CustomerPointsAdjust,
    UpgradeSubscriptionRequest
)
from app.services.customer_service import recalculate_customer_membership, award_customer_points
from app.services.audit_service import log_action

router = APIRouter()

@router.get("/membership-levels", response_model=List[MembershipLevelOut])
@router.get("/membership-levels/all", response_model=List[MembershipLevelOut])
def list_membership_levels(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return db.query(MembershipLevel).order_by(MembershipLevel.discount_percent).all()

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
    for field, val in update_data.items():
        setattr(lvl, field, val)

    db.commit()
    db.refresh(lvl)

    # Automatically re-evaluate all customers against updated thresholds
    all_customers = db.query(Customer).all()
    for cust in all_customers:
        recalculate_customer_membership(db, cust)

    log_action(
        db,
        username=admin.username,
        action="UPDATE_MEMBERSHIP_LEVEL",
        entity="MembershipLevel",
        entity_id=str(lvl.id),
        details=f"تغییر آستانه سطح عضویت {lvl.persian_name} به {lvl.min_points} امتیاز و {lvl.discount_percent}٪ تخفیف",
        user_id=admin.id
    )
    return lvl

@router.get("", response_model=List[CustomerOut])
def list_customers(
    search: Optional[str] = None,
    level_id: Optional[int] = None,
    membership_level_id: Optional[int] = None,
    is_club_member: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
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
        
    return query.order_by(desc(Customer.total_visits)).offset(skip).limit(limit).all()

@router.post("", response_model=CustomerOut)
def create_customer(
    cust_in: CustomerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    # Unique phone check
    existing = db.query(Customer).filter(Customer.phone == cust_in.phone).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"مشتری دیگری با شماره تلفن {cust_in.phone} قبلاً ثبت شده است (نام: {existing.name})"
        )

    customer = Customer(
        name=cust_in.name,
        phone=cust_in.phone,
        notes=cust_in.notes,
        points=cust_in.points or 0
    )
    db.add(customer)
    db.flush()

    # Determine membership level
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
    return customer

@router.get("/{customer_id}", response_model=CustomerDetailOut)
def get_customer_profile(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="مشتری یافت نشد")

    detail = CustomerDetailOut.from_orm(customer)
    detail.visits = db.query(CustomerVisit).filter(CustomerVisit.customer_id == customer_id).order_by(desc(CustomerVisit.arrival_time)).limit(20).all()
    detail.points_transactions = db.query(CustomerPointsTransaction).filter(CustomerPointsTransaction.customer_id == customer_id).order_by(desc(CustomerPointsTransaction.created_at)).limit(20).all()

    # Fetch recent game sessions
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

    # Fetch recent orders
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

    for field, val in update_data.items():
        setattr(customer, field, val)

    if "points" in update_data:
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

    if not level or level.name.lower() not in ["gold", "platinum"]:
        raise HTTPException(
            status_code=400,
            detail="سطح اشتراک انتخاب‌شده نامعتبر است. صرفاً سطوح طلایی یا پلاتینیومی قابل ارتقا هستند."
        )

    customer.is_club_member = True
    customer.membership_level_id = level.id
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
