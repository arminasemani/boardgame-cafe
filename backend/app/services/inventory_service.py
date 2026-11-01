import json
import math
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Any, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, and_, desc

from app.models.inventory import (
    InventoryItem, StockReceipt, StockReceiptLine,
    InventoryTransaction, Recipe, RecipeIngredient, ShoppingListEntry,
    InventoryBatch, InventoryBatchAllocation, InventoryDiscrepancy,
    InvoiceInventoryProcessing
)
from app.models.order import Product, Order, OrderItem
from app.models.invoice import Invoice, InvoiceItem
from app.models.user import User

def to_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if getattr(dt, "tzinfo", None) is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt

from app.schemas.inventory import (
    StockReceiptCreate, StockAdjustmentCreate,
    RecipeCreate, ShoppingListEntryCreate, ShoppingListEntryUpdate
)


# ----------------- Unit Conversion Utilities -----------------

UNIT_ALIASES = {
    # Weight
    "g": "g", "gram": "g", "grams": "g", "گرم": "g",
    "kg": "kg", "kilogram": "kg", "kilograms": "kg", "کیلو": "kg", "کیلوگرم": "kg",
    # Volume
    "ml": "ml", "milliliter": "ml", "milliliters": "ml", "میلی‌لیتر": "ml", "سی‌سی": "ml", "cc": "ml",
    "l": "l", "liter": "l", "liters": "l", "لیتر": "l",
    # Count
    "item": "item", "piece": "item", "pieces": "item", "عدد": "item", "دانه": "item",
    "bottle": "bottle", "bottles": "bottle", "بطری": "bottle",
    "can": "can", "cans": "can", "قوطی": "can",
    "package": "package", "packages": "package", "بسته": "package", "box": "package", "جعبه": "package",
}

WEIGHT_UNITS = {"g", "kg"}
VOLUME_UNITS = {"ml", "l"}
COUNT_UNITS = {"item", "bottle", "can", "package"}


def canonical_unit(unit_str: str) -> str:
    cleaned = unit_str.strip().lower()
    return UNIT_ALIASES.get(cleaned, cleaned)


def is_unit_compatible(unit_a: str, unit_b: str) -> bool:
    ua = canonical_unit(unit_a)
    ub = canonical_unit(unit_b)
    if ua == ub:
        return True
    if ua in WEIGHT_UNITS and ub in WEIGHT_UNITS:
        return True
    if ua in VOLUME_UNITS and ub in VOLUME_UNITS:
        return True
    if ua in COUNT_UNITS and ub in COUNT_UNITS:
        return True
    return False


def normalize_to_base_unit(
    quantity: Decimal,
    purchase_unit: str,
    base_unit: str,
    custom_factor: Optional[Decimal] = None
) -> Decimal:
    """
    Normalizes a quantity in purchase_unit into base_unit.
    Examples:
    - 5 kg to g -> 5000 g
    - 1.5 l to ml -> 1500 ml
    - 2 packages with factor 12 to items -> 24 items
    """
    p_unit = canonical_unit(purchase_unit)
    b_unit = canonical_unit(base_unit)

    if p_unit == b_unit:
        return Decimal(str(quantity))

    # Weight conversions
    if p_unit in WEIGHT_UNITS and b_unit in WEIGHT_UNITS:
        if p_unit == "kg" and b_unit == "g":
            return Decimal(str(quantity)) * Decimal("1000")
        elif p_unit == "g" and b_unit == "kg":
            return Decimal(str(quantity)) / Decimal("1000")

    # Volume conversions
    if p_unit in VOLUME_UNITS and b_unit in VOLUME_UNITS:
        if p_unit == "l" and b_unit == "ml":
            return Decimal(str(quantity)) * Decimal("1000")
        elif p_unit == "ml" and b_unit == "l":
            return Decimal(str(quantity)) / Decimal("1000")

    # Custom factor for countable packages/boxes
    if custom_factor and custom_factor > 0:
        return Decimal(str(quantity)) * Decimal(str(custom_factor))

    # If both are countable
    if p_unit in COUNT_UNITS and b_unit in COUNT_UNITS:
        return Decimal(str(quantity))

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"واحد خرید '{purchase_unit}' با واحد پایه انبار '{base_unit}' سازگار نیست"
    )


