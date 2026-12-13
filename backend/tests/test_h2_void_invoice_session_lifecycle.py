"""
Regression tests for H2 (docs/BUG_HUNT_REPORT_2026-12-13.md):

Voiding / soft-deleting a per-participant early-settlement invoice, or a
session-level early-settlement invoice, must NOT tear down the still-active
session, free the table, or delete the other players' café orders. Only a
genuine full-session close invoice may cancel the session.
"""
import datetime
import os
import sys
import tempfile
import unittest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from tests._orm_compat import install_compat
install_compat()

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.models  # noqa: F401
from app.models.user import User
from app.models.table import CafeTable
from app.models.boardgame import Boardgame
from app.models.order import Product, Order, OrderItem
from app.models.session import GameSession, SessionParticipant
from app.models.invoice import Invoice
from app.models.payment_method import PaymentMethod
from app.models.setting import AppSetting
from app.schemas.invoice import InvoiceVoidRequest
from app.api.v1.invoices import void_or_cancel_invoice, delete_invoice


class TestH2VoidInvoiceSessionLifecycle(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.engine = create_engine(f"sqlite:///{self._tmp.name}")
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.db = self.SessionLocal()

        self.manager = User(
            username="manager_test",
            email="manager@test.local",
            full_name="مدیر تست",
            role="manager",
            is_active=True,
            hashed_password="hash",
        )
        self.db.add(self.manager)
        self.db.add(PaymentMethod(name="کارت‌خوان", code="card", display_order=1, is_active=True))
        self.db.add(AppSetting(key="cafe_name", value="کافه بردگیم تست"))
        self.db.add(AppSetting(key="tax_enabled", value="false"))
        self.db.add(AppSetting(key="game_service_hourly_price_per_person", value="80000"))

        self.table = CafeTable(table_number=1, name="میز ۱", capacity=4, status="Occupied")
        self.db.add(self.table)
        self.game = Boardgame(
            name="Catan", persian_name="کاتان", min_players=2, max_players=4,
            status="In Use", qr_code_identifier="QR-CATAN-H2",
        )
        self.db.add(self.game)
        self.product = Product(name="Americano", persian_name="آمریکانو", price=80000.0, is_available=True)
        self.db.add(self.product)
        self.db.flush()

        self.session = GameSession(
            table_id=self.table.id,
            boardgame_id=self.game.id,
            number_of_players=2,
            start_time=datetime.datetime.utcnow() - datetime.timedelta(minutes=30),
            status="active",
        )
        self.db.add(self.session)
        self.db.flush()
        self.table.current_session_id = self.session.id

        self.p1 = SessionParticipant(
            session_id=self.session.id, name="علی",
            join_time=self.session.start_time, status="completed",
            applied_hourly_rate=80000.0, leave_time=datetime.datetime.utcnow(),
        )
        self.p2 = SessionParticipant(
            session_id=self.session.id, name="سارا",
            join_time=self.session.start_time, status="active",
            applied_hourly_rate=80000.0,
        )
        self.db.add_all([self.p1, self.p2])

        self.order = Order(
            table_id=self.table.id, session_id=self.session.id,
            status="open", payment_status="unpaid", total_price=80000.0,
        )
        self.db.add(self.order)
        self.db.flush()
        self.db.add(OrderItem(
            order_id=self.order.id, product_id=self.product.id,
            quantity=1.0, unit_price=80000.0, total_price=80000.0,
            is_paid=False,
        ))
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

    def _paid_invoice(self, *, participant_id=None, session_id=None, number="INV-TEST-1"):
        inv = Invoice(
            invoice_number=number,
            session_id=session_id if session_id is not None else self.session.id,
            table_id=self.table.id,
            participant_id=participant_id,
            status="PAID",
            payment_status="paid",
            subtotal=80000.0,
            game_service_fee=80000.0,
            final_amount=80000.0,
            created_at=datetime.datetime.utcnow(),
        )
        self.db.add(inv)
        self.db.commit()
        self.db.refresh(inv)
        return inv

    def _assert_session_untouched(self):
        self.db.refresh(self.session)
        self.db.refresh(self.table)
        self.db.refresh(self.p2)
        self.assertEqual(self.session.status, "active")
        self.assertEqual(self.table.status, "Occupied")
        self.assertEqual(self.table.current_session_id, self.session.id)
        self.assertEqual(self.p2.status, "active")
        self.assertIsNotNone(
            self.db.query(Order).filter(Order.id == self.order.id).first(),
            "another player's order must not be deleted",
        )

    # ------------------------------------------------------------------
    # Session-level early settlement (participant_id is None, session active)
    # ------------------------------------------------------------------
    def test_void_session_level_early_settlement_keeps_session(self):
        inv = self._paid_invoice(participant_id=None, number="INV-EARLY-1")
        void_or_cancel_invoice(inv.id, InvoiceVoidRequest(reason="test"), db=self.db, manager=self.manager)
        self._assert_session_untouched()
        self.db.refresh(inv)
        self.assertTrue(inv.is_voided)

    # ------------------------------------------------------------------
    # Per-participant settlement invoice (participant_id set, session active)
    # ------------------------------------------------------------------
    def test_void_participant_invoice_keeps_session(self):
        inv = self._paid_invoice(participant_id=self.p1.id, number="INV-INDIV-1")
        void_or_cancel_invoice(inv.id, InvoiceVoidRequest(reason="test"), db=self.db, manager=self.manager)
        self._assert_session_untouched()

    def test_delete_participant_invoice_keeps_session(self):
        inv = self._paid_invoice(participant_id=self.p1.id, number="INV-INDIV-2")
        delete_invoice(inv.id, db=self.db, manager=self.manager)
        self._assert_session_untouched()
        self.db.refresh(inv)
        self.assertTrue(inv.is_deleted)

    # ------------------------------------------------------------------
    # A genuine full-session close invoice still tears the session down
    # ------------------------------------------------------------------
    def test_void_full_close_invoice_still_cancels_session(self):
        self.p2.status = "completed"
        self.p2.leave_time = datetime.datetime.utcnow()
        self.session.status = "completed"
        self.session.end_time = datetime.datetime.utcnow()
        self.db.commit()

        inv = self._paid_invoice(participant_id=None, number="INV-FINAL-1")
        void_or_cancel_invoice(inv.id, InvoiceVoidRequest(reason="test"), db=self.db, manager=self.manager)

        self.db.refresh(self.session)
        self.db.refresh(self.table)
        self.assertEqual(self.session.status, "cancelled")
        self.assertEqual(self.table.status, "Available")
        self.assertIsNone(self.table.current_session_id)


if __name__ == "__main__":
    unittest.main()
