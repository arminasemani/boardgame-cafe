"""
Regression tests for kitchen receipt resend station routing.

Bug: resending a kitchen ticket from the audit tab sent the master (union)
snapshot to every printer, so per-item routing was lost (kitchen received bar
items and items were duplicated across stations).

Fix: per-printer snapshots are persisted at dispatch time and replayed verbatim
on resend; resend only retries printers that failed; resend fails closed when the
ticket's printers are no longer active.
"""
import os
import sys
import unittest
import tempfile
from unittest.mock import patch

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
from app.models.table import CafeTable
from app.models.order import Product, ProductPrinter
from app.models.printer import KitchenPrinter, KitchenTicket, KitchenTicketDispatch
from app.api.v1.kitchen_tickets import (
    KitchenDispatchRequest,
    dispatch_kitchen_ticket,
    resend_kitchen_ticket_snapshot,
)


class TestKitchenResendRouting(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.engine = create_engine(f"sqlite:///{self._tmp.name}")
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.db = self.SessionLocal()

        self.manager = User(
            username="mgr", email="m@t.local", full_name="مدیر",
            role="manager", is_active=True, hashed_password="h",
        )
        self.db.add(self.manager)

        self.table = CafeTable(table_number=7, name="میز ۷", capacity=4, status="Occupied")
        self.db.add(self.table)

        self.p_kitchen = KitchenPrinter(
            name="Kitchen", connection_type="network", ip_address="10.0.0.10",
            port=9100, is_active=True, is_kitchen_selected=True,
        )
        self.p_bar = KitchenPrinter(
            name="Bar", connection_type="network", ip_address="10.0.0.11",
            port=9100, is_active=True, is_kitchen_selected=True,
        )
        self.db.add_all([self.p_kitchen, self.p_bar])
        self.db.flush()

        self.burger = Product(
            name="Burger", persian_name="برگر", category="Food",
            price=200000.0, is_available=True, has_custom_printers=True,
        )
        self.latte = Product(
            name="Latte", persian_name="لاته", category="Drinks",
            price=90000.0, is_available=True, has_custom_printers=True,
        )
        self.soda = Product(
            name="Soda", persian_name="سودا", category="Drinks",
            price=60000.0, is_available=True, has_custom_printers=True,
        )
        self.db.add_all([self.burger, self.latte, self.soda])
        self.db.flush()

        # Burger -> kitchen + bar, Latte/Soda -> bar only
        self.db.add_all([
            ProductPrinter(product_id=self.burger.id, printer_id=self.p_kitchen.id),
            ProductPrinter(product_id=self.burger.id, printer_id=self.p_bar.id),
            ProductPrinter(product_id=self.latte.id, printer_id=self.p_bar.id),
            ProductPrinter(product_id=self.soda.id, printer_id=self.p_bar.id),
        ])
        self.db.commit()

        self.current_items = [
            {"product_id": self.latte.id, "title": "لاته", "quantity": 1},
            {"product_id": self.soda.id, "title": "سودا", "quantity": 1},
            {"product_id": self.burger.id, "title": "برگر", "quantity": 1},
        ]

    def tearDown(self):
        self.db.close()
        try:
            os.unlink(self._tmp.name)
        except OSError:
            pass

    def _dispatch(self, fail_printer_ids=()):
        calls = []

        def fake_send(printer, snapshot, **_kwargs):
            calls.append((printer.id, sorted(i["title"] for i in snapshot["items"])))
            if printer.id in fail_printer_ids:
                return False, "network unreachable", None
            return True, None, None

        with patch("app.api.v1.kitchen_tickets.send_kitchen_snapshot_to_printer", side_effect=fake_send):
            res = dispatch_kitchen_ticket(
                KitchenDispatchRequest(table_id=self.table.id, current_items=self.current_items),
                db=self.db,
                current_user=self.manager,
            )
        return res, calls

    def _resend(self, ticket_id, fail_printer_ids=()):
        calls = []

        def fake_send(printer, snapshot, **_kwargs):
            calls.append((printer.id, sorted(i["title"] for i in snapshot["items"])))
            if printer.id in fail_printer_ids:
                return False, "network unreachable", None
            return True, None, None

        with patch("app.api.v1.kitchen_tickets.send_kitchen_snapshot_to_printer", side_effect=fake_send):
            res = resend_kitchen_ticket_snapshot(
                ticket_id, db=self.db, current_user=self.manager,
            )
        return res, calls

    def test_initial_dispatch_routes_items_per_printer(self):
        _res, calls = self._dispatch()
        by_printer = dict(calls)
        self.assertEqual(by_printer[self.p_kitchen.id], ["برگر"])
        self.assertEqual(by_printer[self.p_bar.id], ["برگر", "سودا", "لاته"])

    def test_resend_replays_each_printers_own_snapshot(self):
        res, _calls = self._dispatch()
        ticket_id = res["ticket"].id

        _resend_res, resend_calls = self._resend(ticket_id)
        by_printer = dict(resend_calls)
        self.assertEqual(by_printer[self.p_kitchen.id], ["برگر"])
        self.assertEqual(by_printer[self.p_bar.id], ["برگر", "سودا", "لاته"])

    def test_resend_retries_only_failed_printers_and_counts_attempts(self):
        res, _calls = self._dispatch(fail_printer_ids={self.p_kitchen.id})
        ticket = res["ticket"]
        self.assertEqual(ticket.status, "partial_failed")

        _resend_res, resend_calls = self._resend(ticket.id)
        self.assertEqual([pid for pid, _items in resend_calls], [self.p_kitchen.id])

        self.db.expire_all()
        kitchen_dispatches = (
            self.db.query(KitchenTicketDispatch)
            .filter(KitchenTicketDispatch.ticket_id == ticket.id)
            .filter(KitchenTicketDispatch.printer_id == self.p_kitchen.id)
            .order_by(KitchenTicketDispatch.id)
            .all()
        )
        self.assertEqual([d.attempt_count for d in kitchen_dispatches], [1, 2])

    def test_resend_fails_closed_when_assigned_printers_are_inactive(self):
        res, _calls = self._dispatch()
        ticket_id = res["ticket"].id

        for pr in (self.p_kitchen, self.p_bar):
            pr.is_active = False
        self.db.commit()

        with self.assertRaises(HTTPException) as ctx:
            with patch("app.api.v1.kitchen_tickets.send_kitchen_snapshot_to_printer") as mock_send:
                resend_kitchen_ticket_snapshot(ticket_id, db=self.db, current_user=self.manager)
        self.assertEqual(ctx.exception.status_code, 409)
        mock_send.assert_not_called()

    def test_legacy_ticket_without_per_printer_map_still_resends(self):
        res, _calls = self._dispatch()
        ticket = res["ticket"]
        ticket.per_printer_snapshots_json = None
        self.db.commit()

        _resend_res, resend_calls = self._resend(ticket.id)
        self.assertEqual(len(resend_calls), 2)


if __name__ == "__main__":
    unittest.main()
