"""
Automated tests for all 8 requirements in v13:
1. Pre-settlement provisional invoice printing (all staff roles, read-only)
2. Customizable invoice & kitchen/bar receipt templates (fonts, sizes, previews, raster)
3. Targeted settlement discounts (boardgame / cafe / invoice, fixed & percentage, legacy compat)
4. USB printer support (discovery, ESC/POS write, Persian errors, routing)
5. Safe data-preserving installer updates (update.sh, update.ps1, start.sh --update)
6. Inactive menu item server-side & UI enforcement
7. Non-rounded menu prices (e.g., 500 Toman, decimal prices)
8. Standalone public Persian RTL HTML menu export (active-only, XSS-safe, boardgame pricing)
"""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Reuse minimal SQLAlchemy stub if sqlalchemy is not installed in test env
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

from app.services.discount_service import calculate_settlement_discount
from app.services.print_template_service import (
    validate_font_family,
    validate_invoice_font_size,
    validate_receipt_font_size,
    render_print_preview_html,
    get_css_font_stack,
)
from app.services.html_menu_service import generate_public_html_menu
from app.services.kitchen_printer_service import (
    discover_usb_printers,
    send_to_usb_printer,
    render_ticket_to_image,
    format_provisional_invoice_receipt_text,
)
from app.schemas.order import ProductCreate, ProductUpdate


