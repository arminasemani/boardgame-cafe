from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.order import Product, ProductPrinter
from app.models.printer import KitchenPrinter
from app.schemas.order import ProductOut, ProductCreate, ProductUpdate
from app.services.audit_service import log_action

router = APIRouter()


def _sync_product_printers(db: Session, prod: Product, printer_ids: Optional[List[int]]) -> None:
    """
    Syncs per-menu-item printer routing links.
    When printer_ids is explicitly provided (even []), marks has_custom_printers=True
    so 0 printers means no ticket routing, while legacy items keep has_custom_printers=False.
    """
    if printer_ids is None:
        return
    clean_ids = sorted({int(pid) for pid in printer_ids if pid is not None})
    if clean_ids:
        existing_printers = db.query(KitchenPrinter.id).filter(KitchenPrinter.id.in_(clean_ids)).all()
        valid_ids = {row[0] for row in existing_printers}
        invalid_ids = [pid for pid in clean_ids if pid not in valid_ids]
        if invalid_ids:
            raise HTTPException(status_code=400, detail=f"چاپگر انتخاب‌شده یافت نشد: {invalid_ids}")
    db.query(ProductPrinter).filter(ProductPrinter.product_id == prod.id).delete(synchronize_session=False)
    for pid in clean_ids:
        db.add(ProductPrinter(product_id=prod.id, printer_id=pid))
    prod.has_custom_printers = True


@router.get("", response_model=List[ProductOut])
def list_products(
    category: Optional[str] = None,
    available_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Product)
    if category:
        query = query.filter(Product.category == category)
    if available_only:
        query = query.filter(Product.is_available == True)
    return query.order_by(Product.category, Product.persian_name).all()


@router.post("", response_model=ProductOut)
def create_product(
    product_in: ProductCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    prod = Product(
        name=product_in.name,
        persian_name=product_in.persian_name,
        category=product_in.category,
        price=product_in.price,
        is_available=product_in.is_available,
        description=product_in.description,
        image_url=product_in.image_url,
        has_custom_printers=product_in.printer_ids is not None,
    )
    db.add(prod)
    db.flush()

    if product_in.printer_ids is not None:
        _sync_product_printers(db, prod, product_in.printer_ids)

    db.commit()
    db.refresh(prod)
    log_action(
        db,
        username=manager.username,
        action="CREATE_PRODUCT",
        entity="Product",
        entity_id=str(prod.id),
        details=f"افزودن محصول جدید {prod.persian_name} ({prod.price} تومان)",
        user_id=manager.id
    )
    return prod


@router.put("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    product_in: ProductUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="محصول یافت نشد")

    update_data = product_in.dict(exclude_unset=True)
    printer_ids = update_data.pop("printer_ids", None)
    fields_set = getattr(product_in, "model_fields_set", getattr(product_in, "__fields_set__", set()))

    for field, val in update_data.items():
        setattr(prod, field, val)

    if "printer_ids" in fields_set:
        _sync_product_printers(db, prod, printer_ids if printer_ids is not None else [])

    db.commit()
    db.refresh(prod)
    log_action(
        db,
        username=manager.username,
        action="UPDATE_PRODUCT",
        entity="Product",
        entity_id=str(prod.id),
        details=f"ویرایش محصول {prod.persian_name}",
        user_id=manager.id
    )
    return prod


@router.delete("/{product_id}")
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin)
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="محصول یافت نشد")

    name = prod.persian_name
    db.delete(prod)
    db.commit()
    log_action(
        db,
        username=manager.username,
        action="DELETE_PRODUCT",
        entity="Product",
        entity_id=str(product_id),
        details=f"حذف محصول {name}",
        user_id=manager.id
    )
    return {"message": f"محصول '{name}' با موفقیت حذف شد"}
