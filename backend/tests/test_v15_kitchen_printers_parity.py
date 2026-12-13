"""
Automated tests for all 7 v15 requirements:
1. Per-item kitchen notes (validation, trimming, multiline Persian, zero price effect)
2. Reference kitchen & correction receipt layout (kitchen.pdf & kitchen edit.pdf) + short receipt number
3. Persian RTL thermal raster rendering (mixed Persian/English/numbers/punctuation/multiline notes)
4. OS connected printer discovery & configuration
5. Kitchen receipt history & immutable snapshot resend
6. Settings print preview parity with actual printed output
7. Pre-settlement provisional invoice vs final invoice parity (shared unified renderer)
"""
import sys
import types
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import sqlalchemy  # noqa: F401
except ImportError:
    from unittest.mock import MagicMock
    import datetime
    sa_mod = types.ModuleType("sqlalchemy")
    sa_orm = types.ModuleType("sqlalchemy.orm")
    sa_ext = types.ModuleType("sqlalchemy.ext")
    sa_dec = types.ModuleType("sqlalchemy.ext.declarative")

    class _DummyCol:
        def __init__(self, *a, **kw): self.name = None
        def __set_name__(self, owner, name): self.owner = owner; self.name = name
        def __eq__(self, o): return (self.name, "==", o)
        def in_(self, o): return (self.name, "in", o)

    sa_mod.Column = _DummyCol
    sa_mod.Integer = int
    sa_mod.String = lambda *a, **kw: str
    sa_mod.Boolean = bool
    sa_mod.DateTime = datetime.datetime
    sa_mod.Float = float
    sa_mod.Text = str
    sa_mod.ForeignKey = lambda *a, **kw: None
    sa_mod.UniqueConstraint = lambda *a, **kw: None
    sa_mod.func = MagicMock()
    sa_orm.Session = object
    sa_orm.relationship = lambda *a, **kw: None
    sa_dec.declarative_base = lambda: type("Base", (), {})
    sys.modules["sqlalchemy"] = sa_mod
    sys.modules["sqlalchemy.orm"] = sa_orm
    sys.modules["sqlalchemy.ext"] = sa_ext
    sys.modules["sqlalchemy.ext.declarative"] = sa_dec

    db_mod = types.ModuleType("app.core.database")
    db_mod.Base = type("Base", (), {})
    db_mod.SessionLocal = MagicMock()
    sys.modules["app.core.database"] = db_mod

    models_pkg = types.ModuleType("app.models")
    models_pkg.__path__ = [str(BACKEND_DIR / "app" / "models")]
    sys.modules["app.models"] = models_pkg

from app.schemas.order import OrderItemCreate, OrderItemUpdate
from app.services.receipt_renderer import (
    build_kitchen_receipt_snapshot,
    build_sample_kitchen_snapshot,
    extract_short_receipt_number,
    format_status_cell_fa,
    render_kitchen_receipt_html,
    render_kitchen_receipt_to_image,
    sanitize_item_note,
)
from app.services.invoice_renderer import (
    build_invoice_data_from_preview,
    build_sample_invoice_data,
    render_invoice_receipt_to_image,
    render_unified_invoice_html,
)
from app.services.print_template_service import render_print_preview_html
from app.services.kitchen_printer_service import discover_os_printers, image_to_escpos_raster


