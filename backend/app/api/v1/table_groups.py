from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.table import TableGroup, CafeTable
from app.schemas.table import (
    TableGroupCreate, TableGroupUpdate, TableGroupOut, TableGroupReorder
)
from app.services.audit_service import log_action

router = APIRouter()

@router.get("", response_model=List[TableGroupOut])
def list_table_groups(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    groups = db.query(TableGroup).order_by(TableGroup.display_order.asc(), TableGroup.id.asc()).all()
    res = []
    for g in groups:
        cnt = db.query(CafeTable).filter(CafeTable.group_id == g.id).count()
        g_out = TableGroupOut(
            id=g.id,
            name=g.name,
            display_order=g.display_order,
            tables_count=cnt,
            created_at=g.created_at,
            updated_at=g.updated_at
        )
        res.append(g_out)
    return res

@router.post("", response_model=TableGroupOut)
def create_table_group(
    payload: TableGroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    clean_name = payload.name.strip()
    existing = db.query(TableGroup).filter(TableGroup.name == clean_name).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"بخش / تب میزها با نام «{clean_name}» از قبل وجود دارد")

    g = TableGroup(
        name=clean_name,
        display_order=payload.display_order
    )
    db.add(g)
    db.commit()
    db.refresh(g)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_TABLE_GROUP",
        entity="TableGroup",
        entity_id=str(g.id),
        details=f"ایجاد بخش / تب جدید برای میزها: «{g.name}»",
        user_id=current_user.id
    )

    return TableGroupOut(
        id=g.id,
        name=g.name,
        display_order=g.display_order,
        tables_count=0,
        created_at=g.created_at,
        updated_at=g.updated_at
    )

@router.put("/reorder", response_model=List[TableGroupOut])
def reorder_table_groups(
    payload: TableGroupReorder,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    for item in payload.items:
        db.query(TableGroup).filter(TableGroup.id == item.id).update(
            {"display_order": item.display_order}
        )
    db.commit()

    groups = db.query(TableGroup).order_by(TableGroup.display_order.asc(), TableGroup.id.asc()).all()
    res = []
    for g in groups:
        cnt = db.query(CafeTable).filter(CafeTable.group_id == g.id).count()
        res.append(TableGroupOut(
            id=g.id,
            name=g.name,
            display_order=g.display_order,
            tables_count=cnt,
            created_at=g.created_at,
            updated_at=g.updated_at
        ))
    return res

@router.get("/{group_id}", response_model=TableGroupOut)
def get_table_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    g = db.query(TableGroup).filter(TableGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="بخش میز یافت نشد")
    cnt = db.query(CafeTable).filter(CafeTable.group_id == g.id).count()
    return TableGroupOut(
        id=g.id,
        name=g.name,
        display_order=g.display_order,
        tables_count=cnt,
        created_at=g.created_at,
        updated_at=g.updated_at
    )

@router.put("/{group_id}", response_model=TableGroupOut)
def update_table_group(
    group_id: int,
    payload: TableGroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    g = db.query(TableGroup).filter(TableGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="بخش میز یافت نشد")

    if payload.name is not None:
        clean_name = payload.name.strip()
        conflict = db.query(TableGroup).filter(TableGroup.name == clean_name, TableGroup.id != group_id).first()
        if conflict:
            raise HTTPException(status_code=400, detail=f"بخش دیگری با نام «{clean_name}» وجود دارد")
        g.name = clean_name

    if payload.display_order is not None:
        g.display_order = payload.display_order

    db.commit()
    db.refresh(g)

    cnt = db.query(CafeTable).filter(CafeTable.group_id == g.id).count()
    log_action(
        db,
        username=current_user.username,
        action="UPDATE_TABLE_GROUP",
        entity="TableGroup",
        entity_id=str(g.id),
        details=f"ویرایش نام بخش میز به «{g.name}»",
        user_id=current_user.id
    )

    return TableGroupOut(
        id=g.id,
        name=g.name,
        display_order=g.display_order,
        tables_count=cnt,
        created_at=g.created_at,
        updated_at=g.updated_at
    )

@router.delete("/{group_id}")
def delete_table_group(
    group_id: int,
    reassign_to_id: Optional[int] = Query(None, description="شناسه بخش مقصد جهت انتقال میزها (اختیاری)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_manager_or_admin)
):
    g = db.query(TableGroup).filter(TableGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="بخش میز یافت نشد")

    # Handle assigned tables safely: never delete tables!
    assigned_tables = db.query(CafeTable).filter(CafeTable.group_id == group_id).all()
    reassigned_count = len(assigned_tables)

    if reassign_to_id is not None:
        if reassign_to_id == group_id:
            raise HTTPException(status_code=400, detail="امکان انتقال میزها به همان بخش در حال حذف وجود ندارد")
        target_group = db.query(TableGroup).filter(TableGroup.id == reassign_to_id).first()
        if not target_group:
            raise HTTPException(status_code=400, detail="بخش مقصد برای انتقال میزها معتبر نیست")
        for tbl in assigned_tables:
            tbl.group_id = reassign_to_id
    else:
        # Tables become unassigned ("بدون دسته‌بندی")
        for tbl in assigned_tables:
            tbl.group_id = None

    db.delete(g)
    db.commit()

    msg = f"بخش «{g.name}» حذف شد و {reassigned_count} میز به حالت {'بخش ' + str(reassign_to_id) if reassign_to_id else 'بدون دسته‌بندی'} منتقل شدند."
    log_action(
        db,
        username=current_user.username,
        action="DELETE_TABLE_GROUP",
        entity="TableGroup",
        entity_id=str(group_id),
        details=msg,
        user_id=current_user.id
    )
    return {"message": msg, "reassigned_tables_count": reassigned_count}
