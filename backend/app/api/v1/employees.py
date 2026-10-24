from typing import List, Optional
from datetime import datetime, timedelta, date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

from app.api.deps import get_db, get_current_user, require_manager_or_admin, require_staff_or_above
from app.core.security import get_password_hash
from app.models.user import User
from app.models.employee import Employee, EmployeeShift
from app.models.boardgame import Boardgame, BoardgamePersonnel
from sqlalchemy import or_
from app.schemas.employee import (
    EmployeeOut, EmployeeCreate, EmployeeUpdate, EmployeeShiftOut, ShiftClockIn, ShiftClockOut, EmployeeSetPassword,
    EmployeeShiftUpdate, EmployeeShiftDetailOut
)
from app.services.audit_service import log_action
from app.services.session_service import to_utc_naive

router = APIRouter()


def _verify_staff_shift_ownership(current_user: User, emp: Employee):
    if current_user.role in ("admin", "manager"):
        return
    if emp.user_id != current_user.id and emp.username != current_user.username:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="پرسنل عادی فقط مجاز به مدیریت و مشاهده شیفت کاری خود هستند"
        )


@router.get("", response_model=List[EmployeeOut])
def list_employees(
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    total_games = db.query(func.count(Boardgame.id)).scalar() or 0
    query = (
        db.query(
            Employee,
            func.count(func.distinct(BoardgamePersonnel.boardgame_id)).label("teachable_cnt"),
        )
        .outerjoin(
            BoardgamePersonnel,
            or_(
                BoardgamePersonnel.employee_id == Employee.id,
                (Employee.user_id.isnot(None)) & (BoardgamePersonnel.user_id == Employee.user_id),
            ),
        )
    )
    if is_active is not None:
        query = query.filter(Employee.is_active == is_active)
    rows = query.group_by(Employee.id).order_by(Employee.name).all()

    results = []
    for emp, teachable_cnt in rows:
        active_shift = (
            db.query(EmployeeShift)
            .filter(EmployeeShift.employee_id == emp.id, EmployeeShift.end_time.is_(None))
            .first()
        )
        emp_out = EmployeeOut.from_orm(emp)
        emp_out.teachable_games_count = teachable_cnt or 0
        emp_out.teaching_percentage = round((teachable_cnt / total_games) * 100, 1) if total_games > 0 else 0.0
        if active_shift:
            emp_out.active_shift = EmployeeShiftOut.from_orm(active_shift)
        results.append(emp_out)
    return results

@router.post("", response_model=EmployeeOut)
def create_employee(
    emp_in: EmployeeCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    if emp_in.role == "admin" and manager.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="فقط مدیرکل (Super Admin) مجاز به تعریف کاربر با سطح دسترسی مدیرکل است"
        )

    existing = db.query(Employee).filter(Employee.phone == emp_in.phone).first()
    if existing:
        raise HTTPException(status_code=400, detail="کارمندی با این شماره تلفن قبلاً ثبت شده است")

    user_id = emp_in.user_id
    if emp_in.username:
        existing_user = db.query(User).filter(User.username == emp_in.username).first()
        if existing_user:
            raise HTTPException(status_code=400, detail=f"نام کاربری '{emp_in.username}' قبلاً استفاده شده است")
        if emp_in.password:
            new_user = User(
                username=emp_in.username,
                email=f"{emp_in.username}@cafe.local",
                full_name=emp_in.name,
                role=emp_in.role,
                is_active=emp_in.is_active,
                hashed_password=get_password_hash(emp_in.password)
            )
            db.add(new_user)
            db.flush()
            user_id = new_user.id

    emp = Employee(
        name=emp_in.name,
        phone=emp_in.phone,
        username=emp_in.username,
        role=emp_in.role,
        is_active=emp_in.is_active,
        user_id=user_id,
        hire_date=to_utc_naive(emp_in.hire_date) or datetime.utcnow(),
        notes=emp_in.notes
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    log_action(
        db,
        username=manager.username,
        action="CREATE_EMPLOYEE",
        entity="Employee",
        entity_id=str(emp.id),
        details=f"ثبت کارمند جدید {emp.name} ({emp.role})",
        user_id=manager.id
    )
    return emp

@router.get("/my-status")
def get_my_employee_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    emp = db.query(Employee).filter(Employee.user_id == current_user.id).first()
    if not emp:
        emp = db.query(Employee).filter(Employee.username == current_user.username).first()
        if not emp:
            emp = Employee(
                name=current_user.full_name,
                phone=f"0912000{current_user.id:04d}",
                username=current_user.username,
                role=current_user.role,
                user_id=current_user.id,
                is_active=True
            )
            db.add(emp)
            db.commit()
            db.refresh(emp)

    active_shift = (
        db.query(EmployeeShift)
        .filter(EmployeeShift.employee_id == emp.id, EmployeeShift.end_time.is_(None))
        .first()
    )
    return {
        "employee_id": emp.id,
        "name": emp.name,
        "is_clocked_in": active_shift is not None,
        "active_shift": EmployeeShiftOut.from_orm(active_shift) if active_shift else None
    }

@router.post("/{employee_id}/clock-in", response_model=EmployeeShiftOut)
def clock_in(
    employee_id: int,
    shift_in: ShiftClockIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="کارمند یافت نشد")
    _verify_staff_shift_ownership(current_user, emp)

    active_shift = db.query(EmployeeShift).filter(
        EmployeeShift.employee_id == employee_id,
        EmployeeShift.end_time.is_(None)
    ).first()
    if active_shift:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"کارمند {emp.name} در حال حاضر یک شیفت کاری باز دارد (شروع: {active_shift.start_time.strftime('%H:%M')})"
        )

    now = datetime.utcnow()
    shift = EmployeeShift(
        employee_id=employee_id,
        start_time=now,
        notes=shift_in.notes
    )
    db.add(shift)
    db.commit()
    db.refresh(shift)

    log_action(
        db,
        username=current_user.username,
        action="CLOCK_IN",
        entity="EmployeeShift",
        entity_id=str(shift.id),
        details=f"ثبت ورود شیفت کاری برای {emp.name}",
        user_id=current_user.id
    )
    return shift

@router.post("/{employee_id}/clock-out", response_model=EmployeeShiftOut)
def clock_out(
    employee_id: int,
    shift_in: ShiftClockOut,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="کارمند یافت نشد")
    _verify_staff_shift_ownership(current_user, emp)

    active_shift = db.query(EmployeeShift).filter(
        EmployeeShift.employee_id == employee_id,
        EmployeeShift.end_time.is_(None)
    ).first()
    if not active_shift:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"شیفت فعالی برای کارمند {emp.name} یافت نشد"
        )

    now = datetime.utcnow()
    duration_minutes = max(1.0, (now - to_utc_naive(active_shift.start_time)).total_seconds() / 60.0)
    
    active_shift.end_time = now
    active_shift.duration_minutes = round(duration_minutes, 1)
    if shift_in.notes:
        active_shift.notes = (active_shift.notes or "") + " - " + shift_in.notes

    db.commit()
    db.refresh(active_shift)

    duration_hours = round(duration_minutes / 60.0, 2)
    log_action(
        db,
        username=current_user.username,
        action="CLOCK_OUT",
        entity="EmployeeShift",
        entity_id=str(active_shift.id),
        details=f"ثبت خروج شیفت کاری برای {emp.name} (مدت: {duration_hours} ساعت)",
        user_id=current_user.id
    )
    return active_shift