class TestV15KitchenPrintersParity(unittest.TestCase):
    # 1. Per-item kitchen notes
    def test_item_notes_validation_trimming_and_multiline(self):
        self.assertIsNone(sanitize_item_note("   \n  "))
        self.assertEqual(sanitize_item_note("  بدون سس\r\nکم نمک  "), "بدون سس\nکم نمک")
        long_note = "الف" * 400
        self.assertEqual(len(sanitize_item_note(long_note, max_length=250)), 250)

        oi = OrderItemCreate(product_id=1, quantity=2, notes="کم شکر آماده شود")
        self.assertEqual(oi.notes, "کم شکر آماده شود")
        ou = OrderItemUpdate(quantity=2, notes="بسیار برشته")
        self.assertEqual(ou.notes, "بسیار برشته")

    # 2. Short receipt number & standard/correction receipt layout
    def test_short_receipt_number_and_reference_receipt_layouts(self):
        self.assertEqual(extract_short_receipt_number("KT-20261127-147"), "147")
        self.assertEqual(extract_short_receipt_number("KT-20261127183000-0", fallback_id=89), "89")

        self.assertEqual(format_status_cell_fa("added", 1, 1, is_correction=False), "جدید")
        self.assertEqual(format_status_cell_fa("cancelled", -1, 0, is_correction=True), "حذف")
        self.assertEqual(format_status_cell_fa("increased", 2, 4, is_correction=True), "+۲")
        self.assertEqual(format_status_cell_fa("decreased", -1, 2, is_correction=True), "-۱")

        std_snap = build_sample_kitchen_snapshot(is_correction=False)
        std_html = render_kitchen_receipt_html(std_snap, font_family="Vazirmatn", font_size=20)
        self.assertNotIn("**اصلاحی**", std_html)
        self.assertIn("شماره: ۱۴۷", std_html)
        self.assertIn("سفارش گیرنده: مهیار", std_html)
        self.assertIn("میز: ۱۴", std_html)
        self.assertIn("ردیف", std_html)
        self.assertIn("آیتم", std_html)
        self.assertIn("تعداد", std_html)
        self.assertIn("وضعیت", std_html)
        self.assertIn("کم شکر آماده شود", std_html)

        corr_snap = build_sample_kitchen_snapshot(is_correction=True)
        corr_html = render_kitchen_receipt_html(corr_snap, font_family="Vazirmatn", font_size=20)
        self.assertIn("**اصلاحی**", corr_html)
        self.assertIn("حذف", corr_html)
        self.assertIn("+۲", corr_html)
        self.assertIn("-۱", corr_html)
        self.assertIn("جدید", corr_html)

    # 3. Persian RTL thermal raster rendering (mixed Persian/English/numbers/multiline notes)
    def test_kitchen_receipt_thermal_raster_rendering_80mm_and_58mm(self):
        snap = build_kitchen_receipt_snapshot(
            ticket_number="KT-20261127-147",
            ticket_id=147,
            table_label="میز ۱۴ VIP",
            recipient_name="مهیار",
            is_correction=True,
            items=[
                {
                    "title": "لاته فندقی Iced Latte XL",
                    "notes": "کم شکر آماده شود\nبا شیر بادام (Almond Milk) - بدون یخ!",
                    "quantity": 12,
                    "delta": 2,
                    "change_type": "increased",
                },
                {
                    "title": "ماشروم برگر مخصوص سرآشپز با نان تست شده",
                    "notes": "بدون سس",
                    "quantity": 0,
                    "delta": -1,
                    "change_type": "cancelled",
                },
            ],
        )
        img80 = render_kitchen_receipt_to_image(snap, paper_width="80mm", font_family="Vazirmatn", font_size=20)
        self.assertEqual(img80.size[0], 576)
        self.assertGreater(img80.size[1], 180)

        img58 = render_kitchen_receipt_to_image(snap, paper_width="58mm", font_family="DejaVuSans", font_size=18)
        self.assertEqual(img58.size[0], 384)
        self.assertGreater(img58.size[1], 180)

    # 4. OS connected printer discovery
    def test_os_printer_discovery_and_router_wiring(self):
        res = discover_os_printers()
        self.assertIn("printers", res)
        self.assertIsInstance(res["printers"], list)
        self.assertIn("message", res)

        printers_src = (BACKEND_DIR / "app/api/v1/printers.py").read_text(encoding="utf-8")
        self.assertIn('/os/discover', printers_src)
        self.assertIn('"os"', printers_src)

    # 5. Kitchen receipt history & immutable snapshot resend
    def test_kitchen_receipt_history_and_immutable_resend_wiring(self):
        kt_src = (BACKEND_DIR / "app/api/v1/kitchen_tickets.py").read_text(encoding="utf-8")
        self.assertIn('@router.get("/history")', kt_src)
        self.assertIn('@router.post("/{ticket_id}/resend"', kt_src)
        self.assertIn('action="RESEND_KITCHEN_TICKET"', kt_src)
        self.assertIn("stored_snapshot = json.loads(ticket.snapshot_json)", kt_src)

    # 6. Settings print preview parity with real renderers
    def test_settings_preview_matches_real_renderers_exactly(self):
        prev_std = render_print_preview_html(
            doc_type="kitchen", cafe_name="کافه بردگیم", font_family="Vazirmatn", font_size=20, paper_width="80mm"
        )
        real_std = render_kitchen_receipt_html(
            build_sample_kitchen_snapshot(is_correction=False),
            font_family="Vazirmatn",
            font_size=20,
            paper_width="80mm",
        )
        self.assertEqual(prev_std, real_std)

        prev_corr = render_print_preview_html(
            doc_type="kitchen_edit", cafe_name="کافه بردگیم", font_family="Vazirmatn", font_size=20, paper_width="80mm"
        )
        real_corr = render_kitchen_receipt_html(
            build_sample_kitchen_snapshot(is_correction=True),
            font_family="Vazirmatn",
            font_size=20,
            paper_width="80mm",
        )
        self.assertEqual(prev_corr, real_corr)

        prev_inv = render_print_preview_html(
            doc_type="invoice", cafe_name="کافه بردگیم", font_family="Vazirmatn", font_size=10, paper_width="80mm"
        )
        real_inv = render_unified_invoice_html(
            build_sample_invoice_data(cafe_name="کافه بردگیم"),
            font_family="Vazirmatn",
            font_size=10,
            paper_width="80mm",
        )
        self.assertEqual(prev_inv, real_inv)

    # 7. Pre-settlement provisional invoice vs final invoice parity
    def test_pre_invoice_and_final_invoice_share_exact_template_and_calculations(self):
        base = build_sample_invoice_data(cafe_name="کافه بردگیم")
        final_html = render_unified_invoice_html({**base, "is_provisional": False}, font_family="Vazirmatn", font_size=10)
        pre_html = render_unified_invoice_html({**base, "is_provisional": True}, font_family="Vazirmatn", font_size=10)

        # Both share identical table structure, CSS, items, and totals
        self.assertIn("table.inv-table", final_html)
        self.assertIn("table.inv-table", pre_html)
        self.assertIn("۹۲۳٬۵۰۰ تومان", final_html)
        self.assertIn("۹۲۳٬۵۰۰ تومان", pre_html)
        # Provisional badge only on pre-invoice
        self.assertNotIn("پیش‌فاکتور موقت", final_html)
        self.assertIn("پیش‌فاکتور موقت", pre_html)

        # Both endpoints use render_unified_invoice_html
        inv_src = (BACKEND_DIR / "app/api/v1/invoices.py").read_text(encoding="utf-8")
        tbl_src = (BACKEND_DIR / "app/api/v1/tables.py").read_text(encoding="utf-8")
        self.assertIn("render_unified_invoice_html", inv_src)
        self.assertIn("render_unified_invoice_html", tbl_src)

    # 8. Network/OS/USB raster output uses the exact same POS template as browser print
    def test_pre_invoice_raster_matches_shared_pos_template(self):
        preview = {
            "table_name": "میز ۶",
            "table_number": 6,
            "game_fee": 370000.0,
            "game_services_items": [
                {"title": "مافیا", "quantity": 1, "total_price": 50000.0, "is_paid": False},
            ],
            "orders_items": [
                {"title": "گاتوآفو", "quantity": 2, "unit_price": 319000.0, "total_price": 638000.0},
            ],
            "subtotal": 1008000.0,
            "discount_amount": 0.0,
            "tax_enabled": False,
            "tax_amount": 0.0,
            "final_amount": 1008000.0,
            "participants": [
                {"name": "بازیکن ۱", "billable_minutes": 120, "total_charge": 80000.0, "is_club_member": False},
            ],
            "customers": [],
        }
        data = build_invoice_data_from_preview(preview, cafe_name="کافه تست")
        # game_fee already includes unpaid game services; it must not be double-counted.
        self.assertEqual(data["game_service_fee"], 370000.0)
        self.assertEqual(data["orders_total"], 638000.0)

        html = render_unified_invoice_html(data, font_family="Vazirmatn", font_size=10)
        self.assertIn("table.inv-table", html)
        self.assertIn("شرح کالا/خدمات", html)
        self.assertIn("جمع خدمات بازی:", html)
        self.assertIn("۳۷۰٬۰۰۰ تومان", html)
        self.assertIn("۶۳۸٬۰۰۰ تومان", html)

        img = render_invoice_receipt_to_image(data, paper_width="80mm", font_size=20)
        self.assertEqual(img.size[0], 576)
        self.assertGreater(sum(1 for px in img.getdata() if px == 0), 1000)
        raster = image_to_escpos_raster(img)
        self.assertGreater(len(raster), 1000)


if __name__ == "__main__":
    unittest.main()
