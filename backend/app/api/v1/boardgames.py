import io
import base64
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.boardgame import Boardgame
from app.models.shelf import ShelfPosition
from app.schemas.boardgame import BoardgameOut, BoardgameCreate, BoardgameUpdate, BoardgameDetailOut
from app.services.audit_service import log_action

router = APIRouter()

from app.core.qr import generate_qr_data_url

@router.get("", response_model=List[BoardgameOut])
def list_boardgames(
    search: Optional[str] = None,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    players: Optional[int] = None,
    shelf_id: Optional[int] = None,
    skip: int = 0,
    limit: int = Query(1000, le=5000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Boardgame)
    if search:
        search_filter = f"%{search}%"
        query = query.filter(
            or_(
                Boardgame.name.ilike(search_filter),
                Boardgame.persian_name.ilike(search_filter),
                Boardgame.english_name.ilike(search_filter),
                Boardgame.qr_code_identifier.ilike(search_filter),
                Boardgame.category.ilike(search_filter)
            )
        )
    if category:
        query = query.filter(Boardgame.category == category)
    if difficulty:
        query = query.filter(Boardgame.difficulty == difficulty)
    if status_filter:
        st = status_filter.strip().lower()
        if st in ("available", "موجود", "در دسترس"):
            query = query.filter(
                or_(
                    func.lower(Boardgame.status) == "available",
                    Boardgame.status == "موجود",
                    Boardgame.status == "در دسترس",
                    Boardgame.status.is_(None)
                )
            )
        else:
            query = query.filter(func.lower(Boardgame.status) == st)
    if players:
        query = query.filter(Boardgame.min_players <= players, Boardgame.max_players >= players)
    if shelf_id:
        query = query.join(ShelfPosition).filter(ShelfPosition.shelf_id == shelf_id)
        
    games = query.order_by(Boardgame.persian_name).offset(skip).limit(limit).all()
    results = []
    for g in games:
        g_out = BoardgameOut.from_orm(g)
        g_out.qr_svg = generate_qr_data_url(g.qr_code_identifier)
        results.append(g_out)
    return results

@router.get("/qr/{qr_code}", response_model=BoardgameDetailOut)
def get_by_qr_code(
    qr_code: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    game = db.query(Boardgame).filter(Boardgame.qr_code_identifier == qr_code).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم با این کد شناسایی یافت نشد")
    
    result = BoardgameDetailOut.from_orm(game)
    result.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return result

@router.get("/{boardgame_id}", response_model=BoardgameDetailOut)
def get_boardgame(
    boardgame_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم یافت نشد")
        
    result = BoardgameDetailOut.from_orm(game)
    result.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return result

@router.post("", response_model=BoardgameOut)
def create_boardgame(
    game_in: BoardgameCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    # Auto-generate QR code if not provided
    qr = getattr(game_in, "qr_code_identifier", None)
    if not qr:
        max_id = db.query(func.max(Boardgame.id)).scalar() or 0
        candidate_num = max_id + 1
        while db.query(Boardgame).filter(Boardgame.qr_code_identifier == f"BG-{candidate_num:04d}").first():
            candidate_num += 1
        qr = f"BG-{candidate_num:04d}"

    existing_qr = db.query(Boardgame).filter(Boardgame.qr_code_identifier == qr).first()
    if existing_qr:
        raise HTTPException(status_code=400, detail="کد QR تکراری است")

    if game_in.shelf_position_id:
        pos = db.query(ShelfPosition).filter(ShelfPosition.id == game_in.shelf_position_id).first()
        if not pos:
            raise HTTPException(status_code=404, detail="موقعیت قفسه انتخابی معتبر نیست")
        pos.is_occupied = True

    game = Boardgame(
        name=game_in.name,
        persian_name=game_in.persian_name,
        english_name=game_in.english_name,
        description=game_in.description,
        min_players=game_in.min_players,
        max_players=game_in.max_players,
        estimated_play_time=game_in.estimated_play_time,
        category=game_in.category,
        difficulty=game_in.difficulty,
        shelf_position_id=game_in.shelf_position_id,
        status=game_in.status,
        total_copies=getattr(game_in, "total_copies", 1),
        notes=game_in.notes,
        image_url=game_in.image_url,
        qr_code_identifier=qr
    )
    db.add(game)
    db.commit()
    db.refresh(game)
    log_action(db, username=manager.username, action="CREATE_BOARDGAME", entity="Boardgame", entity_id=str(game.id), details=f"افزودن بازی جدید {game.persian_name}", user_id=manager.id)
    res = BoardgameOut.from_orm(game)
    res.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return res

@router.put("/{boardgame_id}", response_model=BoardgameOut)
def update_boardgame(
    boardgame_id: int,
    game_in: BoardgameUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم یافت نشد")
        
    old_pos_id = game.shelf_position_id
    update_data = game_in.dict(exclude_unset=True)

    # Shelf position adjustment
    if "shelf_position_id" in update_data:
        new_pos_id = update_data["shelf_position_id"]
        if old_pos_id != new_pos_id:
            if old_pos_id:
                old_pos = db.query(ShelfPosition).filter(ShelfPosition.id == old_pos_id).first()
                if old_pos:
                    old_pos.is_occupied = False
            if new_pos_id:
                new_pos = db.query(ShelfPosition).filter(ShelfPosition.id == new_pos_id).first()
                if not new_pos:
                    raise HTTPException(status_code=404, detail="موقعیت قفسه انتخابی معتبر نیست")
                new_pos.is_occupied = True

    for field, val in update_data.items():
        setattr(game, field, val)

    db.commit()
    db.refresh(game)
    log_action(db, username=manager.username, action="UPDATE_BOARDGAME", entity="Boardgame", entity_id=str(game.id), details=f"ویرایش بازی {game.persian_name}", user_id=manager.id)
    res = BoardgameOut.from_orm(game)
    res.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return res

@router.delete("/{boardgame_id}")
def delete_boardgame(
    boardgame_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم یافت نشد")
        
    if game.status == "In Use":
        raise HTTPException(status_code=400, detail="این بازی هم‌اکنون روی یک میز در حال بازی است و امکان حذف آن نیست")

    if game.shelf_position:
        game.shelf_position.is_occupied = False

    name = game.persian_name
    db.delete(game)
    db.commit()
    log_action(db, username=manager.username, action="DELETE_BOARDGAME", entity="Boardgame", entity_id=str(boardgame_id), details=f"حذف بازی {name}", user_id=manager.id)
    return {"message": f"بازی '{name}' با موفقیت حذف شد"}
