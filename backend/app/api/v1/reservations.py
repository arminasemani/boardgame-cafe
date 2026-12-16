from typing import List, Optional
from datetime import datetime, date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_salon_or_above
from app.models.user import User
from app.models.reservation import Reservation
from app.models.table import CafeTable
from app.models.customer import Customer
from app.schemas.reservation import (
    ReservationOut, ReservationCreate, ReservationUpdate
)
from app.services.reservation_service import (
    find_reservation_conflicts,
    to_tehran_naive,
)
from app.core.time_utils import (
    now_utc_naive,
    tehran_local_to_utc_naive,
    to_utc_naive,
)
from app.services.audit_service import log_action

router = APIRouter()

@router.get("", response_model=List[ReservationOut])
def list_reservations(
    reservation_date: Optional[date] = None,
    table_id: Optional[int] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    phone: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Reservation)
    if reservation_date:
        query = query.filter(Reservation.reservation_date == reservation_date)
    if table_id:
        query = query.filter(Reservation.table_id == table_id)
    if status_filter:
        query = query.filter(Reservation.status == status_filter)
    if phone:
        query = query.filter(Reservation.customer_phone.contains(phone))
        
    return query.order_by(desc(Reservation.start_time)).offset(skip).limit(limit).all()

@router.post("", response_model=ReservationOut)
def create_reservation(
    res_in: ReservationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == res_in.table_id).with_for_update().first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
        
    res_in.start_time = tehran_local_to_utc_naive(res_in.start_time)
    res_in.end_time = tehran_local_to_utc_naive(res_in.end_time)
    if res_in.end_time <= res_in.start_time:
        raise HTTPException(status_code=400, detail="زمان پایان رزرو باید بعد از زمان شروع باشد")
    # Check double-booking conflicts for both Table and Boardgame copies
    conflict_data = find_reservation_conflicts(
        db=db,
        table_id=res_in.table_id,
        start_time=res_in.start_time,
        end_time=res_in.end_time,
        boardgame_id=res_in.boardgame_id
    )
    if conflict_data["table_conflicts"]:
        conflict = conflict_data["table_conflicts"][0]
        start_str = to_tehran_naive(conflict.start_time).strftime("%H:%M")
        end_str = to_tehran_naive(conflict.end_time).strftime("%H:%M")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"تداخل زمانی در رزرو: میز {table.table_number} در بازه زمانی {start_str} تا {end_str} توسط {conflict.customer_name} رزرو شده است."
        )

    if conflict_data["boardgame_conflict"]:
        bg_c = conflict_data["boardgame_conflict"]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"تداخل در موجودی بازی: تمام {bg_c['total_copies']} نسخه فیزیکی بردگیم '{bg_c['boardgame_name']}' در این بازه زمانی رزرو یا روی میزهای دیگر در حال استفاده است."
        )

    # Optional lookup/association of customer
    cust_id = res_in.customer_id
    if not cust_id and res_in.customer_phone:
        existing_cust = db.query(Customer).filter(Customer.phone == res_in.customer_phone).first()
        if existing_cust:
            cust_id = existing_cust.id

    reservation = Reservation(
        customer_name=res_in.customer_name,
        customer_phone=res_in.customer_phone,
        customer_id=cust_id,
        table_id=res_in.table_id,
        boardgame_id=res_in.boardgame_id,
        number_of_people=res_in.number_of_people,
        reservation_date=res_in.reservation_date,
        start_time=res_in.start_time,
        end_time=res_in.end_time,
        status=res_in.status,
        notes=res_in.notes,
        created_at=now_utc_naive()
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_RESERVATION",
        entity="Reservation",
        entity_id=str(reservation.id),
        details=f"ثبت رزرو برای {reservation.customer_name} روی میز {table.table_number}",
        user_id=current_user.id
    )
    return reservation

@router.put("/{reservation_id}", response_model=ReservationOut)
def update_reservation(
    reservation_id: int,
    res_in: ReservationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    res = db.query(Reservation).filter(Reservation.id == reservation_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="رزرو یافت نشد")

    update_data = res_in.dict(exclude_unset=True)
    
    if "start_time" in update_data and update_data["start_time"] is not None:
        update_data["start_time"] = tehran_local_to_utc_naive(update_data["start_time"])
    if "end_time" in update_data and update_data["end_time"] is not None:
        update_data["end_time"] = tehran_local_to_utc_naive(update_data["end_time"])
    target_table_id = update_data.get("table_id", res.table_id)
    target_start = to_utc_naive(update_data.get("start_time", res.start_time))
    target_end = to_utc_naive(update_data.get("end_time", res.end_time))
    if target_start and target_end and target_end <= target_start:
        raise HTTPException(status_code=400, detail="زمان پایان رزرو باید بعد از زمان شروع باشد")
    target_bg_id = update_data.get("boardgame_id", res.boardgame_id)
    
    if "table_id" in update_data or "start_time" in update_data or "end_time" in update_data or "boardgame_id" in update_data:
        conflict_data = find_reservation_conflicts(
            db=db,
            table_id=target_table_id,
            start_time=target_start,
            end_time=target_end,
            boardgame_id=target_bg_id,
            exclude_id=reservation_id
        )
        if conflict_data["table_conflicts"]:
            conflict = conflict_data["table_conflicts"][0]
            raise HTTPException(
                status_code=400,
                detail=f"تداخل زمانی با رزرو شماره {conflict.id} ({conflict.customer_name})"
            )
        if conflict_data["boardgame_conflict"]:
            bg_c = conflict_data["boardgame_conflict"]
            raise HTTPException(
                status_code=400,
                detail=f"تداخل در موجودی بازی: تمام {bg_c['total_copies']} نسخه فیزیکی بردگیم '{bg_c['boardgame_name']}' رزرو هستند."
            )

    for field, val in update_data.items():
        setattr(res, field, val)

    db.commit()
    db.refresh(res)

    log_action(
        db,
        username=current_user.username,
        action="UPDATE_RESERVATION",
        entity="Reservation",
        entity_id=str(res.id),
        details=f"بروزرسانی رزرو {res.customer_name} (وضعیت: {res.status})",
        user_id=current_user.id
    )
    return res

@router.delete("/{reservation_id}")
def delete_reservation(
    reservation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    res = db.query(Reservation).filter(Reservation.id == reservation_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="رزرو یافت نشد")
        
    db.delete(res)
    db.commit()
    log_action(
        db,
        username=current_user.username,
        action="DELETE_RESERVATION",
        entity="Reservation",
        entity_id=str(reservation_id),
        details=f"حذف رزرو شماره {reservation_id}",
        user_id=current_user.id
    )
    return {"message": "رزرو با موفقیت حذف شد"}
