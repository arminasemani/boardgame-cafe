from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_manager_or_admin, require_salon_or_above
from app.models.user import User
from app.models.table import CafeTable
from app.models.session import GameSession, SessionParticipant
from app.models.game_service import GameServiceItem, SessionGameService
from app.schemas.game_service import (
    GameServiceItemCreate, GameServiceItemUpdate, GameServiceItemOut,
    SessionGameServiceCreate, SessionGameServiceOut
)
from app.services.audit_service import log_action

router = APIRouter()


@router.get("", response_model=List[GameServiceItemOut])
def list_game_service_items(
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(GameServiceItem)
    if is_active is not None:
        query = query.filter(GameServiceItem.is_active == is_active)
    return query.order_by(GameServiceItem.category, GameServiceItem.name).all()


@router.post("", response_model=GameServiceItemOut, status_code=status.HTTP_201_CREATED)
def create_game_service_item(
    payload: GameServiceItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    now = datetime.utcnow()
    item = GameServiceItem(
        name=payload.name.strip(),
        category=payload.category.strip() or "رویداد و ایونت",
        description=payload.description.strip() if payload.description else None,
        price=float(payload.price),
        cafe_share_percent=float(payload.cafe_share_percent),
        is_active=True,
        created_at=now
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_GAME_SERVICE_ITEM",
        entity="GameServiceItem",
        entity_id=str(item.id),
        details=f"تعریف خدمت بازی جدید: {item.name} با تعرفه {int(item.price):,} تومان",
        user_id=current_user.id
    )
    return item


@router.get("/{id}", response_model=GameServiceItemOut)
def get_game_service_item(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    item = db.query(GameServiceItem).filter(GameServiceItem.id == id).first()
    if not item:
        raise HTTPException(status_code=404, detail="خدمت بازی مورد نظر یافت نشد")
    return item


@router.put("/{id}", response_model=GameServiceItemOut)
def update_game_service_item(
    id: int,
    payload: GameServiceItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    item = db.query(GameServiceItem).filter(GameServiceItem.id == id).first()
    if not item:
        raise HTTPException(status_code=404, detail="خدمت بازی مورد نظر یافت نشد")

    if payload.name is not None:
        item.name = payload.name.strip()
    if payload.category is not None:
        item.category = payload.category.strip()
    if payload.description is not None:
        item.description = payload.description.strip() if payload.description else None
    if payload.price is not None:
        item.price = float(payload.price)
    if payload.cafe_share_percent is not None:
        item.cafe_share_percent = float(payload.cafe_share_percent)
    if payload.is_active is not None:
        item.is_active = payload.is_active

    db.commit()
    db.refresh(item)

    log_action(
        db,
        username=current_user.username,
        action="UPDATE_GAME_SERVICE_ITEM",
        entity="GameServiceItem",
        entity_id=str(item.id),
        details=f"ویرایش خدمت بازی: {item.name}",
        user_id=current_user.id
    )
    return item


@router.delete("/{id}")
def delete_game_service_item(
    id: int,
    permanent: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    item = db.query(GameServiceItem).filter(GameServiceItem.id == id).first()
    if not item:
        raise HTTPException(status_code=404, detail="خدمت بازی مورد نظر یافت نشد")

    item_name = item.name
    if permanent:
        db.query(SessionGameService).filter(SessionGameService.game_service_id == id).delete(synchronize_session=False)
        db.delete(item)
        db.commit()

        log_action(
            db,
            username=current_user.username,
            action="PERMANENT_DELETE_GAME_SERVICE_ITEM",
            entity="GameServiceItem",
            entity_id=str(id),
            details=f"حذف دائمی خدمت بازی: {item_name}",
            user_id=current_user.id
        )
        return {"message": f"خدمت بازی «{item_name}» به صورت دائمی از سیستم حذف شد"}
    else:
        item.is_active = False
        db.commit()

        log_action(
            db,
            username=current_user.username,
            action="DEACTIVATE_GAME_SERVICE_ITEM",
            entity="GameServiceItem",
            entity_id=str(item.id),
            details=f"غیرفعال‌سازی خدمت بازی: {item_name}",
            user_id=current_user.id
        )
        return {"message": f"خدمت بازی «{item_name}» با موفقیت غیرفعال شد"}

@router.delete("/{id}/permanent")
def permanent_delete_game_service_item(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    return delete_game_service_item(id=id, permanent=True, db=db, current_user=current_user)



@router.get("/tables/{table_id}", response_model=List[SessionGameServiceOut])
def list_table_game_services(
    table_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if not table.current_session_id:
        return []

    services = db.query(SessionGameService).filter(
        SessionGameService.session_id == table.current_session_id,
        SessionGameService.is_paid == False
    ).order_by(SessionGameService.created_at.desc()).all()

    results = []
    for s in services:
        results.append(SessionGameServiceOut(
            id=s.id,
            session_id=s.session_id,
            table_id=s.table_id,
            game_service_id=s.game_service_id,
            game_service_name=s.service_item.name if s.service_item else "",
            participant_id=s.participant_id,
            participant_name=s.participant.name if s.participant else None,
            quantity=s.quantity,
            unit_price=s.unit_price,
            total_price=s.total_price,
            is_paid=s.is_paid,
            notes=s.notes,
            created_at=s.created_at
        ))
    return results


@router.post("/tables/{table_id}", response_model=SessionGameServiceOut, status_code=status.HTTP_201_CREATED)
def add_game_service_to_table(
    table_id: int,
    payload: SessionGameServiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    table = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not table:
        raise HTTPException(status_code=404, detail="میز مورد نظر یافت نشد")
    if not table.current_session_id:
        raise HTTPException(status_code=400, detail="این میز نشست بازی فعال ندارد")

    svc_item = db.query(GameServiceItem).filter(GameServiceItem.id == payload.game_service_id).first()
    if not svc_item or not svc_item.is_active:
        raise HTTPException(status_code=404, detail="خدمت بازی انتخابی فعال نیست یا یافت نشد")

    qty = max(1, int(payload.quantity or 1))
    unit_p = float(svc_item.price)

    s_entry = None
    for _ in range(qty):
        s_entry = SessionGameService(
            session_id=table.current_session_id,
            table_id=table.id,
            game_service_id=svc_item.id,
            participant_id=payload.participant_id,
            quantity=1,
            unit_price=unit_p,
            total_price=unit_p,
            is_paid=False,
            notes=payload.notes,
            created_at=datetime.utcnow()
        )
        db.add(s_entry)
    db.commit()
    db.refresh(s_entry)

    log_action(
        db,
        username=current_user.username,
        action="ADD_GAME_SERVICE_TO_TABLE",
        entity="SessionGameService",
        entity_id=str(s_entry.id),
        details=f"افزودن خدمت '{svc_item.name}' ({qty} عدد) به میز شماره {table.table_number}",
        user_id=current_user.id
    )

    return SessionGameServiceOut(
        id=s_entry.id,
        session_id=s_entry.session_id,
        table_id=s_entry.table_id,
        game_service_id=s_entry.game_service_id,
        game_service_name=svc_item.name,
        participant_id=s_entry.participant_id,
        participant_name=s_entry.participant.name if s_entry.participant else None,
        quantity=s_entry.quantity,
        unit_price=s_entry.unit_price,
        total_price=s_entry.total_price,
        is_paid=s_entry.is_paid,
        notes=s_entry.notes,
        created_at=s_entry.created_at
    )


@router.delete("/tables/{table_id}/{service_id}")
def remove_game_service_from_table(
    table_id: int,
    service_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    entry = db.query(SessionGameService).filter(
        SessionGameService.id == service_id,
        SessionGameService.table_id == table_id
    ).first()
    if not entry:
        raise HTTPException(status_code=404, detail="خدمت ثبت‌شده روی این میز یافت نشد")
    if entry.is_paid:
        raise HTTPException(status_code=400, detail="امکان حذف خدمت تسویه‌شده وجود ندارد")

    svc_name = entry.service_item.name if entry.service_item else "خدمت بازی"
    db.delete(entry)
    db.commit()

    log_action(
        db,
        username=current_user.username,
        action="REMOVE_GAME_SERVICE_FROM_TABLE",
        entity="SessionGameService",
        entity_id=str(service_id),
        details=f"حذف خدمت '{svc_name}' از میز",
        user_id=current_user.id
    )
    return {"message": f"خدمت '{svc_name}' با موفقیت از میز حذف شد"}
