"""
Comprehensive tests for the Basic HTML POS (`/pos`) interface:
- ES5-only JavaScript & RTL HTML compatibility for Android Lollipop (<= 5.0)
- Category-first item selection UI & search
- Authentication, login rate limiting, HttpOnly cookie + CSRF protection
- Strict RBAC (`سالن دار` blocked from cancel/delete/transfer AND decrementing item qty)
- Batch order submission, repeated-item merging, single consolidated kitchen receipt,
  printer error non-rollback + retry, and idempotency key deduplication
- Full settlement ONLY (rejects partial/early/split/staff-account settlement)
- Paused game resumption (`ادامه بازی`) preserving existing session + Normal Cafe Mode blocking
- Premature cancellation prevention (polling guard & XHR timeout/error state preservation)
- Port 3000 Docker/Windows LAN deployment configuration checks
"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from tests._orm_compat import install_compat
install_compat()

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.models  # noqa: F401
from app.api.deps import get_db
from app.api.v1 import pos_html
from app.core.security import get_password_hash
from app.models.boardgame import Boardgame
from app.models.customer import Customer
from app.models.invoice import Invoice, Payment
from app.models.order import Order, OrderItem, Product
from app.models.payment_method import PaymentMethod
from app.models.printer import KitchenPrinter
from app.models.session import GameSession
from app.models.setting import AppSetting
from app.models.table import CafeTable, TableGroup
from app.models.user import User
from app.services.license_service import is_path_license_exempt


class TestPosBasicHtml(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.engine = create_engine(
            f"sqlite:///{self._tmp.name}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        with pos_html._RATE_LOCK:
            pos_html._FAILED_LOGINS.clear()
        with pos_html._IDEM_LOCK:
            pos_html._IDEM_CACHE.clear()

        self.db = self.SessionLocal()
        self._seed_data()

        self.app = FastAPI()
        self.app.include_router(pos_html.router, prefix="/pos")

        def _override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        self.app.dependency_overrides[get_db] = _override_get_db
        self.client = TestClient(self.app)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        try:
            os.unlink(self._tmp.name)
        except OSError:
            pass

    def _seed_data(self):
        pw_hash = get_password_hash("Pass1234!")
        self.salon_user = User(
            username="salon_u",
            email="salon@t.local",
            full_name="سالن‌دار تست",
            role="salon",
            is_active=True,
            hashed_password=pw_hash,
        )
        self.staff_user = User(
            username="staff_u",
            email="staff@t.local",
            full_name="صندوق‌دار تست",
            role="staff",
            is_active=True,
            hashed_password=pw_hash,
        )
        self.manager_user = User(
            username="mgr_u",
            email="mgr@t.local",
            full_name="مدیر کافه",
            role="manager",
            is_active=True,
            hashed_password=pw_hash,
        )
        self.db.add_all([self.salon_user, self.staff_user, self.manager_user])

        self.group = TableGroup(name="سالن اصلی", display_order=1)
        self.db.add(self.group)
        self.db.flush()

        self.t1 = CafeTable(table_number=1, name="میز ۱", capacity=4, group_id=self.group.id, is_active=True)
        self.t2 = CafeTable(table_number=2, name="میز ۲", capacity=4, group_id=self.group.id, is_active=True)
        self.t3 = CafeTable(table_number=3, name="میز ۳", capacity=6, group_id=self.group.id, is_active=True)
        self.db.add_all([self.t1, self.t2, self.t3])

        self.game = Boardgame(
            name="Catan",
            persian_name="کاتان",
            qr_code_identifier="CATAN-01",
            hourly_rate=50000.0,
            is_active=True,
            total_copies=2,
            available_copies=2,
        )
        self.db.add(self.game)

        self.prod_coffee = Product(
            name="Americano",
            persian_name="آمریکانو",
            category="نوشیدنی گرم",
            price=85000.0,
            is_available=True,
        )
        self.prod_cake = Product(
            name="Cheesecake",
            persian_name="چیزکیک",
            category="کیک و دسر",
            price=120000.0,
            is_available=True,
        )
        self.prod_hidden = Product(
            name="OldTea",
            persian_name="چای غیرفعال",
            category="نوشیدنی غیرفعال",
            price=30000.0,
            is_available=False,
        )
        self.db.add_all([self.prod_coffee, self.prod_cake, self.prod_hidden])

        self.customer = Customer(name="علی رضایی", phone="09121112233", is_active=True)
        self.db.add(self.customer)

        self.pm_card = PaymentMethod(code="card", name="کارتخوان", is_active=True, display_order=1)
        self.pm_cash = PaymentMethod(code="cash", name="نقدی", is_active=True, display_order=2)
        self.db.add_all([self.pm_card, self.pm_cash])

        self.printer = KitchenPrinter(
            name="پرینتر فیش",
            printer_type="thermal",
            connection_type="network",
            ip_address="127.0.0.1",
            port=9100,
            is_active=True,
            is_invoice_selected=True,
        )
        self.db.add(self.printer)
        self.db.commit()

    def _login(self, username: str, password: str = "Pass1234!"):
        c = TestClient(self.app)
        res = c.post("/pos/auth/login", json={"username": username, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        csrf = c.cookies.get("pos_csrf") or res.json().get("csrf_token") or ""
        return c, csrf

    def test_01_pos_html_is_rtl_es5_only_category_batch_and_no_partial_settlement(self):
        res = self.client.get("/pos")
        self.assertEqual(res.status_code, 200)
        body = res.text
        self.assertIn('dir="rtl"', body)
        self.assertIn("میزهای تسویه نشده", body)
        self.assertIn("selectCategory", body)
        self.assertIn("بازگشت به دسته‌بندی‌ها", body)
        self.assertIn("itemSearchInput", body)
        self.assertIn("ارسال به سرور", body)
        self.assertIn("ادامه بازی", body)
        self.assertIn("isUserInteracting", body)
        self.assertIn("xhr.timeout", body)
        # Responsive Lollipop-safe grid cards (no CSS Grid) + safe Persian text wrapping
        self.assertIn(".pos-grid", body)
        self.assertIn(".cat-card, .item-card", body)
        self.assertIn(".menu-scroll", body)
        self.assertIn(".cart-bar", body)
        self.assertIn('id="cartBar"', body)
        self.assertIn("buildMenuBodyHtml", body)
        self.assertIn("renderMenuBody", body)
        self.assertIn('title="بازگشت به دسته‌بندی‌ها"', body)
        self.assertIn("display: inline-block;", body)
        self.assertIn("vertical-align: top;", body)
        self.assertIn("width: 48%;", body)
        self.assertIn("@media (min-width: 600px)", body)
        self.assertIn("word-wrap: break-word;", body)
        self.assertIn("overflow-wrap: break-word;", body)
        self.assertNotIn("display: grid", body)
        self.assertNotIn("http://", body)
        self.assertNotIn("https://", body)
        self.assertNotIn("حساب پرسنلی", body)
        self.assertNotIn("payment_allocations", body)
        self.assertNotIn("stepSettleQty", body)
        self.assertNotIn("selected_order_item_quantities", body)

        m = re.search(r"<script[^>]*>(.*?)</script>", body, re.S | re.I)
        self.assertIsNotNone(m, "Script block missing in /pos HTML")
        js = m.group(1)
        js_no_strings = re.sub(r"'[^'\\]*(?:\\.[^'\\]*)*'|\"[^\"\\]*(?:\\.[^\"\\]*)*\"", "''", js)
        for pat, label in [
            (r"\bconst\s+", "const"),
            (r"\blet\s+", "let"),
            (r"=>", "arrow function"),
            (r"`", "template literal"),
            (r"\bfetch\s*\(", "fetch()"),
            (r"\bPromise\b", "Promise"),
            (r"\basync\s+function", "async function"),
            (r"\bawait\s+", "await"),
            (r"\bclass\s+\w+", "class"),
            (r"\.\.\.", "spread/rest"),
        ]:
            self.assertIsNone(re.search(pat, js_no_strings), f"Forbidden ES6+ token found: {label}")

    def test_02_category_filtering_and_auth_csrf_rate_limit(self):
        # Unauthenticated API call -> 401
        self.assertEqual(self.client.get("/pos/api/state").status_code, 401)

        c, csrf = self._login("salon_u")
        r_ok = c.get("/pos/api/state")
        self.assertEqual(r_ok.status_code, 200)
        data = r_ok.json()
        self.assertEqual(data["user"]["role"], "salon")
        self.assertFalse(data["user"]["can_cancel_or_transfer"])
        self.assertFalse(data["user"]["can_decrement_or_delete"])
        # Active categories only (inactive product's category must not appear)
        self.assertIn("نوشیدنی گرم", data["categories"])
        self.assertIn("کیک و دسر", data["categories"])
        self.assertNotIn("نوشیدنی غیرفعال", data["categories"])
        prod_ids = [p["id"] for p in data["products"]]
        self.assertIn(self.prod_coffee.id, prod_ids)
        self.assertIn(self.prod_cake.id, prod_ids)
        self.assertNotIn(self.prod_hidden.id, prod_ids)

        # Cookie-based POST without CSRF -> 403
        self.assertEqual(c.post(f"/pos/api/tables/{self.t1.id}/occupy").status_code, 403)

        # Cookie-based POST with valid CSRF -> 200
        self.assertEqual(
            c.post(f"/pos/api/tables/{self.t1.id}/occupy", headers={"X-CSRF-Token": csrf}).status_code,
            200,
        )

        # Rate limiting after _RATE_MAX_ATTEMPTS failed logins
        c2 = TestClient(self.app)
        for _ in range(pos_html._RATE_MAX_ATTEMPTS):
            self.assertEqual(c2.post("/pos/auth/login", json={"username": "salon_u", "password": "wrong"}).status_code, 401)
        self.assertEqual(c2.post("/pos/auth/login", json={"username": "salon_u", "password": "Pass1234!"}).status_code, 429)

    def test_03_salon_user_blocked_from_decrement_delete_cancel_and_transfer(self):
        c_staff, csrf_staff = self._login("staff_u")
        self.assertEqual(c_staff.post(f"/pos/api/tables/{self.t1.id}/occupy", headers={"X-CSRF-Token": csrf_staff}).status_code, 200)

        # Batch submit 2 Americanos
        r_sub = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/submit-order",
            json={"new_items": [{"product_id": self.prod_coffee.id, "quantity": 2, "notes": "کم‌شکر"}], "qty_updates": []},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_sub.status_code, 200, r_sub.text)
        detail = c_staff.get(f"/pos/api/tables/{self.t1.id}").json()
        item_id = detail["preview"]["orders_items"][0]["id"]
        order_id = detail["preview"]["orders_items"][0]["order_id"]

        # سالن دار login
        c_salon, csrf_salon = self._login("salon_u")

        # سالن دار CAN increment (2 -> 3)
        r_inc = c_salon.post(
            f"/pos/api/tables/{self.t1.id}/submit-order",
            json={"new_items": [], "qty_updates": [{"order_id": order_id, "item_id": item_id, "quantity": 3}]},
            headers={"X-CSRF-Token": csrf_salon},
        )
        self.assertEqual(r_inc.status_code, 200, r_inc.text)

        # سالن دار CANNOT decrement (3 -> 2) or delete (3 -> 0) via batch submit
        r_dec = c_salon.post(
            f"/pos/api/tables/{self.t1.id}/submit-order",
            json={"new_items": [], "qty_updates": [{"order_id": order_id, "item_id": item_id, "quantity": 2}]},
            headers={"X-CSRF-Token": csrf_salon},
        )
        self.assertEqual(r_dec.status_code, 403)

        r_zero = c_salon.post(
            f"/pos/api/tables/{self.t1.id}/submit-order",
            json={"new_items": [], "qty_updates": [{"order_id": order_id, "item_id": item_id, "quantity": 0}]},
            headers={"X-CSRF-Token": csrf_salon},
        )
        self.assertEqual(r_zero.status_code, 403)

        # Direct DELETE item -> 403
        self.assertEqual(
            c_salon.delete(f"/pos/api/orders/{order_id}/items/{item_id}", headers={"X-CSRF-Token": csrf_salon}).status_code,
            403,
        )
        # Direct transfer -> 403
        self.assertEqual(
            c_salon.post(
                f"/pos/api/tables/{self.t1.id}/transfer",
                json={"target_table_id": self.t2.id, "notify_kitchen": False},
                headers={"X-CSRF-Token": csrf_salon},
            ).status_code,
            403,
        )
        # Direct cancel -> 403
        self.assertEqual(
            c_salon.post(
                f"/pos/api/tables/{self.t1.id}/cancel",
                json={"notify_kitchen": False},
                headers={"X-CSRF-Token": csrf_salon},
            ).status_code,
            403,
        )

        # Verify quantity is still 3 and table still Non-boardgame
        db_check = self.SessionLocal()
        try:
            self.assertEqual(db_check.query(OrderItem).filter(OrderItem.id == item_id).first().quantity, 3)
            self.assertEqual(db_check.query(CafeTable).filter(CafeTable.id == self.t1.id).first().status, "Non-boardgame")
        finally:
            db_check.close()

    def test_04_batch_order_merging_single_kitchen_receipt_retry_and_full_only_settle(self):
        c_staff, csrf_staff = self._login("staff_u")
        self.assertEqual(c_staff.post(f"/pos/api/tables/{self.t1.id}/occupy", headers={"X-CSRF-Token": csrf_staff}).status_code, 200)

        # 1. Batch submit: 2 Americano (no note) + 1 Americano (no note) + 1 Americano (note="بدون یخ")
        #    -> must merge into 2 lines (qty=3 no note, qty=1 "بدون یخ") and dispatch ONE kitchen receipt!
        with patch("app.api.v1.pos_html._dispatch_consolidated_kitchen", return_value={"dispatched": True, "error": None}) as mock_kd:
            idem_batch = "batch-idem-1"
            payload_batch = {
                "new_items": [
                    {"product_id": self.prod_coffee.id, "quantity": 2, "notes": None},
                    {"product_id": self.prod_coffee.id, "quantity": 1, "notes": ""},
                    {"product_id": self.prod_coffee.id, "quantity": 1, "notes": "بدون یخ"},
                ],
                "qty_updates": [],
            }
            r1 = c_staff.post(
                f"/pos/api/tables/{self.t1.id}/submit-order",
                json=payload_batch,
                headers={"X-CSRF-Token": csrf_staff, "X-Idempotency-Key": idem_batch},
            )
            self.assertEqual(r1.status_code, 200, r1.text)
            self.assertTrue(r1.json()["kitchen_dispatched"])
            self.assertEqual(mock_kd.call_count, 1)

            # Retry with same X-Idempotency-Key -> no duplicate order items or kitchen receipt!
            r_dup = c_staff.post(
                f"/pos/api/tables/{self.t1.id}/submit-order",
                json=payload_batch,
                headers={"X-CSRF-Token": csrf_staff, "X-Idempotency-Key": idem_batch},
            )
            self.assertEqual(r_dup.status_code, 200)
            self.assertEqual(mock_kd.call_count, 1)

        db_check = self.SessionLocal()
        try:
            items = db_check.query(OrderItem).all()
            self.assertEqual(len(items), 2)
            qtys = sorted([it.quantity for it in items])
            self.assertEqual(qtys, [1, 3])
        finally:
            db_check.close()

        # 2. Kitchen print failure on second batch -> order MUST remain committed and retryable!
        with patch("app.api.v1.pos_html._dispatch_consolidated_kitchen", return_value={"dispatched": False, "error": "چاپگر قطع است"}):
            r_fail_print = c_staff.post(
                f"/pos/api/tables/{self.t1.id}/submit-order",
                json={"new_items": [{"product_id": self.prod_cake.id, "quantity": 1}], "qty_updates": []},
                headers={"X-CSRF-Token": csrf_staff, "X-Idempotency-Key": "batch-idem-2"},
            )
            self.assertEqual(r_fail_print.status_code, 200)
            self.assertFalse(r_fail_print.json()["kitchen_dispatched"])
            self.assertTrue(r_fail_print.json()["retry_available"])

        with patch("app.api.v1.pos_html._dispatch_consolidated_kitchen", return_value={"dispatched": True, "error": None}) as mock_retry:
            r_retry = c_staff.post(
                f"/pos/api/tables/{self.t1.id}/retry-kitchen-print",
                json={},
                headers={"X-CSRF-Token": csrf_staff},
            )
            self.assertEqual(r_retry.status_code, 200)
            self.assertTrue(r_retry.json()["kitchen_dispatched"])
            self.assertEqual(mock_retry.call_count, 1)

        # 3. Assign customer
        self.assertEqual(
            c_staff.post(
                f"/pos/api/tables/{self.t1.id}/customer",
                json={"customer_id": self.customer.id},
                headers={"X-CSRF-Token": csrf_staff},
            ).status_code,
            200,
        )

        # 4. Reject partial settlement, early settlement, split payment, and staff account
        for bad_payload in [
            {"payment_method": "card", "selected_order_item_quantities": {"1": 1}},
            {"payment_method": "card", "selected_participant_ids": [1]},
            {"payment_method": "card", "is_early_settlement": True},
            {"payment_method": "card", "payment_allocations": [{"payment_method": "card", "amount": 1000}]},
            {"payment_method": "card", "staff_employee_id": 1},
            {"payment_method": "staff_account"},
            {"payment_method": "multi"},
        ]:
            r_bad = c_staff.post(
                f"/pos/api/tables/{self.t1.id}/settle",
                json=bad_payload,
                headers={"X-CSRF-Token": csrf_staff},
            )
            self.assertEqual(r_bad.status_code, 400, f"Should reject {bad_payload}: {r_bad.text}")

        # 5. Full single-method settlement -> creates shared Invoice + Payment
        r_settle = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/settle",
            json={"payment_method": "card"},
            headers={"X-CSRF-Token": csrf_staff, "X-Idempotency-Key": "idem-settle-1"},
        )
        self.assertEqual(r_settle.status_code, 200, r_settle.text)

        db_check2 = self.SessionLocal()
        try:
            invs = db_check2.query(Invoice).all()
            self.assertEqual(len(invs), 1)
            self.assertEqual(invs[0].customer_id, self.customer.id)
            pays = db_check2.query(Payment).filter(Payment.invoice_id == invs[0].id).all()
            self.assertEqual(len(pays), 1)
            self.assertEqual(pays[0].payment_method, "card")
            self.assertEqual(db_check2.query(CafeTable).filter(CafeTable.id == self.t1.id).first().status, "Available")
        finally:
            db_check2.close()

    def test_05_pause_and_resume_same_game_session_and_normal_cafe_mode(self):
        c_staff, csrf_staff = self._login("staff_u")

        # Start game on table 2
        r_sg = c_staff.post(
            f"/pos/api/tables/{self.t2.id}/start-game",
            json={"boardgame_id": self.game.id, "number_of_players": 3},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_sg.status_code, 200, r_sg.text)
        sess_id = r_sg.json()["session_id"]

        d1 = c_staff.get(f"/pos/api/tables/{self.t2.id}").json()
        self.assertFalse(d1["is_game_stopped"])
        self.assertEqual(d1["current_session_id"], sess_id)

        # Stop/pause game
        r_stop = c_staff.post(f"/pos/api/tables/{self.t2.id}/stop-game", headers={"X-CSRF-Token": csrf_staff})
        self.assertEqual(r_stop.status_code, 200, r_stop.text)

        d2 = c_staff.get(f"/pos/api/tables/{self.t2.id}").json()
        self.assertTrue(d2["is_game_stopped"])
        self.assertEqual(d2["current_session_id"], sess_id)

        # Resume paused game -> MUST keep the exact same session_id (no new session)
        r_res = c_staff.post(f"/pos/api/tables/{self.t2.id}/resume-game", headers={"X-CSRF-Token": csrf_staff})
        self.assertEqual(r_res.status_code, 200, r_res.text)

        d3 = c_staff.get(f"/pos/api/tables/{self.t2.id}").json()
        self.assertFalse(d3["is_game_stopped"])
        self.assertEqual(d3["current_session_id"], sess_id)

        db_check = self.SessionLocal()
        try:
            self.assertEqual(db_check.query(GameSession).count(), 1)
        finally:
            db_check.close()

        # Normal Cafe Mode blocks start-game, stop-game, resume-game
        self.db.add(AppSetting(key="normal_cafe_mode", value="true"))
        self.db.commit()
        self.assertTrue(c_staff.get("/pos/api/state").json()["normal_cafe_mode"])
        for ep in ("start-game", "stop-game", "resume-game"):
            body = {"boardgame_id": self.game.id, "number_of_players": 2} if ep == "start-game" else {}
            r_blk = c_staff.post(f"/pos/api/tables/{self.t1.id}/{ep}", json=body, headers={"X-CSRF-Token": csrf_staff})
            self.assertEqual(r_blk.status_code, 403)

    def test_06_deployment_and_license_exemption_wiring(self):
        self.assertTrue(is_path_license_exempt("/pos", "GET"))
        self.assertTrue(is_path_license_exempt("/pos/auth/login", "POST"))
        self.assertFalse(is_path_license_exempt("/pos/api/state", "GET"))

        # Next.js App Router /pos Route Handlers (works in both Docker and Windows standalone .exe)
        pos_route = Path(ROOT_DIR, "frontend", "src", "app", "pos", "route.ts")
        pos_catch = Path(ROOT_DIR, "frontend", "src", "app", "pos", "[...path]", "route.ts")
        pos_proxy = Path(ROOT_DIR, "frontend", "src", "app", "pos", "_proxy.ts")
        self.assertTrue(pos_route.is_file())
        self.assertTrue(pos_catch.is_file())
        self.assertTrue(pos_proxy.is_file())
        proxy_txt = pos_proxy.read_text(encoding="utf-8")
        self.assertIn("BACKEND_INTERNAL_URL", proxy_txt)
        self.assertIn("set-cookie", proxy_txt)

        cmd_txt = Path(ROOT_DIR, "packaging", "windows", "launcher", "Start Boardgame Cafe.cmd").read_text(encoding="utf-8")
        self.assertIn('set "HOSTNAME=0.0.0.0"', cmd_txt)
        self.assertIn('set "BACKEND_INTERNAL_URL=http://127.0.0.1:8000"', cmd_txt)

        ps_txt = Path(ROOT_DIR, "packaging", "windows", "build.ps1").read_text(encoding="utf-8")
        self.assertIn("'.next'", ps_txt)

        iss_txt = Path(ROOT_DIR, "packaging", "windows", "installer.iss").read_text(encoding="utf-8")
        self.assertIn("localport=3000", iss_txt)


if __name__ == "__main__":
    unittest.main()
