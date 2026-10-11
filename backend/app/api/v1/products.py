from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user, require_manager_or_admin
from app.models.user import User
from app.models.order import Product
from app.schemas.order import ProductOut, ProductCreate, ProductUpdate
from app.services.audit_service import log_action

router = APIRouter()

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
        image_url=product_in.image_url
    )
    db.add(prod)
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
    for field, val in update_data.items():
        setattr(prod, field, val)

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