@router.get("/{employee_id}/shifts", response_model=List[EmployeeShiftOut])
def get_employee_shifts(
    employee_id: int,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="کارمند یافت نشد")
    _verify_staff_shift_ownership(current_user, emp)
    return (
        db.query(EmployeeShift)
        .filter(EmployeeShift.employee_id == employee_id)
        .order_by(desc(EmployeeShift.start_time))
        .offset(skip)
        .limit(limit)
        .all()
    )

@router.get("/attendance/summary")
def get_attendance_summary(
    period: str = Query("daily"),
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    now = datetime.utcnow()
    if period == "daily":
        start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "weekly":
        start_date = now - timedelta(days=7)
    else:
        start_date = now - timedelta(days=30)

    shifts = (
        db.query(EmployeeShift)
        .filter(EmployeeShift.start_time >= start_date)
        .order_by(desc(EmployeeShift.start_time))
        .all()
    )

    employees = db.query(Employee).all()
    emp_map = {e.id: e.name for e in employees}

    hours_by_emp = {}
    for s in shifts:
        dur = (s.duration_minutes or 0) / 60.0
        emp_name = emp_map.get(s.employee_id, f"کارمند #{s.employee_id}")
        hours_by_emp[emp_name] = round(hours_by_emp.get(emp_name, 0.0) + dur, 2)

    return {
        "period": period,
        "start_date": start_date,
        "total_shifts_count": len(shifts),
        "total_hours": round(sum(hours_by_emp.values()), 2),
        "employee_breakdown": [{"name": k, "hours": v} for k, v in hours_by_emp.items()],
        "shifts": [
            {
                "id": s.id,
                "employee_name": emp_map.get(s.employee_id, ""),
                "start_time": s.start_time,
                "end_time": s.end_time,
                "duration_minutes": s.duration_minutes
            }
            for s in shifts[:50]
        ]
    }

@router.get("/shifts/all", response_model=List[EmployeeShiftDetailOut])
@router.get("/shifts/history", response_model=List[EmployeeShiftDetailOut])
def list_all_shifts(
    employee_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    query = db.query(EmployeeShift).join(Employee, EmployeeShift.employee_id == Employee.id)
    if employee_id:
        query = query.filter(EmployeeShift.employee_id == employee_id)
    if start_date:
        query = query.filter(EmployeeShift.start_time >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        query = query.filter(EmployeeShift.start_time <= datetime.combine(end_date, datetime.max.time()))

    shifts = query.order_by(desc(EmployeeShift.start_time)).offset(skip).limit(limit).all()
    results = []
    for s in shifts:
        out = EmployeeShiftDetailOut.from_orm(s)
        out.employee_name = s.employee.name if s.employee else f"کارمند #{s.employee_id}"
        out.employee_role = s.employee.role if s.employee else "staff"
        results.append(out)
    return results

@router.put("/shifts/{shift_id}", response_model=EmployeeShiftDetailOut)
def update_shift(
    shift_id: int,
    shift_in: EmployeeShiftUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    shift = db.query(EmployeeShift).filter(EmployeeShift.id == shift_id).first()
    if not shift:
        raise HTTPException(status_code=404, detail="شیفت کاری یافت نشد")

    fields_set = getattr(shift_in, "model_fields_set", getattr(shift_in, "__fields_set__", set()))
    if "start_time" in fields_set and shift_in.start_time is not None:
        shift.start_time = to_utc_naive(shift_in.start_time)
    if "end_time" in fields_set:
        shift.end_time = to_utc_naive(shift_in.end_time)
    if "notes" in fields_set:
        shift.notes = shift_in.notes

    if shift.end_time and shift.start_time:
        st = to_utc_naive(shift.start_time)
        et = to_utc_naive(shift.end_time)
        if et < st:
            raise HTTPException(status_code=400, detail="زمان پایان شیفت نمی‌تواند قبل از زمان شروع باشد")
        dur = max(0.0, (et - st).total_seconds() / 60.0)
        shift.duration_minutes = round(dur, 1)
    else:
        shift.duration_minutes = None

    db.commit()
    db.refresh(shift)

    emp_name = shift.employee.name if shift.employee else f"#{shift.employee_id}"
    log_action(
        db,
        username=manager.username,
        action="UPDATE_SHIFT",
        entity="EmployeeShift",
        entity_id=str(shift.id),
        details=f"ویرایش ساعات شیفت کاری {emp_name}: شروع {shift.start_time} - پایان {shift.end_time}",
        user_id=manager.id
    )

    out = EmployeeShiftDetailOut.from_orm(shift)
    out.employee_name = shift.employee.name if shift.employee else ""
    out.employee_role = shift.employee.role if shift.employee else "staff"
    return out

@router.delete("/shifts/{shift_id}")
def delete_shift(
    shift_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    shift = db.query(EmployeeShift).filter(EmployeeShift.id == shift_id).first()
    if not shift:
        raise HTTPException(status_code=404, detail="شیفت کاری یافت نشد")

    emp_name = shift.employee.name if shift.employee else f"#{shift.employee_id}"
    db.delete(shift)
    db.commit()

    log_action(
        db,
        username=manager.username,
        action="DELETE_SHIFT",
        entity="EmployeeShift",
        entity_id=str(shift_id),
        details=f"حذف شیفت کاری مربوط به {emp_name}",
        user_id=manager.id
    )
    return {"message": "شیفت کاری با موفقیت حذف شد"}

@router.delete("/{employee_id}")
def delete_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="کارمند یافت نشد")
    if emp.role == "admin" and manager.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="فقط مدیرکل (Super Admin) مجاز به حذف کارمند با نقش مدیرکل است"
        )

    name = emp.name
    db.delete(emp)
    db.commit()
    log_action(
        db,
        username=manager.username,
        action="DELETE_EMPLOYEE",
        entity="Employee",
        entity_id=str(employee_id),
        details=f"حذف کارمند {name}",
        user_id=manager.id
    )
    return {"message": f"کارمند '{name}' با موفقیت حذف شد"}

@router.post("/{employee_id}/account", response_model=EmployeeOut)
def set_employee_account(
    employee_id: int,
    account_in: EmployeeSetPassword,
    db: Session = Depends(get_db),
    admin: User = Depends(require_manager_or_admin)
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="کارمند یافت نشد")
    if emp.role == "admin" and admin.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="فقط مدیرکل (Super Admin) مجاز به تغییر حساب یا رمز عبور مدیرکل است"
        )
    
    target_username = account_in.username or emp.username
    if not target_username:
        raise HTTPException(status_code=400, detail="نام کاربری برای ایجاد حساب الزامی است")

    user = None
    if emp.user_id:
        user = db.query(User).filter(User.id == emp.user_id).first()
    if not user:
        user = db.query(User).filter(User.username == target_username).first()

    if user and user.role == "admin" and admin.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="فقط مدیرکل (Super Admin) مجاز به تغییر حساب کاربری مدیرکل است"
        )

    if user:
        if user.username != target_username:
            existing = db.query(User).filter(User.username == target_username, User.id != user.id).first()
            if existing:
                raise HTTPException(status_code=400, detail=f"نام کاربری '{target_username}' قبلاً استفاده شده است")
            user.username = target_username
        user.hashed_password = get_password_hash(account_in.password)
        user.role = emp.role
        user.full_name = emp.name
        user.is_active = True
    else:
        existing = db.query(User).filter(User.username == target_username).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"نام کاربری '{target_username}' قبلاً استفاده شده است")
        user = User(
            username=target_username,
            email=f"{target_username}@cafe.local",
            full_name=emp.name,
            role=emp.role,
            is_active=True,
            hashed_password=get_password_hash(account_in.password)
        )
        db.add(user)
        db.flush()

    emp.user_id = user.id
    emp.username = user.username
    db.commit()
    db.refresh(emp)

    log_action(
        db,
        username=admin.username,
        action="SET_EMPLOYEE_ACCOUNT",
        entity="Employee",
        entity_id=str(emp.id),
        details=f"تنظیم کلمه عبور و حساب ورود برای {emp.name} ({emp.username})",
        user_id=admin.id
    )
    return emp


