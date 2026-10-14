from typing import Optional, List, Any, Literal
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field

# ----------------- Inventory Items -----------------

class InventoryItemBase(BaseModel):
    name: str = Field(..., max_length=100)
    sku: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = Field(None, max_length=255)
    category: str = Field("عمومی", max_length=50)
    unit: str = Field("g", max_length=20)  # Base unit: g, ml, item, bottle, can, etc.
    measurement_type: Literal["weight", "volume", "count"] = "weight"
    critical_threshold: Decimal = Field(Decimal("0.000"), ge=0)
    target_stock: Optional[Decimal] = Field(None, ge=0)


class InventoryItemCreate(InventoryItemBase):
    initial_quantity: Optional[Decimal] = Field(Decimal("0.000"), ge=0)
    initial_unit_cost: Optional[Decimal] = Field(Decimal("0.00"), ge=0)


class InventoryItemUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    sku: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = Field(None, max_length=255)
    category: Optional[str] = Field(None, max_length=50)
    unit: Optional[str] = Field(None, max_length=20)
    measurement_type: Optional[Literal["weight", "volume", "count"]] = None
    critical_threshold: Optional[Decimal] = Field(None, ge=0)
    target_stock: Optional[Decimal] = Field(None, ge=0)
    is_active: Optional[bool] = None


class InventoryItemOut(InventoryItemBase):
    id: int
    current_quantity: Decimal
    average_unit_cost: Decimal
    total_inventory_value: Decimal
    stock_status: Literal["NORMAL", "LOW_STOCK", "OUT_OF_STOCK"] = "NORMAL"
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True


# ----------------- Stock Receipts / Purchases -----------------

class StockReceiptLineCreate(BaseModel):
    item_id: int
    quantity: Decimal = Field(..., gt=0)
    purchase_unit: Optional[str] = Field(None, max_length=20)
    unit_conversion_factor: Optional[Decimal] = Field(Decimal("1.000"), gt=0)
    total_cost: Decimal = Field(..., ge=0)
    notes: Optional[str] = Field(None, max_length=255)


class StockReceiptLineOut(BaseModel):
    id: int
    receipt_id: int
    item_id: int
    item_name: Optional[str] = None
    quantity: Decimal
    purchase_unit: str
    unit_conversion_factor: Decimal
    base_quantity: Decimal
    total_cost: Decimal
    effective_unit_cost: Decimal
    notes: Optional[str] = None

    class Config:
        from_attributes = True
        orm_mode = True


class StockReceiptCreate(BaseModel):
    receipt_number: Optional[str] = Field(None, max_length=50)
    supplier: Optional[str] = Field(None, max_length=100)
    invoice_number: Optional[str] = Field(None, max_length=100)
    purchase_date: Optional[datetime] = None
    notes: Optional[str] = None
    lines: List[StockReceiptLineCreate] = Field(..., min_items=1)


class StockReceiptOut(BaseModel):
    id: int
    receipt_number: str
    supplier: Optional[str] = None
    invoice_number: Optional[str] = None
    purchase_date: datetime
    total_cost: Decimal
    notes: Optional[str] = None
    created_by_id: Optional[int] = None
    created_by_name: Optional[str] = None
    is_finalized: bool
    lines_count: int = 0
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True


class StockReceiptDetailOut(StockReceiptOut):
    lines: List[StockReceiptLineOut] = []


# ----------------- Manual Stock Adjustments -----------------

class StockAdjustmentCreate(BaseModel):
    item_id: int
    quantity_change: Decimal = Field(...)  # Positive to add, negative to deduct
    reason: str = Field(..., max_length=255)
    notes: Optional[str] = None


