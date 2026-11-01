import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey,
    Numeric, Text, Index, CheckConstraint
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    sku = Column(String(50), nullable=True, index=True)
    description = Column(String(255), nullable=True)
    category = Column(String(50), default="عمومی", nullable=False, index=True)

    # Base internal measurement unit: "g", "ml", "item", "can", "bottle", "package", etc.
    unit = Column(String(20), nullable=False, default="g")
    measurement_type = Column(String(20), nullable=False, default="weight")  # weight, volume, count

    # Current stock quantity in base unit (supports decimal/fractional e.g. 1250.500 g)
    current_quantity = Column(Numeric(14, 3), default=0.000, nullable=False)

    # Average unit cost in Toman per base unit (Weighted Average Cost)
    average_unit_cost = Column(Numeric(14, 2), default=0.00, nullable=False)

    # Total inventory valuation in Toman = current_quantity * average_unit_cost
    total_inventory_value = Column(Numeric(16, 2), default=0.00, nullable=False)

    # Critical stock threshold in base unit for shortage alerts
    critical_threshold = Column(Numeric(14, 3), default=0.000, nullable=False)

    # Optional target stock level for suggested purchase calculation
    target_stock = Column(Numeric(14, 3), nullable=True)

    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    receipt_lines = relationship("StockReceiptLine", back_populates="item")
    transactions = relationship("InventoryTransaction", back_populates="item")
    recipe_ingredients = relationship("RecipeIngredient", back_populates="item")
    shopping_list_entries = relationship("ShoppingListEntry", back_populates="item")
    batches = relationship("InventoryBatch", back_populates="item", cascade="all, delete-orphan")
    batch_allocations = relationship("InventoryBatchAllocation", back_populates="item")
    discrepancies = relationship("InventoryDiscrepancy", back_populates="item")

    __table_args__ = (
        CheckConstraint("current_quantity >= 0", name="chk_inventory_non_negative_stock"),
    )


class StockReceipt(Base):
    __tablename__ = "stock_receipts"

    id = Column(Integer, primary_key=True, index=True)
    receipt_number = Column(String(50), unique=True, nullable=False, index=True)
    supplier = Column(String(100), nullable=True, index=True)
    invoice_number = Column(String(100), nullable=True)
    purchase_date = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    total_cost = Column(Numeric(16, 2), default=0.00, nullable=False)
    notes = Column(Text, nullable=True)
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_finalized = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    created_by = relationship("User", foreign_keys=[created_by_id])
    lines = relationship("StockReceiptLine", back_populates="receipt", cascade="all, delete-orphan")
    transactions = relationship("InventoryTransaction", back_populates="receipt")