@router.put("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    emp_in: EmployeeUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    emp = db.query(Employee).filter(Employee.id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="کارمند یافت نشد")
    if (emp.role == "admin" or emp_in.role == "admin") and manager.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="فقط مدیرکل (Super Admin) مجاز به ویرایش یا اعطای نقش مدیرکل است"
        )

    if emp_in.phone and emp_in.phone != emp.phone:
        existing = db.query(Employee).filter(Employee.phone == emp_in.phone, Employee.id != employee_id).first()
        if existing:
            raise HTTPException(status_code=400, detail="شماره تلفن وارد شده متعلق به کارمند دیگری است")
        emp.phone = emp_in.phone

    if emp_in.username and emp_in.username != emp.username:
        existing_u = db.query(User).filter(User.username == emp_in.username).first()
        if existing_u and existing_u.id != emp.user_id:
            raise HTTPException(status_code=400, detail="این نام کاربری قبلاً استفاده شده است")
        emp.username = emp_in.username

    if emp_in.name is not None:
        emp.name = emp_in.name
    if emp_in.role is not None:
        emp.role = emp_in.role
    if emp_in.is_active is not None:
        emp.is_active = emp_in.is_active
    if emp_in.notes is not None:
        emp.notes = emp_in.notes

    if emp.user_id:
        user = db.query(User).filter(User.id == emp.user_id).first()
        if user:
            if emp_in.name is not None:
                user.full_name = emp_in.name
            if emp_in.username is not None:
                user.username = emp_in.username
                user.email = f"{emp_in.username}@cafe.local"
            if emp_in.role is not None:
                user.role = emp_in.role
            if emp_in.is_active is not None:
                user.is_active = emp_in.is_active

    db.commit()
    db.refresh(emp)

    log_action(
        db,
        username=manager.username,
        action="UPDATE_EMPLOYEE",
        entity="Employee",
        entity_id=str(emp.id),
        details=f"ویرایش مشخصات کارمند {emp.name} (نام کاربری: {emp.username})",
        user_id=manager.id
    )
    return emp