class TestV13Features(unittest.TestCase):
    # 1. Targeted Settlement Discounts
    def test_targeted_discounts_boardgame_cafe_invoice_fixed_and_percent(self):
        # 10% on boardgame only (after 20,000 membership discount on 200,000 boardgame -> base 180,000 -> 18,000)
        r_bg = calculate_settlement_discount(
            boardgame_fee=200000,
            cafe_fee=100000,
            membership_discount=20000,
            discount_target="boardgame",
            discount_type="percent",
            discount_value=10,
        )
        self.assertEqual(r_bg["custom_discount_amount"], 18000.0)
        self.assertEqual(r_bg["total_discount"], 38000.0)
        self.assertEqual(r_bg["taxable_base"], 262000.0)
        self.assertIn("هزینه بردگیم", r_bg["summary_fa"])

        # 25% on cafe only (100,000 * 25% = 25,000)
        r_cafe = calculate_settlement_discount(
            boardgame_fee=200000,
            cafe_fee=100000,
            membership_discount=0,
            discount_target="cafe",
            discount_type="percent",
            discount_value=25,
        )
        self.assertEqual(r_cafe["custom_discount_amount"], 25000.0)
        self.assertEqual(r_cafe["taxable_base"], 275000.0)

        # Fixed discount on cafe capped at cafe subtotal (cannot exceed cafe_fee=50,000)
        r_cap = calculate_settlement_discount(
            boardgame_fee=200000,
            cafe_fee=50000,
            discount_target="cafe",
            discount_type="fixed",
            discount_value=90000,
        )
        self.assertEqual(r_cap["custom_discount_amount"], 50000.0)
        self.assertEqual(r_cap["taxable_base"], 200000.0)

        # Entire invoice percentage (20% of 300,000 = 60,000)
        r_inv = calculate_settlement_discount(
            boardgame_fee=200000,
            cafe_fee=100000,
            discount_target="invoice",
            discount_type="percent",
            discount_value=20,
        )
        self.assertEqual(r_inv["custom_discount_amount"], 60000.0)
        self.assertEqual(r_inv["taxable_base"], 240000.0)

        # Backward compatibility: legacy custom_discount_amount only
        r_legacy = calculate_settlement_discount(
            boardgame_fee=150000,
            cafe_fee=50000,
            legacy_custom_discount_amount=15000,
        )
        self.assertEqual(r_legacy["custom_discount_amount"], 15000.0)
        self.assertEqual(r_legacy["discount_target"], "invoice")
        self.assertEqual(r_legacy["discount_type"], "fixed")

        # Invalid negative or >100% rejected
        with self.assertRaises(ValueError):
            calculate_settlement_discount(boardgame_fee=100000, cafe_fee=0, discount_type="fixed", discount_value=-500)
        with self.assertRaises(ValueError):
            calculate_settlement_discount(boardgame_fee=100000, cafe_fee=0, discount_type="percent", discount_value=120)

    # 2. Customizable Print Templates & Persian Previews
    def test_print_template_validation_previews_and_thermal_raster(self):
        self.assertEqual(validate_font_family("Vazirmatn"), "Vazirmatn")
        self.assertEqual(validate_font_family("DejaVuSans"), "DejaVuSans")
        with self.assertRaises(ValueError):
            validate_font_family("UnsupportedFontXYZ")

        self.assertEqual(validate_invoice_font_size(12), 12)
        with self.assertRaises(ValueError):
            validate_invoice_font_size(30)

        self.assertEqual(validate_receipt_font_size(22), 22)
        with self.assertRaises(ValueError):
            validate_receipt_font_size(6)

        inv_html = render_print_preview_html(
            doc_type="invoice", cafe_name="کافه تستی", font_family="DejaVuSans", font_size=11
        )
        self.assertIn('dir="rtl"', inv_html)
        self.assertIn("11pt", inv_html)
        self.assertIn("DejaVu Sans", inv_html)

        rec_html = render_print_preview_html(
            doc_type="receipt", cafe_name="کافه تستی", font_family="Vazirmatn", font_size=22
        )
        self.assertIn("لاته فندقی", rec_html)
        self.assertIn("Vazirmatn", rec_html)

        # Render thermal bitmap with custom font & size without error
        img = render_ticket_to_image("تست فیش فارسی\nلاته × ۲", paper_width="80mm", font_family="DejaVuSans", font_size=22)
        self.assertEqual(img.size[0], 576)
        self.assertGreater(img.size[1], 40)

    # 3. Pre-Settlement Provisional Invoice Print (Permissions & Read-Only)
    def test_provisional_invoice_permissions_and_receipt_text(self):
        tables_src = (BACKEND_DIR / "app/api/v1/tables.py").read_text(encoding="utf-8")
        idx = tables_src.index("def print_provisional_table_invoice_html(")
        sig = tables_src[idx:tables_src.index("):", idx)]
        self.assertIn("require_salon_or_above", sig)
        self.assertIn("پیش‌فاکتور موقت", tables_src)

        txt = format_provisional_invoice_receipt_text(
            {
                "table_name": "میز ۴",
                "game_fee": 160000,
                "orders_items": [{"product_name": "لاته", "quantity": 2, "total_price": 250000}],
                "subtotal": 410000,
                "discount_amount": 0,
                "tax_amount": 0,
                "final_amount": 410000,
            },
            cafe_name="کافه تست",
        )
        self.assertIn("پیش‌فاکتور موقت", txt)
        self.assertIn("لاته", txt)

    # 4. USB Printer Support
    def test_usb_printer_discovery_write_and_error_handling(self):
        disc = discover_usb_printers()
        self.assertIn("devices", disc)
        self.assertIsInstance(disc["devices"], list)

        # Writing to a simulated USB device file succeeds and outputs ESC/POS raster bytes
        with tempfile.NamedTemporaryFile(delete=False) as tf:
            dev_path = tf.name
        try:
            ok, err = send_to_usb_printer("تست چاپگر USB\nلاته × ۱", usb_device_path=dev_path, paper_width="80mm")
            self.assertTrue(ok, f"Expected USB write success, got: {err}")
            data = Path(dev_path).read_bytes()
            self.assertTrue(data.startswith(b"\x1b@"))  # ESC/POS init
            self.assertIn(b"\x1dv0\x00", data)          # GS v 0 raster command
        finally:
            os.unlink(dev_path)

        # Non-existent device returns clear Persian error
        ok_bad, err_bad = send_to_usb_printer("تست", usb_device_path="/dev/usb/nonexistent_lp99")
        self.assertFalse(ok_bad)
        self.assertIn("یافت نشد", err_bad)

    # 5. Inactive Menu Items & Non-Rounded Prices
    def test_inactive_menu_item_rejection_and_non_rounded_prices(self):
        orders_src = (BACKEND_DIR / "app/api/v1/orders.py").read_text(encoding="utf-8")
        self.assertEqual(orders_src.count("در حال حاضر در منو غیرفعال است"), 2)

        # Non-rounded prices (e.g., 500 Toman, 1250.5) accepted cleanly
        p1 = ProductCreate(name="Water", persian_name="آب معدنی کوچک", category="نوشیدنی", price=500, is_available=True)
        self.assertEqual(p1.price, 500.0)
        p2 = ProductUpdate(price=1250.5)
        self.assertEqual(p2.price, 1250.5)

        # Frontend orders/page.tsx has no step="1000" restriction left
        orders_tsx = (PROJECT_ROOT / "frontend/src/app/orders/page.tsx").read_text(encoding="utf-8")
        self.assertNotIn('step="1000"', orders_tsx)

    # 6. Standalone Public HTML Menu Export
    def test_public_html_menu_export_active_only_xss_safe_and_pricing_header(self):
        items = [
            types.SimpleNamespace(
                persian_name="لاته <script>alert(1)</script>",
                category="نوشیدنی گرم",
                price=500,
                description="شیر تازه & اسپرسو",
                is_available=True,
            ),
            types.SimpleNamespace(
                persian_name="آیتم غیرفعال مخفی",
                category="نوشیدنی گرم",
                price=99000,
                description="نباید نمایش داده شود",
                is_available=False,
            ),
        ]
        html_out = generate_public_html_menu(
            cafe_name='کافه "بردگیم" <تست>',
            products=items,
            non_member_hourly_rate=80000,
            member_hourly_rate=60000,
            billing_interval_minutes=30,
            max_billable_hours=5,
        )
        self.assertIn('lang="fa" dir="rtl"', html_out)
        self.assertIn("<style>", html_out)
        # Active item present, inactive item absent
        self.assertIn("لاته &lt;script&gt;alert(1)&lt;/script&gt;", html_out)
        self.assertNotIn("<script>alert(1)</script>", html_out)
        self.assertNotIn("آیتم غیرفعال مخفی", html_out)
        # Non-rounded price 500 formatted in Persian digits
        self.assertIn("۵۰۰", html_out)
        # Prominent boardgame hourly pricing explanation included
        self.assertIn("۸۰,۰۰۰", html_out)
        self.assertIn("۶۰,۰۰۰", html_out)

        # Category filtering: exclude "نوشیدنی گرم" when only "غذا" is selected
        html_filtered = generate_public_html_menu(
            cafe_name="کافه تست",
            products=items,
            non_member_hourly_rate=80000,
            member_hourly_rate=60000,
            included_categories=["غذا"],
        )
        self.assertNotIn("نوشیدنی گرم", html_filtered)
        self.assertNotIn("لاته", html_filtered)

        # Verify tables.py imports calculate_checkout_preview (no ImportError) and api.ts never calls window.open
        tables_src = (BACKEND_DIR / "app/api/v1/tables.py").read_text(encoding="utf-8")
        self.assertIn("from app.services.session_service import calculate_checkout_preview", tables_src)
        api_ts = (PROJECT_ROOT / "frontend/src/lib/api.ts").read_text(encoding="utf-8")
        self.assertNotIn("window.open", api_ts)

    # 7. Safe Data-Preserving Update Scripts
    def test_safe_update_scripts_preserve_data_and_support_rollback(self):
        upd_sh = (PROJECT_ROOT / "update.sh").read_text(encoding="utf-8")
        upd_sh_code = "\n".join(ln for ln in upd_sh.splitlines() if not ln.lstrip().startswith("#"))
        self.assertNotIn("down -v", upd_sh_code)
        self.assertIn("pg_dump", upd_sh)
        self.assertIn("alembic upgrade head", upd_sh)
        self.assertIn("rollback()", upd_sh)

        upd_ps1 = (PROJECT_ROOT / "update.ps1").read_text(encoding="utf-8")
        self.assertNotIn("down -v", upd_ps1)
        self.assertIn("pg_dump", upd_ps1)
        self.assertIn("alembic upgrade head", upd_ps1)

        start_sh = (PROJECT_ROOT / "start.sh").read_text(encoding="utf-8")
        self.assertIn("--update|update)", start_sh)


if __name__ == "__main__":
    unittest.main()
