"""
Comprehensive test suite for Order Grouping, Grouped Invoices,
Counter-Based Partial Settlement, Concurrency Protection,
Safe Open-Order Normalization, and Kitchen/Bar Routing
for BOTH board-game and non-board-game open tables.
"""
import os
import sys
import unittest
import tempfile
import sqlite3
import datetime
from pathlib import Path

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
from app.models.boardgame import Boardgame
from app.models.order import Product, Order, OrderItem
from app.models.session import GameSession, SessionParticipant
from app.models.invoice import Invoice, InvoiceItem
from app.models.payment_method import PaymentMethod
from app.models.setting import AppSetting

from app.schemas.order import OrderCreate, OrderItemCreate, OrderItemUpdate
from app.schemas.session import CheckoutCreate
from app.api.v1.orders import create_order, add_item_to_order, update_order_item
from app.api.v1.tables import (
    get_table_checkout_preview,
    checkout_table_logic,
    print_provisional_table_invoice_html,
    get_visual_tables,
)
from app.api.v1.invoices import print_invoice_html
from app.api.v1.kitchen_tickets import _attach_notes_to_diffs
from app.services.session_service import calculate_checkout_preview, complete_session_checkout
from app.services.order_grouping_service import (
    normalize_open_orders,
    group_invoice_items_for_display,
)
from app.services.invoice_renderer import render_unified_invoice_html
from app.services.kitchen_printer_service import (
    compute_kitchen_diff,
    format_invoice_receipt_text,
    format_provisional_invoice_receipt_text,
)
from app.services.excel_export_service import _extract_invoice_and_items_data


