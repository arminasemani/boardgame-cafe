"""
Comprehensive tests for the Basic HTML POS (`/pos`) interface:
- ES5-only JavaScript & RTL HTML compatibility for Android Lollipop (<= 5.0)
- Authentication, login rate limiting, HttpOnly cookie + CSRF protection
- Strict RBAC (`سالن دار` blocked from cancel/delete/transfer even via direct API)
- Full table workflow reusing shared services (occupy, start/stop game, grouped items + notes,
  customer assignment, pre-invoice printing, transfer, cancel, single-method settlement)
- Rejection of multi-method / split payments and `حساب پرسنلی`
- Idempotency key deduplication & Normal Cafe Mode enforcement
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

        # Reset in-memory rate-limit & idempotency caches between tests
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
            qr_code_identifier="CATAN-01",
            persian_name="کاتان",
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
        self.db.add_all([self.prod_coffee, self.prod_cake])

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

    def test_01_pos_html_is_rtl_es5_only_and_no_split_or_staff_account(self):
        res = self.client.get("/pos")
        self.assertEqual(res.status_code, 200)
        body = res.text
        self.assertIn('dir="rtl"', body)
        self.assertIn("میزهای تسویه نشده", body)
        self.assertNotIn("http://", body)
        self.assertNotIn("https://", body)
        self.assertNotIn("حساب پرسنلی", body)
        self.assertNotIn("payment_allocations", body)

        m = re.search(r"<script[^>]*>(.*?)</script>", body, re.S | re.I)
        self.assertIsNotNone(m, "Script block missing in /pos HTML")
        js = m.group(1)
        # Strip quoted strings before checking for ES6+ tokens such as '...'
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

    def test_02_auth_required_csrf_and_rate_limiting(self):
        # Unauthenticated API call -> 401
        r0 = self.client.get("/pos/api/state")
        self.assertEqual(r0.status_code, 401)

        # Login with salon user
        c, csrf = self._login("salon_u")
        r_ok = c.get("/pos/api/state")
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["user"]["role"], "salon")
        self.assertFalse(r_ok.json()["user"]["can_cancel_or_transfer"])

        # Cookie-based POST without CSRF -> 403
        r_no_csrf = c.post(f"/pos/api/tables/{self.t1.id}/occupy")
        self.assertEqual(r_no_csrf.status_code, 403)

        # Cookie-based POST with valid CSRF -> 200
        r_with_csrf = c.post(
            f"/pos/api/tables/{self.t1.id}/occupy",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(r_with_csrf.status_code, 200)

        # Rate limiting after _RATE_MAX_ATTEMPTS failed logins
        c2 = TestClient(self.app)
        for _ in range(pos_html._RATE_MAX_ATTEMPTS):
            rf = c2.post("/pos/auth/login", json={"username": "salon_u", "password": "wrong"})
            self.assertEqual(rf.status_code, 401)
        r_locked = c2.post("/pos/auth/login", json={"username": "salon_u", "password": "Pass1234!"})
        self.assertEqual(r_locked.status_code, 429)

    def test_03_salon_user_blocked_from_cancel_delete_and_transfer(self):
        # Staff sets up a table with an item
        c_staff, csrf_staff = self._login("staff_u")
        r_occ = c_staff.post(f"/pos/api/tables/{self.t1.id}/occupy", headers={"X-CSRF-Token": csrf_staff})
        self.assertEqual(r_occ.status_code, 200)

        r_add = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/add-item",
            json={"product_id": self.prod_coffee.id, "quantity": 2, "notes": "کم‌شکر"},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_add.status_code, 200)
        detail = c_staff.get(f"/pos/api/tables/{self.t1.id}").json()
        item_id = detail["preview"]["orders_items"][0]["id"]
        order_id = detail["preview"]["orders_items"][0]["order_id"]

        # Login as سالن دار (salon)
        c_salon, csrf_salon = self._login("salon_u")

        # Direct DELETE item -> 403
        r_del = c_salon.delete(
            f"/pos/api/orders/{order_id}/items/{item_id}",
            headers={"X-CSRF-Token": csrf_salon},
        )
        self.assertEqual(r_del.status_code, 403)

        # Direct transfer -> 403
        r_tr = c_salon.post(
            f"/pos/api/tables/{self.t1.id}/transfer",
            json={"target_table_id": self.t2.id, "notify_kitchen": False},
            headers={"X-CSRF-Token": csrf_salon},
        )
        self.assertEqual(r_tr.status_code, 403)

        # Direct cancel -> 403
        r_can = c_salon.post(
            f"/pos/api/tables/{self.t1.id}/cancel",
            json={"notify_kitchen": False},
            headers={"X-CSRF-Token": csrf_salon},
        )
        self.assertEqual(r_can.status_code, 403)

        # Verify item and table are untouched
        db_check = self.SessionLocal()
        try:
            self.assertIsNotNone(db_check.query(OrderItem).filter(OrderItem.id == item_id).first())
            self.assertEqual(db_check.query(CafeTable).filter(CafeTable.id == self.t1.id).first().status, "Non-boardgame")
        finally:
            db_check.close()

    def test_04_full_table_workflow_shared_logic_and_single_method_restriction(self):
        c_staff, csrf_staff = self._login("staff_u")

        # 1. Occupy table 1, then start game on already-occupied table
        self.assertEqual(
            c_staff.post(f"/pos/api/tables/{self.t1.id}/occupy", headers={"X-CSRF-Token": csrf_staff}).status_code,
            200,
        )
        r_sg = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/start-game",
            json={"boardgame_id": self.game.id, "number_of_players": 3},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_sg.status_code, 200, r_sg.text)

        # 2. Start game directly on empty table 2
        r_sg2 = c_staff.post(
            f"/pos/api/tables/{self.t2.id}/start-game",
            json={"boardgame_id": self.game.id, "number_of_players": 2},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_sg2.status_code, 200, r_sg2.text)

        # 3. Add cafe item with quantity=2 and note, plus idempotency retry
        idem_key = "idem-add-1"
        r_add1 = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/add-item",
            json={"product_id": self.prod_coffee.id, "quantity": 2, "notes": "بدون شکر"},
            headers={"X-CSRF-Token": csrf_staff, "X-Idempotency-Key": idem_key},
        )
        self.assertEqual(r_add1.status_code, 200, r_add1.text)
        r_add_dup = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/add-item",
            json={"product_id": self.prod_coffee.id, "quantity": 2, "notes": "بدون شکر"},
            headers={"X-CSRF-Token": csrf_staff, "X-Idempotency-Key": idem_key},
        )
        self.assertEqual(r_add_dup.status_code, 200)

        # 4. Assign customer
        r_cust = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/customer",
            json={"customer_id": self.customer.id},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_cust.status_code, 200, r_cust.text)

        # 5. Stop game on table 1
        r_stop = c_staff.post(f"/pos/api/tables/{self.t1.id}/stop-game", headers={"X-CSRF-Token": csrf_staff})
        self.assertEqual(r_stop.status_code, 200, r_stop.text)

        # 6. Pre-invoice print (mock socket printer failure -> non-fatal warning)
        with patch("app.api.v1.tables.print_provisional_table_invoice_default_printer", side_effect=RuntimeError("Printer offline")):
            r_pre = c_staff.post(
                f"/pos/api/tables/{self.t1.id}/print-preinvoice",
                json={},
                headers={"X-CSRF-Token": csrf_staff},
            )
            self.assertEqual(r_pre.status_code, 200)
            self.assertFalse(r_pre.json()["printed"])
            self.assertIn("خطای چاپ", r_pre.json()["message"])

        # 7. Reject split / multi-method / staff-account settlement attempts
        for bad_payload in [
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

        # 8. Single-method settlement -> creates shared Invoice + Payment
        r_settle = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/settle",
            json={"payment_method": "card"},
            headers={"X-CSRF-Token": csrf_staff, "X-Idempotency-Key": "idem-settle-1"},
        )
        self.assertEqual(r_settle.status_code, 200, r_settle.text)

        db_check = self.SessionLocal()
        try:
            invs = db_check.query(Invoice).all()
            self.assertEqual(len(invs), 1)
            self.assertEqual(invs[0].customer_id, self.customer.id)
            pays = db_check.query(Payment).filter(Payment.invoice_id == invs[0].id).all()
            self.assertEqual(len(pays), 1)
            self.assertEqual(pays[0].payment_method, "card")
            # Idempotency verified: only 2 units of coffee (not 4)
            items = db_check.query(OrderItem).all()
            self.assertEqual(sum(it.quantity for it in items), 2)
            # Table 1 is now available again
            self.assertEqual(db_check.query(CafeTable).filter(CafeTable.id == self.t1.id).first().status, "Available")
        finally:
            db_check.close()

        # 9. Transfer table 2 -> table 3, then cancel table 3 (by staff)
        r_tr = c_staff.post(
            f"/pos/api/tables/{self.t2.id}/transfer",
            json={"target_table_id": self.t3.id, "notify_kitchen": False},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_tr.status_code, 200, r_tr.text)

        r_can = c_staff.post(
            f"/pos/api/tables/{self.t3.id}/cancel",
            json={"notify_kitchen": False},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertEqual(r_can.status_code, 200, r_can.text)

    def test_05_normal_cafe_mode_hides_and_blocks_boardgame_actions(self):
        self.db.add(AppSetting(key="normal_cafe_mode", value="true"))
        self.db.commit()

        c_staff, csrf_staff = self._login("staff_u")
        state = c_staff.get("/pos/api/state").json()
        self.assertTrue(state["normal_cafe_mode"])

        r_sg = c_staff.post(
            f"/pos/api/tables/{self.t1.id}/start-game",
            json={"boardgame_id": self.game.id, "number_of_players": 2},
            headers={"X-CSRF-Token": csrf_staff},
        )
        self.assertIn(r_sg.status_code, (400, 403))

    def test_06_deployment_and_license_exemption_wiring(self):
        # License exemptions
        self.assertTrue(is_path_license_exempt("/pos", "GET"))
        self.assertTrue(is_path_license_exempt("/pos/auth/login", "POST"))
        self.assertFalse(is_path_license_exempt("/pos/api/state", "GET"))

        # Next.js rewrites
        next_cfg = Path(ROOT_DIR, "frontend", "next.config.js").read_text(encoding="utf-8")
        self.assertIn('source: "/pos"', next_cfg)
        self.assertIn('source: "/pos/:path*"', next_cfg)

        # Windows launcher binds 0.0.0.0 on port 3000 for LAN access
        cmd_txt = Path(ROOT_DIR, "packaging", "windows", "launcher", "Start Boardgame Cafe.cmd").read_text(encoding="utf-8")
        self.assertIn('set "HOSTNAME=0.0.0.0"', cmd_txt)

        # Windows Inno Setup installer opens TCP port 3000
        iss_txt = Path(ROOT_DIR, "packaging", "windows", "installer.iss").read_text(encoding="utf-8")
        self.assertIn("localport=3000", iss_txt)


if __name__ == "__main__":
    unittest.main()