class StockReceiptLine(Base):
    __tablename__ = "stock_receipt_lines"

    id = Column(Integer, primary_key=True, index=True)
    receipt_id = Column(Integer, ForeignKey("stock_receipts.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="RESTRICT"), nullable=False, index=True)

    # Quantity in purchased unit (e.g. 5 kg)
    quantity = Column(Numeric(14, 3), nullable=False)
    purchase_unit = Column(String(20), nullable=False)  # kg, g, l, ml, piece, package, etc.
    unit_conversion_factor = Column(Numeric(10, 3), default=1.000, nullable=False)  # e.g. 1000 for kg->g

    # Quantity in base unit = quantity * unit_conversion_factor (e.g. 5000 g)
    base_quantity = Column(Numeric(14, 3), nullable=False)

    # Total purchase cost for this line
    total_cost = Column(Numeric(16, 2), nullable=False)

    # Effective cost per base unit = total_cost / base_quantity
    effective_unit_cost = Column(Numeric(14, 2), nullable=False)
    notes = Column(String(255), nullable=True)

    # Relationships
    receipt = relationship("StockReceipt", back_populates="lines")
    item = relationship("InventoryItem", back_populates="receipt_lines")


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_number = Column(String(50), unique=True, nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="RESTRICT"), nullable=False, index=True)

    # Transaction types:
    # RECEIPT (ورود/خرید), CONSUMPTION (مصرف منو), REVERSAL (ابطال/برگشت به انبار),
    # MANUAL_INCREASE (افزایش دستی), MANUAL_DECREASE (کاهش دستی),
    # COUNT_CORRECTION (اصلاح انبارگردانی), WASTE_SPOILAGE (ضایعات/فساد)
    transaction_type = Column(String(30), nullable=False, index=True)

    # Positive for additions/reversals, Negative for deductions/waste
    quantity_change = Column(Numeric(14, 3), nullable=False)
    quantity_before = Column(Numeric(14, 3), nullable=False)
    quantity_after = Column(Numeric(14, 3), nullable=False)

    unit_cost_snapshot = Column(Numeric(14, 2), default=0.00, nullable=False)
    total_value_snapshot = Column(Numeric(16, 2), default=0.00, nullable=False)

    # Associated business entities
    receipt_id = Column(Integer, ForeignKey("stock_receipts.id", ondelete="SET NULL"), nullable=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    recipe_id = Column(Integer, nullable=True)
    batch_id = Column(Integer, ForeignKey("inventory_batches.id", ondelete="SET NULL"), nullable=True, index=True)
    invoice_item_id = Column(Integer, ForeignKey("invoice_items.id", ondelete="SET NULL"), nullable=True, index=True)
    order_item_id = Column(Integer, ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True, index=True)
    original_transaction_id = Column(Integer, ForeignKey("inventory_transactions.id", ondelete="SET NULL"), nullable=True, index=True)

    idempotency_key = Column(String(100), unique=True, nullable=True, index=True)
    reason = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)

    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)

    is_deleted = Column(Boolean, default=False, nullable=False, index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    deletion_reason = Column(String(255), nullable=True)

    # Relationships
    item = relationship("InventoryItem", back_populates="transactions")
    receipt = relationship("StockReceipt", back_populates="transactions")
    created_by = relationship("User", foreign_keys=[created_by_id])
    invoice = relationship("Invoice")
    order = relationship("Order")
    product = relationship("Product")
    original_transaction = relationship("InventoryTransaction", remote_side=[id])
    batch = relationship("InventoryBatch")
    batch_allocations = relationship(
        "InventoryBatchAllocation",
        back_populates="transaction",
        foreign_keys="[InventoryBatchAllocation.transaction_id]"
    )
    reversal_batch_allocations = relationship(
        "InventoryBatchAllocation",
        back_populates="reversal_transaction",
        foreign_keys="[InventoryBatchAllocation.reversal_transaction_id]",
        overlaps="reversal_transaction"
    )


class Recipe(Base):
    __tablename__ = "recipes"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    name = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    yield_servings = Column(Integer, default=1, nullable=False)
    preparation_notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    version = Column(Integer, default=1, nullable=False)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    product = relationship("Product")
    ingredients = relationship("RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan")


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id = Column(Integer, primary_key=True, index=True)
    recipe_id = Column(Integer, ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="RESTRICT"), nullable=False, index=True)

    # Required quantity in item's base unit (per yield_servings)
    quantity = Column(Numeric(14, 3), nullable=False)
    unit = Column(String(20), nullable=False)  # Display unit e.g. "g", "ml", "piece"

    # Preparation loss / waste factor percentage (e.g. 5.0 for 5%)
    waste_factor = Column(Numeric(5, 2), default=0.00, nullable=False)
    notes = Column(String(255), nullable=True)

    # Relationships
    recipe = relationship("Recipe", back_populates="ingredients")
    item = relationship("InventoryItem", back_populates="recipe_ingredients")


class ShoppingListEntry(Base):
    __tablename__ = "shopping_list_entries"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="CASCADE"), nullable=False, index=True)
    is_auto_generated = Column(Boolean, default=True, nullable=False)
    suggested_quantity = Column(Numeric(14, 3), nullable=False)
    unit = Column(String(20), nullable=False)
    estimated_cost = Column(Numeric(16, 2), nullable=True)
    notes = Column(String(255), nullable=True)
    is_purchased = Column(Boolean, default=False, nullable=False, index=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    item = relationship("InventoryItem", back_populates="shopping_list_entries")


class InventoryBatch(Base):
    __tablename__ = "inventory_batches"

    id = Column(Integer, primary_key=True, index=True)
    batch_number = Column(String(50), unique=True, nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="RESTRICT"), nullable=False, index=True)
    receipt_line_id = Column(Integer, ForeignKey("stock_receipt_lines.id", ondelete="SET NULL"), nullable=True, index=True)
    receipt_id = Column(Integer, ForeignKey("stock_receipts.id", ondelete="SET NULL"), nullable=True, index=True)

    original_quantity = Column(Numeric(14, 3), nullable=False)
    remaining_quantity = Column(Numeric(14, 3), default=0.000, nullable=False)
    purchase_cost_per_unit = Column(Numeric(14, 2), nullable=False)
    total_purchase_cost = Column(Numeric(16, 2), nullable=False)

    receipt_date = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    expiry_date = Column(DateTime, nullable=True)
    notes = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    item = relationship("InventoryItem", back_populates="batches")
    receipt = relationship("StockReceipt")
    receipt_line = relationship("StockReceiptLine")
    allocations = relationship("InventoryBatchAllocation", back_populates="batch")

    __table_args__ = (
        CheckConstraint("remaining_quantity >= 0", name="chk_batch_non_negative_remaining"),
        Index("ix_inventory_batches_cheapest", "item_id", "purchase_cost_per_unit", "receipt_date", "id"),
    )


