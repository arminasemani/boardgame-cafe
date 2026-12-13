"""
Comprehensive tests for:
1. Staff accounts (`حساب پرسنلی`) - RBAC, discount-aware posting, idempotency, audited admin-only edits
2. Multi-method settlement - exact sum validation, blocking under/over/negative/mixing, breakdown in HTML/thermal/Excel
3. Active tables tab (`میزهای مشغول`) & Normal Cafe Mode UI wiring
4. Cancellation/transfer kitchen receipts - routing to all active kitchen printers, immutable snapshots, non-rollback on printer failure
5. Windows `pywin32` dependency, PyInstaller bundling, and safe fallback without raw tracebacks
6. Multi-printer pre-invoice selection (`printer_id`) without mutating default printer
"""
import os
import sys
import unittest
import tempfile
import datetime
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from tests._orm_compat import install_compat
install_compat()

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.models  # noqa: F401
from app.models.user import User
from app.models.employee import Employee
from app.models.table import CafeTable
from app.models.boardgame import Boardgame
from app.models.order import Product, Order, OrderItem
from app.models.session import GameSession, SessionParticipant
from app.models.customer import Customer, MembershipLevel
from app.models.invoice import Invoice, Payment
from app.models.payment_method import PaymentMethod
from app.models.printer import KitchenPrinter, KitchenTicket, KitchenTicketDispatch
from app.models.staff_account import StaffAccountTransaction
from app.models.setting import AppSetting

from app.schemas.order import OrderCreate, OrderItemCreate
from app.schemas.session import CheckoutCreate, PaymentAllocationInput
from app.schemas.table import TableTransferRequest
from app.api.v1.orders import create_order, delete_order_item
from app.api.v1.tables import (
    checkout_table_logic,
    transfer_table,
    print_provisional_table_invoice_default_printer,
)
from app.api.v1.staff_accounts import (
    list_staff_accounts,
    list_staff_account_transactions,
    adjust_staff_account_balance,
    get_staff_account_report,
    StaffAccountAdjustRequest,
)
from app.api.v1.invoices import print_invoice_html
from app.services.session_service import complete_session_checkout
from app.services.payment_allocation_service import record_invoice_payments_and_staff_account
from app.services.kitchen_printer_service import (
    format_invoice_receipt_text,
    send_raw_payload_to_os_printer,
)
from app.services.excel_export_service import _extract_invoice_and_items_data


