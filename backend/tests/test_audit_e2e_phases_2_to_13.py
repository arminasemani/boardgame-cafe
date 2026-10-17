import os
import unittest
from datetime import datetime, timedelta, date, timezone
from decimal import Decimal

from tests._orm_compat import install_compat
install_compat()

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from app.main import app
from app.core.database import Base, engine, SessionLocal
from app.core.security import create_access_token
from app.core.jalali import gregorian_to_jalali, jalali_to_gregorian
from app.models.user import User
from app.models.customer import Customer, MembershipLevel, CustomerPointsTransaction
from app.models.table import CafeTable, TableGroup
from app.models.boardgame import Boardgame
from app.models.session import GameSession, SessionParticipant
from app.models.order import Product, Order, OrderItem
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.models.inventory import InventoryItem, InventoryBatch, InventoryTransaction, InventoryDiscrepancy
from app.services.billing_service import calculate_billable_minutes, calculate_participant_cost
from init_db import init_db


def reset_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    init_db()


class TestPhases2To13Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=True)

    def setUp(self):
        reset_test_db()
        r = self.client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
        self.assertEqual(r.status_code, 200)
        self.admin_token = r.json()["access_token"]
        self.admin_h = {"Authorization": f"Bearer {self.admin_token}"}

        # Create manager and staff users
        r_m = self.client.post("/api/v1/employees", json={
            "name": "Test Manager", "phone": "09120001001", "role": "manager",
            "username": "mgr_user", "password": "password123"
        }, headers=self.admin_h)
        self.assertEqual(r_m.status_code, 200)
        self.mgr_emp_id = r_m.json()["id"]
        self.mgr_token = self.client.post("/api/v1/auth/login", json={"username": "mgr_user", "password": "password123"}).json()["access_token"]
        self.mgr_h = {"Authorization": f"Bearer {self.mgr_token}"}

        r_s = self.client.post("/api/v1/employees", json={
            "name": "Test Staff", "phone": "09120001002", "role": "staff",
            "username": "stf_user", "password": "password123"
        }, headers=self.admin_h)
        self.assertEqual(r_s.status_code, 200)
        self.stf_emp_id = r_s.json()["id"]
        self.stf_token = self.client.post("/api/v1/auth/login", json={"username": "stf_user", "password": "password123"}).json()["access_token"]
        self.stf_h = {"Authorization": f"Bearer {self.stf_token}"}

    # =========================================================================
    # PHASE 2: DATABASE INTEGRITY & DATA LIFECYCLE
    # =========================================================================
    def test_phase2_foreign_key_unique_and_null_constraints(self):
        db = SessionLocal()
        try:
            # 1. Duplicate username on User -> IntegrityError
            u_dup = User(username="admin", email="dup@cafe.local", full_name="Dup", role="staff", hashed_password="x")
            db.add(u_dup)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # 2. Invalid foreign key reference on GameSession -> IntegrityError
            bad_sess = GameSession(table_id=99999, boardgame_id=99999, number_of_players=2, status="active")
            db.add(bad_sess)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # 3. Missing required NOT NULL field on Customer -> IntegrityError
            bad_cust = Customer(name=None, phone="09129990000")
            db.add(bad_cust)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # 4. Duplicate table_number on CafeTable -> IntegrityError
            dup_tbl = CafeTable(table_number=1, capacity=4, status="Available")
            db.add(dup_tbl)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # 5. InventoryItem negative stock CHECK constraint -> IntegrityError
            bad_item = InventoryItem(
                name="BadItem", category="Raw", unit="g", measurement_type="weight",
                current_quantity=Decimal("-5.000"), average_unit_cost=Decimal("10.00"),
                total_inventory_value=Decimal("0.00"), critical_threshold=Decimal("0.000")
            )
            db.add(bad_item)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()
        finally:
            db.close()

    def test_phase2_transaction_rollback_atomicity_and_repeated_init_db(self):
        # Verify repeated init_db execution is idempotent and does not duplicate tables or admin user
        init_db()
        init_db()
        db = SessionLocal()
        try:
            self.assertEqual(db.query(User).filter(User.username == "admin").count(), 1)
            self.assertEqual(db.query(CafeTable).count(), 10)

            # Halfway failed transaction rollback: create customer + invalid duplicate table in one tx
            c = Customer(name="AtomicCustomer", phone="09127778899")
            db.add(c)
            db.flush()
            bad_t = CafeTable(table_number=1, capacity=4)  # duplicate table_number=1
            db.add(bad_t)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # Verify AtomicCustomer was completely rolled back
            self.assertIsNone(db.query(Customer).filter(Customer.phone == "09127778899").first())
        finally:
            db.close()

    # =========================================================================
    # PHASE 3: AUTHENTICATION, AUTHORIZATION & SECURITY
    # =========================================================================
    def test_phase3_authentication_and_jwt_validation(self):
        # Unauthenticated requests rejected with 401
        self.assertEqual(self.client.get("/api/v1/tables").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/invoices").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/inventory/items").status_code, 401)

        # Malformed and expired tokens rejected with 401
        bad_h = {"Authorization": "Bearer malformed.jwt.token"}
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=bad_h).status_code, 401)

        expired_tok = create_access_token(subject="admin", expires_delta=timedelta(seconds=-10), role="admin")
        exp_h = {"Authorization": f"Bearer {expired_tok}"}
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=exp_h).status_code, 401)

    def test_phase3_rbac_matrix_and_privilege_escalation_prevention(self):
        # 1. Inventory endpoints strictly restricted to Super Admin (admin); manager and staff get 403
        self.assertEqual(self.client.get("/api/v1/inventory/items", headers=self.stf_h).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/inventory/items", headers=self.mgr_h).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/inventory/items", headers=self.admin_h).status_code, 200)

        # 2. Manager cannot create an Admin user or escalate role to admin (Defect 5 regression)
        r_esc1 = self.client.post("/api/v1/employees", json={
            "name": "Rogue Admin", "phone": "09128889900", "role": "admin",
            "username": "rogue_admin", "password": "password123"
        }, headers=self.mgr_h)
        self.assertEqual(r_esc1.status_code, 403)

        r_esc2 = self.client.put(f"/api/v1/employees/{self.mgr_emp_id}", json={"role": "admin"}, headers=self.mgr_h)
        self.assertEqual(r_esc2.status_code, 403)

        # 3. Staff cannot clock in/out or view shifts for another employee (Defect 5b IDOR regression)
        r_idor_in = self.client.post(f"/api/v1/employees/{self.mgr_emp_id}/clock-in", json={}, headers=self.stf_h)
        self.assertEqual(r_idor_in.status_code, 403)
        r_idor_sh = self.client.get(f"/api/v1/employees/{self.mgr_emp_id}/shifts", headers=self.stf_h)
        self.assertEqual(r_idor_sh.status_code, 403)
        # Staff CAN clock in/out their own shift
        r_own_in = self.client.post(f"/api/v1/employees/{self.stf_emp_id}/clock-in", json={"notes": "Start"}, headers=self.stf_h)
        self.assertEqual(r_own_in.status_code, 200)
        r_own_out = self.client.post(f"/api/v1/employees/{self.stf_emp_id}/clock-out", json={"notes": "End"}, headers=self.stf_h)
        self.assertEqual(r_own_out.status_code, 200)

        # 4. Backup endpoints restricted to Super Admin & path traversal blocked (Defect 6 regression)
        self.assertEqual(self.client.get("/api/v1/backup/download", headers=self.mgr_h).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/backup/export", json={}, headers=self.mgr_h).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/backup/download", headers=self.admin_h).status_code, 200)

        r_trav1 = self.client.post("/api/v1/backup/export", json={"file_path": "/tmp/evil_dump.json"}, headers=self.admin_h)
        self.assertEqual(r_trav1.status_code, 400)
        r_trav2 = self.client.post("/api/v1/backup/import", json={"file_path": "../../../etc/passwd"}, headers=self.admin_h)
        self.assertEqual(r_trav2.status_code, 400)

    def test_phase3_invoice_print_auth_and_xss_protection_and_permanent_delete_rbac(self):
        # Create customer with XSS payload in name
        cust = self.client.post("/api/v1/customers", json={
            "name": "<script>alert('XSS')</script>", "phone": "09121112233"
        }, headers=self.stf_h).json()
        prod = self.client.post("/api/v1/products", json={
            "name": "Tea", "persian_name": "چای <img src=x onerror=alert(1)>", "category": "Drinks", "price": 40000, "is_available": True
        }, headers=self.admin_h).json()
        ord_res = self.client.post("/api/v1/orders", json={
            "table_id": 1, "customer_id": cust["id"], "items": [{"product_id": prod["id"], "quantity": 1}]
        }, headers=self.stf_h).json()
        self.client.post(f"/api/v1/orders/{ord_res['id']}/pay?payment_method=card", headers=self.stf_h)
        inv = self.client.get("/api/v1/invoices", headers=self.stf_h).json()[0]
        inv_id = inv["id"]

        # Unauthenticated /print must return 401 (Defect 4a regression)
        self.assertEqual(self.client.get(f"/api/v1/invoices/{inv_id}/print").status_code, 401)

        # Authenticated /print must escape HTML tags (Defect 4b regression)
        r_print = self.client.get(f"/api/v1/invoices/{inv_id}/print", headers=self.stf_h)
        self.assertEqual(r_print.status_code, 200)
        self.assertNotIn("<script>alert('XSS')</script>", r_print.text)
        self.assertNotIn("<img src=x onerror=alert(1)>", r_print.text)
        self.assertIn("&lt;script&gt;", r_print.text)

        # Staff cannot permanently delete invoice (Defect 3 regression)
        r_stf_del = self.client.delete(f"/api/v1/invoices/{inv_id}/permanent", headers=self.stf_h)
        self.assertEqual(r_stf_del.status_code, 403)

    # =========================================================================
    # PHASE 4 & 5: TABLES, SESSIONS, PARTICIPANTS, PRICING & GRACE PERIOD
    # =========================================================================
    def test_phase5_pricing_algorithm_and_grace_period_matrices(self):
        # Matrix 1: I = 60 minutes, G = 6 minutes
        matrix_60_6 = [
            (0, 0), (-5, 0),
            (1, 60), (5, 60), (59, 60), (60, 60),
            (61, 60), (65, 60), (66, 60),
            (67, 120), (119, 120), (120, 120), (121, 120), (126, 120), (127, 180)
        ]
        for dur, expected in matrix_60_6:
            actual = calculate_billable_minutes(dur, interval_minutes=60, grace_minutes=6)
            self.assertEqual(actual, expected, f"Failed for I=60, G=6, D={dur}: got {actual}, expected {expected}")

        # Matrix 2: I = 30 minutes, G = 6 minutes
        matrix_30_6 = [
            (0, 0), (-1, 0),
            (1, 30), (5, 30), (30, 30),
            (31, 30), (35, 30), (36, 30),
            (37, 60), (60, 60), (61, 60), (66, 60), (67, 90)
        ]
        for dur, expected in matrix_30_6:
            actual = calculate_billable_minutes(dur, interval_minutes=30, grace_minutes=6)
            self.assertEqual(actual, expected, f"Failed for I=30, G=6, D={dur}: got {actual}, expected {expected}")

        # Zero grace period (G = 0)
        self.assertEqual(calculate_billable_minutes(30, interval_minutes=30, grace_minutes=0), 30)
        self.assertEqual(calculate_billable_minutes(31, interval_minutes=30, grace_minutes=0), 60)

        # Max billable hours cap
        b_min, b_hrs, cost = calculate_participant_cost(300, 80000, interval_minutes=60, grace_minutes=6, max_hours=3.0)
        self.assertEqual(b_min, 180)
        self.assertEqual(b_hrs, 3.0)
        self.assertEqual(cost, 240000.0)

        # Free table rate (0.0)
        b_min0, b_hrs0, cost0 = calculate_participant_cost(90, 0.0, interval_minutes=30, grace_minutes=0)
        self.assertEqual(b_min0, 90)
        self.assertEqual(cost0, 0.0)

    def test_phase4_and_5_session_lifecycle_game_change_and_endpoint_consistency(self):
        # Configure 60m interval, 6m grace, 60,000 Toman/hr rate
        self.client.put("/api/v1/settings", json={
            "game_service_hourly_price_per_person": 60000,
            "billing_interval_minutes": 60,
            "billing_grace_period_minutes": 6,
            "tax_enabled": False
        }, headers=self.admin_h)

        bg1 = self.client.post("/api/v1/boardgames", json={
            "name": "Catan", "persian_name": "کاتان", "category": "Strategy", "min_players": 2, "max_players": 4
        }, headers=self.admin_h).json()
        bg2 = self.client.post("/api/v1/boardgames", json={
            "name": "Splendor", "persian_name": "اسپلندور", "category": "Family", "min_players": 2, "max_players": 4
        }, headers=self.admin_h).json()

        # Set custom rate 90,000 on Table 1
        self.client.put("/api/v1/tables/1/hourly-rate", json={"custom_hourly_rate": 90000}, headers=self.admin_h)

        # Start session on Table 1 with 2 players
        sess = self.client.post("/api/v1/sessions", json={
            "table_id": 1, "boardgame_id": bg1["id"], "number_of_players": 2
        }, headers=self.stf_h).json()
        sid = sess["id"]

        # Add 3rd participant -> must inherit Table 1's custom rate 90,000 (Defect 10b regression)
        p3 = self.client.post(f"/api/v1/sessions/{sid}/participants", json={"player_name": "Player 3"}, headers=self.stf_h).json()
        self.assertEqual(p3["applied_hourly_rate"], 90000.0)

        # Backdate all 3 participants to 65 minutes ago (inside 60m + 6m grace -> 60 billable mins)
        db = SessionLocal()
        orig_join_times = {}
        for sp in db.query(SessionParticipant).filter(SessionParticipant.session_id == sid).all():
            sp.join_time = datetime.utcnow() - timedelta(minutes=65)
            orig_join_times[sp.id] = sp.join_time
        db.commit()
        db.close()

        # Change boardgame from Catan to Splendor -> must NOT reset participant entry times!
        r_chg = self.client.post(f"/api/v1/sessions/{sid}/change-game", json={"new_boardgame_id": bg2["id"]}, headers=self.stf_h)
        self.assertEqual(r_chg.status_code, 200)

        # Verify participant join times are untouched and all endpoints agree on 60 billable minutes (90,000 Toman each)
        parts = self.client.get(f"/api/v1/sessions/{sid}/participants", headers=self.stf_h).json()
        self.assertEqual(len(parts), 3)
        for p in parts:
            self.assertEqual(p["billable_minutes"], 60.0)
            self.assertEqual(p["game_fee"], 90000.0)

        vis_tables = self.client.get("/api/v1/tables/visual", headers=self.stf_h).json()
        t1_vis = [t for t in vis_tables if t["id"] == 1][0]
        self.assertEqual(t1_vis["participants"][0]["billable_minutes"], 60.0)
        self.assertEqual(t1_vis["participants"][0]["game_fee"], 90000.0)

        preview = self.client.get(f"/api/v1/sessions/{sid}/checkout-preview", headers=self.stf_h).json()
        self.assertEqual(preview["game_fee"], 270000.0)

        # Settle Player 3 early (partial checkout)
        r_settle_p3 = self.client.post(f"/api/v1/sessions/{sid}/participants/{p3['id']}/settle", json={"payment_method": "cash"}, headers=self.stf_h)
        self.assertEqual(r_settle_p3.status_code, 200)

        # Stop game on Table 1 -> remaining 2 players paused at 65m -> must still be 60 billable minutes (Defect 10c regression)
        r_stop = self.client.post(f"/api/v1/sessions/{sid}/stop-game", headers=self.stf_h)
        self.assertEqual(r_stop.status_code, 200)

        preview_after_stop = self.client.get(f"/api/v1/sessions/{sid}/checkout-preview", headers=self.stf_h).json()
        self.assertEqual(preview_after_stop["game_fee"], 180000.0)

        # Finalize table checkout for remaining 2 players
        r_final = self.client.post(f"/api/v1/sessions/{sid}/checkout", json={"payment_method": "card"}, headers=self.stf_h)
        self.assertEqual(r_final.status_code, 200)
        self.assertEqual(r_final.json()["final_amount"], 180000.0)

        # Verify guest entries counted in dashboard today_visits_count (3 players total)
        dash = self.client.get("/api/v1/reports/dashboard", headers=self.stf_h).json()
        self.assertEqual(dash["today_visits_count"], 3)

    # =========================================================================
    # PHASE 6 & 9: INVOICES, PAYMENTS, TAX, LOYALTY POINTS & TIERS
    # =========================================================================
    def test_phase6_and_9_financial_invariants_tax_loyalty_and_idempotency(self):
        # Enable 10% tax and 1% points award rate
        self.client.put("/api/v1/settings", json={
            "game_service_hourly_price_per_person": 100000,
            "billing_interval_minutes": 60,
            "billing_grace_period_minutes": 6,
            "tax_enabled": True,
            "tax_percent": 10.0,
            "points_award_rate": 1.0
        }, headers=self.admin_h)

        # Create Points-based Silver tier (min_points=1000, 10% discount) & Purchase-based DiamondVIP tier (20% discount)
        silver = self.client.post("/api/v1/customers/membership-levels", json={
            "name": "Silver", "persian_name": "نقره‌ای", "tier_type": "points",
            "min_points": 1000, "min_spend": 0, "discount_percent": 10.0, "display_order": 2, "is_active": True
        }, headers=self.admin_h).json()
        diamond = self.client.post("/api/v1/customers/membership-levels", json={
            "name": "DiamondVIP", "persian_name": "الماس", "tier_type": "purchase",
            "min_points": 0, "min_spend": 1000000, "discount_percent": 20.0, "display_order": 5, "is_active": True
        }, headers=self.admin_h).json()

        cust = self.client.post("/api/v1/customers", json={"name": "Reza", "phone": "09123334444"}, headers=self.stf_h).json()
        cid = cust["id"]

        # Cannot upgrade subscription to a points-based tier (Defect 15a regression)
        r_bad_up = self.client.post(f"/api/v1/customers/{cid}/upgrade-subscription", json={"level_id": silver["id"]}, headers=self.stf_h)
        self.assertEqual(r_bad_up.status_code, 400)

        # Upgrade to DiamondVIP (purchase tier, 20% discount)
        r_ok_up = self.client.post(f"/api/v1/customers/{cid}/upgrade-subscription", json={"level_id": diamond["id"]}, headers=self.stf_h)
        self.assertEqual(r_ok_up.status_code, 200)

        bg = self.client.post("/api/v1/boardgames", json={
            "name": "Risk", "persian_name": "ریسک", "category": "Strategy", "min_players": 2, "max_players": 6
        }, headers=self.admin_h).json()
        sess = self.client.post("/api/v1/sessions", json={
            "table_id": 2, "boardgame_id": bg["id"], "number_of_players": 2, "customer_id": cid
        }, headers=self.stf_h).json()
        sid = sess["id"]

        # Preview must show 20% discount ONLY on Reza's own 100,000 fee (= 20,000), NOT on guest's 100,000 fee (Defect 8 regression)
        prev = self.client.get(f"/api/v1/sessions/{sid}/checkout-preview", headers=self.stf_h).json()
        self.assertEqual(prev["game_fee"], 200000.0)
        self.assertEqual(prev["discount_amount"], 20000.0)
        self.assertEqual(prev["taxable_base"], 180000.0)
        self.assertEqual(prev["tax_amount"], 18000.0)
        self.assertEqual(prev["total_payable_with_tax"], 198000.0)

        # Complete checkout with tax enabled
        chk = self.client.post(f"/api/v1/sessions/{sid}/checkout", json={
            "payment_method": "card", "tax_enabled": True
        }, headers=self.stf_h)
        self.assertEqual(chk.status_code, 200)
        inv_data = chk.json()
        self.assertEqual(inv_data["subtotal"], 200000.0)
        self.assertEqual(inv_data["discount_amount"], 20000.0)
        self.assertEqual(inv_data["tax_amount"], 18000.0)
        self.assertEqual(inv_data["final_amount"], 198000.0)
        # Points must be calculated on taxable_base (180,000 * 1% = 1800), excluding tax! (Defect 9 regression)
        self.assertEqual(inv_data["points_earned"], 1800)

        # Repeated checkout attempt on already settled session must be rejected with 400 (idempotency)
        chk_retry = self.client.post(f"/api/v1/sessions/{sid}/checkout", json={"payment_method": "card"}, headers=self.stf_h)
        self.assertEqual(chk_retry.status_code, 400)

        # Customer must still hold DiamondVIP tier (not demoted to Silver!) and have 1800 points (Defect 12 regression)
        cust_after = self.client.get(f"/api/v1/customers/{cid}", headers=self.stf_h).json()
        self.assertEqual(cust_after["points"], 1800)
        self.assertEqual(cust_after["membership_level_id"], diamond["id"])

        # Changing settings (e.g., hourly rate to 200,000 and tax to 20%) must NOT alter historical finalized invoice
        self.client.put("/api/v1/settings", json={
            "game_service_hourly_price_per_person": 200000, "tax_percent": 20.0
        }, headers=self.admin_h)
        inv_hist = self.client.get(f"/api/v1/invoices/{inv_data['id']}", headers=self.stf_h).json()
        self.assertEqual(inv_hist["final_amount"], 198000.0)
        self.assertEqual(inv_hist["tax_amount"], 18000.0)

        # Operational revenue in dashboard & financial reports must exclude tax (180,000, not 198,000)
        dash = self.client.get("/api/v1/reports/dashboard", headers=self.admin_h).json()
        self.assertEqual(dash["today_revenue"], 180000.0)

    def test_phase6_non_boardgame_checkout_and_order_pay_idempotency(self):
        cust = self.client.post("/api/v1/customers", json={"name": "Mina", "phone": "09124445555"}, headers=self.stf_h).json()
        prod = self.client.post("/api/v1/products", json={
            "name": "Cake", "persian_name": "کیک", "category": "Food", "price": 120000, "is_available": True
        }, headers=self.admin_h).json()

        # Occupy Table 3 as Non-boardgame, add order, checkout with customer_id (Defect 7 regression)
        self.client.post("/api/v1/tables/3/occupy-non-boardgame", headers=self.stf_h)
        self.client.post("/api/v1/orders", json={
            "table_id": 3, "items": [{"product_id": prod["id"], "quantity": 1}]
        }, headers=self.stf_h)
        r_nbg = self.client.post("/api/v1/tables/3/checkout", json={
            "payment_method": "card", "customer_id": cust["id"]
        }, headers=self.stf_h)
        self.assertEqual(r_nbg.status_code, 200)
        self.assertEqual(r_nbg.json()["points_earned"], 1200)

        # Direct order pay idempotency & paid item edit protection (Defect 2 regression)
        ord2 = self.client.post("/api/v1/orders", json={
            "table_id": 4, "customer_id": cust["id"], "items": [{"product_id": prod["id"], "quantity": 1}]
        }, headers=self.stf_h).json()
        oid = ord2["id"]
        item_id = ord2["items"][0]["id"]

        r_pay1 = self.client.post(f"/api/v1/orders/{oid}/pay?payment_method=card", headers=self.stf_h)
        self.assertEqual(r_pay1.status_code, 200)
        r_pay2 = self.client.post(f"/api/v1/orders/{oid}/pay?payment_method=card", headers=self.stf_h)
        self.assertEqual(r_pay2.status_code, 400)

        # Cannot edit or delete an already paid order item
        self.assertEqual(self.client.put(f"/api/v1/orders/{oid}/items/{item_id}", json={"quantity": 5}, headers=self.stf_h).status_code, 400)
        self.assertEqual(self.client.delete(f"/api/v1/orders/{oid}/items/{item_id}", headers=self.stf_h).status_code, 400)

        # Financial report must NOT double-count standalone paid orders (120k + 120k = 240k, not 480k) (Defect 11 regression)
        fin = self.client.get("/api/v1/reports/financial", headers=self.admin_h).json()
        self.assertEqual(fin["daily_revenue_last_7_days"][-1]["revenue"], 240000.0)
        cust_ref = self.client.get(f"/api/v1/customers/{cust['id']}", headers=self.stf_h).json()
        self.assertEqual(cust_ref["total_spending"], 240000.0)

    # =========================================================================
    # PHASE 7: INVENTORY LIFECYCLE, CHEAPEST-BATCH-FIRST & ATOMIC RECIPES
    # =========================================================================
    def test_phase7_inventory_cheapest_batch_all_or_nothing_and_reversal(self):
        # Create two ingredients: Coffee Beans (g) and Milk (ml)
        beans = self.client.post("/api/v1/inventory/items", json={
            "name": "Coffee Beans", "category": "Raw", "unit": "g", "measurement_type": "weight",
            "initial_quantity": 0, "initial_unit_cost": 0, "critical_threshold": 50
        }, headers=self.admin_h).json()
        milk = self.client.post("/api/v1/inventory/items", json={
            "name": "Fresh Milk", "category": "Dairy", "unit": "ml", "measurement_type": "volume",
            "initial_quantity": 200, "initial_unit_cost": 50, "critical_threshold": 100
        }, headers=self.admin_h).json()

        # Verify initial_quantity=200 on Milk created an initial batch (Defect 13a regression)
        milk_batches = self.client.get(f"/api/v1/inventory/items/{milk['id']}/batches", headers=self.admin_h).json()
        self.assertEqual(len(milk_batches), 1)
        self.assertEqual(float(milk_batches[0]["remaining_quantity"]), 200.0)

        # Receive 2 batches of Coffee Beans: Batch A (expensive: 50g @ 1000/g) and Batch B (cheaper: 40g @ 600/g)
        rec_a = self.client.post("/api/v1/inventory/receipts", json={
            "supplier_name": "Supplier A",
            "lines": [{"item_id": beans["id"], "quantity": 50, "purchase_unit": "g", "total_cost": 50000}]
        }, headers=self.admin_h).json()
        rec_b = self.client.post("/api/v1/inventory/receipts", json={
            "supplier_name": "Supplier B",
            "lines": [{"item_id": beans["id"], "quantity": 40, "purchase_unit": "g", "total_cost": 24000}]
        }, headers=self.admin_h).json()

        # Create Product 1: Cappuccino (requires 25g beans + 100ml milk)
        capp = self.client.post("/api/v1/products", json={
            "name": "Cappuccino", "persian_name": "کاپوچینو", "category": "Coffee", "price": 95000, "is_available": True
        }, headers=self.admin_h).json()
        self.client.post("/api/v1/inventory/recipes", json={
            "product_id": capp["id"],
            "ingredients": [
                {"item_id": beans["id"], "quantity": 25, "waste_factor": 0},
                {"item_id": milk["id"], "quantity": 100, "waste_factor": 0}
            ]
        }, headers=self.admin_h)

        # Sell 2 Cappuccinos (needs 50g beans + 200ml milk)
        # Cheapest-batch-first must consume all 40g from Batch B (@600) + 10g from Batch A (@1000)!
        ord1 = self.client.post("/api/v1/orders", json={
            "table_id": 1, "items": [{"product_id": capp["id"], "quantity": 2}]
        }, headers=self.stf_h).json()
        self.client.post(f"/api/v1/orders/{ord1['id']}/pay?payment_method=card", headers=self.stf_h)

        beans_batches = self.client.get(f"/api/v1/inventory/items/{beans['id']}/batches", headers=self.admin_h).json()
        by_cost = {float(b["purchase_cost_per_unit"]): float(b["remaining_quantity"]) for b in beans_batches}
        self.assertEqual(by_cost[600.0], 0.0)   # Cheaper batch exhausted first
        self.assertEqual(by_cost[1000.0], 40.0) # 10g taken from expensive batch

        # Deleting a receipt whose batch was consumed must be blocked with 400 (Defect 13b regression)
        r_del_rec = self.client.delete(f"/api/v1/inventory/receipts/{rec_b['id']}", headers=self.admin_h)
        self.assertEqual(r_del_rec.status_code, 400)

        # Now Milk has 0ml left, Beans has 40g left.
        # If we sell 1 more Cappuccino (requires 25g beans + 100ml milk), Milk is insufficient!
        # All-or-nothing rule: ZERO beans must be deducted for that Cappuccino, and a discrepancy must be logged!
        ord2 = self.client.post("/api/v1/orders", json={
            "table_id": 1, "items": [{"product_id": capp["id"], "quantity": 1}]
        }, headers=self.stf_h).json()
        self.client.post(f"/api/v1/orders/{ord2['id']}/pay?payment_method=card", headers=self.stf_h)

        beans_after = self.client.get(f"/api/v1/inventory/items/{beans['id']}", headers=self.admin_h).json()
        self.assertEqual(float(beans_after["current_quantity"]), 40.0)  # Unchanged!

        db = SessionLocal()
        discs = db.query(InventoryDiscrepancy).all()
        db.close()
        self.assertGreaterEqual(len(discs), 1)

        # Voiding the first invoice must restore 50g beans and 200ml milk to their exact batches!
        invs = self.client.get("/api/v1/invoices", headers=self.admin_h).json()
        first_inv_id = [i["id"] for i in invs if f"INV-ORD-{ord1['id']}-" in i["invoice_number"]][0]
        r_void = self.client.post(f"/api/v1/invoices/{first_inv_id}/void", json={"reason": "Customer cancelled"}, headers=self.admin_h)
        self.assertEqual(r_void.status_code, 200)

        beans_restored = self.client.get(f"/api/v1/inventory/items/{beans['id']}", headers=self.admin_h).json()
        milk_restored = self.client.get(f"/api/v1/inventory/items/{milk['id']}", headers=self.admin_h).json()
        self.assertEqual(float(beans_restored["current_quantity"]), 90.0)
        self.assertEqual(float(milk_restored["current_quantity"]), 200.0)

    # =========================================================================
    # PHASE 8: CAFE ORDERS & KITCHEN PRINTING DIFFERENTIAL DISPATCH
    # =========================================================================
    def test_phase8_kitchen_differential_dispatch_and_printer_failure(self):
        prod = self.client.post("/api/v1/products", json={
            "name": "Pizza", "persian_name": "پیتزا", "category": "Food", "price": 250000, "is_available": True
        }, headers=self.admin_h).json()
        ord_res = self.client.post("/api/v1/orders", json={
            "table_id": 1, "items": [{"product_id": prod["id"], "quantity": 2}]
        }, headers=self.stf_h).json()
        oid = ord_res["id"]

        # 1st diff & dispatch: 2 Pizzas -> +2 added
        diff1 = self.client.post("/api/v1/kitchen-tickets/diff", json={
            "table_id": 1, "order_id": oid,
            "current_items": [{"title": "پیتزا", "quantity": 2, "product_id": prod["id"]}]
        }, headers=self.stf_h).json()
        self.assertTrue(diff1["has_changes"])
        self.assertEqual(diff1["diffs"][0]["change_type"], "added")
        self.assertEqual(diff1["diffs"][0]["delta"], 2)

        d1 = self.client.post("/api/v1/kitchen-tickets/dispatch", json={
            "table_id": 1, "order_id": oid,
            "current_items": [{"title": "پیتزا", "quantity": 2, "product_id": prod["id"]}]
        }, headers=self.stf_h)
        self.assertEqual(d1.status_code, 200)

        # 2nd diff & dispatch with identical items -> has_changes = False, dispatch returns 400 (no duplicate print)
        diff2 = self.client.post("/api/v1/kitchen-tickets/diff", json={
            "table_id": 1, "order_id": oid,
            "current_items": [{"title": "پیتزا", "quantity": 2, "product_id": prod["id"]}]
        }, headers=self.stf_h).json()
        self.assertFalse(diff2["has_changes"])
        d2 = self.client.post("/api/v1/kitchen-tickets/dispatch", json={
            "table_id": 1, "order_id": oid,
            "current_items": [{"title": "پیتزا", "quantity": 2, "product_id": prod["id"]}]
        }, headers=self.stf_h)
        self.assertEqual(d2.status_code, 400)

        # 3rd diff & dispatch after increasing Pizza to 3 -> delta = +1 (increased)
        diff3 = self.client.post("/api/v1/kitchen-tickets/diff", json={
            "table_id": 1, "order_id": oid,
            "current_items": [{"title": "پیتزا", "quantity": 3, "product_id": prod["id"]}]
        }, headers=self.stf_h).json()
        self.assertTrue(diff3["has_changes"])
        self.assertEqual(diff3["diffs"][0]["change_type"], "increased")
        self.assertEqual(diff3["diffs"][0]["delta"], 1)
        d3 = self.client.post("/api/v1/kitchen-tickets/dispatch", json={
            "table_id": 1, "order_id": oid,
            "current_items": [{"title": "پیتزا", "quantity": 3, "product_id": prod["id"]}]
        }, headers=self.stf_h)
        self.assertEqual(d3.status_code, 200)

        # Configure unreachable network printer and verify dispatch preserves explicit failed status
        self.client.post("/api/v1/printers", json={
            "name": "Kitchen Unreachable", "ip_address": "127.0.0.1", "port": 59999,
            "connection_type": "network", "paper_width": "80mm", "is_active": True, "is_kitchen_selected": True
        }, headers=self.admin_h)
        d4 = self.client.post("/api/v1/kitchen-tickets/dispatch", json={
            "table_id": 1, "order_id": oid,
            "current_items": [{"title": "پیتزا", "quantity": 4, "product_id": prod["id"]}]
        }, headers=self.stf_h).json()
        self.assertEqual(d4["printers_failed"], 1)
        self.assertEqual(d4["printers_succeeded"], 0)

    # =========================================================================
    # PHASE 10, 11, 12 & 13: RESERVATIONS, TABLE GROUPS, SETTINGS & JALALI
    # =========================================================================
    def test_phase10_reservations_table_groups_and_custom_names(self):
        bg = self.client.post("/api/v1/boardgames", json={
            "name": " Brass", "persian_name": "برس", "category": "Strategy",
            "min_players": 2, "max_players": 4, "total_copies": 1
        }, headers=self.admin_h).json()

        # Create reservation with timezone-aware ISO strings spanning now (Defect 16 regression)
        now_tz = datetime.now(timezone.utc)
        r_res = self.client.post("/api/v1/reservations", json={
            "customer_name": "Nima", "customer_phone": "09126667788",
            "table_id": 5, "boardgame_id": bg["id"], "number_of_people": 4,
            "reservation_date": now_tz.strftime("%Y-%m-%d"),
            "start_time": (now_tz - timedelta(minutes=15)).isoformat(),
            "end_time": (now_tz + timedelta(minutes=90)).isoformat()
        }, headers=self.stf_h)
        self.assertEqual(r_res.status_code, 200)
        res_id = r_res.json()["id"]

        # Conflicting table reservation must be rejected with 400
        r_conf_tbl = self.client.post("/api/v1/reservations", json={
            "customer_name": "Other", "customer_phone": "09126660000",
            "table_id": 5, "number_of_people": 2,
            "reservation_date": now_tz.strftime("%Y-%m-%d"),
            "start_time": now_tz.isoformat(),
            "end_time": (now_tz + timedelta(minutes=60)).isoformat()
        }, headers=self.stf_h)
        self.assertEqual(r_conf_tbl.status_code, 400)

        # Conflicting physical boardgame copy reservation on another table must be rejected with 400
        r_conf_bg = self.client.post("/api/v1/reservations", json={
            "customer_name": "Other2", "customer_phone": "09126661111",
            "table_id": 6, "boardgame_id": bg["id"], "number_of_people": 2,
            "reservation_date": now_tz.strftime("%Y-%m-%d"),
            "start_time": now_tz.isoformat(),
            "end_time": (now_tz + timedelta(minutes=60)).isoformat()
        }, headers=self.stf_h)
        self.assertEqual(r_conf_bg.status_code, 400)

        # Partial update setting end_time earlier than existing start_time must be rejected (Defect 16b regression)
        r_bad_upd = self.client.put(f"/api/v1/reservations/{res_id}", json={
            "end_time": (now_tz - timedelta(minutes=45)).isoformat()
        }, headers=self.stf_h)
        self.assertEqual(r_bad_upd.status_code, 400)

        # Table group creation, assignment, self-reassignment block (Defect 18 regression), and safe deletion
        grp = self.client.post("/api/v1/table-groups", json={"name": "VIP Hall", "display_order": 1}, headers=self.admin_h).json()
        gid = grp["id"]
        self.client.put("/api/v1/tables/5", json={"name": "Royal VIP", "group_id": gid}, headers=self.admin_h)

        # Self-reassignment on delete must fail with 400
        r_self_del = self.client.delete(f"/api/v1/table-groups/{gid}?reassign_to_id={gid}", headers=self.admin_h)
        self.assertEqual(r_self_del.status_code, 400)

        # Deleting group without reassign_to_id unassigns Table 5 without deleting Table 5 or its reservation
        r_ok_del = self.client.delete(f"/api/v1/table-groups/{gid}", headers=self.admin_h)
        self.assertEqual(r_ok_del.status_code, 200)
        t5 = [t for t in self.client.get("/api/v1/tables", headers=self.stf_h).json() if t["id"] == 5][0]
        self.assertEqual(t5["name"], "Royal VIP")
        self.assertIsNone(t5["group_id"])

    def test_phase11_and_12_settings_validation_and_jalali_calendar(self):
        # Negative hourly rate or 0 billing interval rejected with 422 (Defect 17 regression)
        self.assertEqual(
            self.client.put("/api/v1/settings", json={"game_service_hourly_price_per_person": -100}, headers=self.admin_h).status_code,
            422
        )
        self.assertEqual(
            self.client.put("/api/v1/settings", json={"billing_interval_minutes": 0}, headers=self.admin_h).status_code,
            422
        )
        self.assertEqual(
            self.client.put("/api/v1/settings", json={"boardgame_team_cafe_share_rate": 1.5}, headers=self.admin_h).status_code,
            422
        )

        # Jalali <-> Gregorian Nowruz & Leap Year boundary checks
        # 1403 is a leap year (Esfand has 30 days: 1403-12-30 -> 2025-03-20; 1404-01-01 -> 2025-03-21)
        self.assertEqual(jalali_to_gregorian(1403, 12, 30), (2025, 3, 20))
        self.assertEqual(jalali_to_gregorian(1404, 1, 1), (2025, 3, 21))
        self.assertEqual(gregorian_to_jalali(2025, 3, 20), (1403, 12, 30))
        self.assertEqual(gregorian_to_jalali(2025, 3, 21), (1404, 1, 1))



    def test_phase13_per_player_invoice_edit_and_print_e2e(self):
        # 1. Update settings with member & non-member hourly rates and discount
        r_set = self.client.put("/api/v1/settings", headers=self.admin_h, json={
            "member_hourly_rate": 70000,
            "non_member_hourly_rate": 80000,
            "membership_discount_percent": 10
        })
        self.assertEqual(r_set.status_code, 200, r_set.text)
        s_data = r_set.json()
        self.assertEqual(s_data["member_hourly_rate"], 70000.0)
        self.assertEqual(s_data["non_member_hourly_rate"], 80000.0)
        self.assertEqual(s_data["membership_discount_percent"], 10.0)

        # 2. Create a boardgame and a club customer, then start a session on Table 1 and settle it
        r_bg = self.client.post("/api/v1/boardgames", headers=self.admin_h, json={
            "name": "Catan", "persian_name": "کاتان", "category": "Strategy",
            "min_players": 2, "max_players": 4, "average_playtime": 60,
            "difficulty": "Medium", "total_copies": 2
        })
        self.assertEqual(r_bg.status_code, 200, r_bg.text)
        bg_id = r_bg.json()["id"]

        r_cust = self.client.post("/api/v1/customers", headers=self.stf_h, json={
            "name": "علی رضایی", "phone": "09120000001", "is_club_member": True
        })
        self.assertEqual(r_cust.status_code, 200, r_cust.text)
        c_id = r_cust.json()["id"]

        r_tbls = self.client.get("/api/v1/tables", headers=self.stf_h)
        t1_id = r_tbls.json()[0]["id"]

        r_start = self.client.post("/api/v1/sessions", headers=self.stf_h, json={
            "table_id": t1_id,
            "boardgame_id": bg_id,
            "number_of_players": 2,
            "customer_ids": [c_id]
        })
        self.assertEqual(r_start.status_code, 200, r_start.text)
        sess_id = r_start.json()["id"]

        r_co = self.client.post(f"/api/v1/sessions/{sess_id}/checkout", headers=self.stf_h, json={
            "payment_method": "card",
            "discount_amount": 0
        })
        self.assertEqual(r_co.status_code, 200, r_co.text)

        r_invs = self.client.get("/api/v1/invoices", headers=self.admin_h)
        self.assertEqual(r_invs.status_code, 200)
        inv_id = r_invs.json()[0]["id"]

        # 3. Call PUT /api/v1/invoices/{inv_id} with per-player array (member + non_member, integer & decimal durations)
        r_upd = self.client.put(f"/api/v1/invoices/{inv_id}", headers=self.admin_h, json={
            "discount_amount": 0,
            "payment_method": "card",
            "players": [
                {
                    "name": "علی (عضو)",
                    "membershipStatus": "member",
                    "membershipId": "09120000001",
                    "duration": 90,
                    "durationUnit": "minutes",
                    "hourlyRate": 70000,
                    "discountType": "percent",
                    "discount": 10
                },
                {
                    "name": "رضا (مهمان)",
                    "membershipStatus": "non_member",
                    "membershipId": "",
                    "duration": 2,
                    "durationUnit": "hours",
                    "hourlyRate": 80000,
                    "discountType": "percent",
                    "discount": 0
                },
                {
                    "name": "سارا (عضو)",
                    "membershipStatus": "member",
                    "membershipId": "M-103",
                    "duration": 60,
                    "durationUnit": "minutes",
                    "hourlyRate": 70000,
                    "discountType": "fixed",
                    "discount": 5000
                }
            ]
        })
        self.assertEqual(r_upd.status_code, 200, r_upd.text)
        upd_data = r_upd.json()
        # 94,500 + 160,000 + 65,000 = 319,500
        self.assertEqual(upd_data["game_service_fee"], 319500.0)
        self.assertEqual(len(upd_data["players"]), 3)
        self.assertEqual(upd_data["players"][0]["finalAmount"], 94500.0)
        self.assertEqual(upd_data["players"][1]["finalAmount"], 160000.0)
        self.assertEqual(upd_data["players"][2]["finalAmount"], 65000.0)

        # 4. Verify print HTML endpoint renders "ورودی بردگیم" and player sub-table
        r_pr = self.client.get(f"/api/v1/invoices/{inv_id}/print", headers=self.stf_h)
        self.assertEqual(r_pr.status_code, 200)
        self.assertIn("ورودی بردگیم", r_pr.text)
        self.assertIn("علی (عضو)", r_pr.text)
        self.assertIn("رضا (مهمان)", r_pr.text)


if __name__ == "__main__":
    unittest.main()
