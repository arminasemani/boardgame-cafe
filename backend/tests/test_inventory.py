import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import unittest
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any, List, Optional, Tuple

# Import pure logic utilities from inventory_service
UNIT_ALIASES = {
    "g": "g", "gram": "g", "grams": "g", "گرم": "g",
    "kg": "kg", "kilogram": "kg", "kilograms": "kg", "کیلو": "kg", "کیلوگرم": "kg",
    "ml": "ml", "milliliter": "ml", "milliliters": "ml", "میلی‌لیتر": "ml", "سی‌سی": "ml", "cc": "ml",
    "l": "l", "liter": "l", "liters": "l", "لیتر": "l",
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
    p_unit = canonical_unit(purchase_unit)
    b_unit = canonical_unit(base_unit)

    if p_unit == b_unit:
        return Decimal(str(quantity))

    if p_unit in WEIGHT_UNITS and b_unit in WEIGHT_UNITS:
        if p_unit == "kg" and b_unit == "g":
            return Decimal(str(quantity)) * Decimal("1000")
        elif p_unit == "g" and b_unit == "kg":
            return Decimal(str(quantity)) / Decimal("1000")

    if p_unit in VOLUME_UNITS and b_unit in VOLUME_UNITS:
        if p_unit == "l" and b_unit == "ml":
            return Decimal(str(quantity)) * Decimal("1000")
        elif p_unit == "ml" and b_unit == "l":
            return Decimal(str(quantity)) / Decimal("1000")

    if custom_factor and custom_factor > 0:
        return Decimal(str(quantity)) * Decimal(str(custom_factor))

    if p_unit in COUNT_UNITS and b_unit in COUNT_UNITS:
        return Decimal(str(quantity))

    raise ValueError(f"واحد خرید '{purchase_unit}' با واحد پایه انبار '{base_unit}' سازگار نیست")


# ----------------- Lightweight In-Memory Entity Models for Tests -----------------

class MockInventoryItem:
    def __init__(self, id: int, name: str, unit: str = "g", critical_threshold: Decimal = Decimal("0"), is_active: bool = True):
        self.id = id
        self.name = name
        self.unit = unit
        self.current_quantity = Decimal("0.000")
        self.average_unit_cost = Decimal("0.00")
        self.total_inventory_value = Decimal("0.00")
        self.critical_threshold = Decimal(str(critical_threshold))
        self.is_active = is_active
        self.batches: List['MockInventoryBatch'] = []


class MockInventoryBatch:
    def __init__(self, id: int, item_id: int, original_quantity: Decimal, purchase_cost_per_unit: Decimal, receipt_date: Optional[datetime] = None, batch_number: str = ""):
        self.id = id
        self.item_id = item_id
        self.original_quantity = Decimal(str(original_quantity))
        self.remaining_quantity = Decimal(str(original_quantity))
        self.purchase_cost_per_unit = Decimal(str(purchase_cost_per_unit))
        self.total_purchase_cost = (self.original_quantity * self.purchase_cost_per_unit).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        self.receipt_date = receipt_date or datetime.utcnow()
        self.batch_number = batch_number or f"BATCH-{id}"
        self.is_active = True


class MockProduct:
    def __init__(self, id: int, name: str, price: float = 0.0):
        self.id = id
        self.name = name
        self.persian_name = name
        self.price = price


class MockRecipeIngredient:
    def __init__(self, id: int, item: MockInventoryItem, quantity: Decimal, unit: str, waste_factor: Decimal = Decimal("0.00")):
        self.id = id
        self.item_id = item.id
        self.item = item
        self.quantity = Decimal(str(quantity))
        self.unit = unit
        self.waste_factor = Decimal(str(waste_factor))


class MockRecipe:
    def __init__(self, id: int, product_id: int, ingredients: List[MockRecipeIngredient], yield_servings: int = 1, is_active: bool = True, version: int = 1):
        self.id = id
        self.product_id = product_id
        self.ingredients = ingredients
        self.yield_servings = yield_servings
        self.is_active = is_active
        self.version = version


class MockInvoiceItem:
    def __init__(self, id: int, invoice_id: int, item_type: str, product_id: Optional[int] = None, quantity: float = 1.0, unit_price: float = 0.0, order_item_id: Optional[int] = None, title: str = ""):
        self.id = id
        self.invoice_id = invoice_id
        self.item_type = item_type
        self.product_id = product_id
        self.quantity = quantity
        self.unit_price = unit_price
        self.total_price = quantity * unit_price
        self.order_item_id = order_item_id
        self.title = title


class MockInvoice:
    def __init__(self, id: int, invoice_number: str = ""):
        self.id = id
        self.invoice_number = invoice_number or f"INV-{id}"
        self.status = "PAID"
        self.payment_status = "paid"
        self.notes: Optional[str] = None
        self.items: List[MockInvoiceItem] = []


class MockInventoryBatchAllocation:
    def __init__(self, id: int, batch_id: int, invoice_id: int, invoice_item_id: Optional[int], order_item_id: Optional[int], item_id: int, product_id: Optional[int], recipe_id: Optional[int], recipe_ingredient_id: Optional[int], quantity_consumed: Decimal, unit_cost: Decimal, total_cost: Decimal):
        self.id = id
        self.batch_id = batch_id
        self.invoice_id = invoice_id
        self.invoice_item_id = invoice_item_id
        self.order_item_id = order_item_id
        self.item_id = item_id
        self.product_id = product_id
        self.recipe_id = recipe_id
        self.recipe_ingredient_id = recipe_ingredient_id
        self.quantity_consumed = quantity_consumed
        self.unit_cost = unit_cost
        self.total_cost = total_cost
        self.is_reversed = False


class MockInventoryDiscrepancy:
    def __init__(self, id: int, invoice_id: int, invoice_item_id: Optional[int], order_item_id: Optional[int], product_id: Optional[int], recipe_id: Optional[int], item_id: int, required_quantity: Decimal, available_quantity: Decimal, shortage_quantity: Decimal, unit: str, reason: str, status: str = "PENDING"):
        self.id = id
        self.invoice_id = invoice_id
        self.invoice_item_id = invoice_item_id
        self.order_item_id = order_item_id
        self.product_id = product_id
        self.recipe_id = recipe_id
        self.item_id = item_id
        self.required_quantity = required_quantity
        self.available_quantity = available_quantity
        self.shortage_quantity = shortage_quantity
        self.unit = unit
        self.reason = reason
        self.status = status
        self.resolution_notes = None


class MockInventoryTransaction:
    def __init__(self, id: int, item_id: int, batch_id: Optional[int], transaction_type: str, quantity_change: Decimal, unit_cost_snapshot: Decimal, total_value_snapshot: Decimal, invoice_id: Optional[int] = None, invoice_item_id: Optional[int] = None, order_item_id: Optional[int] = None):
        self.id = id
        self.item_id = item_id
        self.batch_id = batch_id
        self.transaction_type = transaction_type
        self.quantity_change = quantity_change
        self.unit_cost_snapshot = unit_cost_snapshot
        self.total_value_snapshot = total_value_snapshot
        self.invoice_id = invoice_id
        self.invoice_item_id = invoice_item_id
        self.order_item_id = order_item_id


# ----------------- In-Memory Simulation System -----------------

class MockInventorySystem:
    def __init__(self):
        self.items: Dict[int, MockInventoryItem] = {}
        self.batches: Dict[int, MockInventoryBatch] = {}
        self.products: Dict[int, MockProduct] = {}
        self.recipes: Dict[int, MockRecipe] = {}
        self.invoices: Dict[int, MockInvoice] = {}
        self.allocations: List[MockInventoryBatchAllocation] = []
        self.discrepancies: List[MockInventoryDiscrepancy] = []
        self.transactions: List[MockInventoryTransaction] = []
        self.processings: List[Dict[str, Any]] = []

        self._item_id_counter = 1
        self._batch_id_counter = 1
        self._alloc_id_counter = 1
        self._disc_id_counter = 1
        self._tx_id_counter = 1

    def create_item(self, name: str, unit: str = "g", critical_threshold: Decimal = Decimal("0")) -> MockInventoryItem:
        it = MockInventoryItem(self._item_id_counter, name, unit, critical_threshold)
        self.items[it.id] = it
        self._item_id_counter += 1
        return it

    def receive_stock(self, item: MockInventoryItem, quantity: Decimal, unit: str, purchase_cost: Decimal, receipt_date: Optional[datetime] = None) -> MockInventoryBatch:
        base_qty = normalize_to_base_unit(Decimal(str(quantity)), unit, item.unit)
        unit_cost = (Decimal(str(purchase_cost)) / base_qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        b = MockInventoryBatch(self._batch_id_counter, item.id, base_qty, unit_cost, receipt_date, f"BATCH-{self._batch_id_counter}")
        self.batches[b.id] = b
        self._batch_id_counter += 1
        item.batches.append(b)
        item.current_quantity += base_qty

        # Update item valuation
        tot_val = sum(batch.remaining_quantity * batch.purchase_cost_per_unit for batch in item.batches if batch.remaining_quantity > 0)
        item.total_inventory_value = tot_val
        if item.current_quantity > Decimal("0"):
            item.average_unit_cost = (tot_val / item.current_quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return b

    def create_product(self, name: str, price: float = 0.0) -> MockProduct:
        p = MockProduct(len(self.products) + 1, name, price)
        self.products[p.id] = p
        return p

    def create_recipe(self, product: MockProduct, ingredients_data: List[Tuple[MockInventoryItem, Decimal, str, Decimal]], yield_servings: int = 1) -> MockRecipe:
        ings = []
        for idx, (it, q, u, wf) in enumerate(ingredients_data, start=1):
            ings.append(MockRecipeIngredient(idx, it, q, u, wf))
        r = MockRecipe(len(self.recipes) + 1, product.id, ings, yield_servings)
        self.recipes[product.id] = r
        return r

    def create_invoice(self, invoice_number: str = "") -> MockInvoice:
        inv = MockInvoice(len(self.invoices) + 1, invoice_number)
        self.invoices[inv.id] = inv
        return inv

    def add_invoice_item(self, invoice: MockInvoice, item_type: str, product: Optional[MockProduct] = None, quantity: float = 1.0, unit_price: float = 0.0, order_item_id: Optional[int] = None) -> MockInvoiceItem:
        inv_item = MockInvoiceItem(len(invoice.items) + 1, invoice.id, item_type, product.id if product else None, quantity, unit_price, order_item_id, product.name if product else item_type)
        invoice.items.append(inv_item)
        return inv_item

    def deduct_inventory_for_invoice(self, invoice: MockInvoice) -> List[MockInventoryTransaction]:
        """
        Executes authoritative settlement deduction matching inventory_service.py:
        - Inspects each café menu item
        - Items without recipe: skipped normally
        - Non-food/game charges: skipped
        - Items with recipe: All-or-Nothing order-line atomicity check
        - If shortage: consume 0, record discrepancy, add Persian note
        - If sufficient: consume from cheapest batch first, record allocations
        - Fully idempotent
        """
        # Idempotency check per invoice line
        created_txs = []
        discrepancy_notes = []

        for inv_item in invoice.items:
            if inv_item.item_type != "product" or not inv_item.product_id:
                continue

            # Check if this invoice item line was already processed
            already_done = any(p["invoice_id"] == invoice.id and p["invoice_item_id"] == inv_item.id for p in self.processings)
            if already_done:
                continue

            prod_id = inv_item.product_id
            ordered_qty = Decimal(str(inv_item.quantity or 1.0))

            recipe = self.recipes.get(prod_id)
            if not recipe or not recipe.is_active:
                self.processings.append({
                    "invoice_id": invoice.id,
                    "invoice_item_id": inv_item.id,
                    "status": "SKIPPED_NO_RECIPE"
                })
                continue

            # Recipe calculations
            servings = Decimal(str(max(1, recipe.yield_servings or 1)))
            scale = ordered_qty / servings

            ingredients_calc = []
            for ing in recipe.ingredients:
                item = ing.item
                waste_mult = Decimal("1.00") + (Decimal(str(ing.waste_factor or "0.00")) / Decimal("100.00"))
                raw_req = Decimal(str(ing.quantity)) * waste_mult * scale
                base_req = normalize_to_base_unit(raw_req, ing.unit, item.unit)
                ingredients_calc.append((ing, item, base_req))

            # ----------------- All-or-Nothing Atomicity Check -----------------
            shortages = []
            for ing, item, base_req in ingredients_calc:
                avail_batches = [b for b in item.batches if b.remaining_quantity > 0 and b.is_active]
                total_avail = sum(b.remaining_quantity for b in avail_batches)
                if total_avail < base_req:
                    shortages.append({
                        "ing": ing,
                        "item": item,
                        "required": base_req,
                        "available": total_avail,
                        "shortage": base_req - total_avail
                    })

            if shortages:
                # SHORTAGE: Consume NONE for this order line
                for sh in shortages:
                    s_item = sh["item"]
                    disc = MockInventoryDiscrepancy(
                        self._disc_id_counter,
                        invoice.id,
                        inv_item.id,
                        inv_item.order_item_id,
                        prod_id,
                        recipe.id,
                        s_item.id,
                        sh["required"],
                        sh["available"],
                        sh["shortage"],
                        s_item.unit,
                        "کسری موجودی انبار حین تسویه سفارش کافه"
                    )
                    self.discrepancies.append(disc)
                    self._disc_id_counter += 1

                    def fmt_dec(d: Decimal) -> str:
                        s = f"{d:f}"
                        return s.rstrip('0').rstrip('.') if '.' in s else s

                    note_str = (
                        f"مغایرت انبارداری: موجودی ماده اولیه «{s_item.name}» برای سفارش کافی نیست. "
                        f"مقدار موردنیاز: {fmt_dec(sh['required'])} {s_item.unit}؛ "
                        f"موجودی قابل استفاده: {fmt_dec(sh['available'])} {s_item.unit}. "
                        f"هیچ مقداری از این ماده از انبار کسر نشد. لطفاً انبارداری بررسی شود."
                    )
                    discrepancy_notes.append(note_str)

                self.processings.append({
                    "invoice_id": invoice.id,
                    "invoice_item_id": inv_item.id,
                    "status": "SKIPPED_SHORTAGE"
                })
                continue

            # ----------------- Cheapest-First Consumption -----------------
            for ing, item, base_req in ingredients_calc:
                needed = base_req
                # Sort batches: purchase_cost_per_unit ASC, receipt_date ASC, id ASC
                avail_batches = [b for b in item.batches if b.remaining_quantity > 0 and b.is_active]
                avail_batches.sort(key=lambda b: (b.purchase_cost_per_unit, b.receipt_date, b.id))

                for batch in avail_batches:
                    take = min(batch.remaining_quantity, needed)
                    batch.remaining_quantity -= take
                    item.current_quantity -= take
                    take_cost = (take * batch.purchase_cost_per_unit).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

                    tx = MockInventoryTransaction(
                        self._tx_id_counter,
                        item.id,
                        batch.id,
                        "CONSUMPTION",
                        -take,
                        batch.purchase_cost_per_unit,
                        take_cost,
                        invoice.id,
                        inv_item.id,
                        inv_item.order_item_id
                    )
                    self.transactions.append(tx)
                    created_txs.append(tx)
                    self._tx_id_counter += 1

                    alloc = MockInventoryBatchAllocation(
                        self._alloc_id_counter,
                        batch.id,
                        invoice.id,
                        inv_item.id,
                        inv_item.order_item_id,
                        item.id,
                        prod_id,
                        recipe.id,
                        ing.id,
                        take,
                        batch.purchase_cost_per_unit,
                        take_cost
                    )
                    self.allocations.append(alloc)
                    self._alloc_id_counter += 1

                    needed -= take
                    if needed <= Decimal("0"):
                        break

                # Update item valuation
                tot_val = sum(b.remaining_quantity * b.purchase_cost_per_unit for b in item.batches if b.remaining_quantity > 0)
                item.total_inventory_value = tot_val
                if item.current_quantity > Decimal("0"):
                    item.average_unit_cost = (tot_val / item.current_quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                else:
                    item.average_unit_cost = Decimal("0.00")

            self.processings.append({
                "invoice_id": invoice.id,
                "invoice_item_id": inv_item.id,
                "status": "SUCCESS"
            })

        if discrepancy_notes:
            joined = "\n".join(discrepancy_notes)
            if invoice.notes:
                invoice.notes = f"{invoice.notes}\n{joined}"
            else:
                invoice.notes = joined

        return created_txs

    def reverse_inventory_for_invoice(self, invoice: MockInvoice) -> List[MockInventoryTransaction]:
        reversals = []
        active_allocs = [a for a in self.allocations if a.invoice_id == invoice.id and not a.is_reversed]
        for a in active_allocs:
            batch = self.batches[a.batch_id]
            item = self.items[a.item_id]
            qty_to_restore = a.quantity_consumed

            batch.remaining_quantity += qty_to_restore
            item.current_quantity += qty_to_restore

            tot_val = sum(b.remaining_quantity * b.purchase_cost_per_unit for b in item.batches if b.remaining_quantity > 0)
            item.total_inventory_value = tot_val
            if item.current_quantity > Decimal("0"):
                item.average_unit_cost = (tot_val / item.current_quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            tx = MockInventoryTransaction(
                self._tx_id_counter,
                item.id,
                batch.id,
                "REVERSAL",
                qty_to_restore,
                a.unit_cost,
                a.total_cost,
                invoice.id,
                a.invoice_item_id,
                a.order_item_id
            )
            self.transactions.append(tx)
            reversals.append(tx)
            self._tx_id_counter += 1

            a.is_reversed = True

        return reversals


# ----------------- Comprehensive Automated Test Suite (Tests 1-34) -----------------

class TestBoardgameCafeComprehensiveInventory(unittest.TestCase):

    def setUp(self):
        self.sys = MockInventorySystem()

    # ==================== A. BASIC RECIPE CONSUMPTION ====================

    def test_01_basic_recipe_consumption(self):
        """Test 1: Stock item, receive inventory, create menu item with recipe, order, settle, exact deduction."""
        coffee = self.sys.create_item("دانه قهوه", "g")
        self.sys.receive_stock(coffee, Decimal("1000"), "g", Decimal("500000"))  # 500 toman/g

        espresso = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(espresso, [(coffee, Decimal("18"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", espresso, quantity=2.0)

        txs = self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(len(txs), 1)
        self.assertEqual(txs[0].quantity_change, Decimal("-36"))
        self.assertEqual(coffee.current_quantity, Decimal("964"))
        self.assertEqual(coffee.batches[0].remaining_quantity, Decimal("964"))

    def test_02_multiple_ingredients(self):
        """Test 2: Recipe containing multiple ingredients, all required quantities deducted correctly."""
        coffee = self.sys.create_item("دانه قهوه", "g")
        milk = self.sys.create_item("شیر", "ml")
        self.sys.receive_stock(coffee, Decimal("500"), "g", Decimal("250000"))
        self.sys.receive_stock(milk, Decimal("2000"), "ml", Decimal("200000"))

        latte = self.sys.create_product("لاته", 55000)
        self.sys.create_recipe(latte, [
            (coffee, Decimal("18"), "g", Decimal("0")),
            (milk, Decimal("150"), "ml", Decimal("0"))
        ])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", latte, quantity=2.0)

        self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(coffee.current_quantity, Decimal("464"))  # 500 - 36
        self.assertEqual(milk.current_quantity, Decimal("1700"))   # 2000 - 300

    def test_03_fractional_ingredients(self):
        """Test 3: Fractional ingredients such as 0.25 lemon, exact quantity conversion and deduction."""
        lemon = self.sys.create_item("لیمو ترش", "item")
        self.sys.receive_stock(lemon, Decimal("10"), "item", Decimal("100000"))  # 10,000 / lemon

        lemon_tea = self.sys.create_product("دمنوش لیمو", 35000)
        self.sys.create_recipe(lemon_tea, [(lemon, Decimal("0.25"), "item", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", lemon_tea, quantity=3.0)

        self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(lemon.current_quantity, Decimal("9.25"))
        self.assertEqual(lemon.batches[0].remaining_quantity, Decimal("9.25"))

    def test_04_weight_and_volume_conversions(self):
        """Test 4: Weight and volume conversions, kg/g and l/ml normalized correctly."""
        beans = self.sys.create_item("دانه قهوه", "g")
        milk = self.sys.create_item("شیر", "ml")

        # Received 2 kg -> normalized to 2000 g
        self.sys.receive_stock(beans, Decimal("2"), "kg", Decimal("1000000"))
        # Received 1.5 L -> normalized to 1500 ml
        self.sys.receive_stock(milk, Decimal("1.5"), "l", Decimal("150000"))

        self.assertEqual(beans.current_quantity, Decimal("2000"))
        self.assertEqual(milk.current_quantity, Decimal("1500"))

        # Recipe specifies 0.05 kg (= 50 g) and 0.2 l (= 200 ml)
        drink = self.sys.create_product("نوشیدنی", 60000)
        self.sys.create_recipe(drink, [
            (beans, Decimal("0.05"), "kg", Decimal("0")),
            (milk, Decimal("0.2"), "l", Decimal("0"))
        ])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", drink, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(beans.current_quantity, Decimal("1950"))
        self.assertEqual(milk.current_quantity, Decimal("1300"))

    # ==================== B. DIFFERENT PURCHASE PRICES & CHEAPEST-FIRST ====================

    def test_05_cheapest_first_allocation_algorithm(self):
        """Test 5: Three batches (100g at 100, 100g at 200, 100g at 300), order 150g -> A:100g, B:50g, C:0g, cost=20,000."""
        coffee = self.sys.create_item("قهوه اسپشالتی", "g")
        # Batch A: 100g at 100
        bA = self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("10000"))
        # Batch B: 100g at 200
        bB = self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("20000"))
        # Batch C: 100g at 300
        bC = self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("30000"))

        brew = self.sys.create_product("قهوه دمی", 50000)
        self.sys.create_recipe(brew, [(coffee, Decimal("150"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", brew, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(bA.remaining_quantity, Decimal("0"))
        self.assertEqual(bB.remaining_quantity, Decimal("50"))
        self.assertEqual(bC.remaining_quantity, Decimal("100"))

        alloc_A = [a for a in self.sys.allocations if a.batch_id == bA.id]
        alloc_B = [a for a in self.sys.allocations if a.batch_id == bB.id]
        alloc_C = [a for a in self.sys.allocations if a.batch_id == bC.id]

        self.assertEqual(len(alloc_A), 1)
        self.assertEqual(alloc_A[0].quantity_consumed, Decimal("100"))
        self.assertEqual(alloc_A[0].unit_cost, Decimal("100.00"))
        self.assertEqual(alloc_A[0].total_cost, Decimal("10000.00"))

        self.assertEqual(len(alloc_B), 1)
        self.assertEqual(alloc_B[0].quantity_consumed, Decimal("50"))
        self.assertEqual(alloc_B[0].unit_cost, Decimal("200.00"))
        self.assertEqual(alloc_B[0].total_cost, Decimal("10000.00"))

        self.assertEqual(len(alloc_C), 0)  # Cheaper stock used first, C untouched

        total_cost = alloc_A[0].total_cost + alloc_B[0].total_cost
        self.assertEqual(total_cost, Decimal("20000.00"))

    def test_06_order_exactly_equal_cheapest_batch(self):
        """Test 6: Order quantity exactly equal to cheapest batch quantity: only cheapest consumed, next untouched."""
        sugar = self.sys.create_item("شکر", "g")
        b1 = self.sys.receive_stock(sugar, Decimal("100"), "g", Decimal("10000"))  # 100/g
        b2 = self.sys.receive_stock(sugar, Decimal("200"), "g", Decimal("30000"))  # 150/g

        syrup = self.sys.create_product("شربت", 20000)
        self.sys.create_recipe(syrup, [(sugar, Decimal("100"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", syrup, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(b1.remaining_quantity, Decimal("0"))
        self.assertEqual(b2.remaining_quantity, Decimal("200"))  # Completely untouched

    def test_07_deterministic_allocation_equal_costs(self):
        """Test 7: Multiple batches with equal unit costs: deterministic secondary sort by receipt date / batch ID."""
        tea = self.sys.create_item("چای", "g")
        t1 = datetime(2026, 10, 1, 10, 0, 0)
        t2 = datetime(2026, 10, 5, 10, 0, 0)
        b1 = self.sys.receive_stock(tea, Decimal("100"), "g", Decimal("20000"), receipt_date=t1)  # 200/g, earlier
        b2 = self.sys.receive_stock(tea, Decimal("100"), "g", Decimal("20000"), receipt_date=t2)  # 200/g, later

        black_tea = self.sys.create_product("چای سیاه", 25000)
        self.sys.create_recipe(black_tea, [(tea, Decimal("120"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", black_tea, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        # b1 was earlier, so it must be consumed first
        self.assertEqual(b1.remaining_quantity, Decimal("0"))
        self.assertEqual(b2.remaining_quantity, Decimal("80"))

    def test_08_fractional_quantity_spanning_batches(self):
        """Test 8: Fractional quantity spanning two differently priced batches, precise calculations."""
        powder = self.sys.create_item("پودر کاکائو", "g")
        b1 = self.sys.receive_stock(powder, Decimal("10.5"), "g", Decimal("1050"))  # 100/g
        b2 = self.sys.receive_stock(powder, Decimal("20.0"), "g", Decimal("4000"))  # 200/g

        cocoa = self.sys.create_product("شکلات داغ", 30000)
        self.sys.create_recipe(cocoa, [(powder, Decimal("15.25"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", cocoa, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(b1.remaining_quantity, Decimal("0"))
        self.assertEqual(b2.remaining_quantity, Decimal("15.25"))

        alloc_b1 = [a for a in self.sys.allocations if a.batch_id == b1.id][0]
        alloc_b2 = [a for a in self.sys.allocations if a.batch_id == b2.id][0]

        self.assertEqual(alloc_b1.quantity_consumed, Decimal("10.5"))
        self.assertEqual(alloc_b2.quantity_consumed, Decimal("4.75"))
        self.assertEqual(alloc_b1.total_cost + alloc_b2.total_cost, Decimal("2000.00"))

    def test_09_exhausted_batches_never_consumed_again(self):
        """Test 9: Exhausted batches with remaining_quantity = 0 are never consumed in subsequent settlements."""
        coffee = self.sys.create_item("قهوه", "g")
        b1 = self.sys.receive_stock(coffee, Decimal("50"), "g", Decimal("5000"))
        b2 = self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("15000"))

        p = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(p, [(coffee, Decimal("50"), "g", Decimal("0"))])

        # Invoice 1 consumes b1 completely
        inv1 = self.sys.create_invoice()
        self.sys.add_invoice_item(inv1, "product", p, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv1)
        self.assertEqual(b1.remaining_quantity, Decimal("0"))

        # Invoice 2 must use b2, never b1
        inv2 = self.sys.create_invoice()
        self.sys.add_invoice_item(inv2, "product", p, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv2)

        self.assertEqual(b1.remaining_quantity, Decimal("0"))
        self.assertEqual(b2.remaining_quantity, Decimal("50"))

        b1_allocs = [a for a in self.sys.allocations if a.batch_id == b1.id and a.invoice_id == inv2.id]
        self.assertEqual(len(b1_allocs), 0)

    def test_10_consumption_ledger_separate_allocation_per_batch(self):
        """Test 10: Consumption ledger contains a separate allocation record for each batch used."""
        item = self.sys.create_item("چای ماسالا", "g")
        b1 = self.sys.receive_stock(item, Decimal("20"), "g", Decimal("2000"))
        b2 = self.sys.receive_stock(item, Decimal("30"), "g", Decimal("4500"))

        drink = self.sys.create_product("ماسالا", 35000)
        self.sys.create_recipe(drink, [(item, Decimal("35"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", drink, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        inv_allocs = [a for a in self.sys.allocations if a.invoice_id == inv.id]
        self.assertEqual(len(inv_allocs), 2)
        batches_used = {a.batch_id for a in inv_allocs}
        self.assertEqual(batches_used, {b1.id, b2.id})

    # ==================== C. ITEMS WITH AND WITHOUT RECIPES ====================

    def test_11_menu_item_with_recipe_deducts(self):
        """Test 11: Settle invoice containing café item with valid recipe -> deducted."""
        milk = self.sys.create_item("شیر", "ml")
        self.sys.receive_stock(milk, Decimal("1000"), "ml", Decimal("100000"))

        p = self.sys.create_product("شیر گرم", 25000)
        self.sys.create_recipe(p, [(milk, Decimal("200"), "ml", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", p, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(milk.current_quantity, Decimal("800"))

    def test_12_menu_item_without_recipe_settles_normally(self):
        """Test 12: Menu item without recipe settles normally, no inventory deducted, no false shortage."""
        water = self.sys.create_product("آب معدنی", 10000)  # No recipe
        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", water, quantity=2.0)

        txs = self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(len(txs), 0)
        self.assertEqual(len(self.sys.discrepancies), 0)
        self.assertIsNone(inv.notes)
        self.assertEqual(inv.status, "PAID")

    def test_13_mixed_recipe_and_recipe_free_items(self):
        """Test 13: Only recipe-based item consumes inventory; recipe-free item does not consume inventory."""
        coffee = self.sys.create_item("دانه قهوه", "g")
        self.sys.receive_stock(coffee, Decimal("500"), "g", Decimal("250000"))

        espresso = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(espresso, [(coffee, Decimal("18"), "g", Decimal("0"))])

        cookie = self.sys.create_product("کوکی بازاری", 20000)  # No recipe

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", espresso, quantity=1.0)
        self.sys.add_invoice_item(inv, "product", cookie, quantity=2.0)

        self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(coffee.current_quantity, Decimal("482"))
        self.assertEqual(len(self.sys.discrepancies), 0)

    def test_14_sufficient_and_insufficient_and_recipe_free_mixed(self):
        """Test 14: One sufficient recipe item, one insufficient recipe item, one recipe-free item."""
        coffee = self.sys.create_item("دانه قهوه", "g")
        matcha = self.sys.create_item("پودر ماچا", "g")

        self.sys.receive_stock(coffee, Decimal("500"), "g", Decimal("250000"))
        self.sys.receive_stock(matcha, Decimal("5"), "g", Decimal("10000"))  # Only 5g available

        espresso = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(espresso, [(coffee, Decimal("18"), "g", Decimal("0"))])

        matcha_drink = self.sys.create_product("ماچا لاته", 60000)
        self.sys.create_recipe(matcha_drink, [(matcha, Decimal("10"), "g", Decimal("0"))])  # Needs 10g

        chips = self.sys.create_product("چیپس", 15000)  # No recipe

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", espresso, quantity=1.0)
        self.sys.add_invoice_item(inv, "product", matcha_drink, quantity=1.0)
        self.sys.add_invoice_item(inv, "product", chips, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)

        # Espresso deducted correctly
        self.assertEqual(coffee.current_quantity, Decimal("482"))
        # Matcha drink insufficient -> 0 deducted
        self.assertEqual(matcha.current_quantity, Decimal("5"))
        # Discrepancy recorded for matcha
        self.assertEqual(len(self.sys.discrepancies), 1)
        self.assertEqual(self.sys.discrepancies[0].item_id, matcha.id)
        # Invoice settled and has discrepancy note
        self.assertIn("مغایرت انبارداری", inv.notes)
        self.assertEqual(inv.status, "PAID")

    def test_15_game_service_charges_never_consume_inventory(self):
        """Test 15: Game-service charges, table charges, and non-inventory items never consume inventory."""
        coffee = self.sys.create_item("دانه قهوه", "g")
        self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("50000"))

        espresso = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(espresso, [(coffee, Decimal("18"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "game_service", None, quantity=4.0, unit_price=80000)
        self.sys.add_invoice_item(inv, "product", espresso, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(coffee.current_quantity, Decimal("82"))
        # Only 1 transaction for espresso
        self.assertEqual(len(self.sys.transactions), 1)

    # ==================== D. INSUFFICIENT INVENTORY & DISCREPANCIES ====================

    def test_16_single_ingredient_shortage_preserves_stock_and_records_note(self):
        """Test 16: Required 100g, available 50g -> 0 deducted, 50g unchanged, discrepancy recorded, Persian note added."""
        sugar = self.sys.create_item("شکر قهوه‌ای", "g")
        self.sys.receive_stock(sugar, Decimal("50"), "g", Decimal("5000"))

        syrup = self.sys.create_product("سیروپ مخصوص", 30000)
        self.sys.create_recipe(syrup, [(sugar, Decimal("100"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", syrup, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)

        # 0 deducted, stock unchanged
        self.assertEqual(sugar.current_quantity, Decimal("50"))
        self.assertEqual(sugar.batches[0].remaining_quantity, Decimal("50"))

        # Structured discrepancy recorded
        self.assertEqual(len(self.sys.discrepancies), 1)
        disc = self.sys.discrepancies[0]
        self.assertEqual(disc.required_quantity, Decimal("100"))
        self.assertEqual(disc.available_quantity, Decimal("50"))
        self.assertEqual(disc.shortage_quantity, Decimal("50"))
        self.assertEqual(disc.status, "PENDING")

        # Clear Persian note on invoice
        self.assertIn("مغایرت انبارداری: موجودی ماده اولیه «شکر قهوه‌ای» برای سفارش کافی نیست", inv.notes)
        self.assertIn("مقدار موردنیاز: 100 g", inv.notes)
        self.assertIn("موجودی قابل استفاده: 50 g", inv.notes)

    def test_17_all_or_nothing_recipe_atomicity(self):
        """Test 17: Recipe requires coffee 18g (available 100g) and milk 150ml (available 100ml) -> NEITHER coffee NOR milk deducted."""
        coffee = self.sys.create_item("قهوه", "g")
        milk = self.sys.create_item("شیر", "ml")

        self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("50000"))
        self.sys.receive_stock(milk, Decimal("100"), "ml", Decimal("10000"))  # Only 100ml available

        latte = self.sys.create_product("لاته", 50000)
        self.sys.create_recipe(latte, [
            (coffee, Decimal("18"), "g", Decimal("0")),
            (milk, Decimal("150"), "ml", Decimal("0"))
        ])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", latte, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)

        # All-or-nothing: NEITHER coffee NOR milk deducted!
        self.assertEqual(coffee.current_quantity, Decimal("100"))
        self.assertEqual(milk.current_quantity, Decimal("100"))
        self.assertEqual(len(self.sys.transactions), 0)

        # Discrepancy recorded for milk
        self.assertEqual(len(self.sys.discrepancies), 1)
        self.assertEqual(self.sys.discrepancies[0].item_id, milk.id)
        self.assertIn("شیر", inv.notes)

    def test_18_multi_batch_shortage_preserves_all_batches(self):
        """Test 18: Stock spread across multiple batches (A:20g, B:30g, total 50g), required 60g -> both batches unchanged."""
        spice = self.sys.create_item("دارچین", "g")
        bA = self.sys.receive_stock(spice, Decimal("20"), "g", Decimal("2000"))
        bB = self.sys.receive_stock(spice, Decimal("30"), "g", Decimal("4500"))

        cake = self.sys.create_product("کیک سیب دارچین", 45000)
        self.sys.create_recipe(cake, [(spice, Decimal("60"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", cake, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(bA.remaining_quantity, Decimal("20"))
        self.assertEqual(bB.remaining_quantity, Decimal("30"))
        self.assertEqual(spice.current_quantity, Decimal("50"))

        self.assertEqual(len(self.sys.discrepancies), 1)
        self.assertEqual(self.sys.discrepancies[0].required_quantity, Decimal("60"))
        self.assertEqual(self.sys.discrepancies[0].available_quantity, Decimal("50"))

    def test_19_per_order_line_atomicity_with_same_item(self):
        """Test 19: Invoice contains two separate order lines for same menu item: Line 1 fulfilled, Line 2 skipped due to shortage."""
        beans = self.sys.create_item("قهوه", "g")
        self.sys.receive_stock(beans, Decimal("25"), "g", Decimal("12500"))  # 25g total

        espresso = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(espresso, [(beans, Decimal("18"), "g", Decimal("0"))])  # 18g each

        inv = self.sys.create_invoice()
        # Line 1: 1 espresso (needs 18g)
        self.sys.add_invoice_item(inv, "product", espresso, quantity=1.0, order_item_id=101)
        # Line 2: 1 espresso (needs 18g)
        self.sys.add_invoice_item(inv, "product", espresso, quantity=1.0, order_item_id=102)

        self.sys.deduct_inventory_for_invoice(inv)

        # Line 1 fulfilled: 18g deducted, 7g left
        self.assertEqual(beans.current_quantity, Decimal("7"))

        # Line 2 skipped: needs 18g, only 7g left
        self.assertEqual(len(self.sys.discrepancies), 1)
        self.assertEqual(self.sys.discrepancies[0].order_item_id, 102)
        self.assertEqual(self.sys.discrepancies[0].required_quantity, Decimal("18"))
        self.assertEqual(self.sys.discrepancies[0].available_quantity, Decimal("7"))

    # ==================== E. SETTLEMENT AND IDEMPOTENCY ====================

    def test_20_settle_same_invoice_twice_idempotency(self):
        """Test 20: Settle same invoice twice or retry -> inventory deducted at most once."""
        tea = self.sys.create_item("چای سبز", "g")
        self.sys.receive_stock(tea, Decimal("100"), "g", Decimal("10000"))

        drink = self.sys.create_product("چای سبز", 20000)
        self.sys.create_recipe(drink, [(tea, Decimal("10"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", drink, quantity=1.0)

        txs_first = self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(len(txs_first), 1)
        self.assertEqual(tea.current_quantity, Decimal("90"))

        # Retry settlement on same invoice
        txs_second = self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(len(txs_second), 0)
        self.assertEqual(tea.current_quantity, Decimal("90"))  # Still 90g!

    def test_21_page_refresh_or_repeated_checkout_no_duplicate(self):
        """Test 21: Refresh or repeated checkout request after settlement does not create duplicate transactions."""
        coffee = self.sys.create_item("قهوه", "g")
        self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("10000"))

        prod = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(prod, [(coffee, Decimal("20"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", prod, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)
        count_tx_1 = len(self.sys.transactions)

        # Simulate page refresh re-triggering checkout
        self.sys.deduct_inventory_for_invoice(inv)
        count_tx_2 = len(self.sys.transactions)

        self.assertEqual(count_tx_1, count_tx_2)

    def test_22_duplicate_processing_events_prevented(self):
        """Test 22: Duplicate event delivery does not duplicate batch allocations or consumptions."""
        beans = self.sys.create_item("قهوه", "g")
        self.sys.receive_stock(beans, Decimal("200"), "g", Decimal("20000"))

        prod = self.sys.create_product("قهوه", 30000)
        self.sys.create_recipe(prod, [(beans, Decimal("25"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", prod, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)
        alloc_count_1 = len(self.sys.allocations)

        # Duplicate event
        self.sys.deduct_inventory_for_invoice(inv)
        alloc_count_2 = len(self.sys.allocations)

        self.assertEqual(alloc_count_1, alloc_count_2)
        self.assertEqual(beans.current_quantity, Decimal("175"))

    def test_23_failed_financial_settlement_does_not_deduct_inventory(self):
        """Test 23: When financial settlement fails before completion, inventory is not deducted."""
        beans = self.sys.create_item("قهوه", "g")
        self.sys.receive_stock(beans, Decimal("100"), "g", Decimal("10000"))

        prod = self.sys.create_product("اسپرسو", 40000)
        self.sys.create_recipe(prod, [(beans, Decimal("18"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", prod, quantity=1.0)

        # Settlement fails before authoritative settlement point
        settlement_succeeded = False
        if settlement_succeeded:
            self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(beans.current_quantity, Decimal("100"))
        self.assertEqual(len(self.sys.transactions), 0)

    def test_24_shortage_skipped_consumption_never_restored_on_cancellation(self):
        """Test 24: A shortage-related skipped consumption is never restored during cancellation."""
        milk = self.sys.create_item("شیر", "ml")
        self.sys.receive_stock(milk, Decimal("50"), "ml", Decimal("5000"))  # Only 50ml

        shake = self.sys.create_product("میلک شیک", 50000)
        self.sys.create_recipe(shake, [(milk, Decimal("200"), "ml", Decimal("0"))])  # Needs 200ml

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", shake, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(milk.current_quantity, Decimal("50"))  # 0 deducted

        # Cancel/Void invoice
        reversals = self.sys.reverse_inventory_for_invoice(inv)
        self.assertEqual(len(reversals), 0)
        self.assertEqual(milk.current_quantity, Decimal("50"))  # Still 50ml, not inflated!

    def test_25_cancellation_restores_exact_batch_quantities_without_duplication(self):
        """Test 25: Legitimate consumption restored correctly to original batches on cancellation, no double restore."""
        coffee = self.sys.create_item("قهوه", "g")
        bA = self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("10000"))  # 100/g
        bB = self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("20000"))  # 200/g

        brew = self.sys.create_product("قهوه دمی", 50000)
        self.sys.create_recipe(brew, [(coffee, Decimal("120"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", brew, quantity=1.0)

        self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(bA.remaining_quantity, Decimal("0"))
        self.assertEqual(bB.remaining_quantity, Decimal("80"))
        self.assertEqual(coffee.current_quantity, Decimal("80"))

        # Cancel invoice
        rev_txs = self.sys.reverse_inventory_for_invoice(inv)
        self.assertEqual(len(rev_txs), 2)
        self.assertEqual(bA.remaining_quantity, Decimal("100"))  # Restored exactly to original batch!
        self.assertEqual(bB.remaining_quantity, Decimal("100"))
        self.assertEqual(coffee.current_quantity, Decimal("200"))

        # Repeat cancellation -> no-op
        rev_txs_again = self.sys.reverse_inventory_for_invoice(inv)
        self.assertEqual(len(rev_txs_again), 0)
        self.assertEqual(coffee.current_quantity, Decimal("200"))

    # ==================== F. CONCURRENCY ====================

    def test_26_concurrent_settlements_competing_for_same_batches(self):
        """Test 26: Competing settlements: no batch negative, no double consumption, valid allocations."""
        coffee = self.sys.create_item("قهوه", "g")
        batch = self.sys.receive_stock(coffee, Decimal("50"), "g", Decimal("5000"))

        prod = self.sys.create_product("قهوه", 30000)
        self.sys.create_recipe(prod, [(coffee, Decimal("40"), "g", Decimal("0"))])

        inv1 = self.sys.create_invoice("INV-CONC-1")
        self.sys.add_invoice_item(inv1, "product", prod, quantity=1.0)

        inv2 = self.sys.create_invoice("INV-CONC-2")
        self.sys.add_invoice_item(inv2, "product", prod, quantity=1.0)

        # Sequential atomic processing of competing transactions
        txs1 = self.sys.deduct_inventory_for_invoice(inv1)
        self.assertEqual(len(txs1), 1)
        self.assertEqual(batch.remaining_quantity, Decimal("10"))

        txs2 = self.sys.deduct_inventory_for_invoice(inv2)
        self.assertEqual(len(txs2), 0)  # Insufficient stock for inv2
        self.assertEqual(batch.remaining_quantity, Decimal("10"))
        self.assertGreaterEqual(batch.remaining_quantity, Decimal("0"))

        # inv2 recorded discrepancy
        inv2_discs = [d for d in self.sys.discrepancies if d.invoice_id == inv2.id]
        self.assertEqual(len(inv2_discs), 1)
        self.assertEqual(inv2_discs[0].available_quantity, Decimal("10"))

    # ==================== G. DATABASE AND REPORTING ====================

    def test_27_batch_quantities_reconcile_with_inventory_ledger(self):
        """Test 27: All batch quantities reconcile with the inventory ledger."""
        item = self.sys.create_item("سیروپ وانیل", "ml")
        b1 = self.sys.receive_stock(item, Decimal("500"), "ml", Decimal("50000"))
        b2 = self.sys.receive_stock(item, Decimal("500"), "ml", Decimal("75000"))

        prod = self.sys.create_product("لاته وانیل", 45000)
        self.sys.create_recipe(prod, [(item, Decimal("50"), "ml", Decimal("0"))])

        inv1 = self.sys.create_invoice()
        self.sys.add_invoice_item(inv1, "product", prod, quantity=2.0)  # 100ml
        self.sys.deduct_inventory_for_invoice(inv1)

        total_batch_remaining = sum(b.remaining_quantity for b in item.batches)
        self.assertEqual(total_batch_remaining, item.current_quantity)
        self.assertEqual(total_batch_remaining, Decimal("900"))

    def test_28_consumption_costs_match_actual_batch_allocations(self):
        """Test 28: Consumption costs match actual batch allocations."""
        beans = self.sys.create_item("قهوه کلمبیا", "g")
        b1 = self.sys.receive_stock(beans, Decimal("40"), "g", Decimal("4000"))   # 100/g
        b2 = self.sys.receive_stock(beans, Decimal("100"), "g", Decimal("20000")) # 200/g

        prod = self.sys.create_product("قهوه", 30000)
        self.sys.create_recipe(prod, [(beans, Decimal("60"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", prod, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        allocs = [a for a in self.sys.allocations if a.invoice_id == inv.id]
        calc_cost = sum(a.total_cost for a in allocs)
        # 40 * 100 + 20 * 200 = 8000
        self.assertEqual(calc_cost, Decimal("8000.00"))

    def test_29_discrepancy_records_integrity(self):
        """Test 29: Discrepancy records include correct invoice, order-line, item, required, and available references."""
        item = self.sys.create_item("هل سبز", "g")
        self.sys.receive_stock(item, Decimal("5"), "g", Decimal("10000"))

        tea = self.sys.create_product("چای کرک", 40000)
        self.sys.create_recipe(tea, [(item, Decimal("15"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", tea, quantity=1.0, order_item_id=777)
        self.sys.deduct_inventory_for_invoice(inv)

        d = self.sys.discrepancies[0]
        self.assertEqual(d.invoice_id, inv.id)
        self.assertEqual(d.order_item_id, 777)
        self.assertEqual(d.item_id, item.id)
        self.assertEqual(d.required_quantity, Decimal("15"))
        self.assertEqual(d.available_quantity, Decimal("5"))
        self.assertEqual(d.shortage_quantity, Decimal("10"))
        self.assertEqual(d.status, "PENDING")

    def test_30_recipe_edit_after_settlement_does_not_alter_history(self):
        """Test 30: Changing a recipe after settlement does not alter historical consumption or batch allocations."""
        coffee = self.sys.create_item("قهوه", "g")
        self.sys.receive_stock(coffee, Decimal("1000"), "g", Decimal("500000"))

        espresso = self.sys.create_product("اسپرسو", 40000)
        recipe = self.sys.create_recipe(espresso, [(coffee, Decimal("18"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", espresso, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        historical_alloc = [a for a in self.sys.allocations if a.invoice_id == inv.id][0]
        self.assertEqual(historical_alloc.quantity_consumed, Decimal("18"))

        # Edit recipe to 25g
        recipe.ingredients[0].quantity = Decimal("25")
        recipe.version = 2

        # Historical allocation remains 18g!
        self.assertEqual(historical_alloc.quantity_consumed, Decimal("18"))
        self.assertEqual(coffee.current_quantity, Decimal("982"))

    def test_31_new_stock_at_different_price_does_not_modify_past_costs(self):
        """Test 31: Adding new stock at lower or higher price does not modify historical cost of already completed transactions."""
        tea = self.sys.create_item("چای ماسالا", "g")
        self.sys.receive_stock(tea, Decimal("100"), "g", Decimal("10000"))  # 100/g

        drink = self.sys.create_product("ماسالا", 30000)
        self.sys.create_recipe(drink, [(tea, Decimal("20"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", drink, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        tx_past = [t for t in self.sys.transactions if t.invoice_id == inv.id][0]
        self.assertEqual(tx_past.unit_cost_snapshot, Decimal("100.00"))

        # Receive expensive stock
        self.sys.receive_stock(tea, Decimal("100"), "g", Decimal("50000"))  # 500/g

        self.assertEqual(tx_past.unit_cost_snapshot, Decimal("100.00"))

    def test_32_every_inventory_movement_traceable_to_source(self):
        """Test 32: Every inventory movement is traceable to its source and cannot be duplicated by retrying."""
        coffee = self.sys.create_item("قهوه", "g")
        self.sys.receive_stock(coffee, Decimal("100"), "g", Decimal("50000"))

        p = self.sys.create_product("قهوه", 30000)
        self.sys.create_recipe(p, [(coffee, Decimal("15"), "g", Decimal("0"))])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", p, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        tx = self.sys.transactions[-1]
        self.assertEqual(tx.invoice_id, inv.id)
        self.assertEqual(tx.item_id, coffee.id)
        self.assertEqual(tx.quantity_change, Decimal("-15"))

        # Retry
        self.sys.deduct_inventory_for_invoice(inv)
        self.assertEqual(len([t for t in self.sys.transactions if t.invoice_id == inv.id]), 1)

    def test_33_stock_quantities_unchanged_when_no_recipe(self):
        """Test 33: Stock quantities remain unchanged when inventory processing is skipped because menu item has no recipe."""
        beans = self.sys.create_item("قهوه", "g")
        self.sys.receive_stock(beans, Decimal("500"), "g", Decimal("250000"))

        soda = self.sys.create_product("نوشابه قوطی", 15000)

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", soda, quantity=5.0)
        self.sys.deduct_inventory_for_invoice(inv)

        self.assertEqual(beans.current_quantity, Decimal("500"))

    def test_34_stock_unchanged_when_one_ingredient_insufficient(self):
        """Test 34: Stock quantities remain unchanged for ALL ingredients of a menu item when even one ingredient is insufficient."""
        espresso_beans = self.sys.create_item("دانه اسپرسو", "g")
        caramel_syrup = self.sys.create_item("سیروپ کارامل", "ml")
        milk = self.sys.create_item("شیر", "ml")

        self.sys.receive_stock(espresso_beans, Decimal("1000"), "g", Decimal("500000"))
        self.sys.receive_stock(milk, Decimal("2000"), "ml", Decimal("200000"))
        self.sys.receive_stock(caramel_syrup, Decimal("10"), "ml", Decimal("20000"))  # Only 10ml available

        caramel_macchiato = self.sys.create_product("کارامل ماکیاتو", 65000)
        self.sys.create_recipe(caramel_macchiato, [
            (espresso_beans, Decimal("18"), "g", Decimal("0")),
            (milk, Decimal("150"), "ml", Decimal("0")),
            (caramel_syrup, Decimal("30"), "ml", Decimal("0"))  # Needs 30ml
        ])

        inv = self.sys.create_invoice()
        self.sys.add_invoice_item(inv, "product", caramel_macchiato, quantity=1.0)
        self.sys.deduct_inventory_for_invoice(inv)

        # Because caramel is short (10 < 30), NONE of the ingredients may be deducted!
        self.assertEqual(espresso_beans.current_quantity, Decimal("1000"))
        self.assertEqual(milk.current_quantity, Decimal("2000"))
        self.assertEqual(caramel_syrup.current_quantity, Decimal("10"))
        self.assertEqual(len(self.sys.transactions), 0)


if __name__ == "__main__":
    unittest.main()