class StockAdjustmentOut(BaseModel):
    transaction_id: int
    transaction_number: str
    item_id: int
    item_name: str
    quantity_change: Decimal
    quantity_before: Decimal
    quantity_after: Decimal
    reason: str
    notes: Optional[str] = None
    created_by_id: Optional[int] = None
    created_by_name: Optional[str] = None
    created_at: datetime
    created_at_jalali: Optional[str] = None
    is_deleted: Optional[bool] = False
    deleted_at: Optional[datetime] = None
    deleted_at_jalali: Optional[str] = None
    deleted_by_id: Optional[int] = None
    deletion_reason: Optional[str] = None


# ----------------- Recipes and Ingredient Costs -----------------

class RecipeIngredientCreate(BaseModel):
    item_id: int
    quantity: Decimal = Field(..., gt=0)  # In item's base unit
    unit: Optional[str] = Field(None, max_length=20)
    waste_factor: Decimal = Field(Decimal("0.00"), ge=0, le=100)
    notes: Optional[str] = Field(None, max_length=255)


class RecipeIngredientOut(BaseModel):
    id: int
    recipe_id: int
    item_id: int
    item_name: Optional[str] = None
    item_unit: Optional[str] = None
    item_average_cost: Optional[Decimal] = None
    quantity: Decimal
    unit: str
    waste_factor: Decimal
    effective_quantity: Decimal
    ingredient_cost: Decimal
    cost_percentage: Decimal = Decimal("0.00")
    notes: Optional[str] = None

    class Config:
        from_attributes = True
        orm_mode = True


class RecipeCreate(BaseModel):
    product_id: int
    name: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    yield_servings: int = Field(1, ge=1)
    preparation_notes: Optional[str] = None
    ingredients: List[RecipeIngredientCreate] = Field(..., min_items=1)


class RecipeOut(BaseModel):
    id: int
    product_id: int
    product_name: Optional[str] = None
    product_persian_name: Optional[str] = None
    product_price: Optional[Decimal] = None
    name: Optional[str] = None
    description: Optional[str] = None
    yield_servings: int
    preparation_notes: Optional[str] = None
    is_active: bool
    version: int

    # Cost Analysis
    estimated_cost: Decimal = Decimal("0.00")
    selling_price: Decimal = Decimal("0.00")
    estimated_gross_profit: Decimal = Decimal("0.00")
    estimated_gross_margin_percent: Decimal = Decimal("0.00")
    has_incomplete_cost: bool = False

    ingredients: List[RecipeIngredientOut] = []
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True


# ----------------- Shopping List -----------------

class ShoppingListEntryCreate(BaseModel):
    item_id: int
    suggested_quantity: Decimal = Field(..., gt=0)
    unit: Optional[str] = Field(None, max_length=20)
    estimated_cost: Optional[Decimal] = Field(None, ge=0)
    notes: Optional[str] = Field(None, max_length=255)


class ShoppingListEntryUpdate(BaseModel):
    suggested_quantity: Optional[Decimal] = Field(None, gt=0)
    unit: Optional[str] = Field(None, max_length=20)
    estimated_cost: Optional[Decimal] = Field(None, ge=0)
    notes: Optional[str] = Field(None, max_length=255)
    is_purchased: Optional[bool] = None


class ShoppingListEntryOut(BaseModel):
    id: int
    item_id: int
    item_name: str
    item_category: str
    current_stock: Decimal
    critical_threshold: Decimal
    suggested_quantity: Decimal
    unit: str
    estimated_cost: Optional[Decimal] = None
    notes: Optional[str] = None
    is_auto_generated: bool
    is_purchased: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True


# ----------------- Inventory Transactions / Ledger -----------------

class InventoryTransactionOut(BaseModel):
    id: int
    transaction_number: str
    item_id: int
    item_name: Optional[str] = None
    item_unit: Optional[str] = None
    transaction_type: str
    quantity_change: Decimal
    quantity_before: Decimal
    quantity_after: Decimal
    unit_cost_snapshot: Decimal
    total_value_snapshot: Decimal
    receipt_id: Optional[int] = None
    invoice_id: Optional[int] = None
    order_id: Optional[int] = None
    product_id: Optional[int] = None
    product_name: Optional[str] = None
    original_transaction_id: Optional[int] = None
    reason: Optional[str] = None
    notes: Optional[str] = None
    created_by_id: Optional[int] = None
    created_by_name: Optional[str] = None
    created_at: datetime
    created_at_jalali: Optional[str] = None
    is_deleted: Optional[bool] = False
    deleted_at: Optional[datetime] = None
    deleted_at_jalali: Optional[str] = None
    deleted_by_id: Optional[int] = None
    deletion_reason: Optional[str] = None

    class Config:
        from_attributes = True
        orm_mode = True
        extra = "allow" 


