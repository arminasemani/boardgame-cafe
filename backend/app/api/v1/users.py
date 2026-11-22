from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, require_admin, get_current_user
from app.core.security import get_password_hash
from app.models.user import User
from app.models.employee import Employee
from app.models.boardgame import BoardgamePersonnel
from app.models.session import GameSession, GameSessionSegment, Checkout
from app.models.order import Order
from app.models.invoice import Invoice, Payment
from app.models.inventory import StockReceipt, InventoryTransaction, InventoryDiscrepancy
from app.models.printer import KitchenTicket
from app.models.audit import AuditLog
from app.schemas.user import UserOut, UserCreate, UserUpdate
from app.services.audit_service import log_action

router = APIRouter()


@router.get("", response_model=List[UserOut])
def list_users(
    active_only: bool = False,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    query = db.query(User)
    if active_only:
        deleted_emp_user_ids = [
            row[0]
            for row in db.query(Employee.user_id)
            .filter(Employee.is_deleted == True, Employee.user_id.isnot(None))
            .all()
        ]
        query = query.filter(User.is_active == True)
        if deleted_emp_user_ids:
            query = query.filter(~User.id.in_(deleted_emp_user_ids))
    return query.offset(skip).limit(limit).all()


@router.post("", response_model=UserOut)
def create_user(
    user_in: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    existing = db.query(User).filter(User.username == user_in.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="این نام کاربری قبلاً ثبت شده است")

    user = User(
        username=user_in.username,
        email=user_in.email,
        full_name=user_in.full_name,
        role=user_in.role,
        is_active=user_in.is_active,
        hashed_password=get_password_hash(user_in.password)
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_action(db, username=admin.username, action="CREATE_USER", entity="User", entity_id=str(user.id), details=f"ایجاد کاربر {user.username} با نقش {user.role}", user_id=admin.id)
    return user


@router.put("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    user_in: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")

    if user_in.full_name is not None:
        user.full_name = user_in.full_name
    if user_in.email is not None:
        user.email = user_in.email
    if user_in.role is not None:
        user.role = user_in.role
    if user_in.is_active is not None:
        user.is_active = user_in.is_active
    if user_in.password:
        user.hashed_password = get_password_hash(user_in.password)

    db.commit()
    db.refresh(user)
    log_action(db, username=admin.username, action="UPDATE_USER", entity="User", entity_id=str(user.id), details=f"ویرایش کاربر {user.username}", user_id=admin.id)
    return user


@router.delete("/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="نمی‌توانید حساب کاربری خودتان را حذف کنید")

    db.query(Employee).filter(Employee.user_id == user_id).update({Employee.user_id: None}, synchronize_session=False)
    db.query(BoardgamePersonnel).filter(BoardgamePersonnel.user_id == user_id).delete(synchronize_session=False)
    db.query(GameSession).filter(GameSession.staff_user_id == user_id).update({GameSession.staff_user_id: None}, synchronize_session=False)
    db.query(GameSessionSegment).filter(GameSessionSegment.created_by_id == user_id).update({GameSessionSegment.created_by_id: None}, synchronize_session=False)
    db.query(Checkout).filter(Checkout.staff_user_id == user_id).update({Checkout.staff_user_id: None}, synchronize_session=False)
    db.query(Order).filter(Order.staff_user_id == user_id).update({Order.staff_user_id: None}, synchronize_session=False)
    db.query(Invoice).filter(Invoice.created_by_id == user_id).update({Invoice.created_by_id: None}, synchronize_session=False)
    db.query(Invoice).filter(Invoice.voided_by_id == user_id).update({Invoice.voided_by_id: None}, synchronize_session=False)
    db.query(Payment).filter(Payment.staff_user_id == user_id).update({Payment.staff_user_id: None}, synchronize_session=False)
    db.query(StockReceipt).filter(StockReceipt.created_by_id == user_id).update({StockReceipt.created_by_id: None}, synchronize_session=False)
    db.query(InventoryTransaction).filter(InventoryTransaction.created_by_id == user_id).update({InventoryTransaction.created_by_id: None}, synchronize_session=False)
    db.query(InventoryTransaction).filter(InventoryTransaction.deleted_by_id == user_id).update({InventoryTransaction.deleted_by_id: None}, synchronize_session=False)
    db.query(InventoryDiscrepancy).filter(InventoryDiscrepancy.resolved_by_id == user_id).update({InventoryDiscrepancy.resolved_by_id: None}, synchronize_session=False)
    db.query(KitchenTicket).filter(KitchenTicket.created_by_id == user_id).update({KitchenTicket.created_by_id: None}, synchronize_session=False)
    db.query(AuditLog).filter(AuditLog.user_id == user_id).update({AuditLog.user_id: None}, synchronize_session=False)

    username = user.username
    db.delete(user)
    db.commit()
    log_action(db, username=admin.username, action="DELETE_USER", entity="User", entity_id=str(user_id), details=f"حذف کاربر {username}", user_id=admin.id)
    return {"message": "کاربر با موفقیت حذف شد"}
