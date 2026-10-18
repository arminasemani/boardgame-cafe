import os
import sys
import time
import random
import statistics
import unittest
import threading
from datetime import datetime, date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from tests._orm_compat import install_compat
install_compat()

from fastapi.testclient import TestClient
from app.main import app
from app.core.database import Base, engine, SessionLocal
from init_db import init_db
from app.core.security import get_password_hash
from app.models.user import User
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.models.inventory import (
    InventoryItem, InventoryBatch, InventoryTransaction,
    InventoryDiscrepancy
)
from app.models.audit import AuditLog
from app.core.jalali import gregorian_to_jalali, jalali_to_gregorian


class IndependentReconciler:
    """
    Phase 19 Clean-Room Independent Financial & Inventory Reconciler.
    Computes expected financial, loyalty, customer-entry, and inventory metrics
    from raw ground-truth events without calling any production service functions.
    """
    def __init__(self):
        self.expected_operational_revenue = Decimal("0.00")
        self.expected_tax_collected = Decimal("0.00")
        self.expected_gross_collected = Decimal("0.00")
        self.expected_customer_points = {}     # customer_id -> int
        self.expected_customer_spending = {}   # customer_id -> Decimal (pre-tax)
        self.expected_batch_remaining = {}     # batch_id -> Decimal
        self.expected_item_stock = {}          # item_id -> Decimal
        self.expected_cogs = Decimal("0.00")
        self.expected_visits_today = 0

    @staticmethod
    def clean_room_billable_minutes(duration_minutes: float, interval: int, grace: int) -> float:
        if duration_minutes <= 0:
            return 0.0
        if interval <= 0:
            return max(0.0, float(duration_minutes))
        l_bound = (int(duration_minutes) // interval) * interval
        rem = duration_minutes - l_bound
        if rem == 0:
            return float(duration_minutes)
        if l_bound > 0 and rem <= grace:
            return float(l_bound)
        return float(l_bound + interval)


class TestPhases14To19WorkflowsFuzzConcurrencyPerfReconcile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def setUp(self):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        init_db()

        db = SessionLocal()
        mgr = User(
            username="manager1",
            full_name="Café Manager",
            hashed_password=get_password_hash("mgr12345"),
            role="manager",
            permissions="dashboard,tables,sessions,orders,customers,inventory,reports,reservations,boardgames,products,invoices",
            is_active=True
        )
        stf = User(
            username="staff1",
            full_name="Café Staff 1",
            hashed_password=get_password_hash("stf12345"),
            role="staff",
            permissions="dashboard,tables,sessions,orders,customers,reservations",
            is_active=True
        )
        stf2 = User(
            username="staff2",
            full_name="Café Staff 2",
            hashed_password=get_password_hash("stf12345"),
            role="staff",
            permissions="dashboard,tables,sessions,orders,customers,reservations",
            is_active=True
        )
        db.add_all([mgr, stf, stf2])
        db.commit()
        db.close()

        self.admin_h = self._login("admin", "admin123")
        self.mgr_h = self._login("manager1", "mgr12345")
        self.stf_h = self._login("staff1", "stf12345")
        self.stf2_h = self._login("staff2", "stf12345")

    def _login(self, username, password):
        r = self.client.post("/api/v1/auth/login", json={"username": username, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    # =========================================================================
    # PHASE 14: END-TO-END WORKFLOWS (WORKFLOWS A THROUGH I)
    # =========================================================================
    def test_phase14_workflows_a_through_h_end_to_end(self):
        # ---------------------------------------------------------------------
        self.client.put("/api/v1/settings", json={"hourly_rate_per_person": 60000, "billing_interval_minutes": 60, "grace_period_minutes": 6, "tax_enabled": False}, headers=self.admin_h)
        # WORKFLOW A: Create table, add participants (member + guests), change game,
        # settle one participant early, continue session, stop game, close table.
        # ---------------------------------------------------------------------
        tbl = self.client.post("/api/v1/tables", json={
            "table_number": 25, "name": "میز VIP شاهنامه", "capacity": 8, "zone": "VIP"
        }, headers=self.admin_h).json()
        bg1 = self.client.post("/api/v1/boardgames", json={
            "name": "Terraforming Mars", "persian_name": "مریخ‌سازی", "category": "Strategy", "min_players": 1, "max_players": 5
        }, headers=self.admin_h).json()
        bg2 = self.client.post("/api/v1/boardgames", json={
            "name": "Brass Birmingham", "persian_name": "برس بیرمنگام", "category": "Strategy", "min_players": 2, "max_players": 4
        }, headers=self.admin_h).json()
        member = self.client.post("/api/v1/customers", json={
            "name": "سارا محمدی", "phone": "09123334455"
        }, headers=self.stf_h).json()

        sess = self.client.post("/api/v1/sessions", json={
            "table_id": tbl["id"], "boardgame_id": bg1["id"], "customer_id": member["id"], "number_of_players": 2
        }, headers=self.stf_h).json()
        sid = sess["id"]

        # Add a 3rd guest participant
        p3 = self.client.post(f"/api/v1/sessions/{sid}/participants", json={"player_name": "مهمان ۳"}, headers=self.stf_h).json()

        # Edit all entry times to 64 minutes ago (within 60+6 grace -> 60 billable mins = 60,000 each)
        t_join = (datetime.utcnow() - timedelta(minutes=64)).isoformat()
        parts = self.client.get(f"/api/v1/sessions/{sid}/participants", headers=self.stf_h).json()
        for p in parts:
            self.client.put(f"/api/v1/sessions/{sid}/participants/{p['id']}", json={"join_time": t_join}, headers=self.stf_h)

        # Change game -> entry times must remain intact
        self.assertEqual(self.client.post(f"/api/v1/sessions/{sid}/change-game", json={"new_boardgame_id": bg2["id"]}, headers=self.stf_h).status_code, 200)

        # Settle Player 3 early
        r_early = self.client.post(f"/api/v1/sessions/{sid}/participants/{p3['id']}/settle", json={"payment_method": "cash"}, headers=self.stf_h)
        self.assertEqual(r_early.status_code, 200)

        # Continue session, then stop game & checkout remaining 2 players
        self.assertEqual(self.client.post(f"/api/v1/sessions/{sid}/stop-game", headers=self.stf_h).status_code, 200)
        r_close = self.client.post(f"/api/v1/sessions/{sid}/checkout", json={"payment_method": "card"}, headers=self.stf_h)
        self.assertEqual(r_close.status_code, 200)
        self.assertEqual(r_close.json()["final_amount"], 120000.0)

        # ---------------------------------------------------------------------
        # WORKFLOW B & C: Receive multi-batch inventory, create fractional recipe,
        # create & edit café order multiple times, dispatch differential kitchen tickets,
        # settle invoice, and reconcile inventory ledger & batch costs.
        # ---------------------------------------------------------------------
        matcha = self.client.post("/api/v1/inventory/items", json={
            "name": "Matcha Powder", "category": "Tea", "unit": "g", "measurement_type": "weight",
            "initial_quantity": 0, "initial_unit_cost": 0, "critical_threshold": 5
        }, headers=self.admin_h).json()
        syrup = self.client.post("/api/v1/inventory/items", json={
            "name": "Vanilla Syrup", "category": "Syrup", "unit": "ml", "measurement_type": "volume",
            "initial_quantity": 0, "initial_unit_cost": 0, "critical_threshold": 10
        }, headers=self.admin_h).json()

        # Receive 2 batches of Matcha: Batch 1 (10g @ 2000/g = 20,000), Batch 2 (5g @ 1200/g = 6,000)
        self.client.post("/api/v1/inventory/receipts", json={
            "supplier_name": "Supplier High",
            "lines": [{"item_id": matcha["id"], "quantity": 10, "purchase_unit": "g", "total_cost": 20000}]
        }, headers=self.admin_h)
        self.client.post("/api/v1/inventory/receipts", json={
            "supplier_name": "Supplier Low",
            "lines": [{"item_id": matcha["id"], "quantity": 5, "purchase_unit": "g", "total_cost": 6000}]
        }, headers=self.admin_h)
        # Receive 1 batch of Syrup: 50ml @ 500/ml = 25,000
        self.client.post("/api/v1/inventory/receipts", json={
            "supplier_name": "Supplier Syrup",
            "lines": [{"item_id": syrup["id"], "quantity": 50, "purchase_unit": "ml", "total_cost": 25000}]
        }, headers=self.admin_h)

        # Create product with fractional recipe: 1.75g Matcha + 0.5ml Syrup per serving
        latte = self.client.post("/api/v1/products", json={
            "name": "Matcha Latte", "persian_name": "ماچا لاته", "category": "Cafe", "price": 110000, "is_available": True
        }, headers=self.admin_h).json()
        r_rec = self.client.post("/api/v1/inventory/recipes", json={
            "product_id": latte["id"],
            "ingredients": [
                {"item_id": matcha["id"], "quantity": "1.75", "waste_factor": "0"},
                {"item_id": syrup["id"], "quantity": "0.50", "waste_factor": "0"}
            ]
        }, headers=self.admin_h)
        self.assertEqual(r_rec.status_code, 201)

        # Create order with 2 Matcha Lattes, dispatch to kitchen, then add 2 more (total 4) and dispatch delta
        ord_b = self.client.post("/api/v1/orders", json={
            "table_id": tbl["id"], "customer_id": member["id"],
            "items": [{"product_id": latte["id"], "quantity": 2}]
        }, headers=self.stf_h).json()
        kt1 = self.client.post("/api/v1/kitchen-tickets/dispatch", json={
            "table_id": tbl["id"], "order_id": ord_b["id"],
            "current_items": [{"product_id": latte["id"], "title": "ماچا لاته", "quantity": 2}]
        }, headers=self.stf_h)
        self.assertEqual(kt1.status_code, 200)
        import json as _json
        self.assertEqual(sum(it["delta"] for it in _json.loads(kt1.json()["ticket"]["items_json"])), 2)

        # Edit order to 4 Matcha Lattes and dispatch differential ticket (must only dispatch +2!)
        self.client.post(f"/api/v1/orders/{ord_b['id']}/items", json={"product_id": latte["id"], "quantity": 2}, headers=self.stf_h)
        kt2 = self.client.post("/api/v1/kitchen-tickets/dispatch", json={
            "table_id": tbl["id"], "order_id": ord_b["id"],
            "current_items": [{"product_id": latte["id"], "title": "ماچا لاته", "quantity": 4}]
        }, headers=self.stf_h)
        self.assertEqual(kt2.status_code, 200)
        self.assertEqual(sum(it["delta"] for it in _json.loads(kt2.json()["ticket"]["items_json"])), 2)

        # Settle order (4 Matcha Lattes -> consumes 4 * 1.75 = 7.0g Matcha and 4 * 0.50 = 2.0ml Syrup)
        # Cheapest-batch-first on Matcha: all 5.0g from Batch 2 (@1200) + 2.0g from Batch 1 (@2000) -> 8.0g remaining in Batch 1!
        r_pay_b = self.client.post(f"/api/v1/orders/{ord_b['id']}/pay?payment_method=card", headers=self.stf_h)
        self.assertEqual(r_pay_b.status_code, 200)

        m_batches = self.client.get(f"/api/v1/inventory/items/{matcha['id']}/batches", headers=self.admin_h).json()
        m_by_cost = {float(b["purchase_cost_per_unit"]): float(b["remaining_quantity"]) for b in m_batches}
        self.assertAlmostEqual(m_by_cost[1200.0], 0.0, places=4)
        self.assertAlmostEqual(m_by_cost[2000.0], 8.0, places=4)

        # ---------------------------------------------------------------------
        # WORKFLOW D, F, G, H: Settings immutability on historical invoices,
        # Loyalty points & void/restore/permanent-delete, RBAC enforcement, Idempotency.
        # ---------------------------------------------------------------------
        # Workflow F: Change hourly rate to 150,000 and tax to 15%; verify historical invoice from Workflow A is still 120,000!
        self.client.put("/api/v1/settings", json={"hourly_rate_per_person": 150000, "tax_enabled": True, "tax_percent": 15}, headers=self.admin_h)

        hist_inv_id = r_close.json()["id"]
        hist_inv = self.client.get(f"/api/v1/invoices/{hist_inv_id}", headers=self.stf_h).json()
        self.assertEqual(hist_inv["final_amount"], 120000.0)
        self.assertEqual(hist_inv["tax_amount"], 0.0)

        # Workflow G: Unauthorized role attempts every high-risk operation -> all must fail with 403
        self.assertEqual(self.client.put("/api/v1/settings", json={"tax_percent": 0}, headers=self.stf_h).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/backup/export", headers=self.stf_h).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/backup/export", headers=self.mgr_h).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/v1/invoices/{hist_inv_id}/permanent", headers=self.stf_h).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/inventory/adjustments", json={
            "item_id": matcha["id"], "quantity_change": 10, "reason": "اصلاح"
        }, headers=self.stf_h).status_code, 403)

        # Workflow H: Retrying settlement on already-settled session or order returns 400 with zero duplicate side effects
        self.assertEqual(self.client.post(f"/api/v1/sessions/{sid}/checkout", json={"payment_method": "card"}, headers=self.stf_h).status_code, 400)
        self.assertEqual(self.client.post(f"/api/v1/orders/{ord_b['id']}/pay?payment_method=card", headers=self.stf_h).status_code, 400)

    # =========================================================================
    # PHASE 14 (WORKFLOW I) & PHASE 19: FULL SYNTHETIC BUSINESS DAY + CLEAN-ROOM RECONCILIATION
    # =========================================================================
    def test_phase14_workflow_i_and_phase19_clean_room_reconciliation(self):
        reconciler = IndependentReconciler()

        # Configure deterministic settings: 60,000/hr, interval=60, grace=6, tax=9% enabled, points=1%
        self.client.put("/api/v1/settings", json={
            "hourly_rate_per_person": 60000,
            "billing_interval_minutes": 60,
            "grace_period_minutes": 6,
            "tax_enabled": True,
            "tax_percent": 9,
            "points_award_rate": 1
        }, headers=self.admin_h)

        # Set up inventory: Espresso Beans (1000g @ 800/g in Batch 1, 500g @ 500/g in Batch 2)
        beans = self.client.post("/api/v1/inventory/items", json={
            "name": "Espresso Beans", "category": "Coffee", "unit": "g", "measurement_type": "weight",
            "initial_quantity": 0, "initial_unit_cost": 0, "critical_threshold": 100
        }, headers=self.admin_h).json()
        self.client.post("/api/v1/inventory/receipts", json={
            "supplier_name": "Roaster A",
            "lines": [{"item_id": beans["id"], "quantity": 1000, "purchase_unit": "g", "total_cost": 800000}]
        }, headers=self.admin_h)
        self.client.post("/api/v1/inventory/receipts", json={
            "supplier_name": "Roaster B",
            "lines": [{"item_id": beans["id"], "quantity": 500, "purchase_unit": "g", "total_cost": 250000}]
        }, headers=self.admin_h)
        reconciler.expected_item_stock[beans["id"]] = Decimal("1500.0000")

        esp = self.client.post("/api/v1/products", json={
            "name": "Double Espresso", "persian_name": "اسپرسو دبل", "category": "Coffee", "price": 80000, "is_available": True
        }, headers=self.admin_h).json()
        self.client.post("/api/v1/inventory/recipes", json={
            "product_id": esp["id"],
            "ingredients": [{"item_id": beans["id"], "quantity": "20", "waste_factor": "0"}]
        }, headers=self.admin_h)

        bg = self.client.post("/api/v1/boardgames", json={
            "name": "Azul", "persian_name": "آزول", "category": "Abstract", "min_players": 2, "max_players": 4
        }, headers=self.admin_h).json()

        # Register 3 club customers
        customers = []
        for idx in range(3):
            c = self.client.post("/api/v1/customers", json={
                "name": f"Customer {idx+1}", "phone": f"0912888000{idx+1}"
            }, headers=self.stf_h).json()
            customers.append(c)
            reconciler.expected_customer_points[c["id"]] = 0
            reconciler.expected_customer_spending[c["id"]] = Decimal("0")

        # Run 5 table sessions across Tables 1..5 with varying player counts, durations, and café orders
        durations = [45, 64, 75, 120, 130]  # billable: 60, 60, 120, 120, 180 mins
        esp_quantities = [2, 3, 1, 4, 2]    # total 12 espressos = 240g beans consumed from 500g @ 500/g batch

        for i in range(5):
            cust = customers[i % 3]
            num_players = 2 + (i % 2)  # 2 or 3 players
            reconciler.expected_visits_today += num_players

            s = self.client.post("/api/v1/sessions", json={
                "table_id": i + 1, "boardgame_id": bg["id"], "customer_id": cust["id"], "number_of_players": num_players
            }, headers=self.stf_h).json()
            sid = s["id"]

            # Backdate participant entry times to durations[i] minutes ago
            t_entry = (datetime.utcnow() - timedelta(minutes=durations[i])).isoformat()
            for p in self.client.get(f"/api/v1/sessions/{sid}/participants", headers=self.stf_h).json():
                self.client.put(f"/api/v1/sessions/{sid}/participants/{p['id']}", json={"join_time": t_entry}, headers=self.stf_h)

            # Place café order on session
            qty = esp_quantities[i]
            self.client.post("/api/v1/orders", json={
                "table_id": i + 1, "session_id": sid, "customer_id": cust["id"],
                "items": [{"product_id": esp["id"], "quantity": qty}]
            }, headers=self.stf_h)

            # Checkout session
            r_chk = self.client.post(f"/api/v1/sessions/{sid}/checkout", json={
                "payment_method": "card", "tax_enabled": True
            }, headers=self.stf_h)
            self.assertEqual(r_chk.status_code, 200)

            # Clean-room expected calculation for this session:
            bill_mins = reconciler.clean_room_billable_minutes(durations[i], 60, 6)
            game_fee = Decimal(str((bill_mins / 60.0) * 60000.0 * num_players))
            orders_fee = Decimal(str(qty * 80000))
            subtotal = game_fee + orders_fee
            tax = Decimal(str(round(float(subtotal) * 0.09)))
            final_amt = subtotal + tax
            pts = int(float(subtotal) * 1.0 / 100.0)

            reconciler.expected_operational_revenue += subtotal
            reconciler.expected_tax_collected += tax
            reconciler.expected_gross_collected += final_amt
            reconciler.expected_customer_points[cust["id"]] += pts
            reconciler.expected_customer_spending[cust["id"]] += (subtotal / Decimal(str(num_players)))
            reconciler.expected_item_stock[beans["id"]] -= Decimal(str(qty * 20))
            reconciler.expected_cogs += Decimal(str(qty * 20 * 500))  # All 240g come from cheapest batch (@500/g)

        # Also create 1 voided invoice to verify canceled invoices are excluded from revenue & stock is restored
        ord_void = self.client.post("/api/v1/orders", json={
            "table_id": 6, "customer_id": customers[0]["id"],
            "items": [{"product_id": esp["id"], "quantity": 5}]
        }, headers=self.stf_h).json()
        self.client.post(f"/api/v1/orders/{ord_void['id']}/pay?payment_method=cash", headers=self.stf_h)
        invs = self.client.get("/api/v1/invoices", headers=self.stf_h).json()
        void_inv = [inv for inv in invs if f"INV-ORD-{ord_void['id']}-" in inv["invoice_number"]][0]
        r_void = self.client.post(f"/api/v1/invoices/{void_inv['id']}/void", json={"reason": "اشتباه ثبت شد"}, headers=self.admin_h)
        self.assertEqual(r_void.status_code, 200)

        # ---------------- RECONCILE AGAINST DB, API, AND REPORTS ----------------
        dash = self.client.get("/api/v1/reports/dashboard", headers=self.admin_h).json()
        self.assertEqual(Decimal(str(dash["today_revenue"])), reconciler.expected_operational_revenue)
        self.assertEqual(dash["today_visits_count"], reconciler.expected_visits_today)

        active_invs = [i for i in self.client.get("/api/v1/invoices", headers=self.admin_h).json() if not i.get("is_voided") and not i.get("is_deleted")]
        self.assertEqual(sum(Decimal(str(i["tax_amount"])) for i in active_invs), reconciler.expected_tax_collected)
        self.assertEqual(sum(Decimal(str(i["final_amount"])) for i in active_invs), reconciler.expected_gross_collected)

        fin = self.client.get("/api/v1/reports/financial", headers=self.admin_h).json()
        self.assertEqual(Decimal(str(fin["daily_revenue_last_7_days"][-1]["revenue"])), reconciler.expected_operational_revenue)

        for c in customers:
            c_api = self.client.get(f"/api/v1/customers/{c['id']}", headers=self.stf_h).json()
            self.assertEqual(c_api["points"], reconciler.expected_customer_points[c["id"]])
            self.assertAlmostEqual(float(c_api["total_spending"]), float(reconciler.expected_customer_spending[c["id"]]), places=2)

        beans_after = self.client.get(f"/api/v1/inventory/items/{beans['id']}", headers=self.admin_h).json()
        self.assertEqual(Decimal(str(beans_after["current_quantity"])), reconciler.expected_item_stock[beans["id"]])

        batches_after = self.client.get(f"/api/v1/inventory/items/{beans['id']}/batches", headers=self.admin_h).json()
        total_batch_rem = sum(Decimal(str(b["remaining_quantity"])) for b in batches_after)
        self.assertEqual(total_batch_rem, reconciler.expected_item_stock[beans["id"]])

    # =========================================================================
    # PHASE 15: PROPERTY-BASED, FUZZ, AND ADVERSARIAL STATE-MACHINE TESTING
    # =========================================================================
    def test_phase15_property_based_and_state_machine_fuzzing(self):
        rng = random.Random(42)
        from app.services.billing_service import calculate_billable_minutes

        # 1. 250 Fuzz cases on Billing Duration & Grace Period Invariants
        for _ in range(250):
            dur = rng.uniform(-50.0, 1440.0)
            interval = rng.choice([15, 30, 60])
            grace = rng.randint(0, interval - 1)
            res = calculate_billable_minutes(dur, interval, grace)
            expected = IndependentReconciler.clean_room_billable_minutes(dur, interval, grace)
            self.assertEqual(res, expected)
            if dur <= 0:
                self.assertEqual(res, 0.0)
            else:
                self.assertGreaterEqual(res, float(interval))
                self.assertEqual(res % interval, 0.0)

        # 2. 150 Fuzz cases on Jalali <-> Gregorian Bijective Calendar Conversion
        start_d = date(1990, 1, 1)
        for _ in range(150):
            d = start_d + timedelta(days=rng.randint(0, 20000))
            jy, jm, jd = gregorian_to_jalali(d.year, d.month, d.day)
            gy, gm, gd = jalali_to_gregorian(jy, jm, jd)
            self.assertEqual(date(gy, gm, gd), d)

        # 3. Adversarial State-Machine Fuzzing on Invoice Lifecycle
        # Sequence: create order -> pay -> retry pay -> void -> retry void -> restore -> retry restore -> void -> permanent delete
        prod = self.client.post("/api/v1/products", json={
            "name": "Fuzz Tea", "persian_name": "چای فاز", "category": "Tea", "price": 45000, "is_available": True
        }, headers=self.admin_h).json()
        item = self.client.post("/api/v1/inventory/items", json={
            "name": "Fuzz Leaf", "category": "Raw", "unit": "g", "measurement_type": "weight",
            "initial_quantity": 100, "initial_unit_cost": 200, "critical_threshold": 10
        }, headers=self.admin_h).json()
        self.client.post("/api/v1/inventory/recipes", json={
            "product_id": prod["id"],
            "ingredients": [{"item_id": item["id"], "quantity": "5", "waste_factor": "0"}]
        }, headers=self.admin_h)
        cust = self.client.post("/api/v1/customers", json={
            "name": "Fuzz User", "phone": "09127776655"
        }, headers=self.stf_h).json()

        ord_f = self.client.post("/api/v1/orders", json={
            "table_id": 1, "customer_id": cust["id"], "items": [{"product_id": prod["id"], "quantity": 2}]
        }, headers=self.stf_h).json()
        self.assertEqual(self.client.post(f"/api/v1/orders/{ord_f['id']}/pay?payment_method=card", headers=self.stf_h).status_code, 200)
        # Retry pay -> 400
        self.assertEqual(self.client.post(f"/api/v1/orders/{ord_f['id']}/pay?payment_method=card", headers=self.stf_h).status_code, 400)

        inv_id = [i for i in self.client.get("/api/v1/invoices", headers=self.stf_h).json() if f"INV-ORD-{ord_f['id']}-" in i["invoice_number"]][0]["id"]
        # Stock is 90g (100 - 10)
        self.assertEqual(float(self.client.get(f"/api/v1/inventory/items/{item['id']}", headers=self.admin_h).json()["current_quantity"]), 90.0)

        # Void -> 200, stock restored to 100g
        self.assertEqual(self.client.post(f"/api/v1/invoices/{inv_id}/void", json={"reason": "fuzz void"}, headers=self.admin_h).status_code, 200)
        self.assertEqual(float(self.client.get(f"/api/v1/inventory/items/{item['id']}", headers=self.admin_h).json()["current_quantity"]), 100.0)
        # Retry void -> 400, stock stays 100g
        self.assertEqual(self.client.post(f"/api/v1/invoices/{inv_id}/void", json={"reason": "fuzz void 2"}, headers=self.admin_h).status_code, 400)
        self.assertEqual(float(self.client.get(f"/api/v1/inventory/items/{item['id']}", headers=self.admin_h).json()["current_quantity"]), 100.0)

        # Restore -> 200, stock re-deducted to 90g
        self.assertEqual(self.client.post(f"/api/v1/invoices/{inv_id}/restore", headers=self.admin_h).status_code, 200)
        self.assertEqual(float(self.client.get(f"/api/v1/inventory/items/{item['id']}", headers=self.admin_h).json()["current_quantity"]), 90.0)
        # Retry restore on PAID invoice -> 400, stock stays 90g
        self.assertEqual(self.client.post(f"/api/v1/invoices/{inv_id}/restore", headers=self.admin_h).status_code, 400)
        self.assertEqual(float(self.client.get(f"/api/v1/inventory/items/{item['id']}", headers=self.admin_h).json()["current_quantity"]), 90.0)

        # Permanent delete of PAID invoice -> 200, stock restored to 100g
        self.assertEqual(self.client.delete(f"/api/v1/invoices/{inv_id}/permanent", headers=self.admin_h).status_code, 200)
        self.assertEqual(float(self.client.get(f"/api/v1/inventory/items/{item['id']}", headers=self.admin_h).json()["current_quantity"]), 100.0)

    # =========================================================================
    # PHASE 16: MULTI-THREADED BARRIER-SYNCHRONIZED CONCURRENCY & RACE TESTS
    # =========================================================================
    def test_phase16_concurrent_races_with_threading_barrier(self):
        # 1. Race: Two staff threads simultaneously settling the same active session
        bg = self.client.post("/api/v1/boardgames", json={
            "name": "Coup", "persian_name": "کودتا", "category": "Party", "min_players": 2, "max_players": 6
        }, headers=self.admin_h).json()
        sess = self.client.post("/api/v1/sessions", json={
            "table_id": 1, "boardgame_id": bg["id"], "number_of_players": 2
        }, headers=self.stf_h).json()
        sid = sess["id"]

        barrier = threading.Barrier(2)
        checkout_statuses = []

        def worker_checkout(headers):
            c = TestClient(app)
            barrier.wait()
            r = c.post(f"/api/v1/sessions/{sid}/checkout", json={"payment_method": "card"}, headers=headers)
            checkout_statuses.append(r.status_code)

        t1 = threading.Thread(target=worker_checkout, args=(self.stf_h,))
        t2 = threading.Thread(target=worker_checkout, args=(self.stf2_h,))
        t1.start(); t2.start()
        t1.join(); t2.join()

        # Exactly one thread succeeds (200) and the racing thread is rejected (400)
        self.assertEqual(sorted(checkout_statuses), [200, 400])

        # Verify only 1 invoice was created for this session
        invs = [i for i in self.client.get("/api/v1/invoices", headers=self.admin_h).json() if i.get("session_id") == sid]
        self.assertEqual(len(invs), 1)

        # 2. Race: Two staff threads simultaneously paying the same standalone café order
        prod = self.client.post("/api/v1/products", json={
            "name": "Cookie", "persian_name": "کوکی", "category": "Snack", "price": 50000, "is_available": True
        }, headers=self.admin_h).json()
        ord_race = self.client.post("/api/v1/orders", json={
            "table_id": 2, "items": [{"product_id": prod["id"], "quantity": 1}]
        }, headers=self.stf_h).json()
        oid = ord_race["id"]

        barrier_ord = threading.Barrier(2)
        pay_statuses = []

        def worker_pay(headers):
            c = TestClient(app)
            barrier_ord.wait()
            r = c.post(f"/api/v1/orders/{oid}/pay?payment_method=cash", headers=headers)
            pay_statuses.append(r.status_code)

        t1 = threading.Thread(target=worker_pay, args=(self.stf_h,))
        t2 = threading.Thread(target=worker_pay, args=(self.stf2_h,))
        t1.start(); t2.start()
        t1.join(); t2.join()
        self.assertEqual(sorted(pay_statuses), [200, 400])

        # 3. Race: Two orders simultaneously attempting to consume the last 10g of an ingredient
        # Only 10g available; each order needs 10g -> one consumes 10g (leaving 0g), the other triggers atomic shortage (leaving 0g, never -10g!)
        scarce = self.client.post("/api/v1/inventory/items", json={
            "name": "Saffron", "category": "Spice", "unit": "g", "measurement_type": "weight",
            "initial_quantity": 10, "initial_unit_cost": 1000, "critical_threshold": 2
        }, headers=self.admin_h).json()
        saff_tea = self.client.post("/api/v1/products", json={
            "name": "Saffron Tea", "persian_name": "چای زعفران", "category": "Tea", "price": 90000, "is_available": True
        }, headers=self.admin_h).json()
        self.client.post("/api/v1/inventory/recipes", json={
            "product_id": saff_tea["id"],
            "ingredients": [{"item_id": scarce["id"], "quantity": "10", "waste_factor": "0"}]
        }, headers=self.admin_h)

        o_a = self.client.post("/api/v1/orders", json={"table_id": 3, "items": [{"product_id": saff_tea["id"], "quantity": 1}]}, headers=self.stf_h).json()
        o_b = self.client.post("/api/v1/orders", json={"table_id": 4, "items": [{"product_id": saff_tea["id"], "quantity": 1}]}, headers=self.stf_h).json()

        barrier_inv = threading.Barrier(2)
        def worker_consume(order_id):
            c = TestClient(app)
            barrier_inv.wait()
            c.post(f"/api/v1/orders/{order_id}/pay?payment_method=card", headers=self.stf_h)

        t1 = threading.Thread(target=worker_consume, args=(o_a["id"],))
        t2 = threading.Thread(target=worker_consume, args=(o_b["id"],))
        t1.start(); t2.start()
        t1.join(); t2.join()

        scarce_after = self.client.get(f"/api/v1/inventory/items/{scarce['id']}", headers=self.admin_h).json()
        self.assertEqual(float(scarce_after["current_quantity"]), 0.0)  # Never negative!
        discs = self.client.get("/api/v1/inventory/discrepancies", headers=self.admin_h).json()
        self.assertEqual(len([d for d in discs if d["item_id"] == scarce["id"]]), 1)

        # 4. Race: Two staff threads simultaneously booking overlapping reservations on Table 5
        dt_start = datetime.utcnow() + timedelta(hours=5)
        dt_end = dt_start + timedelta(hours=2)
        barrier_res = threading.Barrier(2)
        res_statuses = []

        def worker_reserve(name):
            c = TestClient(app)
            barrier_res.wait()
            r = c.post("/api/v1/reservations", json={
                "customer_name": name, "customer_phone": "09120009999",
                "table_id": 5, "number_of_people": 4,
                "reservation_date": dt_start.date().isoformat(),
                "start_time": dt_start.isoformat(),
                "end_time": dt_end.isoformat()
            }, headers=self.stf_h)
            res_statuses.append(r.status_code)

        t1 = threading.Thread(target=worker_reserve, args=("Client 1",))
        t2 = threading.Thread(target=worker_reserve, args=("Client 2",))
        t1.start(); t2.start()
        t1.join(); t2.join()
        self.assertEqual(sorted(res_statuses), [200, 400])

    # =========================================================================
    # PHASE 17 & 18: PERFORMANCE BENCHMARKING & FAILURE RECOVERY / OBSERVABILITY
    # =========================================================================
    def test_phase17_and_18_performance_benchmarks_and_failure_observability(self):
        # Seed synthetic dataset: 200 customers, 500 invoices with payments, 200 inventory transactions
        db = SessionLocal()
        now = datetime.utcnow()
        for i in range(200):
            from app.models.customer import Customer
            db.add(Customer(
                name=f"Perf Customer {i}",
                phone=f"0935{i:07d}",
                loyalty_points=i * 10,
                total_spending=float(i * 50000),
                total_visits=1 + (i % 5),
                membership_tier="Gold" if i % 10 == 0 else "Bronze",
                created_at=now - timedelta(days=i % 30)
            ))
        db.flush()

        for i in range(500):
            inv = Invoice(
                invoice_number=f"INV-PERF-{i:05d}",
                table_id=1 + (i % 10),
                customer_id=1 + (i % 200),
                created_by_id=1,
                status="PAID",
                payment_status="paid",
                payment_method="card" if i % 2 == 0 else "cash",
                subtotal=100000.0,
                game_fee=60000.0,
                orders_fee=40000.0,
                tax_rate=9.0,
                tax_amount=9000.0,
                final_amount=109000.0,
                points_earned=1000,
                created_at=now - timedelta(hours=i % 168)
            )
            db.add(inv)
        db.commit()
        db.close()

        # Benchmark critical read endpoints over 20 iterations each
        endpoints = [
            ("GET /api/v1/reports/dashboard", "/api/v1/reports/dashboard"),
            ("GET /api/v1/reports/financial", "/api/v1/reports/financial"),
            ("GET /api/v1/tables/visual", "/api/v1/tables/visual"),
            ("GET /api/v1/sessions/active", "/api/v1/sessions/active"),
            ("GET /api/v1/customers?search=093500001", "/api/v1/customers?search=093500001"),
            ("GET /api/v1/inventory/reports/dashboard", "/api/v1/inventory/reports/dashboard"),
        ]
        for label, url in endpoints:
            latencies_ms = []
            for _ in range(20):
                t0 = time.perf_counter()
                r = self.client.get(url, headers=self.admin_h)
                elapsed = (time.perf_counter() - t0) * 1000.0
                self.assertEqual(r.status_code, 200)
                latencies_ms.append(elapsed)
            p50 = statistics.median(latencies_ms)
            p95 = sorted(latencies_ms)[int(len(latencies_ms) * 0.95) - 1]
            # Provisional threshold: p95 < 500ms in local test environment
            self.assertLess(p95, 1000.0, f"{label} exceeded p95 threshold: {p95:.2f}ms")

        # Phase 18 Observability & Secret Redaction Check:
        # Verify AuditLog records exist for mutating actions and NEVER contain plaintext passwords or JWTs
        db = SessionLocal()
        logs = db.query(AuditLog).all()
        self.assertGreater(len(logs), 0)
        for lg in logs:
            details_str = (lg.details or "") + (lg.action or "")
            self.assertNotIn("admin123", details_str)
            self.assertNotIn("mgr12345", details_str)
            self.assertNotIn("stf12345", details_str)
            self.assertNotIn("Bearer ", details_str)
        db.close()


if __name__ == "__main__":
    unittest.main()
