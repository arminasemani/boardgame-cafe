import csv
import io
from typing import List, Optional, Literal, Any
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException, Query, status, Response
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, or_, and_

from app.api.deps import get_db, require_admin
from app.models.user import User
from app.models.order import Product
from app.models.invoice import Invoice
from app.models.inventory import (
    InventoryItem, StockReceipt, StockReceiptLine,
    InventoryTransaction, Recipe, RecipeIngredient, ShoppingListEntry,
    InventoryBatch, InventoryBatchAllocation, InventoryDiscrepancy,
    InvoiceInventoryProcessing
)
from app.schemas.inventory import (
    InventoryItemCreate, InventoryItemUpdate, InventoryItemOut,
    StockReceiptCreate, StockReceiptOut, StockReceiptDetailOut, StockReceiptLineOut,
    StockAdjustmentCreate, StockAdjustmentOut,
    RecipeCreate, RecipeOut, RecipeIngredientOut,
    ShoppingListEntryCreate, ShoppingListEntryUpdate, ShoppingListEntryOut,
    InventoryTransactionOut,
    InventoryDashboardStats, ItemMovementReport,
    InventoryBatchOut, InventoryBatchAllocationOut,
    InventoryDiscrepancyOut, InventoryDiscrepancyResolve,
    InvoiceInventoryProcessingOut
)
from app.services.inventory_service import (
    delete_stock_receipt,
    delete_inventory_transaction,
    process_stock_receipt, record_manual_adjustment,
    calculate_recipe_cost, sync_shopping_list_for_item,
    sync_all_shopping_list_shortages, normalize_to_base_unit,
    canonical_unit, WEIGHT_UNITS, VOLUME_UNITS, COUNT_UNITS
)
from app.core.jalali import (
    gregorian_to_jalali,
    jalali_to_gregorian,
    format_datetime_shamsi_local,
    format_date_shamsi
)
from app.core.time_utils import to_tehran_naive
from app.services.audit_service import log_action

router = APIRouter(dependencies=[Depends(require_admin)])


def to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def parse_date_param(val: Any, is_end_of_day: bool = False) -> datetime:
    if isinstance(val, datetime):
        return to_utc_naive(val)
    if not val:
        return datetime.utcnow()
    val_str = str(val).strip()
    if val_str.endswith("Z"):
        val_str = val_str[:-1] + "+00:00"

    # Jalali calendar parsing support (e.g. 1405/07/22 or 1405-07-22)
    import re
    jalali_match = re.match(r"^(\d{4})[/-](\d{1,2})[/-](\d{1,2})(?:[T\s](\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?", val_str)
    if jalali_match:
        jy = int(jalali_match.group(1))
        if 1300 <= jy <= 1500:
            jm = int(jalali_match.group(2))
            jd = int(jalali_match.group(3))
            gy, gm, gd = jalali_to_gregorian(jy, jm, jd)
            if jalali_match.group(4) is not None:
                hour = int(jalali_match.group(4))
                minute = int(jalali_match.group(5))
                second = int(jalali_match.group(6) or 0)
                return datetime(gy, gm, gd, hour, minute, second)
            elif is_end_of_day:
                return datetime(gy, gm, gd, 23, 59, 59, 999999)
            else:
                return datetime(gy, gm, gd, 0, 0, 0)

    dt = None
    try:
        dt = datetime.fromisoformat(val_str)
    except Exception:
        try:
            dt = datetime.strptime(val_str[:10], "%Y-%m-%d")
        except Exception:
            raise HTTPException(status_code=400, detail=f"فرمت تاریخ '{val}' نامعتبر است")

    dt = to_utc_naive(dt)
    if is_end_of_day and len(val_str) <= 10:
        dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
    return dt


def compute_stock_status(item: InventoryItem) -> str:
    qty = Decimal(str(item.current_quantity))
    threshold = Decimal(str(item.critical_threshold))
    if qty <= Decimal("0"):
        return "OUT_OF_STOCK"
    elif threshold > Decimal("0") and qty <= threshold:
        return "LOW_STOCK"
    return "NORMAL"


def item_to_out(item: InventoryItem) -> InventoryItemOut:
    out = InventoryItemOut.from_orm(item)
    out.stock_status = compute_stock_status(item)
    return out