class TestStaffAccountsMultiPaymentAndPrinters(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.engine = create_engine(f"sqlite:///{self._tmp.name}")
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.db = self.SessionLocal()

        # Users across all 4 roles
        self.admin = User(username="admin_u", email="a@t.local", full_name="مدیر کل", role="admin", is_active=True, hashed_password="h")
        self.manager = User(username="mgr_u", email="m@t.local", full_name="مدیر کافه", role="manager", is_active=True, hashed_password="h")
        self.staff = User(username="staff_u", email="s@t.local", full_name="پرسنل", role="staff", is_active=True, hashed_password="h")
        self.salon = User(username="salon_u", email="sl@t.local", full_name="سالن‌دار", role="salon", is_active=True, hashed_password="h")
        self.db.add_all([self.admin, self.manager, self.staff, self.salon])

        # Employee
        self.emp1 = Employee(name="آرمین", phone="09120000001", role="staff", is_active=True, account_balance=0.0)
        self.emp2 = Employee(name="سارا", phone="09120000002", role="manager", is_active=True, account_balance=100000.0)
        self.db.add_all([self.emp1, self.emp2])

        # Payment methods
        self.db.add_all([
            PaymentMethod(name="کارتخوان", code="card", display_order=1, is_active=True),
            PaymentMethod(name="کارت به کارت", code="card_to_card", display_order=2, is_active=True),
            PaymentMethod(name="نقدی", code="cash", display_order=3, is_active=True),
        ])

        # Settings
        self.db.add_all([
            AppSetting(key="cafe_name", value="کافه تست"),
            AppSetting(key="tax_enabled", value="false"),
            AppSetting(key="game_service_hourly_price_per_person", value="100000"),
        ])

        # Tables & Game & Product
        self.bg_table = CafeTable(table_number=1, name="میز ۱", capacity=4, status="Occupied")
        self.nbg_table = CafeTable(table_number=2, name="میز ۲", capacity=4, status="Non-boardgame")
        self.free_table = CafeTable(table_number=3, name="میز ۳", capacity=4, status="Available")
        self.db.add_all([self.bg_table, self.nbg_table, self.free_table])

        self.game = Boardgame(
            name="Azul", persian_name="آزول", min_players=2, max_players=4,
            estimated_play_time=45, category="Abstract", difficulty="Easy",
            status="In Use", qr_code_identifier="QR-AZUL",
        )
        self.db.add(self.game)

        self.item_big = Product(name="Platter", persian_name="سینی ویژه", category="Food", price=1000000.0, is_available=True)
        self.americano = Product(name="Americano", persian_name="آمریکانو", category="Drinks", price=100000.0, is_available=True)
        self.db.add_all([self.item_big, self.americano])
        self.db.flush()

        # Club level & customer for discount-aware staff account test
        self.lvl = MembershipLevel(name="gold", persian_name="طلایی", min_hours=0, min_points=0, discount_percent=20.0)
        self.db.add(self.lvl)
        self.db.flush()
        self.cust = Customer(name="مشتری عضو", phone="09129999999", is_club_member=True, membership_level_id=self.lvl.id)
        self.db.add(self.cust)
        self.db.flush()

        # Active boardgame session
        self.session = GameSession(
            table_id=self.bg_table.id,
            boardgame_id=self.game.id,
            customer_id=self.cust.id,
            number_of_players=1,
            start_time=datetime.datetime.utcnow() - datetime.timedelta(minutes=59),
            status="active",
        )
        self.db.add(self.session)
        self.db.flush()
        self.bg_table.current_session_id = self.session.id
        self.p1 = SessionParticipant(
            session_id=self.session.id,
            customer_id=self.cust.id,
            name="مشتری عضو",
            join_time=self.session.start_time,
            status="active",
            applied_hourly_rate=100000.0,
        )
        self.p1.is_club_member = True
        self.db.add(self.p1)
        self.db.commit()

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass
        try:
            os.unlink(self._tmp.name)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 1. Staff Account RBAC, Discount-Aware Posting, Idempotency & Audit
    # ------------------------------------------------------------------
    def test_staff_account_rbac_and_discount_aware_boardgame_settlement(self):
        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=2, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )

        # staff & salon MUST be blocked from settling to staff_account (403)
        for unauth_user in (self.staff, self.salon):
            with self.assertRaises(HTTPException) as ctx:
                checkout_table_logic(
                    db=self.db,
                    table_id=self.nbg_table.id,
                    payload=CheckoutCreate(
                        payment_method="staff_account",
                        staff_employee_id=self.emp1.id,
                    ),
                    current_user_id=unauth_user.id,
                )
            self.db.rollback()
            self.assertEqual(ctx.exception.status_code, 403)

        # manager CAN settle board-game session to staff_account after club + manual discounts
        # Game fee = 100,000, Club 20% discount = 20,000, Manual discount = 10,000 -> final = 70,000
        res = complete_session_checkout(
            db=self.db,
            session_id=self.session.id,
            staff_user_id=self.manager.id,
            payment_method="staff_account",
            staff_employee_id=self.emp1.id,
            custom_discount_amount=10000.0,
        )
        self.assertEqual(res["final_amount"], 70000.0)
        self.db.refresh(self.emp1)
        self.assertEqual(self.emp1.account_balance, 70000.0)

        txs = list_staff_account_transactions(self.emp1.id, db=self.db, current_user=self.manager)
        self.assertEqual(len(txs), 1)
        self.assertEqual(txs[0].amount, 70000.0)
        self.assertEqual(txs[0].balance_after, 70000.0)
        self.assertEqual(txs[0].actor_username, self.manager.username)

        # Duplicate posting on retry MUST be blocked (409)
        inv_obj = self.db.query(Invoice).filter(Invoice.id == res["id"]).first()
        with self.assertRaises(HTTPException) as ctx_dup:
            record_invoice_payments_and_staff_account(
                self.db,
                invoice=inv_obj,
                allocations=[{"payment_method": "staff_account", "amount": 70000.0}],
                staff_employee=self.emp1,
                actor_user_id=self.manager.id,
                actor_username=self.manager.username,
            )
        self.assertEqual(ctx_dup.exception.status_code, 409)

    def test_staff_account_audited_adjustment_admin_only(self):
        # manager cannot adjust -> FastAPI dependency is require_admin; verify balance adjustment by admin
        tx = adjust_staff_account_balance(
            self.emp2.id,
            StaffAccountAdjustRequest(new_balance=40000.0, reason="تسویه نقدی ۶۰ هزار تومان"),
            db=self.db,
            admin_user=self.admin,
        )
        self.assertEqual(tx.old_balance, 100000.0)
        self.assertEqual(tx.new_balance, 40000.0)
        self.assertEqual(tx.difference, -60000.0)
        self.assertEqual(tx.reason, "تسویه نقدی ۶۰ هزار تومان")
        self.assertEqual(tx.actor_username, self.admin.username)

        accounts = list_staff_accounts(db=self.db, current_user=self.manager)
        emp2_acc = next(a for a in accounts if a.employee_id == self.emp2.id)
        self.assertEqual(emp2_acc.account_balance, 40000.0)
        self.assertEqual(emp2_acc.transactions_count, 1)

    def test_staff_account_report_jalali_range_invoices_and_edits(self):
        from app.core.jalali import gregorian_to_jalali

        jy = gregorian_to_jalali(datetime.datetime.utcnow().year, datetime.datetime.utcnow().month, datetime.datetime.utcnow().day)[0]

        # Settle a board-game session to Armin's staff account (creates invoice + charge)
        res = complete_session_checkout(
            db=self.db,
            session_id=self.session.id,
            staff_user_id=self.manager.id,
            payment_method="staff_account",
            staff_employee_id=self.emp1.id,
        )
        self.db.refresh(self.emp1)
        charge = res["final_amount"]
        self.assertGreater(charge, 0)

        # Admin edits the balance (audited adjustment)
        adjust_staff_account_balance(
            self.emp1.id,
            StaffAccountAdjustRequest(difference=-10000.0, reason="تسویه نقدی بخشی از بدهی"),
            db=self.db,
            admin_user=self.admin,
        )

        # A wide Jalali range covering today must include the invoice + both activities
        report = get_staff_account_report(
            self.emp1.id,
            start_date=f"{jy}/01/01",
            end_date=f"{jy}/12/29",
            db=self.db,
            current_user=self.manager,
        )
        self.assertEqual(report.employee.employee_id, self.emp1.id)
        self.assertEqual(report.summary.invoices_count, 1)
        self.assertEqual(report.invoices[0].invoice_number, self.db.query(Invoice).filter(Invoice.id == res["id"]).first().invoice_number)
        self.assertEqual(report.summary.invoices_total, charge)
        # Both the settlement charge and the admin edit must appear as activities
        self.assertEqual(report.summary.activities_count, 2)
        self.assertEqual(report.summary.adjustments_count, 1)
        self.assertTrue(any(a.is_edit for a in report.activities))
        self.assertTrue(any((not a.is_edit) and a.invoice_number for a in report.activities))
        self.assertEqual(report.summary.opening_balance, 0.0)
        self.assertEqual(report.summary.closing_balance, charge - 10000.0)
        self.assertEqual(report.summary.current_balance, charge - 10000.0)

        # An out-of-range Jalali window (past year) must yield nothing
        empty = get_staff_account_report(
            self.emp1.id,
            start_date=f"{jy - 4}/01/01",
            end_date=f"{jy - 4}/01/31",
            db=self.db,
            current_user=self.manager,
        )
        self.assertEqual(empty.summary.invoices_count, 0)
        self.assertEqual(empty.summary.activities_count, 0)
        self.assertEqual(empty.summary.opening_balance, 0.0)

        # Invalid date format must raise 400
        with self.assertRaises(HTTPException) as ctx_bad:
            get_staff_account_report(
                self.emp1.id,
                start_date="not-a-date",
                end_date=None,
                db=self.db,
                current_user=self.manager,
            )
        self.assertEqual(ctx_bad.exception.status_code, 400)

    # ------------------------------------------------------------------
    # 2. Multi-Method Settlement
    # ------------------------------------------------------------------
    def test_multi_method_settlement_exact_sum_validation_and_outputs(self):
        # Create 4,000,000 Toman order on non-boardgame table
        create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.item_big.id, quantity=4, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )

        # Underpayment (3,900,000 != 4,000,000) -> 400
        with self.assertRaises(HTTPException) as ctx_under:
            checkout_table_logic(
                db=self.db,
                table_id=self.nbg_table.id,
                payload=CheckoutCreate(
                    payment_method="multi",
                    payment_allocations=[
                        PaymentAllocationInput(payment_method="card", amount=1000000),
                        PaymentAllocationInput(payment_method="card_to_card", amount=2500000),
                        PaymentAllocationInput(payment_method="cash", amount=400000),
                    ],
                ),
                current_user_id=self.admin.id,
            )
        self.db.rollback()
        self.assertEqual(ctx_under.exception.status_code, 400)

        # Overpayment (4,100,000 != 4,000,000) -> 400
        with self.assertRaises(HTTPException) as ctx_over:
            checkout_table_logic(
                db=self.db,
                table_id=self.nbg_table.id,
                payload=CheckoutCreate(
                    payment_method="multi",
                    payment_allocations=[
                        PaymentAllocationInput(payment_method="card", amount=1000000),
                        PaymentAllocationInput(payment_method="card_to_card", amount=2500000),
                        PaymentAllocationInput(payment_method="cash", amount=600000),
                    ],
                ),
                current_user_id=self.admin.id,
            )
        self.db.rollback()
        self.assertEqual(ctx_over.exception.status_code, 400)

        # Unsupported mixing of staff_account + cash -> 400
        with self.assertRaises(HTTPException) as ctx_mix:
            checkout_table_logic(
                db=self.db,
                table_id=self.nbg_table.id,
                payload=CheckoutCreate(
                    payment_method="multi",
                    staff_employee_id=self.emp1.id,
                    payment_allocations=[
                        PaymentAllocationInput(payment_method="staff_account", amount=2000000),
                        PaymentAllocationInput(payment_method="cash", amount=2000000),
                    ],
                ),
                current_user_id=self.admin.id,
            )
        self.db.rollback()
        self.assertEqual(ctx_mix.exception.status_code, 400)

        # Exact match: 1,000,000 + 2,500,000 + 500,000 = 4,000,000
        inv = checkout_table_logic(
            db=self.db,
            table_id=self.nbg_table.id,
            payload=CheckoutCreate(
                payment_method="multi",
                payment_allocations=[
                    PaymentAllocationInput(payment_method="card", amount=1000000),
                    PaymentAllocationInput(payment_method="card_to_card", amount=2500000),
                    PaymentAllocationInput(payment_method="cash", amount=500000),
                ],
            ),
            current_user_id=self.admin.id,
        )
        self.assertEqual(inv.payment_method, "multi")
        self.assertEqual(inv.final_amount, 4000000.0)

        pmts = self.db.query(Payment).filter(Payment.invoice_id == inv.id).all()
        self.assertEqual(len(pmts), 3)
        self.assertEqual({p.payment_method: p.amount for p in pmts}, {
            "card": 1000000.0,
            "card_to_card": 2500000.0,
            "cash": 500000.0,
        })

        # Verify HTML invoice, thermal receipt, and Excel export include payment breakdown
        html_out = print_invoice_html(inv.id, db=self.db, current_user=self.admin).body.decode("utf-8")
        self.assertIn("کارتخوان", html_out)
        self.assertIn("کارت به کارت", html_out)
        self.assertIn("نقدی", html_out)

        thermal_txt = format_invoice_receipt_text(inv, cafe_name="کافه تست")
        self.assertIn("جزئیات پرداخت:", thermal_txt)
        self.assertIn("کارت به کارت", thermal_txt)

        inv_rows, _ = _extract_invoice_and_items_data([inv])
        self.assertIn("کارت به کارت", inv_rows[0]["pay_method"])
        self.assertIn("2,500,000", inv_rows[0]["pay_method"])

    # ------------------------------------------------------------------
    # 3. Cancellation / Transfer Kitchen Receipts & Resilience
    # ------------------------------------------------------------------
    def test_cancel_and_transfer_kitchen_receipts_and_failure_resilience(self):
        pr1 = KitchenPrinter(name="آشپزخانه ۱", connection_type="network", ip_address="192.168.1.50", port=9100, is_active=True, is_kitchen_selected=True)
        pr2 = KitchenPrinter(name="بار سرد", connection_type="network", ip_address="192.168.1.51", port=9100, is_active=True, is_kitchen_selected=True)
        self.db.add_all([pr1, pr2])
        self.db.commit()

        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=2, is_shared=True, notes="داغ")],
            ),
            db=self.db,
            current_user=self.admin,
        )
        item = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).first()

        # Simulate pr1 succeeding and pr2 failing during table transfer!
        def _fake_send(printer, snapshot, **kwargs):
            if printer.id == pr2.id:
                return False, "چاپگر بار سرد آفلاین است", None
            return True, None, None

        with patch("app.services.kitchen_printer_service.send_kitchen_snapshot_to_printer", side_effect=_fake_send):
            res = transfer_table(
                self.nbg_table.id,
                TableTransferRequest(target_table_id=self.free_table.id, notes="درخواست مشتری", notify_kitchen=True),
                db=self.db,
                current_user=self.admin,
            )

        # Transfer MUST succeed even though pr2 failed
        self.assertEqual(res["target_table_id"], self.free_table.id)
        self.assertEqual(res["kitchen_dispatch"]["printers_attempted"], 2)
        self.assertEqual(res["kitchen_dispatch"]["printers_succeeded"], 1)
        self.assertEqual(res["kitchen_dispatch"]["printers_failed"], 1)

        tkt = self.db.query(KitchenTicket).filter(KitchenTicket.id == res["kitchen_dispatch"]["ticket_id"]).first()
        self.assertEqual(tkt.ticket_type, "transfer")
        self.assertIn("انتقال میز", tkt.rendered_html)
        self.assertIn("میز ۲", tkt.rendered_html)
        self.assertIn("میز ۳", tkt.rendered_html)

        dispatches = self.db.query(KitchenTicketDispatch).filter(KitchenTicketDispatch.ticket_id == tkt.id).all()
        self.assertEqual(len(dispatches), 2)
        self.assertEqual(sorted(d.status for d in dispatches), ["failed", "printed"])

        # Now test item cancellation with notify_kitchen=True
        with patch("app.services.kitchen_printer_service.send_kitchen_snapshot_to_printer", return_value=(True, None, None)):
            delete_order_item(order.id, item.id, notify_kitchen=True, db=self.db, current_user=self.admin)

        cancel_tkt = self.db.query(KitchenTicket).filter(KitchenTicket.ticket_type == "cancel").first()
        self.assertIsNotNone(cancel_tkt)
        self.assertIn("لغو سفارش", cancel_tkt.rendered_html)
        self.assertIn("آمریکانو", cancel_tkt.rendered_html)

    # ------------------------------------------------------------------
    # 4. Pre-Invoice Multi-Printer Selection
    # ------------------------------------------------------------------
    def test_pre_invoice_printer_selection_does_not_mutate_default(self):
        create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=1, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )
        pr_def = KitchenPrinter(name="صندوق ۱", connection_type="network", ip_address="192.168.1.60", port=9100, is_active=True, is_invoice_selected=True)
        pr_alt = KitchenPrinter(name="صندوق ۲", connection_type="network", ip_address="192.168.1.61", port=9100, is_active=True, is_invoice_selected=True)
        self.db.add_all([pr_def, pr_alt])
        self.db.flush()
        self.db.add(AppSetting(key="default_invoice_printer_id", value=str(pr_def.id)))
        self.db.commit()

        with patch("app.services.kitchen_printer_service.send_to_network_printer", return_value=(True, None)) as mock_net:
            res = print_provisional_table_invoice_default_printer(
                self.nbg_table.id,
                printer_id=pr_alt.id,
                db=self.db,
                current_user=self.admin,
            )
            self.assertTrue(res["success"])
            self.assertEqual(res["printer_id"], pr_alt.id)
            mock_net.assert_called_once()
            self.assertEqual(mock_net.call_args[0][0], "192.168.1.61")

        # Default printer setting MUST remain pr_def.id
        def_row = self.db.query(AppSetting).filter(AppSetting.key == "default_invoice_printer_id").first()
        self.assertEqual(def_row.value, str(pr_def.id))

    # ------------------------------------------------------------------
    # 5. Windows Packaging & Fallback + Active Tables UI Wiring
    # ------------------------------------------------------------------
    def test_windows_pywin32_packaging_and_safe_fallback(self):
        req_txt = Path(ROOT_DIR, "backend", "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("pywin32", req_txt)

        ps1_txt = Path(ROOT_DIR, "packaging", "windows", "build.ps1").read_text(encoding="utf-8")
        self.assertIn("win32print", ps1_txt)
        self.assertIn("--collect-all pywin32", ps1_txt)

        # Simulate Windows without win32print -> invokes PowerShell fallback & never leaks traceback
        with patch("platform.system", return_value="Windows"), \
             patch("app.services.kitchen_printer_service._send_raw_via_windows_powershell", return_value=(False, "ارسال فیش به چاپگر ویندوز ناموفق بود.")) as mock_ps:
            ok, err = send_raw_payload_to_os_printer("POS-80", b"\x1b@")
            self.assertFalse(ok)
            self.assertNotIn("Traceback", err or "")
            self.assertNotIn("ImportError", err or "")
            mock_ps.assert_called_once()

        # Verify Active Tables Tab (`میزهای مشغول`) & Pre-Invoice Printer Dialog in Dashboard UI
        dash_txt = Path(ROOT_DIR, "frontend", "src", "app", "page.tsx").read_text(encoding="utf-8")
        self.assertIn("میزهای مشغول", dash_txt)
        self.assertIn("preInvoicePrinterModal", dash_txt)
        self.assertIn("transferNotifyKitchen", dash_txt)


    def test_employees_endpoint_and_ui_wiring_for_staff_account(self):
        from app.schemas.employee import EmployeeOut
        emps_out = [EmployeeOut.from_orm(e) for e in self.db.query(Employee).filter(Employee.is_active == True).all()]
        self.assertEqual({e.name: e.account_balance for e in emps_out}["سارا"], 100000.0)
        accs = list_staff_accounts(include_inactive=False, db=self.db, current_user=self.manager)
        names = {a.name: a.account_balance for a in accs}
        self.assertIn("آرمین", names)
        self.assertIn("سارا", names)
        self.assertEqual(names["سارا"], 100000.0)

        cm_txt = Path(ROOT_DIR, "frontend", "src", "components", "CheckoutModal.tsx").read_text(encoding="utf-8")
        self.assertNotIn("api.employees.list({ is_active: true })", cm_txt)
        self.assertIn("api.employees.list(true)", cm_txt)
        self.assertIn("loadStaffEmployees", cm_txt)

        emp_page_txt = Path(ROOT_DIR, "frontend", "src", "app", "employees", "page.tsx").read_text(encoding="utf-8")
        self.assertIn("حساب پرسنلی", emp_page_txt)
        self.assertIn("openStaffAccountModal", emp_page_txt)
        self.assertIn("openStaffAdjustModal", emp_page_txt)


if __name__ == "__main__":
    unittest.main()