# ----------------- Reports -----------------

class InventoryDashboardStats(BaseModel):
    active_items_count: int
    low_stock_count: int
    out_of_stock_count: int
    total_inventory_valuation: Decimal
    recent_receipts: List[StockReceiptOut] = []
    recent_consumptions: List[InventoryTransactionOut] = []


class ItemMovementReport(BaseModel):
    item_id: int
    item_name: str
    sku: Optional[str] = None
    category: str
    unit: str
    date_from: datetime
    date_to: datetime
    date_from_jalali: Optional[str] = None
    date_to_jalali: Optional[str] = None
    opening_quantity: Decimal
    total_receipts: Decimal
    total_consumption: Decimal
    total_manual_increases: Decimal
    total_manual_decreases: Decimal
    total_reversals: Decimal
    closing_quantity: Decimal
    reconciled_closing_quantity: Decimal
    is_reconciled: bool
    transactions: List[InventoryTransactionOut] = []


# ----------------- Stock Batches -----------------

class InventoryBatchOut(BaseModel):
    id: int
    batch_number: str
    item_id: int
    item_name: Optional[str] = None
    receipt_line_id: Optional[int] = None
    receipt_id: Optional[int] = None
    original_quantity: Decimal
    remaining_quantity: Decimal
    purchase_cost_per_unit: Decimal
    total_purchase_cost: Decimal
    receipt_date: datetime
    expiry_date: Optional[datetime] = None
    notes: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True


class InventoryBatchAllocationOut(BaseModel):
    id: int
    batch_id: int
    batch_number: Optional[str] = None
    transaction_id: Optional[int] = None
    invoice_id: int
    invoice_number: Optional[str] = None
    invoice_item_id: Optional[int] = None
    order_id: Optional[int] = None
    order_item_id: Optional[int] = None
    item_id: int
    item_name: Optional[str] = None
    item_unit: Optional[str] = None
    product_id: Optional[int] = None
    product_name: Optional[str] = None
    recipe_id: Optional[int] = None
    quantity_consumed: Decimal
    unit_cost: Decimal
    total_cost: Decimal
    is_reversed: bool
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True


# ----------------- Inventory Discrepancies -----------------

class InventoryDiscrepancyOut(BaseModel):
    id: int
    invoice_id: int
    invoice_number: Optional[str] = None
    invoice_item_id: Optional[int] = None
    order_id: Optional[int] = None
    order_item_id: Optional[int] = None
    product_id: Optional[int] = None
    product_name: Optional[str] = None
    recipe_id: Optional[int] = None
    item_id: int
    item_name: Optional[str] = None
    required_quantity: Decimal
    available_quantity: Decimal
    shortage_quantity: Decimal
    unit: str
    reason: Optional[str] = None
    status: str
    resolution_notes: Optional[str] = None
    resolved_by_id: Optional[int] = None
    resolved_by_name: Optional[str] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
        orm_mode = True


class InventoryDiscrepancyResolve(BaseModel):
    status: Literal["REVIEWED", "RESOLVED"] = "RESOLVED"
    resolution_notes: Optional[str] = None


class InvoiceInventoryProcessingOut(BaseModel):
    id: int
    invoice_id: int
    invoice_item_id: Optional[int] = None
    order_item_id: Optional[int] = None
    product_id: int
    status: str
    recipe_id: Optional[int] = None
    recipe_version: Optional[int] = None
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True