class TestGroupedOrdersAndPartialSettlement(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.engine = create_engine(f"sqlite:///{self._tmp.name}")
        Base.metadata.create_all(bind=self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.db = self.SessionLocal()

        # Seed users (admin + salon)
        self.admin = User(
            username="admin_test",
            email="admin@test.local",
            full_name="مدیر تست",
            role="admin",
            is_active=True,
            hashed_password="hash",
        )
        self.salon = User(
            username="salon_test",
            email="salon@test.local",
            full_name="سالن‌دار تست",
            role="salon",
            is_active=True,
            hashed_password="hash",
        )
        self.db.add(self.admin)
        self.db.add(self.salon)

        # Seed payment methods
        self.db.add(PaymentMethod(name="کارت‌خوان", code="card", display_order=1, is_active=True))
        self.db.add(PaymentMethod(name="وجه نقد", code="cash", display_order=2, is_active=True))

        # Seed settings (disable tax for clean arithmetic checks)
        self.db.add(AppSetting(key="cafe_name", value="کافه بردگیم تست"))
        self.db.add(AppSetting(key="tax_enabled", value="false"))
        self.db.add(AppSetting(key="game_service_hourly_price_per_person", value="80000"))

        # Seed tables & boardgame
        self.bg_table = CafeTable(table_number=1, name="میز ۱", capacity=4, status="Occupied")
        self.nbg_table = CafeTable(table_number=2, name="میز ۲", capacity=4, status="Non-boardgame")
        self.db.add(self.bg_table)
        self.db.add(self.nbg_table)

        self.game = Boardgame(
            name="Catan",
            persian_name="کاتان",
            min_players=3,
            max_players=4,
            estimated_play_time=60,
            category="Strategy",
            difficulty="Medium",
            status="In Use",
            qr_code_identifier="QR-CATAN-1",
        )
        self.db.add(self.game)

        # Seed menu items
        self.americano = Product(
            name="Americano",
            persian_name="آمریکانو",
            category="Drinks",
            price=80000.0,
            is_available=True,
        )
        self.latte = Product(
            name="Latte",
            persian_name="لاته",
            category="Drinks",
            price=120000.0,
            is_available=True,
        )
        self.db.add(self.americano)
        self.db.add(self.latte)
        self.db.flush()

        # Seed active boardgame session on bg_table
        self.session = GameSession(
            table_id=self.bg_table.id,
            boardgame_id=self.game.id,
            number_of_players=2,
            start_time=datetime.datetime.utcnow() - datetime.timedelta(minutes=30),
            status="active",
        )
        self.db.add(self.session)
        self.db.flush()
        self.bg_table.current_session_id = self.session.id

        self.p1 = SessionParticipant(
            session_id=self.session.id,
            name="علی",
            join_time=self.session.start_time,
            status="active",
            applied_hourly_rate=80000.0,
        )
        self.p2 = SessionParticipant(
            session_id=self.session.id,
            name="سارا",
            join_time=self.session.start_time,
            status="active",
            applied_hourly_rate=80000.0,
        )
        self.db.add(self.p1)
        self.db.add(self.p2)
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
    # 1. Single grouped order line: dropdown qty > 1, repeated add, +/-
    # ------------------------------------------------------------------
    def test_dropdown_quantity_add_creates_single_grouped_row(self):
        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=3, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )
        items = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].quantity, 3)
        self.assertEqual(items[0].total_price, 240000.0)
        self.assertEqual(order.total_price, 240000.0)

    def test_repeated_additions_group_into_single_line(self):
        order = create_order(
            OrderCreate(
                table_id=self.bg_table.id,
                session_id=self.session.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=2, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )
        add_item_to_order(
            order.id,
            OrderItemCreate(product_id=self.americano.id, quantity=3, is_shared=True),
            db=self.db,
            current_user=self.admin,
        )
        items = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].quantity, 5)
        self.assertEqual(items[0].total_price, 400000.0)
        self.assertEqual(items[0].version, 2)

    def test_plus_minus_quantity_updates_and_salon_rbac(self):
        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=2, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )
        item = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).first()

        # Salon user can increment (+)
        update_order_item(
            order.id,
            item.id,
            OrderItemUpdate(quantity=4),
            db=self.db,
            current_user=self.salon,
        )
        self.db.refresh(item)
        self.assertEqual(item.quantity, 4)
        self.assertEqual(item.total_price, 320000.0)

        # Salon user CANNOT decrement (-)
        with self.assertRaises(HTTPException) as ctx:
            update_order_item(
                order.id,
                item.id,
                OrderItemUpdate(quantity=3),
                db=self.db,
                current_user=self.salon,
            )
        self.assertEqual(ctx.exception.status_code, 403)

        # Admin CAN decrement (-)
        update_order_item(
            order.id,
            item.id,
            OrderItemUpdate(quantity=2),
            db=self.db,
            current_user=self.admin,
        )
        self.db.refresh(item)
        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.total_price, 160000.0)

    def test_separate_lines_preserved_for_different_notes_and_unit_prices(self):
        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[
                    OrderItemCreate(product_id=self.americano.id, quantity=2, is_shared=True),
                    OrderItemCreate(product_id=self.americano.id, quantity=1, is_shared=True, notes="بدون شکر"),
                    OrderItemCreate(product_id=self.americano.id, quantity=2, unit_price=95000.0, is_shared=True),
                ],
            ),
            db=self.db,
            current_user=self.admin,
        )
        # Adding another "بدون شکر" merges ONLY with the "بدون شکر" line
        add_item_to_order(
            order.id,
            OrderItemCreate(product_id=self.americano.id, quantity=2, is_shared=True, notes="  بدون   شکر "),
            db=self.db,
            current_user=self.admin,
        )
        items = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        self.assertEqual(len(items), 3)
        by_sig = {(it.unit_price, it.notes): it.quantity for it in items}
        self.assertEqual(by_sig[(80000.0, None)], 2)
        self.assertEqual(by_sig[(80000.0, "بدون شکر")], 3)
        self.assertEqual(by_sig[(95000.0, None)], 2)

    # ------------------------------------------------------------------
    # 2. Counter-based partial settlement: Non-Board-Game Table
    # ------------------------------------------------------------------
    def test_non_boardgame_counter_partial_settlement_and_remaining_qty(self):
        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=5, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )
        item = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).first()

        # Preview shows 1 grouped line with qty=5
        preview1 = get_table_checkout_preview(self.db, self.nbg_table.id)
        self.assertEqual(len(preview1["orders_items"]), 1)
        self.assertEqual(preview1["orders_items"][0]["quantity"], 5)
        self.assertEqual(preview1["orders_fee"], 400000.0)

        # Partial settle 3 of 5
        inv1 = checkout_table_logic(
            db=self.db,
            table_id=self.nbg_table.id,
            payload=CheckoutCreate(
                payment_method="card",
                selected_order_item_quantities={item.id: 3},
                expected_item_versions={item.id: item.version},
                is_early_settlement=True,
            ),
            current_user_id=self.admin.id,
        )
        self.assertEqual(inv1.orders_fee, 240000.0)
        self.assertEqual(inv1.final_amount, 240000.0)
        inv1_items = self.db.query(InvoiceItem).filter(InvoiceItem.invoice_id == inv1.id).all()
        self.assertEqual(len(inv1_items), 1)
        self.assertEqual(inv1_items[0].title, "آمریکانو")
        self.assertEqual(inv1_items[0].quantity, 3.0)
        self.assertEqual(inv1_items[0].total_price, 240000.0)

        # Table stays occupied with remaining quantity = 2
        self.db.refresh(self.nbg_table)
        self.assertEqual(self.nbg_table.status, "Non-boardgame")
        preview2 = get_table_checkout_preview(self.db, self.nbg_table.id)
        self.assertEqual(len(preview2["orders_items"]), 1)
        self.assertEqual(preview2["orders_items"][0]["quantity"], 2)
        self.assertEqual(preview2["orders_fee"], 160000.0)

        # Settle remaining 2 of 2 -> table becomes Available
        inv2 = checkout_table_logic(
            db=self.db,
            table_id=self.nbg_table.id,
            payload=CheckoutCreate(
                payment_method="cash",
                selected_order_item_quantities={item.id: 2},
                expected_item_versions={item.id: preview2["orders_items"][0]["version"]},
                is_early_settlement=False,
            ),
            current_user_id=self.admin.id,
        )
        self.assertEqual(inv2.final_amount, 160000.0)
        self.db.refresh(self.nbg_table)
        self.assertEqual(self.nbg_table.status, "Available")

    # ------------------------------------------------------------------
    # 3. Counter-based partial settlement: Board-Game Table
    # ------------------------------------------------------------------
    def test_boardgame_counter_partial_settlement_and_remaining_qty(self):
        order = create_order(
            OrderCreate(
                table_id=self.bg_table.id,
                session_id=self.session.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=5, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )
        item = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).first()

        # Preview MUST NOT split the 5 Americanos into 5 rows!
        preview1 = calculate_checkout_preview(self.db, self.session.id)
        unpaid_preview = [x for x in preview1["orders_items"] if not x["is_paid"]]
        self.assertEqual(len(unpaid_preview), 1)
        self.assertEqual(unpaid_preview[0]["quantity"], 5)

        # Partial settle 3 Americanos only (no participants settled yet)
        inv1 = complete_session_checkout(
            db=self.db,
            session_id=self.session.id,
            staff_user_id=self.admin.id,
            payment_method="card",
            selected_participant_ids=[],
            selected_order_item_quantities={item.id: 3},
            expected_item_versions={item.id: unpaid_preview[0]["version"]},
            selected_game_service_ids=[],
            is_early_settlement=True,
        )
        self.assertEqual(inv1["orders_fee"], 240000.0)
        inv_obj = self.db.query(Invoice).filter(Invoice.id == inv1["id"]).first()
        prod_lines = [it for it in inv_obj.items if it.item_type == "product"]
        self.assertEqual(len(prod_lines), 1)
        self.assertEqual(prod_lines[0].quantity, 3.0)
        self.assertEqual(prod_lines[0].title, "آمریکانو")

        # Session stays active, table stays Occupied, remaining unpaid qty == 2
        self.db.refresh(self.session)
        self.assertEqual(self.session.status, "active")
        preview2 = calculate_checkout_preview(self.db, self.session.id)
        unpaid_preview2 = [x for x in preview2["orders_items"] if not x["is_paid"]]
        self.assertEqual(len(unpaid_preview2), 1)
        self.assertEqual(unpaid_preview2[0]["quantity"], 2)
        self.assertEqual(preview2["orders_fee"], 160000.0)

        # Table visual card accurately counts 2 remaining unpaid units
        cards = get_visual_tables(db=self.db, current_user=self.admin)
        bg_card = next(c for c in cards if c.id == self.bg_table.id)
        self.assertEqual(bg_card.unpaid_orders_count, 2)
        self.assertEqual(bg_card.unpaid_orders_total, 160000.0)

    # ------------------------------------------------------------------
    # 4. Validation & Concurrent Settlement Protection
    # ------------------------------------------------------------------
    def test_block_empty_overselected_and_concurrent_settlement(self):
        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[OrderItemCreate(product_id=self.americano.id, quantity=5, is_shared=True)],
            ),
            db=self.db,
            current_user=self.admin,
        )
        item = self.db.query(OrderItem).filter(OrderItem.order_id == order.id).first()
        initial_version = item.version

        # 4a. Block empty selection (0 units selected) -> 400
        with self.assertRaises(HTTPException) as ctx_empty:
            checkout_table_logic(
                db=self.db,
                table_id=self.nbg_table.id,
                payload=CheckoutCreate(
                    payment_method="card",
                    selected_order_item_quantities={item.id: 0},
                ),
                current_user_id=self.admin.id,
            )
        self.assertEqual(ctx_empty.exception.status_code, 400)

        # 4b. Block over-selection (6 > 5) -> 409
        with self.assertRaises(HTTPException) as ctx_over:
            checkout_table_logic(
                db=self.db,
                table_id=self.nbg_table.id,
                payload=CheckoutCreate(
                    payment_method="card",
                    selected_order_item_quantities={item.id: 6},
                ),
                current_user_id=self.admin.id,
            )
        self.assertEqual(ctx_over.exception.status_code, 409)

        # 4c. Concurrent settlement: Cashier A settles 3 units, Cashier B tries to settle 3 with stale version -> 409
        checkout_table_logic(
            db=self.db,
            table_id=self.nbg_table.id,
            payload=CheckoutCreate(
                payment_method="card",
                selected_order_item_quantities={item.id: 3},
                expected_item_versions={item.id: initial_version},
                is_early_settlement=True,
            ),
            current_user_id=self.admin.id,
        )
        with self.assertRaises(HTTPException) as ctx_stale_ver:
            checkout_table_logic(
                db=self.db,
                table_id=self.nbg_table.id,
                payload=CheckoutCreate(
                    payment_method="card",
                    selected_order_item_quantities={item.id: 1},
                    expected_item_versions={item.id: initial_version},
                    is_early_settlement=True,
                ),
                current_user_id=self.admin.id,
            )
        self.assertEqual(ctx_stale_ver.exception.status_code, 409)

        # Even without version map, trying to settle 3 when only 2 remain -> 409
        with self.assertRaises(HTTPException) as ctx_over_after:
            checkout_table_logic(
                db=self.db,
                table_id=self.nbg_table.id,
                payload=CheckoutCreate(
                    payment_method="card",
                    selected_order_item_quantities={item.id: 3},
                    is_early_settlement=True,
                ),
                current_user_id=self.admin.id,
            )
        self.assertEqual(ctx_over_after.exception.status_code, 409)

    # ------------------------------------------------------------------
    # 5. Grouped Invoice Rendering, Pre-Invoice, Thermal Receipt & Excel
    # ------------------------------------------------------------------
    def test_grouped_invoice_html_preinvoice_thermal_and_excel(self):
        # Create order with 2 Americanos (no note) + 1 Americano (with note)
        order = create_order(
            OrderCreate(
                table_id=self.nbg_table.id,
                items=[
                    OrderItemCreate(product_id=self.americano.id, quantity=2, is_shared=True),
                    OrderItemCreate(product_id=self.americano.id, quantity=1, is_shared=True, notes="بدون شکر"),
                ],
            ),
            db=self.db,
            current_user=self.admin,
        )
        # Pre-invoice HTML shows grouped line `۲ عدد` + separate `۱ عدد` with note
        prov_resp = print_provisional_table_invoice_html(
            table_id=self.nbg_table.id,
            db=self.db,
            current_user=self.admin,
        )
        prov_html = prov_resp.body.decode("utf-8")
        self.assertIn('dir="rtl"', prov_html)
        self.assertIn("۲ عدد", prov_html)
        self.assertIn("بدون شکر", prov_html)
        self.assertIn("white-space: nowrap", prov_html)

        # Thermal provisional receipt text
        prov_preview = get_table_checkout_preview(self.db, self.nbg_table.id)
        prov_txt = format_provisional_invoice_receipt_text(prov_preview, cafe_name="کافه تست")
        self.assertIn("آمریکانو — ۲ عدد", prov_txt)
        self.assertIn("آمریکانو [بدون شکر] — ۱ عدد", prov_txt)

        # Full settle -> final invoice print, thermal text, and Excel export
        inv = checkout_table_logic(
            db=self.db,
            table_id=self.nbg_table.id,
            payload=CheckoutCreate(payment_method="card"),
            current_user_id=self.admin.id,
        )
        final_resp = print_invoice_html(invoice_id=inv.id, db=self.db, current_user=self.admin)
        final_html = final_resp.body.decode("utf-8")
        self.assertIn("۲ عدد", final_html)
        self.assertIn("بدون شکر", final_html)
        self.assertNotIn("آمریکانو</td>\n          <td class=\"col-qty\">۱ عدد</td>\n          <td class=\"col-num\">۸۰,۰۰۰</td>\n          <td class=\"col-num col-total\">۸۰,۰۰۰</td>\n        </tr>\n        <tr>\n          <td class=\"col-idx\">۲</td>\n          <td class=\"col-title\">آمریکانو</td>", final_html)

        thermal_txt = format_invoice_receipt_text(inv, cafe_name="کافه تست")
        self.assertIn("آمریکانو — ۲ عدد", thermal_txt)
        self.assertIn("آمریکانو [بدون شکر] — ۱ عدد", thermal_txt)

        _, excel_items = _extract_invoice_and_items_data([inv])
        self.assertEqual(len(excel_items), 2)
        qtys = sorted(r["qty"] for r in excel_items)
        self.assertEqual(qtys, [1, 2])

    # ------------------------------------------------------------------
    # 6. Safe Open-Order Normalization & Historical Preservation
    # ------------------------------------------------------------------
    def test_normalize_open_orders_merges_duplicates_and_preserves_history(self):
        # Legacy OPEN order with 3 duplicate qty=1 Americanos + 1 noted Americano
        open_ord = Order(
            table_id=self.nbg_table.id,
            status="delivered",
            payment_status="unpaid",
            total_price=320000.0,
        )
        self.db.add(open_ord)
        self.db.flush()
        for _ in range(3):
            self.db.add(OrderItem(
                order_id=open_ord.id,
                product_id=self.americano.id,
                quantity=1,
                unit_price=80000.0,
                total_price=80000.0,
                is_shared=True,
                is_paid=False,
            ))
        self.db.add(OrderItem(
            order_id=open_ord.id,
            product_id=self.americano.id,
            quantity=1,
            unit_price=80000.0,
            total_price=80000.0,
            is_shared=True,
            is_paid=False,
            notes="کم‌شیر",
        ))

        # Historical PAID order with 2 qty=1 rows MUST NOT be mutated
        hist_ord = Order(
            table_id=self.nbg_table.id,
            status="delivered",
            payment_status="paid",
            total_price=160000.0,
        )
        self.db.add(hist_ord)
        self.db.flush()
        for _ in range(2):
            self.db.add(OrderItem(
                order_id=hist_ord.id,
                product_id=self.americano.id,
                quantity=1,
                unit_price=80000.0,
                total_price=80000.0,
                is_shared=True,
                is_paid=True,
            ))
        self.db.commit()

        stats = normalize_open_orders(self.db, commit=True)
        self.assertEqual(stats["rows_merged"], 2)

        open_items = self.db.query(OrderItem).filter(OrderItem.order_id == open_ord.id).all()
        self.assertEqual(len(open_items), 2)
        by_note = {it.notes: it.quantity for it in open_items}
        self.assertEqual(by_note[None], 3)
        self.assertEqual(by_note["کم‌شیر"], 1)

        # Historical paid order untouched!
        hist_items = self.db.query(OrderItem).filter(OrderItem.order_id == hist_ord.id).all()
        self.assertEqual(len(hist_items), 2)

    # ------------------------------------------------------------------
    # 7. Kitchen/Bar Receipt Diff & Per-Item Notes
    # ------------------------------------------------------------------
    def test_kitchen_routing_preserves_total_quantity_and_per_item_notes(self):
        current_items = [
            {"title": "آمریکانو", "quantity": 2, "product_id": self.americano.id, "notes": None},
            {"title": "آمریکانو", "quantity": 1, "product_id": self.americano.id, "notes": "بدون شکر"},
        ]
        current_dict = {}
        for it in current_items:
            current_dict[it["title"]] = current_dict.get(it["title"], 0.0) + float(it["quantity"])
        diffs = _attach_notes_to_diffs(compute_kitchen_diff({}, current_dict), current_items)
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0]["title"], "آمریکانو")
        self.assertEqual(diffs[0]["new_quantity"], 3.0)
        self.assertIn("بدون شکر", diffs[0]["notes"])
        self.assertIn("1 عدد", diffs[0]["notes"])


if __name__ == "__main__":
    unittest.main()