def calculate_new_wac(
    previous_quantity: Decimal,
    previous_wac: Decimal,
    received_quantity: Decimal,
    new_purchase_cost: Decimal
) -> Decimal:
    """
    Calculates Weighted Average Cost (WAC):
    New WAC = (Previous Value + New Purchase Cost) / (Previous Quantity + Newly Received Quantity)
    """
    prev_qty = Decimal(str(previous_quantity))
    prev_cost = Decimal(str(previous_wac))
    rec_qty = Decimal(str(received_quantity))
    new_cost = Decimal(str(new_purchase_cost))

    if prev_qty <= Decimal("0"):
        if rec_qty <= Decimal("0"):
            return prev_cost
        return (new_cost / rec_qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    prev_total_val = prev_qty * prev_cost
    new_total_val = prev_total_val + new_cost
    new_total_qty = prev_qty + rec_qty

    if new_total_qty <= Decimal("0"):
        return Decimal("0.00")

    return (new_total_val / new_total_qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ----------------- Batch Helper Functions -----------------

def ensure_item_batches(db: Session, item: InventoryItem) -> List[InventoryBatch]:
    """
    Ensures an item with current_quantity > 0 has backing batches.
    If the item has legacy stock without batches, creates a backward-compatible legacy batch.
    """
    existing_batches = db.query(InventoryBatch).filter(
        InventoryBatch.item_id == item.id,
        InventoryBatch.is_active == True
    ).order_by(
        InventoryBatch.purchase_cost_per_unit.asc(),
        InventoryBatch.receipt_date.asc(),
        InventoryBatch.id.asc()
    ).all()

    total_batch_qty = sum((Decimal(str(b.remaining_quantity)) for b in existing_batches if b.remaining_quantity > 0), Decimal("0"))
    curr_item_qty = Decimal(str(item.current_quantity or "0.000"))

    if curr_item_qty > total_batch_qty:
        # Create legacy batch for unbacked stock
        diff = curr_item_qty - total_batch_qty
        cost = Decimal(str(item.average_unit_cost or "0.00"))
        tot_cost = (diff * cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        now = datetime.utcnow()
        batch_num = f"BATCH-LEGACY-{item.id}-{int(now.timestamp())}"

        legacy_batch = InventoryBatch(
            batch_number=batch_num,
            item_id=item.id,
            original_quantity=diff,
            remaining_quantity=diff,
            purchase_cost_per_unit=cost,
            total_purchase_cost=tot_cost,
            receipt_date=item.created_at or now,
            notes="بچ اولیه انتقالی از موجودی قبلی",
            is_active=True,
            created_at=now
        )
        db.add(legacy_batch)
        db.flush()
        existing_batches.append(legacy_batch)
        # Re-sort
        existing_batches.sort(key=lambda b: (Decimal(str(b.purchase_cost_per_unit)), b.receipt_date, b.id))

    return existing_batches


def get_available_stock_across_batches(db: Session, item_id: int) -> Decimal:
    """
    Returns the total available (unexhausted) quantity across all active batches for an item.
    """
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id).first()
    if not item or not item.is_active:
        return Decimal("0.000")

    ensure_item_batches(db, item)

    batches = db.query(InventoryBatch).filter(
        InventoryBatch.item_id == item_id,
        InventoryBatch.remaining_quantity > 0,
        InventoryBatch.is_active == True
    ).all()

    return sum((Decimal(str(b.remaining_quantity)) for b in batches), Decimal("0"))


def validate_recipe(recipe: Optional[Recipe]) -> Tuple[bool, Optional[str]]:
    """
    Validates a recipe according to business rules:
    - Must exist and be active.
    - Ingredients list must be non-empty.
    - Ingredient quantities must be positive.
    - Units must be compatible with inventory items.
    """
    if not recipe or not recipe.is_active:
        return False, "رسپی یافت نشد یا غیرفعال است"

    if not recipe.ingredients:
        return False, "رسپی فاقد مواد اولیه است"

    for ing in recipe.ingredients:
        if not ing.item or not ing.item.is_active:
            return False, f"ماده اولیه شناسه {ing.item_id} نامعتبر یا غیرفعال است"

        qty = Decimal(str(ing.quantity or 0))
        if qty <= Decimal("0"):
            return False, f"مقدار ماده اولیه '{ing.item.name}' باید بزرگتر از صفر باشد"

        if not is_unit_compatible(ing.unit, ing.item.unit):
            return False, f"واحد رسپی '{ing.unit}' با واحد انبار '{ing.item.unit}' برای '{ing.item.name}' ناسازگار است"

    return True, None


# ----------------- Stock Receipts / Purchases -----------------

def process_stock_receipt(
    db: Session,
    receipt_in: StockReceiptCreate,
    user_id: Optional[int] = None
) -> StockReceipt:
    """
    Processes a stock receipt atomically:
    1. Normalizes purchased quantities to base units.
    2. Calculates effective unit cost.
    3. Creates a separate InventoryBatch for each received line.
    4. Increases available stock and updates WAC.
    5. Writes permanent ledger transactions.
    6. Updates shopping list shortage entries.
    """
    now = datetime.utcnow()
    receipt_num = receipt_in.receipt_number or f"REC-{now.strftime('%Y%m%d%H%M%S%f')[:18]}"

    existing_rec = db.query(StockReceipt).filter(StockReceipt.receipt_number == receipt_num).first()
    if existing_rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"رسید ورود با شماره '{receipt_num}' قبلاً ثبت شده است"
        )

    receipt = StockReceipt(
        receipt_number=receipt_num,
        supplier=receipt_in.supplier,
        invoice_number=receipt_in.invoice_number,
        purchase_date=to_utc_naive(receipt_in.purchase_date) or now,
        total_cost=Decimal("0.00"),
        notes=receipt_in.notes,
        created_by_id=user_id,
        is_finalized=True,
        created_at=now
    )
    db.add(receipt)
    db.flush()

    total_receipt_cost = Decimal("0.00")

    for line_idx, line_in in enumerate(receipt_in.lines, start=1):
        item = db.query(InventoryItem).filter(InventoryItem.id == line_in.item_id).with_for_update().first()
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"کالای انبار با شناسه {line_in.item_id} یافت نشد")
        if not item.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"کالای '{item.name}' غیرفعال است و امکان ورود موجودی ندارد")

        qty_decimal = Decimal(str(line_in.quantity))
        cost_decimal = Decimal(str(line_in.total_cost))
        conversion_factor = Decimal(str(line_in.unit_conversion_factor or "1.000"))

        base_qty = normalize_to_base_unit(qty_decimal, line_in.purchase_unit, item.unit, conversion_factor)
        if base_qty <= Decimal("0"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="مقدار ورود به انبار باید بزرگتر از صفر باشد")

        effective_unit_cost = (cost_decimal / base_qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Create Receipt Line
        line = StockReceiptLine(
            receipt_id=receipt.id,
            item_id=item.id,
            quantity=qty_decimal,
            purchase_unit=line_in.purchase_unit,
            unit_conversion_factor=conversion_factor,
            base_quantity=base_qty,
            total_cost=cost_decimal,
            effective_unit_cost=effective_unit_cost,
            notes=line_in.notes
        )
        db.add(line)
        db.flush()

        # Create Stock Batch
        batch_num = f"BATCH-{now.strftime('%Y%m%d%H%M%S%f')[:18]}-{receipt.id}-{item.id}-{line_idx}"
        batch = InventoryBatch(
            batch_number=batch_num,
            item_id=item.id,
            receipt_line_id=line.id,
            receipt_id=receipt.id,
            original_quantity=base_qty,
            remaining_quantity=base_qty,
            purchase_cost_per_unit=effective_unit_cost,
            total_purchase_cost=cost_decimal,
            receipt_date=receipt.purchase_date,
            notes=line_in.notes or f"رسید شماره {receipt.receipt_number}",
            is_active=True,
            created_at=now
        )
        db.add(batch)

        # Update Item Stock and Valuation
        prev_qty = Decimal(str(item.current_quantity))
        prev_wac = Decimal(str(item.average_unit_cost))
        new_wac = calculate_new_wac(prev_qty, prev_wac, base_qty, cost_decimal)
        new_qty = prev_qty + base_qty
        new_total_val = (new_qty * new_wac).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        item.current_quantity = new_qty
        item.average_unit_cost = new_wac
        item.total_inventory_value = new_total_val

        # Create Ledger Transaction
        tx_num = f"TX-{now.strftime('%Y%m%d%H%M%S%f')}-{receipt.id}-{item.id}-{line_idx}"
        idem_key = f"rec-{receipt.id}-line-{line_idx}"
        tx = InventoryTransaction(
            transaction_number=tx_num,
            item_id=item.id,
            batch_id=batch.id,
            transaction_type="RECEIPT",
            quantity_change=base_qty,
            quantity_before=prev_qty,
            quantity_after=new_qty,
            unit_cost_snapshot=effective_unit_cost,
            total_value_snapshot=cost_decimal,
            receipt_id=receipt.id,
            idempotency_key=idem_key,
            reason=f"ورود کالا بر اساس رسید خرید شماره {receipt.receipt_number}",
            notes=line_in.notes,
            created_by_id=user_id,
            created_at=now
        )
        db.add(tx)

        total_receipt_cost += cost_decimal

        if item.critical_threshold > 0 and item.current_quantity > item.critical_threshold:
            auto_entry = db.query(ShoppingListEntry).filter(
                ShoppingListEntry.item_id == item.id,
                ShoppingListEntry.is_auto_generated == True,
                ShoppingListEntry.is_purchased == False
            ).first()
            if auto_entry:
                db.delete(auto_entry)

    receipt.total_cost = total_receipt_cost
    db.commit()
    db.refresh(receipt)
    return receipt


# ----------------- Manual Stock Adjustments -----------------

def delete_stock_receipt(
    db: Session,
    receipt_id: int,
    user_id: Optional[int] = None
) -> Dict[str, Any]:
    """
    Deletes a stock purchase receipt and rolls back all quantities added to inventory.
    """
    receipt = db.query(StockReceipt).filter(StockReceipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="فاکتور خرید مورد نظر یافت نشد")

    receipt_num = receipt.receipt_number
    lines_count = len(receipt.lines)
    now = datetime.utcnow()

    # Verify none of the batches from this receipt have been consumed
    receipt_batches = db.query(InventoryBatch).filter(InventoryBatch.receipt_id == receipt.id).all()
    for b in receipt_batches:
        if Decimal(str(b.remaining_quantity or "0")) < Decimal(str(b.original_quantity or "0")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"امکان حذف فاکتور خرید '{receipt_num}' وجود ندارد زیرا بخشی از موجودی دسته '{b.batch_number}' در فروش مصرف شده است."
            )
        has_alloc = db.query(InventoryBatchAllocation).filter(InventoryBatchAllocation.batch_id == b.id).first()
        if has_alloc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"امکان حذف فاکتور خرید '{receipt_num}' به دلیل وجود سابقه تخصیص مصرف وجود ندارد."
            )

    # Roll back inventory item quantities
    for line in receipt.lines:
        item = db.query(InventoryItem).filter(InventoryItem.id == line.item_id).with_for_update().first()
        if item:
            prev_qty = Decimal(str(item.current_quantity or "0.00"))
            base_qty = Decimal(str(line.base_quantity or "0.00"))
            if prev_qty < base_qty:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"موجودی فعلی کالای '{item.name}' کمتر از مقدار این رسید خرید است و امکان حذف آن وجود ندارد."
                )
            new_qty = prev_qty - base_qty
            item.current_quantity = new_qty
            item.total_inventory_value = (new_qty * Decimal(str(item.average_unit_cost or "0.00"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    # Delete batches created by this receipt
    db.query(InventoryBatch).filter(InventoryBatch.receipt_id == receipt.id).delete(synchronize_session=False)

    # Delete inventory transactions created by this receipt
    db.query(InventoryTransaction).filter(InventoryTransaction.receipt_id == receipt.id).delete(synchronize_session=False)

    # Delete receipt (lines cascade delete)
    db.delete(receipt)
    db.commit()

    return {
        "message": f"فاکتور خرید '{receipt_num}' با موفقیت حذف شد و مقادیر {lines_count} قلم از موجودی انبار کسر گردید.",
        "receipt_id": receipt_id
    }


def record_manual_adjustment(
    db: Session,
    adj_in: StockAdjustmentCreate,
    user_id: Optional[int] = None
) -> InventoryTransaction:
    """
    Records a manual stock adjustment with validation:
    - Verifies non-negative resulting stock.
    - Synchronizes batch quantities if adjusting downwards or upwards.
    - Writes immutable transaction ledger entry.
    """
    now = datetime.utcnow()
    item = db.query(InventoryItem).filter(InventoryItem.id == adj_in.item_id).with_for_update().first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="کالای انبار یافت نشد")

    change = Decimal(str(adj_in.quantity_change))
    if change == Decimal("0"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="مقدار تعدیل موجودی نمی‌تواند صفر باشد")

    prev_qty = Decimal(str(item.current_quantity))
    new_qty = prev_qty + change
    if new_qty < Decimal("0"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"موجودی انبار برای '{item.name}' نمی‌تواند منفی شود (موجودی فعلی: {prev_qty}، تغییر درخواستی: {change})"
        )

    # Classify transaction type
    reason_clean = adj_in.reason.strip()
    if "ضایعات" in reason_clean or "خرابی" in reason_clean or "فاسد" in reason_clean or "انقضا" in reason_clean:
        tx_type = "WASTE_SPOILAGE"
    elif "انبارگردانی" in reason_clean or "شمارش" in reason_clean or "اصلاح" in reason_clean:
        tx_type = "COUNT_CORRECTION"
    elif change > 0:
        tx_type = "MANUAL_INCREASE"
    else:
        tx_type = "MANUAL_DECREASE"

    ensure_item_batches(db, item)

    if change > 0:
        # Increase: create an adjustment batch at current average cost
        cost = Decimal(str(item.average_unit_cost or "0.00"))
        tot_c = (change * cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        batch = InventoryBatch(
            batch_number=f"BATCH-ADJ-{now.strftime('%Y%m%d%H%M%S%f')[:18]}-{item.id}",
            item_id=item.id,
            original_quantity=change,
            remaining_quantity=change,
            purchase_cost_per_unit=cost,
            total_purchase_cost=tot_c,
            receipt_date=now,
            notes=reason_clean,
            is_active=True,
            created_at=now
        )
        db.add(batch)
    else:
        # Decrease: consume from cheapest batch first
        needed = abs(change)
        batches = db.query(InventoryBatch).filter(
            InventoryBatch.item_id == item.id,
            InventoryBatch.remaining_quantity > 0,
            InventoryBatch.is_active == True
        ).order_by(
            InventoryBatch.purchase_cost_per_unit.asc(),
            InventoryBatch.receipt_date.asc(),
            InventoryBatch.id.asc()
        ).with_for_update().all()

        for b in batches:
            rem = Decimal(str(b.remaining_quantity))
            take = min(rem, needed)
            b.remaining_quantity = rem - take
            needed -= take
            if needed <= Decimal("0"):
                break

    item.current_quantity = new_qty
    item.total_inventory_value = (new_qty * Decimal(str(item.average_unit_cost))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    tx_num = f"TX-ADJ-{now.strftime('%Y%m%d%H%M%S%f')[:18]}-{item.id}"
    unit_cost_snap = Decimal(str(item.average_unit_cost))
    total_val_snap = (abs(change) * unit_cost_snap).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    tx = InventoryTransaction(
        transaction_number=tx_num,
        item_id=item.id,
        transaction_type=tx_type,
        quantity_change=change,
        quantity_before=prev_qty,
        quantity_after=new_qty,
        unit_cost_snapshot=unit_cost_snap,
        total_value_snapshot=total_val_snap,
        reason=reason_clean,
        notes=adj_in.notes,
        created_by_id=user_id,
        created_at=now
    )
    db.add(tx)

    if item.critical_threshold > 0:
        if new_qty <= item.critical_threshold:
            sync_shopping_list_for_item(db, item)
        else:
            auto_entry = db.query(ShoppingListEntry).filter(
                ShoppingListEntry.item_id == item.id,
                ShoppingListEntry.is_auto_generated == True,
                ShoppingListEntry.is_purchased == False
            ).first()
            if auto_entry:
                db.delete(auto_entry)

    db.commit()
    db.refresh(tx)
    return tx


# ----------------- Recipes and Ingredient Costs -----------------

def calculate_recipe_cost(db: Session, recipe: Recipe) -> Dict[str, Any]:
    """
    Calculates estimated ingredient cost and gross margin for a recipe.
    """
    product = recipe.product
    selling_price = Decimal(str(product.price if product and product.price else "0.00"))

    total_cost = Decimal("0.00")
    has_incomplete_cost = False
    ingredients_detail = []

    for ing in recipe.ingredients:
        item = ing.item
        qty = Decimal(str(ing.quantity))
        waste_pct = Decimal(str(ing.waste_factor or "0.00"))
        effective_qty = qty * (Decimal("1.00") + waste_pct / Decimal("100.00"))

        item_wac = Decimal(str(item.average_unit_cost or "0.00")) if item else Decimal("0.00")
        if item_wac <= Decimal("0"):
            has_incomplete_cost = True

        ing_cost = (effective_qty * item_wac).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total_cost += ing_cost

        ingredients_detail.append({
            "ingredient": ing,
            "effective_quantity": effective_qty,
            "ingredient_cost": ing_cost
        })

    servings = max(1, recipe.yield_servings or 1)
    cost_per_serving = (total_cost / Decimal(str(servings))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    gross_profit = selling_price - cost_per_serving
    gross_margin_pct = Decimal("0.00")
    if selling_price > Decimal("0"):
        gross_margin_pct = ((gross_profit / selling_price) * Decimal("100.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "estimated_cost": cost_per_serving,
        "selling_price": selling_price,
        "estimated_gross_profit": gross_profit,
        "estimated_gross_margin_percent": gross_margin_pct,
        "has_incomplete_cost": has_incomplete_cost,
        "ingredients_detail": ingredients_detail
    }


# ----------------- Authoritative Stock Deduction on Invoice Settlement -----------------

def deduct_inventory_for_invoice(
    db: Session,
    invoice: Invoice,
    user_id: Optional[int] = None
) -> List[InventoryTransaction]:
    """
    Authoritative settlement workflow (Sections 1-4, 6):
    When an invoice is settled:
    1. Inspects each café menu item on the invoice.
    2. Items without recipes: skipped, settle normally without error.
    3. Game services / table charges: strictly ignored, never consume inventory.
    4. For each recipe-based item:
       - Calculates required ingredient quantities based on quantity ordered.
       - Atomic All-or-Nothing check per order-line:
         If ANY ingredient has insufficient stock, consumes NONE of the ingredients for this item!
         Records structured discrepancy, adds clear Persian note to invoice.
       - If sufficient stock: consumes from CHEAPEST AVAILABLE BATCH FIRST.
       - Records transaction, batch allocations, and processing log.
    5. Fully idempotent: repeated settlements/refreshes do not consume stock twice.
    """
    db.flush()

    # 1. Fetch invoice product lines
    inv_items = db.query(InvoiceItem).filter(
        InvoiceItem.invoice_id == invoice.id,
        InvoiceItem.item_type == "product",
        InvoiceItem.product_id != None
    ).all()

    if not inv_items and invoice.items:
        inv_items = [it for it in invoice.items if it.item_type == "product" and it.product_id]

    if not inv_items:
        return []

    now = datetime.utcnow()
    rev_count = db.query(InventoryTransaction).filter(
        InventoryTransaction.invoice_id == invoice.id,
        InventoryTransaction.transaction_type == "REVERSAL"
    ).count()
    rev_suffix = f"-r{rev_count}" if rev_count > 0 else ""
    created_txs: List[InventoryTransaction] = []
    discrepancy_notes: List[str] = []

    for inv_item in inv_items:
        prod_id = inv_item.product_id
        if not prod_id:
            continue

        # Idempotency check per invoice line
        existing_proc = db.query(InvoiceInventoryProcessing).filter(
            InvoiceInventoryProcessing.invoice_id == invoice.id,
            InvoiceInventoryProcessing.invoice_item_id == inv_item.id
        ).first()

        if existing_proc:
            # Already processed for this order line
            continue

        order_line_id = getattr(inv_item, "order_item_id", None)
        ordered_qty = Decimal(str(inv_item.quantity or 1.0))

        # Check recipe for this menu item
        recipe = db.query(Recipe).filter(Recipe.product_id == prod_id, Recipe.is_active == True).first()
        if not recipe:
            # Menu item without a recipe: settles normally, no inventory deducted, no shortage
            proc_log = InvoiceInventoryProcessing(
                invoice_id=invoice.id,
                invoice_item_id=inv_item.id,
                order_item_id=order_line_id,
                product_id=prod_id,
                status="SKIPPED_NO_RECIPE",
                notes="کالای منو فاقد رسپی تعریف‌شده است",
                created_at=now
            )
            db.add(proc_log)
            continue

        # Validate recipe
        is_valid, err_msg = validate_recipe(recipe)
        if not is_valid:
            proc_log = InvoiceInventoryProcessing(
                invoice_id=invoice.id,
                invoice_item_id=inv_item.id,
                order_item_id=order_line_id,
                product_id=prod_id,
                status="FAILED",
                recipe_id=recipe.id,
                recipe_version=recipe.version,
                notes=f"رسپی نامعتبر است: {err_msg}",
                created_at=now
            )
            db.add(proc_log)
            continue

        # Calculate required quantities per ingredient
        servings = Decimal(str(max(1, recipe.yield_servings or 1)))
        scale = ordered_qty / servings

        ingredients_calc = []
        for ing in recipe.ingredients:
            item = ing.item
            ensure_item_batches(db, item)

            waste_mult = Decimal("1.00") + (Decimal(str(ing.waste_factor or "0.00")) / Decimal("100.00"))
            raw_req = Decimal(str(ing.quantity)) * waste_mult * scale
            base_req = normalize_to_base_unit(raw_req, ing.unit, item.unit)
            ingredients_calc.append((ing, item, base_req))

        # ----------------- ATOMIC ALL-OR-NOTHING CHECK FOR THIS ORDER LINE -----------------
        # Verify sufficient stock across batches for ALL ingredients
        shortages = []
        for ing, item, base_req in ingredients_calc:
            # Query currently available stock across batches
            batches = db.query(InventoryBatch).filter(
                InventoryBatch.item_id == item.id,
                InventoryBatch.remaining_quantity > 0,
                InventoryBatch.is_active == True
            ).all()

            avail_qty = sum((Decimal(str(b.remaining_quantity)) for b in batches), Decimal("0"))
            if avail_qty < base_req:
                shortages.append({
                    "ing": ing,
                    "item": item,
                    "required_quantity": base_req,
                    "available_quantity": avail_qty,
                    "shortage_quantity": base_req - avail_qty
                })

        if shortages:
            # SHORTAGE OCCURRED:
            # Consume NONE of the ingredients for this menu item!
            # Leave all batches completely unchanged!
            for sh in shortages:
                short_item = sh["item"]
                req_q = sh["required_quantity"]
                avail_q = sh["available_quantity"]
                short_q = sh["shortage_quantity"]

                # Create structured discrepancy
                discrepancy = InventoryDiscrepancy(
                    invoice_id=invoice.id,
                    invoice_item_id=inv_item.id,
                    order_id=invoice.order_id if hasattr(invoice, "order_id") else None,
                    order_item_id=order_line_id,
                    product_id=prod_id,
                    recipe_id=recipe.id,
                    item_id=short_item.id,
                    required_quantity=req_q,
                    available_quantity=avail_q,
                    shortage_quantity=short_q,
                    unit=short_item.unit,
                    reason="کسری موجودی انبار حین تسویه سفارش کافه",
                    status="PENDING",
                    created_at=now
                )
                db.add(discrepancy)

                # Format required Persian invoice note
                def fmt_dec(d: Decimal) -> str:
                    s = f"{d:f}"
                    return s.rstrip('0').rstrip('.') if '.' in s else s

                note_str = (
                    f"مغایرت انبارداری: موجودی ماده اولیه «{short_item.name}» برای سفارش کافی نیست. "
                    f"مقدار موردنیاز: {fmt_dec(req_q)} {short_item.unit}؛ "
                    f"موجودی قابل استفاده: {fmt_dec(avail_q)} {short_item.unit}. "
                    f"هیچ مقداری از این ماده از انبار کسر نشد. لطفاً انبارداری بررسی شود."
                )
                discrepancy_notes.append(note_str)

            # Record skipped shortage processing log
            proc_log = InvoiceInventoryProcessing(
                invoice_id=invoice.id,
                invoice_item_id=inv_item.id,
                order_item_id=order_line_id,
                product_id=prod_id,
                status="SKIPPED_SHORTAGE",
                recipe_id=recipe.id,
                recipe_version=recipe.version,
                notes="کسری موجودی ماده اولیه؛ به علت قاعده اتمیک مصرف این آیتم لغو شد",
                created_at=now
            )
            db.add(proc_log)
            continue

        # ----------------- CHEAPEST-FIRST STOCK CONSUMPTION -----------------
        # All ingredients have sufficient stock: consume each from cheapest batch first
        for ing, item, base_req in ingredients_calc:
            needed = base_req
            item_obj = db.query(InventoryItem).filter(InventoryItem.id == item.id).with_for_update().first()
            prev_item_qty = Decimal(str(item_obj.current_quantity))

            # Query batches sorted by purchase_cost_per_unit ASC, receipt_date ASC, id ASC
            batches = db.query(InventoryBatch).filter(
                InventoryBatch.item_id == item.id,
                InventoryBatch.remaining_quantity > 0,
                InventoryBatch.is_active == True
            ).order_by(
                InventoryBatch.purchase_cost_per_unit.asc(),
                InventoryBatch.receipt_date.asc(),
                InventoryBatch.id.asc()
            ).with_for_update().all()

            for batch in batches:
                batch_rem = Decimal(str(batch.remaining_quantity))
                take = min(batch_rem, needed)
                batch.remaining_quantity = batch_rem - take

                unit_cost = Decimal(str(batch.purchase_cost_per_unit))
                take_cost = (take * unit_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

                # Create Ledger Transaction for this batch consumption
                tx_num = f"TX-CONS-{now.strftime('%Y%m%d%H%M%S')}-{invoice.id}-{inv_item.id}-{item.id}-{batch.id}{rev_suffix}"
                idem_key = f"cons-inv-{invoice.id}-line-{inv_item.id}-item-{item.id}-batch-{batch.id}{rev_suffix}"

                tx = InventoryTransaction(
                    transaction_number=tx_num,
                    item_id=item.id,
                    batch_id=batch.id,
                    transaction_type="CONSUMPTION",
                    quantity_change=-take,
                    quantity_before=item_obj.current_quantity,
                    quantity_after=item_obj.current_quantity - take,
                    unit_cost_snapshot=unit_cost,
                    total_value_snapshot=take_cost,
                    invoice_id=invoice.id,
                    invoice_item_id=inv_item.id,
                    order_item_id=order_line_id,
                    product_id=prod_id,
                    recipe_id=recipe.id,
                    idempotency_key=idem_key,
                    reason=f"مصرف خودکار اقلام فاکتور {invoice.invoice_number} (بچ {batch.batch_number})",
                    created_by_id=user_id or invoice.created_by_id,
                    created_at=now
                )
                db.add(tx)
                db.flush()
                created_txs.append(tx)

                # Create Batch Allocation record
                allocation = InventoryBatchAllocation(
                    batch_id=batch.id,
                    transaction_id=tx.id,
                    invoice_id=invoice.id,
                    invoice_item_id=inv_item.id,
                    order_item_id=order_line_id,
                    item_id=item.id,
                    product_id=prod_id,
                    recipe_id=recipe.id,
                    recipe_ingredient_id=ing.id,
                    quantity_consumed=take,
                    unit_cost=unit_cost,
                    total_cost=take_cost,
                    is_reversed=False,
                    created_at=now
                )
                db.add(allocation)

                item_obj.current_quantity = Decimal(str(item_obj.current_quantity)) - take
                needed -= take
                if needed <= Decimal("0"):
                    break

            # Update item valuation
            active_b = db.query(InventoryBatch).filter(
                InventoryBatch.item_id == item.id,
                InventoryBatch.remaining_quantity > 0,
                InventoryBatch.is_active == True
            ).all()
            tot_val = sum((Decimal(str(b.remaining_quantity)) * Decimal(str(b.purchase_cost_per_unit)) for b in active_b), Decimal("0"))
            item_obj.total_inventory_value = tot_val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if item_obj.current_quantity > Decimal("0"):
                item_obj.average_unit_cost = (tot_val / item_obj.current_quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            else:
                item_obj.average_unit_cost = Decimal("0.00")

            if item_obj.critical_threshold > 0 and item_obj.current_quantity <= item_obj.critical_threshold:
                sync_shopping_list_for_item(db, item_obj)

        # Snapshot of recipe at settlement
        snapshot_data = {
            "recipe_id": recipe.id,
            "version": recipe.version,
            "yield_servings": recipe.yield_servings,
            "ingredients": [
                {
                    "item_id": i.item_id,
                    "item_name": i.item.name if i.item else "",
                    "quantity": str(i.quantity),
                    "unit": i.unit,
                    "waste_factor": str(i.waste_factor)
                }
                for i in recipe.ingredients
            ]
        }
        proc_log = InvoiceInventoryProcessing(
            invoice_id=invoice.id,
            invoice_item_id=inv_item.id,
            order_item_id=order_line_id,
            product_id=prod_id,
            status="SUCCESS",
            recipe_id=recipe.id,
            recipe_version=recipe.version,
            recipe_snapshot=json.dumps(snapshot_data, ensure_ascii=False),
            notes="مصرف با موفقیت بر اساس ارزان‌ترین بچ‌ها ثبت شد",
            created_at=now
        )
        db.add(proc_log)

    # Append discrepancy notes to invoice if any
    if discrepancy_notes:
        joined_notes = "\n".join(discrepancy_notes)
        if invoice.notes:
            invoice.notes = f"{invoice.notes}\n{joined_notes}"
        else:
            invoice.notes = joined_notes

    db.flush()
    return created_txs


# ----------------- Stock Restoration on Cancellation / Void -----------------

def reverse_inventory_for_invoice(
    db: Session,
    invoice: Invoice,
    reason: Optional[str] = None,
    user_id: Optional[int] = None
) -> List[InventoryTransaction]:
    """
    Authoritative cancellation & reversal workflow (Section 6):
    Restores only the exact quantities actually deducted from each batch.
    - Idempotent: allocations already reversed are never reversed again.
    - Shortage-skipped items consume nothing and therefore generate no restoration.
    - Restores the exact batch remaining quantity.
    """
    now = datetime.utcnow()

    allocations = db.query(InventoryBatchAllocation).filter(
        InventoryBatchAllocation.invoice_id == invoice.id,
        InventoryBatchAllocation.is_reversed == False
    ).all()

    if not allocations:
        return []

    reversal_txs = []

    for alloc in allocations:
        batch = db.query(InventoryBatch).filter(InventoryBatch.id == alloc.batch_id).with_for_update().first()
        item = db.query(InventoryItem).filter(InventoryItem.id == alloc.item_id).with_for_update().first()

        qty_to_restore = Decimal(str(alloc.quantity_consumed))

        # Restore to batch
        if batch:
            batch.remaining_quantity = Decimal(str(batch.remaining_quantity)) + qty_to_restore

        # Restore to item
        if item:
            prev_qty = Decimal(str(item.current_quantity))
            new_qty = prev_qty + qty_to_restore
            item.current_quantity = new_qty

            active_b = db.query(InventoryBatch).filter(
                InventoryBatch.item_id == item.id,
                InventoryBatch.remaining_quantity > 0,
                InventoryBatch.is_active == True
            ).all()
            tot_val = sum((Decimal(str(b.remaining_quantity)) * Decimal(str(b.purchase_cost_per_unit)) for b in active_b), Decimal("0"))
            item.total_inventory_value = tot_val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if new_qty > Decimal("0"):
                item.average_unit_cost = (tot_val / new_qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        tx_num = f"TX-REV-{now.strftime('%Y%m%d%H%M%S')}-{alloc.id}"
        idem_key = f"rev-alloc-{alloc.id}"

        rev_tx = InventoryTransaction(
            transaction_number=tx_num,
            item_id=alloc.item_id,
            batch_id=alloc.batch_id,
            transaction_type="REVERSAL",
            quantity_change=qty_to_restore,
            quantity_before=prev_qty if item else Decimal("0.000"),
            quantity_after=new_qty if item else qty_to_restore,
            unit_cost_snapshot=alloc.unit_cost,
            total_value_snapshot=alloc.total_cost,
            invoice_id=invoice.id,
            invoice_item_id=alloc.invoice_item_id,
            order_item_id=alloc.order_item_id,
            product_id=alloc.product_id,
            recipe_id=alloc.recipe_id,
            original_transaction_id=alloc.transaction_id,
            idempotency_key=idem_key,
            reason=f"ابطال و بازگشت به بچ {batch.batch_number if batch else ''} پیرو لغو فاکتور {invoice.invoice_number} ({reason or 'لغو فاکتور'})",
            created_by_id=user_id,
            created_at=now
        )
        db.add(rev_tx)
        db.flush()

        alloc.is_reversed = True
        alloc.reversal_transaction_id = rev_tx.id
        reversal_txs.append(rev_tx)

        if item and item.critical_threshold > 0 and item.current_quantity > item.critical_threshold:
            auto_entry = db.query(ShoppingListEntry).filter(
                ShoppingListEntry.item_id == item.id,
                ShoppingListEntry.is_auto_generated == True,
                ShoppingListEntry.is_purchased == False
            ).first()
            if auto_entry:
                db.delete(auto_entry)

    db.query(InvoiceInventoryProcessing).filter(
        InvoiceInventoryProcessing.invoice_id == invoice.id
    ).delete()
    db.flush()
    return reversal_txs


# ----------------- Shopping List Synchronization -----------------

def sync_shopping_list_for_item(db: Session, item: InventoryItem):
    """
    Ensures an item at or below critical threshold has a shopping list entry.
    Avoids duplicate entries.
    """
    if not item.is_active or item.critical_threshold <= Decimal("0"):
        return

    curr_qty = Decimal(str(item.current_quantity))
    crit_threshold = Decimal(str(item.critical_threshold))

    if curr_qty <= crit_threshold:
        entry = db.query(ShoppingListEntry).filter(
            ShoppingListEntry.item_id == item.id,
            ShoppingListEntry.is_purchased == False
        ).first()

        target = Decimal(str(item.target_stock)) if item.target_stock and item.target_stock > 0 else (crit_threshold * Decimal("2"))
        suggested_qty = max(Decimal("1.000"), target - curr_qty)
        est_cost = (suggested_qty * Decimal(str(item.average_unit_cost))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if item.average_unit_cost > 0 else None

        if entry:
            if entry.is_auto_generated:
                entry.suggested_quantity = suggested_qty
                entry.estimated_cost = est_cost
        else:
            new_entry = ShoppingListEntry(
                item_id=item.id,
                is_auto_generated=True,
                suggested_quantity=suggested_qty,
                unit=item.unit,
                estimated_cost=est_cost,
                notes=f"کسری موجودی بحرانی (موجودی: {curr_qty}، حد بحرانی: {crit_threshold})"
            )
            db.add(new_entry)


def sync_all_shopping_list_shortages(db: Session) -> int:
    """
    Scans all active items and populates/refreshes the shortage list.
    """
    items = db.query(InventoryItem).filter(InventoryItem.is_active == True, InventoryItem.critical_threshold > 0).all()
    count = 0
    for item in items:
        curr_qty = Decimal(str(item.current_quantity))
        crit_threshold = Decimal(str(item.critical_threshold))
        if curr_qty <= crit_threshold:
            sync_shopping_list_for_item(db, item)
            count += 1
        else:
            auto_entry = db.query(ShoppingListEntry).filter(
                ShoppingListEntry.item_id == item.id,
                ShoppingListEntry.is_auto_generated == True,
                ShoppingListEntry.is_purchased == False
            ).first()
            if auto_entry:
                db.delete(auto_entry)
    db.commit()
    return count


def delete_inventory_transaction(
    db: Session,
    transaction_id: int,
    user_id: Optional[int] = None,
    reason: Optional[str] = None
) -> Dict[str, Any]:
    """
    Deletes or reverses an inventory transaction from the ledger while strictly
    maintaining stock consistency, batch quantities, and audit logs.
    """
    tx = db.query(InventoryTransaction).filter(InventoryTransaction.id == transaction_id).first()
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="تراکنش انبار مورد نظر یافت نشد")

    if getattr(tx, "is_deleted", False):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="این تراکنش قبلاً حذف یا باطل شده است")

    item = db.query(InventoryItem).filter(InventoryItem.id == tx.item_id).with_for_update().first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="کالای انبار وابسته به این تراکنش یافت نشد")

    now = datetime.utcnow()
    change = Decimal(str(tx.quantity_change))
    prev_qty = Decimal(str(item.current_quantity or "0.000"))
    tx_type = tx.transaction_type

    if tx_type == "RECEIPT":
        if prev_qty < change:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="موجودی فعلی کالا کمتر از مقدار این تراکنش ورود است (بخشی از آن مصرف شده) و امکان حذف مستقیم وجود ندارد."
            )
        batches = db.query(InventoryBatch).filter(
            or_(
                InventoryBatch.receipt_id == tx.receipt_id if tx.receipt_id else False,
                InventoryBatch.id == tx.batch_id if tx.batch_id else False
            )
        ).all()
        for b in batches:
            if Decimal(str(b.remaining_quantity or "0")) < Decimal(str(b.original_quantity or "0")):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"بخشی از دسته '{b.batch_number}' مصرف شده است و امکان حذف تراکنش ورود آن وجود ندارد."
                )

        new_qty = prev_qty - change
        item.current_quantity = new_qty
        item.total_inventory_value = (new_qty * Decimal(str(item.average_unit_cost or "0.00"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        for b in batches:
            b.remaining_quantity = Decimal("0.000")
            b.is_active = False

    elif tx_type == "CONSUMPTION":
        # Check if linked to an active invoice
        if tx.invoice_id:
            inv = db.query(Invoice).filter(Invoice.id == tx.invoice_id).first()
            if inv and not inv.is_voided and not inv.is_deleted and inv.status not in ["VOID", "CANCELLED"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"امکان حذف مستقیم تراکنش مصرف فاکتور فعال #{tx.invoice_id} وجود ندارد. برای لغو مصرف، ابتدا فاکتور مربوطه را از بخش فاکتورها ابطال فرمایید تا تمام سوابق مالی و انبار به صورت خودکار و دقیق همگام شوند."
                )

        # Restore consumed quantity back to inventory and batches
        restore_qty = abs(change)
        new_qty = prev_qty + restore_qty
        item.current_quantity = new_qty
        item.total_inventory_value = (new_qty * Decimal(str(item.average_unit_cost or "0.00"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Restore batch allocations if any
        allocs = db.query(InventoryBatchAllocation).filter(
            InventoryBatchAllocation.transaction_id == tx.id,
            InventoryBatchAllocation.is_reversed == False
        ).all()
        for al in allocs:
            batch = db.query(InventoryBatch).filter(InventoryBatch.id == al.batch_id).first()
            if batch:
                batch.remaining_quantity = Decimal(str(batch.remaining_quantity)) + Decimal(str(al.quantity_consumed))
            al.is_reversed = True

    elif tx_type in ("MANUAL_INCREASE", "COUNT_CORRECTION") and change > Decimal("0"):
        if prev_qty < change:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="موجودی فعلی کالا کمتر از مقدار افزایش دستی است و امکان حذف این تراکنش وجود ندارد."
            )
        new_qty = prev_qty - change
        item.current_quantity = new_qty
        item.total_inventory_value = (new_qty * Decimal(str(item.average_unit_cost or "0.00"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        needed = change
        batches = db.query(InventoryBatch).filter(
            InventoryBatch.item_id == item.id,
            InventoryBatch.remaining_quantity > 0,
            InventoryBatch.is_active == True
        ).order_by(InventoryBatch.purchase_cost_per_unit.asc(), InventoryBatch.id.asc()).with_for_update().all()

        for b in batches:
            rem = Decimal(str(b.remaining_quantity))
            take = min(rem, needed)
            b.remaining_quantity = rem - take
            needed -= take
            if needed <= Decimal("0"):
                break

    elif tx_type in ("MANUAL_DECREASE", "COUNT_CORRECTION", "WASTE_SPOILAGE") and change < Decimal("0"):
        restore_qty = abs(change)
        new_qty = prev_qty + restore_qty
        item.current_quantity = new_qty
        item.total_inventory_value = (new_qty * Decimal(str(item.average_unit_cost or "0.00"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        cost = Decimal(str(tx.unit_cost_snapshot or item.average_unit_cost or "0.00"))
        tot_c = (restore_qty * cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ts_str = now.strftime("%Y%m%d%H%M%S")
        batch = InventoryBatch(
            batch_number=f"BATCH-REV-{ts_str}-{item.id}",
            item_id=item.id,
            original_quantity=restore_qty,
            remaining_quantity=restore_qty,
            purchase_cost_per_unit=cost,
            total_purchase_cost=tot_c,
            receipt_date=now,
            notes=f"برگشت حذف تراکنش {tx.transaction_number}",
            is_active=True,
            created_at=now
        )
        db.add(batch)

    elif tx_type == "REVERSAL":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="امکان حذف مستقیم تراکنش برگشت خودکار فاکتور وجود ندارد."
        )

    # Sync shopping list
    if item.critical_threshold > 0:
        if item.current_quantity <= item.critical_threshold:
            sync_shopping_list_for_item(db, item)
        else:
            auto_entry = db.query(ShoppingListEntry).filter(
                ShoppingListEntry.item_id == item.id,
                ShoppingListEntry.is_auto_generated == True,
                ShoppingListEntry.is_purchased == False
            ).first()
            if auto_entry:
                db.delete(auto_entry)

    # Soft delete and audit
    tx.is_deleted = True
    tx.deleted_at = now
    tx.deleted_by_id = user_id
    tx.deletion_reason = reason.strip() if reason and reason.strip() else "حذف و اصلاح توسط کاربر مجاز"

    db.commit()
    db.refresh(tx)
    db.refresh(item)

    return {
        "success": True,
        "message": f"تراکنش {tx.transaction_number} ({tx_type}) با موفقیت حذف شد و اثر موجودی آن در انبار تعدیل گردید.",
        "transaction_id": tx.id,
        "transaction_number": tx.transaction_number,
        "item_id": item.id,
        "item_name": item.name,
        "new_quantity": float(item.current_quantity)
    }
