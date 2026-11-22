from typing import List, Dict, Optional, Set
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.api.deps import get_db, get_current_user, require_manager_or_admin, require_staff_or_above
from app.models.user import User
from app.models.shelf import Shelf, ShelfPosition
from app.models.boardgame import Boardgame
from app.schemas.shelf import (
    ShelfOut,
    ShelfCreate,
    ShelfPositionOut,
    AddShelfSlotRequest,
)
from app.services.audit_service import log_action

router = APIRouter()


class MoveBoardgamePositionRequest(BaseModel):
    boardgame_id: int = Field(..., description="شناسه بردگیم مورد نظر برای جابجایی")
    target_shelf_id: Optional[int] = Field(default=None, description="شناسه قفسه مقصد (یا خالی برای خارج کردن از قفسه)")
    target_level: Optional[int] = Field(default=None, ge=0, description="شماره طبقه مقصد")
    target_position: Optional[int] = Field(default=None, ge=1, description="شماره جایگاه مقصد در طبقه (۱ به بالا)")
    target_position_id: Optional[int] = Field(default=None, description="شناسه جایگاه مقصد")
    unassign: bool = Field(default=False, description="خارج کردن بازی از قفسه")


def _recompute_shelf_occupancy(db: Session, shelf_ids: Set[int]) -> None:
    """به‌روزرسانی دقیق وضعیت is_occupied تمامی جایگاه‌های قفسه‌های تغییریافته بر اساس بازی‌های متصل."""
    if not shelf_ids:
        return
    positions = db.query(ShelfPosition).filter(ShelfPosition.shelf_id.in_(list(shelf_ids))).all()
    if not positions:
        return
    pos_ids = [p.id for p in positions]
    occupied_ids = {
        r[0]
        for r in db.query(Boardgame.shelf_position_id)
        .filter(Boardgame.shelf_position_id.in_(pos_ids))
        .all()
        if r[0] is not None
    }
    for p in positions:
        p.is_occupied = p.id in occupied_ids


def _ensure_level_positions_map(
    db: Session, shelf: Shelf, level: int, required_max_pos: int
) -> Dict[int, ShelfPosition]:
    """تضمین وجود جایگاه‌های ۱ تا required_max_pos در طبقه مشخص‌شده و بازگرداندن دیکشنری {شماره_جایگاه: آبجکت_جایگاه}."""
    existing = (
        db.query(ShelfPosition)
        .filter(ShelfPosition.shelf_id == shelf.id, ShelfPosition.level == level)
        .order_by(ShelfPosition.position.asc())
        .all()
    )
    pos_map: Dict[int, ShelfPosition] = {p.position: p for p in existing}
    max_needed = max(required_max_pos, max(pos_map.keys()) if pos_map else 0)
    created_new = False
    for p_num in range(1, max_needed + 1):
        if p_num not in pos_map:
            new_slot = ShelfPosition(
                shelf_id=shelf.id,
                level=level,
                position=p_num,
                label=f"{shelf.name} ← طبقه {level} ← جایگاه {p_num}",
                is_occupied=False,
            )
            db.add(new_slot)
            pos_map[p_num] = new_slot
            created_new = True
    if created_new:
        db.flush()
    return pos_map


