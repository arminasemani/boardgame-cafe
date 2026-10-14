from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.shelf import Shelf, ShelfPosition
from app.models.boardgame import Boardgame
from app.schemas.shelf import ShelfOut, ShelfCreate, ShelfPositionOut, AddShelfSlotRequest
from app.services.audit_service import log_action

router = APIRouter()

@router.get("", response_model=List[ShelfOut])
def list_shelves(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return db.query(Shelf).order_by(Shelf.name).all()

@router.get("/positions/available", response_model=List[ShelfPositionOut])
def list_available_positions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return db.query(ShelfPosition).filter(ShelfPosition.is_occupied == False).all()

@router.post("", response_model=ShelfOut)
def create_shelf(
    shelf_in: ShelfCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    existing = db.query(Shelf).filter(Shelf.name == shelf_in.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="قفسه‌ای با این نام قبلاً ثبت شده است")
    
    shelf = Shelf(name=shelf_in.name, description=shelf_in.description)
    db.add(shelf)
    db.flush()

    # Generate grid of positions: Shelf -> Level -> Position
    for lvl in range(1, shelf_in.levels + 1):
        for pos in range(1, shelf_in.positions_per_level + 1):
            position_obj = ShelfPosition(
                shelf_id=shelf.id,
                level=lvl,
                position=pos,
                label=f"{shelf.name} ← طبقه {lvl} ← جایگاه {pos}",
                is_occupied=False
            )
            db.add(position_obj)

    db.commit()
    db.refresh(shelf)
    log_action(db, username=manager.username, action="CREATE_SHELF", entity="Shelf", entity_id=str(shelf.id), details=f"ایجاد قفسه {shelf.name} با {shelf_in.levels} طبقه و {shelf_in.positions_per_level} جایگاه", user_id=manager.id)
    return shelf


@router.post("/{shelf_id}/positions", response_model=ShelfPositionOut)
def add_shelf_slot(
    shelf_id: int,
    slot_in: AddShelfSlotRequest,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    shelf = db.query(Shelf).filter(Shelf.id == shelf_id).first()
    if not shelf:
        raise HTTPException(status_code=404, detail="قفسه یافت نشد")

    if slot_in.position is not None:
        new_pos = slot_in.position
        existing = db.query(ShelfPosition).filter(
            ShelfPosition.shelf_id == shelf_id,
            ShelfPosition.level == slot_in.level,
            ShelfPosition.position == new_pos
        ).first()
        if existing:
            max_pos = db.query(func.max(ShelfPosition.position)).filter(
                ShelfPosition.shelf_id == shelf_id,
                ShelfPosition.level == slot_in.level
            ).scalar()
            new_pos = (max_pos + 1) if max_pos is not None else 1
    else:
        max_pos = db.query(func.max(ShelfPosition.position)).filter(
            ShelfPosition.shelf_id == shelf_id,
            ShelfPosition.level == slot_in.level
        ).scalar()
        new_pos = (max_pos + 1) if max_pos is not None else 1

    label = slot_in.label or f"{shelf.name} ← طبقه {slot_in.level} ← جایگاه {new_pos}"

    pos_obj = ShelfPosition(
        shelf_id=shelf.id,
        level=slot_in.level,
        position=new_pos,
        label=label,
        is_occupied=False
    )
    db.add(pos_obj)
    db.commit()
    db.refresh(pos_obj)
    log_action(db, username=manager.username, action="ADD_SHELF_POSITION", entity="ShelfPosition", entity_id=str(pos_obj.id), details=f"افزودن جایگاه خالی به طبقه {slot_in.level} قفسه {shelf.name}", user_id=manager.id)
    return pos_obj

@router.delete("/{shelf_id}")
def delete_shelf(
    shelf_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    shelf = db.query(Shelf).filter(Shelf.id == shelf_id).first()
    if not shelf:
        raise HTTPException(status_code=404, detail="قفسه یافت نشد")
        
    occupied = db.query(ShelfPosition).filter(
        ShelfPosition.shelf_id == shelf_id,
        ShelfPosition.is_occupied == True
    ).count()
    if occupied > 0:
        raise HTTPException(status_code=400, detail="نمی‌توان قفسه‌ای که دارای بردگیم فعال است را حذف کرد")

    name = shelf.name
    db.delete(shelf)
    db.commit()
    log_action(db, username=manager.username, action="DELETE_SHELF", entity="Shelf", entity_id=str(shelf_id), details=f"حذف قفسه {name}", user_id=manager.id)
    return {"message": f"قفسه '{name}' با موفقیت حذف شد"}


@router.delete("/positions/{position_id}")
@router.delete("/{shelf_id}/positions/{position_id}")
def delete_shelf_position(
    position_id: int,
    shelf_id: int = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    q = db.query(ShelfPosition).filter(ShelfPosition.id == position_id)
    if shelf_id is not None:
        q = q.filter(ShelfPosition.shelf_id == shelf_id)
    pos = q.first()
    if not pos:
        raise HTTPException(status_code=404, detail="جایگاه قفسه یافت نشد")
    if pos.is_occupied:
        raise HTTPException(status_code=400, detail="نمی‌توان جایگاهی که دارای بردگیم است را حذف کرد")
    label = pos.label
    db.delete(pos)
    db.commit()
    log_action(db, username=manager.username, action="DELETE_SHELF_POSITION", entity="ShelfPosition", entity_id=str(position_id), details=f"حذف جایگاه {label}", user_id=manager.id)
    return {"message": f"جایگاه '{label}' با موفقیت حذف شد"}