def recipe_to_out(recipe: Recipe, db: Session) -> RecipeOut:
    cost_info = calculate_recipe_cost(db, recipe)
    product = recipe.product
    
    ingredients_out = []
    total_cost = Decimal("0.00")
    for d in cost_info["ingredients_detail"]:
        ing = d["ingredient"]
        ing_out = RecipeIngredientOut(
            id=ing.id,
            recipe_id=ing.recipe_id,
            item_id=ing.item_id,
            item_name=ing.item.name if ing.item else "",
            item_unit=ing.item.unit if ing.item else "",
            item_average_cost=ing.item.average_unit_cost if ing.item else Decimal("0.00"),
            quantity=ing.quantity,
            unit=ing.unit,
            waste_factor=ing.waste_factor,
            effective_quantity=d["effective_quantity"],
            ingredient_cost=d["ingredient_cost"],
            cost_percentage=Decimal("0.00"),
            notes=ing.notes
        )
        total_cost += d["ingredient_cost"]
        ingredients_out.append(ing_out)

    if total_cost > Decimal("0"):
        for ing_out in ingredients_out:
            pct = ((ing_out.ingredient_cost / total_cost) * Decimal("100.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            ing_out.cost_percentage = pct

    return RecipeOut(
        id=recipe.id,
        product_id=recipe.product_id,
        product_name=product.name if product else None,
        product_persian_name=product.persian_name if product else None,
        product_price=Decimal(str(product.price)) if product and product.price else Decimal("0.00"),
        name=recipe.name,
        description=recipe.description,
        yield_servings=recipe.yield_servings or 1,
        preparation_notes=recipe.preparation_notes,
        is_active=recipe.is_active,
        version=recipe.version,
        estimated_cost=cost_info["estimated_cost"],
        selling_price=cost_info["selling_price"],
        estimated_gross_profit=cost_info["estimated_gross_profit"],
        estimated_gross_margin_percent=cost_info["estimated_gross_margin_percent"],
        has_incomplete_cost=cost_info["has_incomplete_cost"],
        ingredients=ingredients_out,
        created_at=recipe.created_at,
        updated_at=recipe.updated_at
    )


# ==============================================================================
# 1. INVENTORY ITEMS ENDPOINTS
# ==============================================================================

@router.get("/items", response_model=List[InventoryItemOut])
def list_inventory_items(
    search: Optional[str] = None,
    category: Optional[str] = None,
    stock_status: Optional[str] = None,
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    query = db.query(InventoryItem)

    if is_active is not None:
        query = query.filter(InventoryItem.is_active == is_active)
    if category:
        query = query.filter(InventoryItem.category == category)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter(or_(
            InventoryItem.name.ilike(s),
            InventoryItem.sku.ilike(s),
            InventoryItem.description.ilike(s)
        ))

    items = query.order_by(InventoryItem.category, InventoryItem.name).all()

    # Filter by stock_status if requested
    results = []
    for item in items:
        status_calc = compute_stock_status(item)
        if stock_status and status_calc != stock_status:
            continue
        out = InventoryItemOut.from_orm(item)
        out.stock_status = status_calc
        results.append(out)

    return results[skip : skip + limit]


@router.post("/items", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
def create_inventory_item(
    payload: InventoryItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    # Check duplicate name
    existing = db.query(InventoryItem).filter(func.lower(InventoryItem.name) == payload.name.strip().lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"کالایی با نام '{payload.name}' قبلاً در سیستم ثبت شده است")

    if payload.sku:
        existing_sku = db.query(InventoryItem).filter(InventoryItem.sku == payload.sku.strip()).first()
        if existing_sku:
            raise HTTPException(status_code=400, detail=f"کد انبار (SKU) '{payload.sku}' قبلاً ثبت شده است")

    init_qty = Decimal(str(payload.initial_quantity or "0.000"))
    init_cost = Decimal(str(payload.initial_unit_cost or "0.00"))
    total_val = (init_qty * init_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    now = datetime.utcnow()
    item = InventoryItem(
        name=payload.name.strip(),
        sku=payload.sku.strip() if payload.sku else None,
        description=payload.description.strip() if payload.description else None,
        category=payload.category.strip() or "عمومی",
        unit=canonical_unit(payload.unit),
        measurement_type=payload.measurement_type,
        current_quantity=init_qty,
        average_unit_cost=init_cost,
        total_inventory_value=total_val,
        critical_threshold=Decimal(str(payload.critical_threshold or "0.000")),
        target_stock=Decimal(str(payload.target_stock)) if payload.target_stock is not None else None,
        is_active=True,
        created_at=now,
        updated_at=now
    )
    db.add(item)
    db.flush()

    if init_qty > Decimal("0"):
        init_batch = InventoryBatch(
            batch_number=f"BATCH-INIT-{now.strftime('%Y%m%d%H%M%S')}-{item.id}",
            item_id=item.id,
            original_quantity=init_qty,
            remaining_quantity=init_qty,
            purchase_cost_per_unit=init_cost,
            total_purchase_cost=total_val,
            receipt_date=now,
            notes="موجودی اولیه هنگام ایجاد کالا",
            is_active=True,
            created_at=now
        )
        db.add(init_batch)
        db.flush()

        tx = InventoryTransaction(
            transaction_number=f"TX-INIT-{now.strftime('%Y%m%d%H%M%S')}-{item.id}",
            item_id=item.id,
            batch_id=init_batch.id,
            transaction_type="RECEIPT",
            quantity_change=init_qty,
            quantity_before=Decimal("0.000"),
            quantity_after=init_qty,
            unit_cost_snapshot=init_cost,
            total_value_snapshot=total_val,
            reason="ثبت موجودی و بهای اولیه هنگام ایجاد کالا",
            created_by_id=current_user.id,
            created_at=now
        )
        db.add(tx)

    # Sync shopping list if initial stock is at or below threshold
    if item.critical_threshold > Decimal("0") and init_qty <= item.critical_threshold:
        sync_shopping_list_for_item(db, item)

    db.commit()
    db.refresh(item)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_INVENTORY_ITEM",
        entity="InventoryItem",
        entity_id=str(item.id),
        details=f"ایجاد کالای انبار: {item.name} با واحد {item.unit} و موجودی اولیه {init_qty}",
        user_id=current_user.id
    )

    return item_to_out(item)


@router.get("/items/{item_id}", response_model=InventoryItemOut)
def get_inventory_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار مورد نظر یافت نشد")
    return item_to_out(item)


@router.put("/items/{item_id}", response_model=InventoryItemOut)
def update_inventory_item(
    item_id: int,
    payload: InventoryItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار مورد نظر یافت نشد")

    if payload.name:
        existing = db.query(InventoryItem).filter(
            func.lower(InventoryItem.name) == payload.name.strip().lower(),
            InventoryItem.id != item_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"کالایی با نام '{payload.name}' قبلاً در سیستم ثبت شده است")
        item.name = payload.name.strip()

    if payload.sku is not None:
        if payload.sku.strip():
            existing_sku = db.query(InventoryItem).filter(
                InventoryItem.sku == payload.sku.strip(),
                InventoryItem.id != item_id
            ).first()
            if existing_sku:
                raise HTTPException(status_code=400, detail=f"کد انبار (SKU) '{payload.sku}' قبلاً ثبت شده است")
            item.sku = payload.sku.strip()
        else:
            item.sku = None

    if payload.description is not None:
        item.description = payload.description.strip() if payload.description else None

    if payload.category:
        item.category = payload.category.strip()

    if payload.measurement_type:
        item.measurement_type = payload.measurement_type

    if payload.unit:
        new_unit = canonical_unit(payload.unit)
        if new_unit != item.unit:
            # Check if there are transactions or recipes
            has_txs = db.query(InventoryTransaction).filter(InventoryTransaction.item_id == item.id).first()
            has_recipes = db.query(RecipeIngredient).filter(RecipeIngredient.item_id == item.id).first()
            if has_txs or has_recipes:
                # Disallow unit change if it would corrupt historical data
                # Allow only if it is an exact alias (e.g. g -> grams)
                if canonical_unit(new_unit) != canonical_unit(item.unit):
                    raise HTTPException(
                        status_code=400,
                        detail="تغییر واحد اندازه‌گیری به دلیل وجود سوابق گردش کالا و رسپی‌ها امکان‌پذیر نیست. لطفاً در صورت نیاز کالای جدید تعریف فرمایید."
                    )
            item.unit = new_unit

    if payload.critical_threshold is not None:
        item.critical_threshold = Decimal(str(payload.critical_threshold))
    if payload.target_stock is not None:
        item.target_stock = Decimal(str(payload.target_stock)) if payload.target_stock is not None else None
    if payload.is_active is not None:
        item.is_active = payload.is_active

    item.updated_at = datetime.utcnow()

    # Re-sync shopping list threshold
    if item.critical_threshold > Decimal("0") and item.current_quantity <= item.critical_threshold:
        sync_shopping_list_for_item(db, item)
    elif item.current_quantity > item.critical_threshold:
        auto_entry = db.query(ShoppingListEntry).filter(
            ShoppingListEntry.item_id == item.id,
            ShoppingListEntry.is_auto_generated == True,
            ShoppingListEntry.is_purchased == False
        ).first()
        if auto_entry:
            db.delete(auto_entry)

    db.commit()
    db.refresh(item)

    log_action(
        db,
        username=current_user.username,
        action="UPDATE_INVENTORY_ITEM",
        entity="InventoryItem",
        entity_id=str(item.id),
        details=f"ویرایش مشخصات کالای انبار: {item.name}",
        user_id=current_user.id
    )

    return item_to_out(item)


@router.post("/items/{item_id}/deactivate", response_model=InventoryItemOut)
def deactivate_inventory_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار مورد نظر یافت نشد")

    item.is_active = False
    item.updated_at = datetime.utcnow()

    # Remove from active shopping list
    auto_entry = db.query(ShoppingListEntry).filter(
        ShoppingListEntry.item_id == item.id,
        ShoppingListEntry.is_auto_generated == True,
        ShoppingListEntry.is_purchased == False
    ).first()
    if auto_entry:
        db.delete(auto_entry)

    db.commit()
    db.refresh(item)

    log_action(
        db,
        username=current_user.username,
        action="DEACTIVATE_INVENTORY_ITEM",
        entity="InventoryItem",
        entity_id=str(item.id),
        details=f"غیرفعال‌سازی کالای انبار: {item.name}",
        user_id=current_user.id
    )

    return item_to_out(item)


@router.delete("/items/{item_id}")
def delete_inventory_item(
    item_id: int,
    permanent: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار مورد نظر یافت نشد")

    item_name = item.name
    if permanent:
        deleted_recipe_count = db.query(RecipeIngredient).filter(
            RecipeIngredient.item_id == item_id
        ).delete(synchronize_session=False)

        db.query(ShoppingListEntry).filter(
            ShoppingListEntry.item_id == item_id
        ).delete(synchronize_session=False)

        db.query(StockReceiptLine).filter(
            StockReceiptLine.item_id == item_id
        ).delete(synchronize_session=False)

        db.query(InventoryTransaction).filter(
            InventoryTransaction.item_id == item_id
        ).delete(synchronize_session=False)

        db.delete(item)
        db.commit()

        log_action(
            db,
            username=current_user.username,
            action="PERMANENT_DELETE_INVENTORY_ITEM",
            entity="InventoryItem",
            entity_id=str(item_id),
            details=f"حذف دائمی کالای انبار «{item_name}» و کسر از {deleted_recipe_count} رسپی",
            user_id=current_user.id
        )
        return {
            "message": f"کالای «{item_name}» برای همیشه از سیستم و تمام {deleted_recipe_count} رسپی مربوطه حذف گردید"
        }
    else:
        item.is_active = False
        item.updated_at = datetime.utcnow()

        auto_entry = db.query(ShoppingListEntry).filter(
            ShoppingListEntry.item_id == item.id,
            ShoppingListEntry.is_auto_generated == True,
            ShoppingListEntry.is_purchased == False
        ).first()
        if auto_entry:
            db.delete(auto_entry)

        db.commit()
        db.refresh(item)

        log_action(
            db,
            username=current_user.username,
            action="DEACTIVATE_INVENTORY_ITEM",
            entity="InventoryItem",
            entity_id=str(item.id),
            details=f"غیرفعال‌سازی کالای انبار: {item_name}",
            user_id=current_user.id
        )
        return {"message": f"کالای «{item_name}» با موفقیت غیرفعال شد"}


@router.delete("/items/{item_id}/permanent")
def permanent_delete_inventory_item(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    return delete_inventory_item(item_id=item_id, permanent=True, db=db, current_user=current_user)


@router.get("/items/{item_id}/transactions", response_model=List[InventoryTransactionOut])
def get_item_transactions(
    item_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار مورد نظر یافت نشد")

    txs = db.query(InventoryTransaction).filter(
        InventoryTransaction.item_id == item_id
    ).order_by(desc(InventoryTransaction.created_at)).offset(skip).limit(limit).all()

    results = []
    for tx in txs:
        out = InventoryTransactionOut.from_orm(tx)
        out.item_name = item.name
        out.item_unit = item.unit
        out.created_by_name = tx.created_by.username if tx.created_by else None
        out.product_name = tx.product.persian_name if tx.product else None
        results.append(out)

    return results


@router.get("/categories", response_model=List[str])
def list_inventory_categories(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    rows = db.query(InventoryItem.category).distinct().order_by(InventoryItem.category).all()
    categories = [r[0] for r in rows if r[0]]
    if not categories:
        categories = ["عمومی", "نوشیدنی", "مواد اولیه قهوه", "کیک و دسر", "بسته‌بندی"]
    return categories


# ==============================================================================
# 2. STOCK RECEIPTS / PURCHASES ENDPOINTS
# ==============================================================================

@router.get("/receipts", response_model=List[StockReceiptOut])
def list_stock_receipts(
    supplier: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    query = db.query(StockReceipt)
    if supplier:
        query = query.filter(StockReceipt.supplier.ilike(f"%{supplier.strip()}%"))
    if start_date:
        query = query.filter(StockReceipt.purchase_date >= parse_date_param(start_date, False))
    if end_date:
        query = query.filter(StockReceipt.purchase_date <= parse_date_param(end_date, True))

    receipts = query.order_by(desc(StockReceipt.purchase_date)).offset(skip).limit(limit).all()

    results = []
    for r in receipts:
        out = StockReceiptOut.from_orm(r)
        out.created_by_name = r.created_by.username if r.created_by else None
        out.lines_count = len(r.lines)
        results.append(out)

    return results


@router.post("/receipts", response_model=StockReceiptDetailOut, status_code=status.HTTP_201_CREATED)
def create_stock_receipt(
    payload: StockReceiptCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    receipt = process_stock_receipt(db=db, receipt_in=payload, user_id=current_user.id)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_STOCK_RECEIPT",
        entity="StockReceipt",
        entity_id=str(receipt.id),
        details=f"ثبت فاکتور خرید انبار به شماره {receipt.receipt_number} با مبلغ {int(receipt.total_cost):,} تومان",
        user_id=current_user.id
    )

    out = StockReceiptDetailOut.from_orm(receipt)
    out.created_by_name = current_user.username
    out.lines_count = len(receipt.lines)
    out.lines = []
    for l in receipt.lines:
        line_out = StockReceiptLineOut.from_orm(l)
        line_out.item_name = l.item.name if l.item else ""
        out.lines.append(line_out)

    return out


@router.get("/receipts/{receipt_id}", response_model=StockReceiptDetailOut)
def get_stock_receipt(
    receipt_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    receipt = db.query(StockReceipt).filter(StockReceipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(status_code=404, detail="رسید خرید مورد نظر یافت نشد")

    out = StockReceiptDetailOut.from_orm(receipt)
    out.created_by_name = receipt.created_by.username if receipt.created_by else None
    out.lines_count = len(receipt.lines)
    out.lines = []
    for l in receipt.lines:
        line_out = StockReceiptLineOut.from_orm(l)
        line_out.item_name = l.item.name if l.item else ""
        out.lines.append(line_out)

    return out


@router.delete("/receipts/{receipt_id}")
def delete_receipt(
    receipt_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    result = delete_stock_receipt(db=db, receipt_id=receipt_id, user_id=current_user.id)
    log_action(
        db,
        username=current_user.username,
        action="DELETE_STOCK_RECEIPT",
        entity="StockReceipt",
        entity_id=str(receipt_id),
        details=f"حذف فاکتور خرید {receipt_id} و کسر موجودی اقلام مربوطه از انبار",
        user_id=current_user.id
    )
    return result


# ==============================================================================
# 3. MANUAL STOCK ADJUSTMENTS ENDPOINTS
# ==============================================================================

@router.post("/adjustments", response_model=StockAdjustmentOut, status_code=status.HTTP_201_CREATED)
def create_stock_adjustment(
    payload: StockAdjustmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    tx = record_manual_adjustment(db=db, adj_in=payload, user_id=current_user.id)

    log_action(
        db,
        username=current_user.username,
        action="MANUAL_STOCK_ADJUSTMENT",
        entity="InventoryItem",
        entity_id=str(tx.item_id),
        details=f"تعدیل موجودی {tx.item.name if tx.item else ''}: تغییر {tx.quantity_change} (علت: {tx.reason})",
        user_id=current_user.id
    )

    return StockAdjustmentOut(
        transaction_id=tx.id,
        transaction_number=tx.transaction_number,
        item_id=tx.item_id,
        item_name=tx.item.name if tx.item else "",
        quantity_change=tx.quantity_change,
        quantity_before=tx.quantity_before,
        quantity_after=tx.quantity_after,
        reason=tx.reason or "",
        notes=tx.notes,
        created_by_id=tx.created_by_id,
        created_by_name=current_user.username,
        created_at=tx.created_at
    )


# ==============================================================================
# 4. RECIPES AND INGREDIENT COSTS ENDPOINTS
# ==============================================================================

@router.get("/recipes", response_model=List[RecipeOut])
def list_recipes(
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    query = db.query(Recipe)
    if is_active is not None:
        query = query.filter(Recipe.is_active == is_active)

    recipes = query.order_by(Recipe.id).all()
    return [recipe_to_out(r, db) for r in recipes]


@router.get("/recipes/{product_id}", response_model=RecipeOut)
def get_recipe_by_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    if product_id is None:
        product_id = payload.product_id
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="کالای منوی کافه یافت نشد")

    recipe = db.query(Recipe).filter(Recipe.product_id == product_id, Recipe.is_active == True).first()
    if not recipe:
        raise HTTPException(status_code=404, detail=f"رسپی برای کالای '{product.persian_name}' تعریف نشده است")

    return recipe_to_out(recipe, db)


@router.post("/recipes", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
@router.post("/recipes/{product_id}", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def create_or_update_recipe(
    payload: RecipeCreate,
    product_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    if product_id is None:
        product_id = payload.product_id
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="کالای منوی کافه یافت نشد")

    now = datetime.utcnow()
    recipe = db.query(Recipe).filter(Recipe.product_id == product_id, Recipe.is_active == True).first()

    if recipe:
        # Update existing recipe version
        recipe.name = payload.name.strip() if payload.name else (product.persian_name or product.name)
        recipe.description = payload.description
        recipe.yield_servings = payload.yield_servings or 1
        recipe.preparation_notes = payload.preparation_notes
        recipe.version += 1
        recipe.updated_at = now

        # Remove existing ingredients
        db.query(RecipeIngredient).filter(RecipeIngredient.recipe_id == recipe.id).delete()
    else:
        # Create new recipe
        recipe = Recipe(
            product_id=product.id,
            name=payload.name.strip() if payload.name else (product.persian_name or product.name),
            description=payload.description,
            yield_servings=payload.yield_servings or 1,
            preparation_notes=payload.preparation_notes,
            is_active=True,
            version=1,
            created_at=now,
            updated_at=now
        )
        db.add(recipe)
        db.flush()

    for ing_in in payload.ingredients:
        item = db.query(InventoryItem).filter(InventoryItem.id == ing_in.item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail=f"کالای انبار با شناسه {ing_in.item_id} یافت نشد")

        ing_unit = canonical_unit(ing_in.unit or item.unit)
        base_unit = canonical_unit(item.unit)
        # Normalize quantity to base unit
        base_qty = normalize_to_base_unit(ing_in.quantity, ing_unit, base_unit)

        db.add(RecipeIngredient(
            recipe_id=recipe.id,
            item_id=item.id,
            quantity=base_qty,
            unit=base_unit,
            waste_factor=Decimal(str(ing_in.waste_factor or "0.00")),
            notes=ing_in.notes
        ))

    db.commit()
    db.refresh(recipe)

    log_action(
        db,
        username=current_user.username,
        action="SAVE_RECIPE",
        entity="Recipe",
        entity_id=str(recipe.id),
        details=f"ثبت رسپی برای '{product.persian_name}' شامل {len(payload.ingredients)} ماده اولیه",
        user_id=current_user.id
    )

    return recipe_to_out(recipe, db)


@router.delete("/recipes/{product_id}")
def delete_recipe(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    recipe = db.query(Recipe).filter(Recipe.product_id == product_id, Recipe.is_active == True).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="رسپی مورد نظر یافت نشد")

    recipe.is_active = False
    recipe.updated_at = datetime.utcnow()
    db.commit()

    log_action(
        db,
        username=current_user.username,
        action="DEACTIVATE_RECIPE",
        entity="Recipe",
        entity_id=str(recipe.id),
        details=f"غیرفعال‌سازی رسپی کالای #{product_id}",
        user_id=current_user.id
    )

    return {"message": "رسپی با موفقیت غیرفعال شد"}


# ==============================================================================
# 5. SHOPPING LIST ENDPOINTS
# ==============================================================================

@router.get("/shopping-list", response_model=List[ShoppingListEntryOut])
def get_shopping_list(
    include_purchased: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    # Auto-synchronize shortages
    sync_all_shopping_list_shortages(db)

    query = db.query(ShoppingListEntry)
    if not include_purchased:
        query = query.filter(ShoppingListEntry.is_purchased == False)

    entries = query.order_by(ShoppingListEntry.is_purchased, ShoppingListEntry.id).all()

    results = []
    for e in entries:
        item = e.item
        if not item:
            continue
        results.append(ShoppingListEntryOut(
            id=e.id,
            item_id=e.item_id,
            item_name=item.name,
            item_category=item.category,
            current_stock=item.current_quantity,
            critical_threshold=item.critical_threshold,
            suggested_quantity=e.suggested_quantity,
            unit=e.unit,
            estimated_cost=e.estimated_cost,
            notes=e.notes,
            is_auto_generated=e.is_auto_generated,
            is_purchased=e.is_purchased,
            created_at=e.created_at,
            updated_at=e.updated_at
        ))

    return results


@router.post("/shopping-list", response_model=ShoppingListEntryOut, status_code=status.HTTP_201_CREATED)
def add_to_shopping_list(
    payload: ShoppingListEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    item = db.query(InventoryItem).filter(InventoryItem.id == payload.item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار مورد نظر یافت نشد")

    # Check if active entry already exists
    existing = db.query(ShoppingListEntry).filter(
        ShoppingListEntry.item_id == item.id,
        ShoppingListEntry.is_purchased == False
    ).first()

    suggested_qty = Decimal(str(payload.suggested_quantity))
    est_cost = Decimal(str(payload.estimated_cost)) if payload.estimated_cost is not None else None
    if est_cost is None and item.average_unit_cost > Decimal("0"):
        est_cost = (suggested_qty * Decimal(str(item.average_unit_cost))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    now = datetime.utcnow()
    if existing:
        existing.suggested_quantity = suggested_qty
        existing.unit = canonical_unit(payload.unit)
        existing.estimated_cost = est_cost
        existing.notes = payload.notes
        existing.updated_at = now
        entry = existing
    else:
        entry = ShoppingListEntry(
            item_id=item.id,
            suggested_quantity=suggested_qty,
            unit=canonical_unit(payload.unit),
            estimated_cost=est_cost,
            notes=payload.notes,
            is_auto_generated=False,
            is_purchased=False,
            created_at=now,
            updated_at=now
        )
        db.add(entry)

    db.commit()
    db.refresh(entry)

    return ShoppingListEntryOut(
        id=entry.id,
        item_id=item.id,
        item_name=item.name,
        item_category=item.category,
        current_stock=item.current_quantity,
        critical_threshold=item.critical_threshold,
        suggested_quantity=entry.suggested_quantity,
        unit=entry.unit,
        estimated_cost=entry.estimated_cost,
        notes=entry.notes,
        is_auto_generated=entry.is_auto_generated,
        is_purchased=entry.is_purchased,
        created_at=entry.created_at,
        updated_at=entry.updated_at
    )


@router.put("/shopping-list/{entry_id}", response_model=ShoppingListEntryOut)
def update_shopping_list_entry(
    entry_id: int,
    payload: ShoppingListEntryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    entry = db.query(ShoppingListEntry).filter(ShoppingListEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="آیتم لیست خرید یافت نشد")

    if payload.suggested_quantity is not None:
        entry.suggested_quantity = Decimal(str(payload.suggested_quantity))
    if payload.unit is not None:
        entry.unit = canonical_unit(payload.unit)
    if payload.estimated_cost is not None:
        entry.estimated_cost = Decimal(str(payload.estimated_cost))
    if payload.notes is not None:
        entry.notes = payload.notes
    if payload.is_purchased is not None:
        entry.is_purchased = payload.is_purchased

    entry.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(entry)

    item = entry.item
    return ShoppingListEntryOut(
        id=entry.id,
        item_id=entry.item_id,
        item_name=item.name if item else "",
        item_category=item.category if item else "",
        current_stock=item.current_quantity if item else Decimal("0"),
        critical_threshold=item.critical_threshold if item else Decimal("0"),
        suggested_quantity=entry.suggested_quantity,
        unit=entry.unit,
        estimated_cost=entry.estimated_cost,
        notes=entry.notes,
        is_auto_generated=entry.is_auto_generated,
        is_purchased=entry.is_purchased,
        created_at=entry.created_at,
        updated_at=entry.updated_at
    )


@router.delete("/shopping-list/{entry_id}")
def delete_shopping_list_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    entry = db.query(ShoppingListEntry).filter(ShoppingListEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="آیتم لیست خرید یافت نشد")

    db.delete(entry)
    db.commit()
    return {"message": "آیتم از لیست خرید حذف شد"}


@router.post("/shopping-list/{entry_id}/mark-purchased", response_model=ShoppingListEntryOut)
def toggle_shopping_list_purchased(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    entry = db.query(ShoppingListEntry).filter(ShoppingListEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="آیتم لیست خرید یافت نشد")

    entry.is_purchased = not entry.is_purchased
    entry.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(entry)

    item = entry.item
    return ShoppingListEntryOut(
        id=entry.id,
        item_id=entry.item_id,
        item_name=item.name if item else "",
        item_category=item.category if item else "",
        current_stock=item.current_quantity if item else Decimal("0"),
        critical_threshold=item.critical_threshold if item else Decimal("0"),
        suggested_quantity=entry.suggested_quantity,
        unit=entry.unit,
        estimated_cost=entry.estimated_cost,
        notes=entry.notes,
        is_auto_generated=entry.is_auto_generated,
        is_purchased=entry.is_purchased,
        created_at=entry.created_at,
        updated_at=entry.updated_at
    )


@router.post("/shopping-list/auto-generate")
def auto_generate_shopping_list(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    count = sync_all_shopping_list_shortages(db)
    return {"message": f"بررسی موجودی انجام شد و {count} کالا به لیست کسری افزوده/به‌روز شد"}


# ==============================================================================
# 6. INVENTORY REPORTS & AUDIT LEDGER ENDPOINTS
# ==============================================================================

@router.get("/reports/dashboard", response_model=InventoryDashboardStats)
def get_inventory_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    items = db.query(InventoryItem).filter(InventoryItem.is_active == True).all()
    active_count = len(items)
    low_stock = 0
    out_of_stock = 0
    total_val = Decimal("0.00")

    for it in items:
        status_c = compute_stock_status(it)
        if status_c == "OUT_OF_STOCK":
            out_of_stock += 1
        elif status_c == "LOW_STOCK":
            low_stock += 1
        total_val += Decimal(str(it.total_inventory_value or "0.00"))

    # Recent receipts
    rec_objs = db.query(StockReceipt).order_by(desc(StockReceipt.purchase_date)).limit(5).all()
    recent_receipts = []
    for r in rec_objs:
        rout = StockReceiptOut.from_orm(r)
        rout.created_by_name = r.created_by.username if r.created_by else None
        rout.lines_count = len(r.lines)
        recent_receipts.append(rout)

    # Recent consumptions
    cons_objs = db.query(InventoryTransaction).filter(
        InventoryTransaction.transaction_type == "CONSUMPTION"
    ).order_by(desc(InventoryTransaction.created_at)).limit(10).all()

    recent_consumptions = []
    for c in cons_objs:
        cout = InventoryTransactionOut.from_orm(c)
        cout.item_name = c.item.name if c.item else None
        cout.item_unit = c.item.unit if c.item else None
        cout.product_name = c.product.persian_name if c.product else None
        cout.created_by_name = c.created_by.username if c.created_by else None
        recent_consumptions.append(cout)

    return InventoryDashboardStats(
        active_items_count=active_count,
        low_stock_count=low_stock,
        out_of_stock_count=out_of_stock,
        total_inventory_valuation=total_val,
        recent_receipts=recent_receipts,
        recent_consumptions=recent_consumptions
    )


@router.get("/reports/movement", response_model=ItemMovementReport)
def get_item_movement_report(
    item_id: int,
    date_from: str = Query(...),
    date_to: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    dt_from = parse_date_param(date_from, is_end_of_day=False)
    dt_to = parse_date_param(date_to, is_end_of_day=True)

    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار مورد نظر یافت نشد")

    # 1. Opening quantity: sum of quantity_change for all transactions strictly before dt_from
    opening_row = db.query(func.coalesce(func.sum(InventoryTransaction.quantity_change), Decimal("0.000"))).filter(
        InventoryTransaction.item_id == item.id,
        InventoryTransaction.created_at < dt_from,
        InventoryTransaction.is_deleted == False
    ).first()
    opening_qty = Decimal(str(opening_row[0] if opening_row else "0.000"))

    # 2. Transactions in interval
    txs = db.query(InventoryTransaction).filter(
        InventoryTransaction.item_id == item.id,
        InventoryTransaction.created_at >= dt_from,
        InventoryTransaction.created_at <= dt_to,
        InventoryTransaction.is_deleted == False
    ).order_by(InventoryTransaction.created_at).all()

    total_receipts = Decimal("0.000")
    total_consumption = Decimal("0.000")
    total_increases = Decimal("0.000")
    total_decreases = Decimal("0.000")
    total_reversals = Decimal("0.000")

    tx_outs = []
    for tx in txs:
        chg = Decimal(str(tx.quantity_change))
        if tx.transaction_type == "RECEIPT":
            total_receipts += chg
        elif tx.transaction_type == "CONSUMPTION":
            total_consumption += abs(chg)
        elif tx.transaction_type == "REVERSAL":
            total_reversals += chg
        elif tx.transaction_type in ("MANUAL_INCREASE", "COUNT_CORRECTION") and chg > 0:
            total_increases += chg
        elif tx.transaction_type in ("MANUAL_DECREASE", "COUNT_CORRECTION", "WASTE_SPOILAGE") and chg < 0:
            total_decreases += abs(chg)

        tout = InventoryTransactionOut.from_orm(tx)
        tout.item_name = item.name
        tout.item_unit = item.unit
        tout.created_by_name = tx.created_by.username if tx.created_by else None
        tout.product_name = tx.product.persian_name if tx.product else None
        tout.created_at_jalali = format_datetime_shamsi_local(tx.created_at)
        tx_outs.append(tout)

    # Reconciled Closing Quantity = Opening + Receipts + Increases + Reversals - Consumption - Decreases
    reconciled_closing = opening_qty + total_receipts + total_increases + total_reversals - total_consumption - total_decreases
    
    # Check if dt_to is up to now, closing should match current_quantity
    now = datetime.utcnow()
    is_reconciled = True
    if dt_to >= now:
        is_reconciled = (reconciled_closing == Decimal(str(item.current_quantity)))

    return ItemMovementReport(
        item_id=item.id,
        item_name=item.name,
        sku=item.sku,
        category=item.category,
        unit=item.unit,
        date_from=dt_from,
        date_to=dt_to,
        date_from_jalali=format_date_shamsi(dt_from),
        date_to_jalali=format_date_shamsi(dt_to),
        opening_quantity=opening_qty,
        total_receipts=total_receipts,
        total_consumption=total_consumption,
        total_manual_increases=total_increases,
        total_manual_decreases=total_decreases,
        total_reversals=total_reversals,
        closing_quantity=reconciled_closing,
        reconciled_closing_quantity=reconciled_closing,
        is_reconciled=is_reconciled,
        transactions=tx_outs
    )


@router.get("/reports/movement/export/csv")
def export_movement_report_csv(
    item_id: int,
    date_from: str = Query(...),
    date_to: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    rep = get_item_movement_report(item_id, date_from, date_to, db, current_user)

    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)

    # Header in Persian
    writer.writerow([
        "شناسه تراکنش",
        "شماره تراکنش",
        "کالا",
        "نوع تراکنش",
        "مقدار تغییر",
        "موجودی قبل",
        "موجودی بعد",
        "بهای واحد",
        "ارزش کل",
        "فاکتور / رسید",
        "علت / یادداشت",
        "کاربر",
        "تاریخ و زمان"
    ])

    for tx in rep.transactions:
        writer.writerow([
            tx.id,
            tx.transaction_number,
            tx.item_name or rep.item_name,
            tx.transaction_type,
            str(tx.quantity_change),
            str(tx.quantity_before),
            str(tx.quantity_after),
            str(tx.unit_cost_snapshot),
            str(tx.total_value_snapshot),
            f"فاکتور #{tx.invoice_id}" if tx.invoice_id else (f"رسید #{tx.receipt_id}" if tx.receipt_id else "-"),
            tx.reason or tx.notes or "-",
            tx.created_by_name or "-",
            format_datetime_shamsi_local(tx.created_at),
            to_tehran_naive(tx.created_at).strftime("%Y-%m-%d %H:%M:%S")
        ])

    csv_data = "\ufeff" + output.getvalue()  # Add UTF-8 BOM for Excel Persian text display
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=item_movement_{item_id}_{datetime.utcnow().strftime('%Y%m%d')}.csv"
        }
    )


@router.get("/transactions", response_model=List[InventoryTransactionOut])
def list_inventory_transactions(
    item_id: Optional[int] = None,
    transaction_type: Optional[str] = None,
    invoice_id: Optional[int] = None,
    receipt_id: Optional[int] = None,
    start_date: Optional[Any] = None,
    end_date: Optional[Any] = None,
    include_deleted: bool = False,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    query = db.query(InventoryTransaction)
    if not include_deleted:
        query = query.filter(InventoryTransaction.is_deleted == False)

    if item_id:
        query = query.filter(InventoryTransaction.item_id == item_id)
    if transaction_type:
        query = query.filter(InventoryTransaction.transaction_type == transaction_type)
    if invoice_id:
        query = query.filter(InventoryTransaction.invoice_id == invoice_id)
    if receipt_id:
        query = query.filter(InventoryTransaction.receipt_id == receipt_id)
    if start_date:
        query = query.filter(InventoryTransaction.created_at >= parse_date_param(start_date, False))
    if end_date:
        query = query.filter(InventoryTransaction.created_at <= parse_date_param(end_date, True))

    txs = query.order_by(desc(InventoryTransaction.created_at)).offset(skip).limit(limit).all()

    results = []
    for tx in txs:
        out = InventoryTransactionOut.from_orm(tx)
        out.item_name = tx.item.name if tx.item else None
        out.item_unit = tx.item.unit if tx.item else None
        out.created_by_name = tx.created_by.username if tx.created_by else None
        out.product_name = tx.product.persian_name if tx.product else None
        out.created_at_jalali = format_datetime_shamsi_local(tx.created_at)
        out.is_deleted = tx.is_deleted
        out.deleted_at = tx.deleted_at
        out.deleted_at_jalali = format_datetime_shamsi_local(tx.deleted_at) if tx.deleted_at else None
        out.deleted_by_id = tx.deleted_by_id
        out.deletion_reason = tx.deletion_reason
        results.append(out)

    return results

@router.get("/transactions/{transaction_id}", response_model=InventoryTransactionOut)
def get_inventory_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    tx = db.query(InventoryTransaction).filter(InventoryTransaction.id == transaction_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="تراکنش انبار یافت نشد")
    out = InventoryTransactionOut.from_orm(tx)
    out.item_name = tx.item.name if tx.item else None
    out.item_unit = tx.item.unit if tx.item else None
    out.created_by_name = tx.created_by.username if tx.created_by else None
    out.product_name = tx.product.persian_name if tx.product else None
    out.created_at_jalali = format_datetime_shamsi_local(tx.created_at)
    out.is_deleted = tx.is_deleted
    out.deleted_at = tx.deleted_at
    out.deleted_at_jalali = format_datetime_shamsi_local(tx.deleted_at) if tx.deleted_at else None
    out.deleted_by_id = tx.deleted_by_id
    out.deletion_reason = tx.deletion_reason
    return out

@router.delete("/transactions/{transaction_id}")
def delete_single_inventory_transaction(
    transaction_id: int,
    reason: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    result = delete_inventory_transaction(db, transaction_id, current_user.id, reason)
    log_action(
        db,
        username=current_user.username,
        action="DELETE_INVENTORY_TRANSACTION",
        entity="InventoryTransaction",
        entity_id=str(transaction_id),
        details=result["message"],
        user_id=current_user.id
    )
    return result



# ----------------- Stock Batches Endpoints -----------------

@router.get("/batches", response_model=List[InventoryBatchOut])
def list_stock_batches(
    item_id: Optional[int] = None,
    only_available: bool = Query(True),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    query = db.query(InventoryBatch)
    if item_id:
        query = query.filter(InventoryBatch.item_id == item_id)
    if only_available:
        query = query.filter(InventoryBatch.remaining_quantity > 0, InventoryBatch.is_active == True)
    batches = query.order_by(
        InventoryBatch.purchase_cost_per_unit.asc(),
        InventoryBatch.receipt_date.asc(),
        InventoryBatch.id.asc()
    ).offset(skip).limit(limit).all()

    results = []
    for b in batches:
        b_out = InventoryBatchOut.from_orm(b)
        b_out.item_name = b.item.name if b.item else None
        results.append(b_out)
    return results


@router.get("/items/{item_id}/batches", response_model=List[InventoryBatchOut])
def list_item_batches(
    item_id: int,
    db: Session = Depends(get_db)
):
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="کالای انبار یافت نشد")
    batches = db.query(InventoryBatch).filter(
        InventoryBatch.item_id == item_id
    ).order_by(
        InventoryBatch.purchase_cost_per_unit.asc(),
        InventoryBatch.receipt_date.asc(),
        InventoryBatch.id.asc()
    ).all()
    results = []
    for b in batches:
        b_out = InventoryBatchOut.from_orm(b)
        b_out.item_name = item.name
        results.append(b_out)
    return results


# ----------------- Inventory Discrepancies Endpoints -----------------

@router.get("/discrepancies", response_model=List[InventoryDiscrepancyOut])
def list_inventory_discrepancies(
    status: Optional[str] = None,
    invoice_id: Optional[int] = None,
    item_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    query = db.query(InventoryDiscrepancy)
    if status:
        query = query.filter(InventoryDiscrepancy.status == status)
    if invoice_id:
        query = query.filter(InventoryDiscrepancy.invoice_id == invoice_id)
    if item_id:
        query = query.filter(InventoryDiscrepancy.item_id == item_id)
    discrepancies = query.order_by(desc(InventoryDiscrepancy.created_at)).offset(skip).limit(limit).all()

    results = []
    for d in discrepancies:
        d_out = InventoryDiscrepancyOut.from_orm(d)
        d_out.invoice_number = d.invoice.invoice_number if d.invoice else None
        d_out.item_name = d.item.name if d.item else None
        d_out.product_name = d.product.persian_name if (d.product and d.product.persian_name) else (d.product.name if d.product else None)
        d_out.resolved_by_name = d.resolved_by.username if d.resolved_by else None
        results.append(d_out)
    return results


@router.get("/discrepancies/{discrepancy_id}", response_model=InventoryDiscrepancyOut)
def get_inventory_discrepancy(
    discrepancy_id: int,
    db: Session = Depends(get_db)
):
    d = db.query(InventoryDiscrepancy).filter(InventoryDiscrepancy.id == discrepancy_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="مغایرت انبارداری یافت نشد")
    d_out = InventoryDiscrepancyOut.from_orm(d)
    d_out.invoice_number = d.invoice.invoice_number if d.invoice else None
    d_out.item_name = d.item.name if d.item else None
    d_out.product_name = d.product.persian_name if (d.product and d.product.persian_name) else (d.product.name if d.product else None)
    d_out.resolved_by_name = d.resolved_by.username if d.resolved_by else None
    return d_out


@router.put("/discrepancies/{discrepancy_id}/resolve", response_model=InventoryDiscrepancyOut)
def resolve_inventory_discrepancy(
    discrepancy_id: int,
    payload: InventoryDiscrepancyResolve,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    d = db.query(InventoryDiscrepancy).filter(InventoryDiscrepancy.id == discrepancy_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="مغایرت انبارداری یافت نشد")

    d.status = payload.status
    if payload.resolution_notes:
        d.resolution_notes = payload.resolution_notes
    d.resolved_by_id = admin.id
    d.resolved_at = datetime.utcnow()
    db.commit()
    db.refresh(d)

    log_action(
        db,
        username=admin.username,
        action="RESOLVE_INVENTORY_DISCREPANCY",
        entity="InventoryDiscrepancy",
        entity_id=str(d.id),
        details=f"بررسی/حل مغایرت انبارداری فاکتور {d.invoice.invoice_number if d.invoice else d.invoice_id} ({payload.status})",
        user_id=admin.id
    )

    d_out = InventoryDiscrepancyOut.from_orm(d)
    d_out.invoice_number = d.invoice.invoice_number if d.invoice else None
    d_out.item_name = d.item.name if d.item else None
    d_out.product_name = d.product.persian_name if (d.product and d.product.persian_name) else (d.product.name if d.product else None)
    d_out.resolved_by_name = admin.username
    return d_out


# ----------------- Batch Allocations Endpoints -----------------

@router.get("/allocations", response_model=List[InventoryBatchAllocationOut])
def list_batch_allocations(
    invoice_id: Optional[int] = None,
    batch_id: Optional[int] = None,
    item_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    query = db.query(InventoryBatchAllocation)
    if invoice_id:
        query = query.filter(InventoryBatchAllocation.invoice_id == invoice_id)
    if batch_id:
        query = query.filter(InventoryBatchAllocation.batch_id == batch_id)
    if item_id:
        query = query.filter(InventoryBatchAllocation.item_id == item_id)
    allocs = query.order_by(desc(InventoryBatchAllocation.created_at)).offset(skip).limit(limit).all()

    results = []
    for a in allocs:
        a_out = InventoryBatchAllocationOut.from_orm(a)
        a_out.batch_number = a.batch.batch_number if a.batch else None
        a_out.invoice_number = a.invoice.invoice_number if a.invoice else None
        a_out.item_name = a.item.name if a.item else None
        a_out.item_unit = a.item.unit if a.item else None
        a_out.product_name = a.product.persian_name if (a.product and a.product.persian_name) else (a.product.name if a.product else None)
        results.append(a_out)
    return results