@router.get("", response_model=List[ShelfOut])
def list_shelves(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    shelves = db.query(Shelf).order_by(Shelf.name.asc()).all()
    if shelves:
        occupied_pos_ids = {
            r[0]
            for r in db.query(Boardgame.shelf_position_id)
            .filter(Boardgame.shelf_position_id.isnot(None))
            .all()
        }
        changed = False
        for s in shelves:
            s.positions.sort(key=lambda p: (int(p.level or 0), int(p.position or 0)))
            for p in s.positions:
                actual = p.id in occupied_pos_ids
                if bool(p.is_occupied) != actual:
                    p.is_occupied = actual
                    changed = True
        if changed:
            db.commit()
    return shelves


@router.get("/positions/available", response_model=List[ShelfPositionOut])
def list_available_positions(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    occupied_pos_ids = [
        r[0]
        for r in db.query(Boardgame.shelf_position_id)
        .filter(Boardgame.shelf_position_id.isnot(None))
        .all()
    ]
    q = db.query(ShelfPosition)
    if occupied_pos_ids:
        q = q.filter(~ShelfPosition.id.in_(occupied_pos_ids))
    return (
        q.order_by(ShelfPosition.shelf_id.asc(), ShelfPosition.level.asc(), ShelfPosition.position.asc())
        .all()
    )


@router.post("/move-boardgame")
def move_boardgame_position(
    payload: MoveBoardgamePositionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    """
    جابجایی بردگیم با Drag & Drop بین جایگاه‌ها، طبقات و قفسه‌ها:
    - در صورت انتقال به یک جایگاه پر در همان طبقه یا طبقه/قفسه دیگر، سایر بازی‌های آن طبقه به صورت خودکار
      یک واحد شیفت پیدا کرده و جایگاه خود را متناسب با بردگیم اضافه‌شده اصلاح می‌کنند.
    - در صورتی که تمام جایگاه‌های طبقه مقصد پر باشند، یک جایگاه جدید به انتهای آن طبقه اضافه می‌شود.
    - در طبقه مبدأ نیز پس از خروج بازی، بازی‌های بعدی شیفت پیدا می‌کنند تا ترتیب جایگاه‌ها پیوسته بماند.
    """
    game = db.query(Boardgame).filter(Boardgame.id == payload.boardgame_id).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم مورد نظر یافت نشد")

    old_pos = (
        db.query(ShelfPosition).filter(ShelfPosition.id == game.shelf_position_id).first()
        if game.shelf_position_id
        else None
    )
    src_shelf_id = old_pos.shelf_id if old_pos else None
    src_level = old_pos.level if old_pos else None
    src_pos_num = old_pos.position if old_pos else None

    affected_shelf_ids: Set[int] = set()
    affected_game_ids: Set[int] = {game.id}
    if src_shelf_id is not None:
        affected_shelf_ids.add(src_shelf_id)

    # حالت خارج کردن بازی از قفسه (Unassign)
    if payload.unassign or (payload.target_shelf_id is None and payload.target_position_id is None):
        game.shelf_position_id = None
        db.flush()
        if src_shelf_id is not None and src_level is not None and src_pos_num is not None:
            src_shelf = db.query(Shelf).filter(Shelf.id == src_shelf_id).first()
            if src_shelf:
                src_pos_map = _ensure_level_positions_map(db, src_shelf, src_level, src_pos_num)
                src_games = (
                    db.query(Boardgame)
                    .join(ShelfPosition, Boardgame.shelf_position_id == ShelfPosition.id)
                    .filter(
                        ShelfPosition.shelf_id == src_shelf_id,
                        ShelfPosition.level == src_level,
                        Boardgame.id != game.id,
                    )
                    .all()
                )
                src_game_by_pos: Dict[int, Boardgame] = {}
                for sg in sorted(src_games, key=lambda g: (g.shelf_position.position if g.shelf_position else 9999, g.id)):
                    p_idx = sg.shelf_position.position
                    while p_idx in src_game_by_pos:
                        p_idx += 1
                    src_game_by_pos[p_idx] = sg

                occupied_positions = sorted(src_game_by_pos.keys())
                for p_idx in occupied_positions:
                    if p_idx > src_pos_num and (p_idx - 1) not in src_game_by_pos and (p_idx - 1) in src_pos_map:
                        moving_g = src_game_by_pos.pop(p_idx)
                        moving_g.shelf_position_id = src_pos_map[p_idx - 1].id
                        src_game_by_pos[p_idx - 1] = moving_g
                        affected_game_ids.add(moving_g.id)
                db.flush()

        _recompute_shelf_occupancy(db, affected_shelf_ids)
        db.commit()
        return {
            "status": "success",
            "message": f"بازی «{game.persian_name}» از قفسه خارج شد",
            "boardgame_id": game.id,
            "affected_game_ids": list(affected_game_ids),
        }

    # استخراج مشخصات مقصد (قفسه، طبقه، جایگاه)
    target_shelf_id = payload.target_shelf_id
    target_level = payload.target_level
    target_position = payload.target_position

    if payload.target_position_id is not None:
        target_pos_obj = db.query(ShelfPosition).filter(ShelfPosition.id == payload.target_position_id).first()
        if not target_pos_obj:
            raise HTTPException(status_code=404, detail="جایگاه مقصد یافت نشد")
        target_shelf_id = target_pos_obj.shelf_id
        target_level = target_pos_obj.level
        target_position = target_pos_obj.position

    if target_shelf_id is None or target_level is None:
        raise HTTPException(status_code=400, detail="مشخصات قفسه و طبقه مقصد الزامی است")

    target_shelf = db.query(Shelf).filter(Shelf.id == target_shelf_id).first()
    if not target_shelf:
        raise HTTPException(status_code=404, detail="قفسه مقصد یافت نشد")

    affected_shelf_ids.add(target_shelf_id)

    dst_pos_map = _ensure_level_positions_map(db, target_shelf, target_level, int(target_position or 1))

    # واکشی تمام بردگیم‌های موجود در طبقه مقصد (به جز بازی در حال جابجایی)
    dst_games = (
        db.query(Boardgame)
        .join(ShelfPosition, Boardgame.shelf_position_id == ShelfPosition.id)
        .filter(
            ShelfPosition.shelf_id == target_shelf_id,
            ShelfPosition.level == target_level,
            Boardgame.id != game.id,
        )
        .all()
    )
    dst_game_by_pos: Dict[int, Boardgame] = {}
    for dg in sorted(dst_games, key=lambda g: (g.shelf_position.position if g.shelf_position else 9999, g.id)):
        p_idx = dg.shelf_position.position
        while p_idx in dst_game_by_pos:
            p_idx += 1
        dst_game_by_pos[p_idx] = dg

    if target_position is None:
        # اگر روی کل طبقه رها شده باشد: اولین جایگاه خالی، یا انتهای طبقه
        candidate = 1
        while candidate in dst_game_by_pos:
            candidate += 1
        dst_pos_num = candidate
    else:
        dst_pos_num = max(1, int(target_position))

    # اگر مبدأ و مقصد دقیقاً یک جایگاه واحد باشند، نیازی به تغییر نیست
    if src_shelf_id == target_shelf_id and src_level == target_level and src_pos_num == dst_pos_num:
        return {
            "status": "unchanged",
            "message": "جایگاه بازی تغییری نکرد",
            "boardgame_id": game.id,
            "affected_game_ids": [game.id],
        }

    # حالت اول: جابجایی در همان قفسه و همان طبقه
    if src_shelf_id == target_shelf_id and src_level == target_level and src_pos_num is not None:
        max_pos_needed = max([dst_pos_num, src_pos_num] + list(dst_game_by_pos.keys()) + [1])
        dst_pos_map = _ensure_level_positions_map(db, target_shelf, target_level, max_pos_needed)

        if dst_pos_num in dst_game_by_pos:
            if src_pos_num < dst_pos_num:
                # پیدا کردن نزدیک‌ترین جایگاه خالی سمت چپ dst_pos_num (حداقل src_pos_num خالی است)
                empty_slot = src_pos_num
                for cand in range(dst_pos_num - 1, src_pos_num - 1, -1):
                    if cand not in dst_game_by_pos:
                        empty_slot = cand
                        break
                for p_idx in range(empty_slot + 1, dst_pos_num + 1):
                    moving_g = dst_game_by_pos.pop(p_idx)
                    dst_game_by_pos[p_idx - 1] = moving_g
                    affected_game_ids.add(moving_g.id)
            else:
                # src_pos_num > dst_pos_num: پیدا کردن نزدیک‌ترین جایگاه خالی سمت راست dst_pos_num
                empty_slot = src_pos_num
                for cand in range(dst_pos_num + 1, src_pos_num + 1):
                    if cand not in dst_game_by_pos:
                        empty_slot = cand
                        break
                for p_idx in range(empty_slot - 1, dst_pos_num - 1, -1):
                    moving_g = dst_game_by_pos.pop(p_idx)
                    dst_game_by_pos[p_idx + 1] = moving_g
                    affected_game_ids.add(moving_g.id)

        dst_game_by_pos[dst_pos_num] = game

        max_final_pos = max(dst_game_by_pos.keys()) if dst_game_by_pos else dst_pos_num
        dst_pos_map = _ensure_level_positions_map(db, target_shelf, target_level, max_final_pos)
        for p_idx, g_obj in dst_game_by_pos.items():
            g_obj.shelf_position_id = dst_pos_map[p_idx].id
            g_obj.custom_position_text = None

        db.flush()

    # حالت دوم: انتقال به قفسه یا طبقه‌ای دیگر (یا بازی بدون جایگاه قبلی)
    else:
        # ۱. در صورت وجود مبدأ قبلی، جایگاه‌های طبقه مبدأ را پس از خروج بازی مرتب/شیفت می‌کنیم
        if src_shelf_id is not None and src_level is not None and src_pos_num is not None:
            src_shelf = db.query(Shelf).filter(Shelf.id == src_shelf_id).first()
            if src_shelf:
                src_pos_map = _ensure_level_positions_map(db, src_shelf, src_level, src_pos_num)
                src_games = (
                    db.query(Boardgame)
                    .join(ShelfPosition, Boardgame.shelf_position_id == ShelfPosition.id)
                    .filter(
                        ShelfPosition.shelf_id == src_shelf_id,
                        ShelfPosition.level == src_level,
                        Boardgame.id != game.id,
                    )
                    .all()
                )
                src_game_by_pos: Dict[int, Boardgame] = {}
                for sg in sorted(src_games, key=lambda g: (g.shelf_position.position if g.shelf_position else 9999, g.id)):
                    p_idx = sg.shelf_position.position
                    while p_idx in src_game_by_pos:
                        p_idx += 1
                    src_game_by_pos[p_idx] = sg

                for p_idx in sorted(list(src_game_by_pos.keys())):
                    if p_idx > src_pos_num and (p_idx - 1) not in src_game_by_pos and (p_idx - 1) in src_pos_map:
                        moving_g = src_game_by_pos.pop(p_idx)
                        moving_g.shelf_position_id = src_pos_map[p_idx - 1].id
                        moving_g.custom_position_text = None
                        src_game_by_pos[p_idx - 1] = moving_g
                        affected_game_ids.add(moving_g.id)
                db.flush()

        # ۲. درج بازی در طبقه مقصد و شیفت دادن بازی‌های موجود در آن طبقه به سمت راست
        if dst_pos_num in dst_game_by_pos:
            # پیدا کردن اولین جایگاه خالی بعد از dst_pos_num
            first_empty = dst_pos_num + 1
            while first_empty in dst_game_by_pos:
                first_empty += 1

            dst_pos_map = _ensure_level_positions_map(db, target_shelf, target_level, first_empty)

            for p_idx in range(first_empty - 1, dst_pos_num - 1, -1):
                moving_g = dst_game_by_pos.pop(p_idx)
                dst_game_by_pos[p_idx + 1] = moving_g
                affected_game_ids.add(moving_g.id)

        dst_game_by_pos[dst_pos_num] = game
        max_final_pos = max(dst_game_by_pos.keys()) if dst_game_by_pos else dst_pos_num
        dst_pos_map = _ensure_level_positions_map(db, target_shelf, target_level, max_final_pos)

        for p_idx, g_obj in dst_game_by_pos.items():
            g_obj.shelf_position_id = dst_pos_map[p_idx].id
            g_obj.custom_position_text = None

        db.flush()

    _recompute_shelf_occupancy(db, affected_shelf_ids)
    db.commit()
    db.refresh(game)

    # همگام‌سازی موقعیت جدید (قفسه و طبقه) در Google Sheets
    try:
        from app.services.google_sheets_service import sheet_sync_manager
        for gid in affected_game_ids:
            sheet_sync_manager.enqueue_boardgame_sync(db, gid, operation="UPSERT_ROW")
    except Exception:
        pass

    log_action(
        db,
        username=current_user.username,
        action="MOVE_BOARDGAME_SHELF_POSITION",
        entity="Boardgame",
        entity_id=str(game.id),
        details=f"جابجایی بردگیم «{game.persian_name}» به {target_shelf.name} ← طبقه {target_level} ← جایگاه {dst_pos_num} (تعداد بازی‌های تنظیم‌شده در طبقه: {len(affected_game_ids)})",
        user_id=current_user.id,
    )

    return {
        "status": "success",
        "message": f"«{game.persian_name}» در {target_shelf.name} ← طبقه {target_level} ← جایگاه {dst_pos_num} قرار گرفت و چیدمان طبقه اصلاح شد",
        "boardgame_id": game.id,
        "target_shelf_id": target_shelf.id,
        "target_level": target_level,
        "target_position": dst_pos_num,
        "affected_game_ids": list(affected_game_ids),
    }


@router.post("", response_model=ShelfOut)
def create_shelf(
    shelf_in: ShelfCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin),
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
                is_occupied=False,
            )
            db.add(position_obj)

    db.commit()
    db.refresh(shelf)
    log_action(
        db,
        username=manager.username,
        action="CREATE_SHELF",
        entity="Shelf",
        entity_id=str(shelf.id),
        details=f"ایجاد قفسه {shelf.name} با {shelf_in.levels} طبقه و {shelf_in.positions_per_level} جایگاه",
        user_id=manager.id,
    )
    return shelf


@router.post("/{shelf_id}/positions", response_model=ShelfPositionOut)
def add_shelf_slot(
    shelf_id: int,
    slot_in: AddShelfSlotRequest,
    db: Session = Depends(get_db),
    manager: User = Depends(require_staff_or_above),
):
    shelf = db.query(Shelf).filter(Shelf.id == shelf_id).first()
    if not shelf:
        raise HTTPException(status_code=404, detail="قفسه یافت نشد")

    if slot_in.position is not None:
        new_pos = slot_in.position
        existing = (
            db.query(ShelfPosition)
            .filter(
                ShelfPosition.shelf_id == shelf_id,
                ShelfPosition.level == slot_in.level,
                ShelfPosition.position == new_pos,
            )
            .first()
        )
        if existing:
            max_pos = (
                db.query(func.max(ShelfPosition.position))
                .filter(ShelfPosition.shelf_id == shelf_id, ShelfPosition.level == slot_in.level)
                .scalar()
            )
            new_pos = (max_pos + 1) if max_pos is not None else 1
    else:
        max_pos = (
            db.query(func.max(ShelfPosition.position))
            .filter(ShelfPosition.shelf_id == shelf_id, ShelfPosition.level == slot_in.level)
            .scalar()
        )
        new_pos = (max_pos + 1) if max_pos is not None else 1

    label = slot_in.label or f"{shelf.name} ← طبقه {slot_in.level} ← جایگاه {new_pos}"

    pos_obj = ShelfPosition(
        shelf_id=shelf.id,
        level=slot_in.level,
        position=new_pos,
        label=label,
        is_occupied=False,
    )
    db.add(pos_obj)
    db.commit()
    db.refresh(pos_obj)
    log_action(
        db,
        username=manager.username,
        action="ADD_SHELF_POSITION",
        entity="ShelfPosition",
        entity_id=str(pos_obj.id),
        details=f"افزودن جایگاه خالی به طبقه {slot_in.level} قفسه {shelf.name}",
        user_id=manager.id,
    )
    return pos_obj


@router.delete("/positions/{position_id}")
@router.delete("/{shelf_id}/positions/{position_id}")
def delete_shelf_position(
    position_id: int,
    shelf_id: Optional[int] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin),
):
    """
    حذف جایگاه خالی قفسه و شماره‌گذاری مجدد جایگاه‌های باقی‌مانده آن طبقه از ۱ بدون فاصله.
    بررسی اشغال‌بودن صرفاً بر اساس اتصال واقعی بردگیم (Boardgame.shelf_position_id) انجام می‌شود
    تا مقادیر قدیمی is_occupied مانع حذف جایگاه واقعاً خالی نشوند.
    """
    q = db.query(ShelfPosition).filter(ShelfPosition.id == position_id)
    if shelf_id is not None:
        q = q.filter(ShelfPosition.shelf_id == shelf_id)
    pos = q.first()
    if not pos:
        raise HTTPException(status_code=404, detail="جایگاه قفسه یافت نشد")

    assigned_count = (
        db.query(Boardgame)
        .filter(Boardgame.shelf_position_id == pos.id)
        .count()
    )
    if assigned_count > 0:
        if not pos.is_occupied:
            pos.is_occupied = True
            db.commit()
        raise HTTPException(
            status_code=400,
            detail="نمی‌توان جایگاهی که دارای بردگیم است را حذف کرد",
        )

    label = pos.label
    target_shelf_id = pos.shelf_id
    target_level = pos.level
    shelf_obj = db.query(Shelf).filter(Shelf.id == target_shelf_id).first()
    shelf_name = shelf_obj.name if shelf_obj else f"قفسه {target_shelf_id}"

    db.delete(pos)
    db.flush()

    # Renumber remaining positions on the same shelf & level sequentially starting from 1 (no gaps)
    remaining = (
        db.query(ShelfPosition)
        .filter(ShelfPosition.shelf_id == target_shelf_id, ShelfPosition.level == target_level)
        .order_by(ShelfPosition.position.asc(), ShelfPosition.id.asc())
        .all()
    )
    # Two-phase renumber to avoid unique constraint collision on (shelf_id, level, position)
    for idx, slot in enumerate(remaining, start=1):
        slot.position = -idx
    db.flush()
    for idx, slot in enumerate(remaining, start=1):
        slot.position = idx
        slot.label = f"{shelf_name} ← طبقه {target_level} ← جایگاه {idx}"

    _recompute_shelf_occupancy(db, {target_shelf_id})
    db.commit()
    log_action(
        db,
        username=manager.username,
        action="DELETE_SHELF_POSITION",
        entity="ShelfPosition",
        entity_id=str(position_id),
        details=f"حذف جایگاه {label} و شماره‌گذاری مجدد {len(remaining)} جایگاه باقی‌مانده طبقه {target_level}",
        user_id=manager.id,
    )
    return {
        "message": f"جایگاه '{label}' با موفقیت حذف شد",
        "remaining_positions": [
            {"id": s.id, "position": s.position, "label": s.label, "is_occupied": bool(s.is_occupied)}
            for s in remaining
        ],
    }


@router.delete("/{shelf_id}")
def delete_shelf(
    shelf_id: int,
    force: bool = Query(False),
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin),
):
    shelf = db.query(Shelf).filter(Shelf.id == shelf_id).first()
    if not shelf:
        raise HTTPException(status_code=404, detail="قفسه یافت نشد")

    pos_ids = [p.id for p in shelf.positions]
    if pos_ids:
        attached_games = db.query(Boardgame).filter(Boardgame.shelf_position_id.in_(pos_ids)).all()
        if attached_games and not force:
            raise HTTPException(status_code=400, detail="نمی‌توان قفسه‌ای که دارای بردگیم فعال است را حذف کرد")
        for g in attached_games:
            g.shelf_position_id = None
        db.flush()

    name = shelf.name
    db.delete(shelf)
    db.commit()
    log_action(
        db,
        username=manager.username,
        action="DELETE_SHELF",
        entity="Shelf",
        entity_id=str(shelf_id),
        details=f"حذف قفسه {name}",
        user_id=manager.id,
    )
    return {"message": f"قفسه '{name}' با موفقیت حذف شد"}