class InventoryBatchAllocation(Base):
    __tablename__ = "inventory_batch_allocations"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("inventory_batches.id", ondelete="RESTRICT"), nullable=False, index=True)
    transaction_id = Column(Integer, ForeignKey("inventory_transactions.id", ondelete="CASCADE"), nullable=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_item_id = Column(Integer, ForeignKey("invoice_items.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    order_item_id = Column(Integer, ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="RESTRICT"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    recipe_id = Column(Integer, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True, index=True)
    recipe_ingredient_id = Column(Integer, ForeignKey("recipe_ingredients.id", ondelete="SET NULL"), nullable=True, index=True)

    quantity_consumed = Column(Numeric(14, 3), nullable=False)
    unit_cost = Column(Numeric(14, 2), nullable=False)
    total_cost = Column(Numeric(16, 2), nullable=False)
    is_reversed = Column(Boolean, default=False, nullable=False, index=True)
    reversal_transaction_id = Column(Integer, ForeignKey("inventory_transactions.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    batch = relationship("InventoryBatch", back_populates="allocations")
    transaction = relationship("InventoryTransaction", back_populates="batch_allocations", foreign_keys=[transaction_id])
    reversal_transaction = relationship("InventoryTransaction", back_populates="reversal_batch_allocations", foreign_keys=[reversal_transaction_id], overlaps="reversal_batch_allocations")
    invoice = relationship("Invoice")
    invoice_item = relationship("InvoiceItem")
    order = relationship("Order")
    order_item = relationship("OrderItem")
    item = relationship("InventoryItem", back_populates="batch_allocations")
    product = relationship("Product")
    recipe = relationship("Recipe")
    recipe_ingredient = relationship("RecipeIngredient")


class InventoryDiscrepancy(Base):
    __tablename__ = "inventory_discrepancies"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_item_id = Column(Integer, ForeignKey("invoice_items.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    order_item_id = Column(Integer, ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    recipe_id = Column(Integer, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id", ondelete="RESTRICT"), nullable=False, index=True)

    required_quantity = Column(Numeric(14, 3), nullable=False)
    available_quantity = Column(Numeric(14, 3), nullable=False)
    shortage_quantity = Column(Numeric(14, 3), nullable=False)
    unit = Column(String(20), nullable=False)
    reason = Column(String(255), nullable=True)

    status = Column(String(30), default="PENDING", nullable=False, index=True)  # PENDING, REVIEWED, RESOLVED
    resolution_notes = Column(Text, nullable=True)
    resolved_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    invoice = relationship("Invoice")
    invoice_item = relationship("InvoiceItem")
    order = relationship("Order")
    order_item = relationship("OrderItem")
    product = relationship("Product")
    recipe = relationship("Recipe")
    item = relationship("InventoryItem", back_populates="discrepancies")
    resolved_by = relationship("User", foreign_keys=[resolved_by_id])


class InvoiceInventoryProcessing(Base):
    __tablename__ = "invoice_inventory_processings"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_item_id = Column(Integer, ForeignKey("invoice_items.id", ondelete="SET NULL"), nullable=True, index=True)
    order_item_id = Column(Integer, ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=False)

    status = Column(String(30), nullable=False)  # SUCCESS, SKIPPED_NO_RECIPE, SKIPPED_SHORTAGE, FAILED
    recipe_id = Column(Integer, nullable=True)
    recipe_version = Column(Integer, nullable=True)
    recipe_snapshot = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    invoice = relationship("Invoice")
    invoice_item = relationship("InvoiceItem")
    order_item = relationship("OrderItem")
    product = relationship("Product")

    __table_args__ = (
        Index("ix_inv_proc_item", "invoice_id", "invoice_item_id"),
    )
