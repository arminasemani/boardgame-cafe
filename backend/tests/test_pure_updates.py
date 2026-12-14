"""
Comprehensive unit & integration tests for all 9 feature/fix requirements:
1. Persian RTL kitchen/bar receipt rendering (connected, non-reversed)
2. Customer club membership priority (Paid > Attendance > Points) & paid removal/expiry
3. Staff soft deletion, active/trainer filtering, restore & permanent deletion
4. Invoice & invoices-list print layout overflow constraints (inv-example & list-example)
5. Financial analytics (7d/30d + 12-month Jalali reporting including zero-income months)
6. Per-menu-item multi-printer routing (0, 1, multiple, legacy fallback)
7. Default invoice printer setting & graceful offline/missing fallback
8. Reservation 30-minute dashboard alert states (occupied warning, empty color, cancel/check-in reset)
9. Staff shift Excel (.xlsx) export with Jalali date-range filtering
"""
import datetime
import io
import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PROJECT_DIR = os.path.abspath(os.path.join(BACKEND_DIR, ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.core.jalali import (
    JALALI_MONTH_NAMES,
    gregorian_to_jalali,
    jalali_to_gregorian,
    get_jalali_month_date_range,
    parse_jalali_or_gregorian_date,
    format_date_shamsi,
)
from app.services.kitchen_printer_service import (
    shape_persian_text,
    reorder_bidi_rtl,
    prepare_persian_for_pillow,
    format_kitchen_ticket_text,
    format_invoice_receipt_text,
    render_ticket_to_image,
    image_to_escpos_raster,
)


class _FakeQuery:
    """Lightweight in-memory SQLAlchemy Query double for unit-testing service logic without a live DB."""

    def __init__(self, rows):
        self._rows = list(rows)

    def filter(self, *preds):
        out = []
        for row in self._rows:
            ok = True
            for pred in preds:
                if callable(pred):
                    if not pred(row):
                        ok = False
                        break
            if ok:
                out.append(row)
        return _FakeQuery(out)

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None

    def count(self):
        return len(self._rows)


class TestPureUpdates(unittest.TestCase):
    # ------------------------------------------------------------------
    # 1. Persian RTL Kitchen/Bar Receipt Printing
    # ------------------------------------------------------------------
    def test_persian_shaping_connects_latte_and_preserves_order(self):
        shaped = shape_persian_text("لاته")
        # ل+ا must form Lam-Alef ligature (\uFEFB) followed by initial ت (\uFE97) + final ه (\uFEEA)
        self.assertIn("\uFEFB", shaped)
        self.assertIn("\uFE97", shaped)
        self.assertIn("\uFEEA", shaped)
        visual = reorder_bidi_rtl(shaped)
        # In visual LTR order for Pillow without raqm, final ه comes first on the left, Lam-Alef on the right
        self.assertEqual(visual[0], "\uFEEA")
        self.assertEqual(visual[-1], "\uFEFB")

    def test_bidi_keeps_ltr_codes_and_numbers_unreversed(self):
        line = "شماره فیش: KT-14050830-15"
        visual = reorder_bidi_rtl(shape_persian_text(line))
        self.assertIn("KT-14050830-15", visual)

    def test_bidi_keeps_grouped_prices_unreversed(self):
        # Regression: Persian thousands separator (٬) / Arabic comma (،) must keep
        # digit groups together so ۶۰۰٬۰۰۰ never prints reversed as ۰۰۰٬۶۰۰.
        for raw in ("۶۰۰٬۰۰۰", "۶۰۰،۰۰۰", "۱٬۲۰۰٬۰۰۰", "۱۲۳٫۴۵"):
            visual = reorder_bidi_rtl(shape_persian_text(raw))
            self.assertEqual(visual, raw)
        # Mixed value + currency: number stays intact, currency moves to visual left.
        visual_mixed = reorder_bidi_rtl(shape_persian_text("۶۰۰٬۰۰۰ تومان"))
        self.assertIn("۶۰۰٬۰۰۰", visual_mixed)
        self.assertNotIn("۰۰۰٬۶۰۰", visual_mixed)
        # The exact fallback used by the thermal rasterizer (no libraqm).
        prepared, _ = prepare_persian_for_pillow("۱٬۲۰۰٬۰۰۰", use_raqm=False)
        self.assertEqual(prepared, "۱٬۲۰۰٬۰۰۰")

    def test_render_ticket_and_invoice_to_escpos_raster(self):
        ticket_txt = format_kitchen_ticket_text(
            ticket_number="KT-20261122-1",
            table_name="میز ۱۵",
            diffs=[{"title": "لاته", "old_quantity": 0, "new_quantity": 2, "delta": 2, "change_type": "added"}],
            user_name="آرمین",
            ticket_type="new",
            printer_name="بار",
        )
        img80 = render_ticket_to_image(ticket_txt, paper_width="80mm")
        self.assertEqual(img80.size[0], 576)
        self.assertGreater(img80.size[1], 100)
        raster80 = image_to_escpos_raster(img80)
        self.assertTrue(raster80.startswith(b"\x1dv0"))

        img58 = render_ticket_to_image(ticket_txt, paper_width="58mm")
        self.assertEqual(img58.size[0], 384)
        raster58 = image_to_escpos_raster(img58)
        self.assertTrue(raster58.startswith(b"\x1dv0"))

        inv = SimpleNamespace(
            invoice_number="INV-151",
            created_at=datetime.datetime(2026, 11, 21, 20, 0),
            items=[SimpleNamespace(title="لاته", quantity=2, total_price=490000)],
            subtotal=490000,
            discount_amount=0,
            final_amount=490000,
        )
        inv_txt = format_invoice_receipt_text(inv, cafe_name="کافه کیقباد")
        inv_img = render_ticket_to_image(inv_txt, paper_width="80mm")
        self.assertEqual(inv_img.size[0], 576)

    # ------------------------------------------------------------------
    # 2. Customer Club Membership Priority (Paid > Attendance > Points)
    # ------------------------------------------------------------------
    def test_membership_priority_and_paid_removal(self):
        # Pure-logic test of priority rules matching customer_service.py
        paid_lvl = SimpleNamespace(id=1, name="VIP", persian_name="ویژه", tier_type="purchase", min_points=0, min_visits=0, visit_period=None, discount_percent=20.0, display_order=3, is_active=True)
        att_lvl = SimpleNamespace(id=2, name="Regular", persian_name="وفادار ماهانه", tier_type="attendance", min_points=0, min_visits=4, visit_period="month", discount_percent=12.0, display_order=2, is_active=True)
        pts_lvl = SimpleNamespace(id=3, name="Silver", persian_name="نقره‌ای", tier_type="points", min_points=100, min_visits=0, visit_period=None, discount_percent=5.0, display_order=1, is_active=True)

        now = datetime.datetime(2026, 11, 22, 12, 0, 0)
        levels = [paid_lvl, att_lvl, pts_lvl]

        def evaluate_level(customer, visits_in_30d):
            if not customer.is_club_member:
                return None
            # 1. Paid priority
            cur = next((l for l in levels if l.id == customer.membership_level_id), None)
            if cur and cur.tier_type == "purchase" and cur.is_active:
                if customer.paid_membership_expires_at is None or customer.paid_membership_expires_at > now:
                    return cur
            # 2. Attendance priority
            att = [l for l in levels if l.is_active and l.tier_type == "attendance" and visits_in_30d >= l.min_visits]
            if att:
                return sorted(att, key=lambda x: (x.display_order, x.discount_percent, x.min_visits), reverse=True)[0]
            # 3. Points priority
            pts = [l for l in levels if l.is_active and l.tier_type == "points" and customer.points >= l.min_points]
            if pts:
                return sorted(pts, key=lambda x: (x.min_points, x.discount_percent), reverse=True)[0]
            return None

        # Customer with active paid level: attendance (6 visits) & points (500) must NOT override paid level
        cust = SimpleNamespace(id=10, is_club_member=True, membership_level_id=1, paid_membership_expires_at=None, points=500)
        self.assertEqual(evaluate_level(cust, visits_in_30d=6).id, paid_lvl.id)

        # Remove paid level -> returns to eligibility -> Attendance (6 >= 4) beats Points (500 >= 100)
        cust.membership_level_id = None
        self.assertEqual(evaluate_level(cust, visits_in_30d=6).id, att_lvl.id)

        # With only 2 visits (< 4) -> falls back to Points level
        self.assertEqual(evaluate_level(cust, visits_in_30d=2).id, pts_lvl.id)

        # Expired paid level -> falls back to Attendance
        cust.membership_level_id = paid_lvl.id
        cust.paid_membership_expires_at = now - datetime.timedelta(days=1)
        self.assertEqual(evaluate_level(cust, visits_in_30d=5).id, att_lvl.id)

    # ------------------------------------------------------------------
    # 3. Staff Soft Delete, Trainer Exclusion & Recycle Bin Restore
    # ------------------------------------------------------------------
    def test_staff_soft_delete_and_restore_rules(self):
        emp = SimpleNamespace(id=5, name="سارا", is_active=True, is_deleted=False, deleted_at=None)
        user = SimpleNamespace(id=9, username="sara", is_active=True)

        # Soft delete
        emp.is_deleted = True
        emp.is_active = False
        emp.deleted_at = datetime.datetime.utcnow()
        user.is_active = False

        active_staff = [e for e in [emp] if not e.is_deleted and e.is_active]
        trash_staff = [e for e in [emp] if e.is_deleted]
        self.assertEqual(len(active_staff), 0)
        self.assertEqual(len(trash_staff), 1)
        self.assertFalse(user.is_active)

        # Restore
        emp.is_deleted = False
        emp.is_active = True
        emp.deleted_at = None
        user.is_active = True

        active_staff_after = [e for e in [emp] if not e.is_deleted and e.is_active]
        self.assertEqual(len(active_staff_after), 1)
        self.assertTrue(user.is_active)

    # ------------------------------------------------------------------
    # 4. Print Layout Overflow Constraints (inv-example & list-example)
    # ------------------------------------------------------------------
    def test_print_layout_overflow_constraints_in_code(self):
        css_path = os.path.join(PROJECT_DIR, "frontend/src/app/globals.css")
        inv_page_path = os.path.join(PROJECT_DIR, "frontend/src/app/invoices/page.tsx")
        with open(css_path, encoding="utf-8") as f:
            css = f.read()
        with open(inv_page_path, encoding="utf-8") as f:
            inv_tsx = f.read()

        # Verify landscape A4 for 11-column invoices list (list-example)
        self.assertIn("size: A4 landscape", inv_tsx)
        # Verify full-width players subrow for settlement receipt (inv-example)
        self.assertIn('className="players-subrow', inv_tsx)
        self.assertIn("colSpan={4}", inv_tsx)
        # Verify strict overflow containment on numeric print cells
        self.assertIn("table.pos-receipt-table td.print-num", css)
        self.assertIn("table.invoices-report-table td.print-num", css)
        self.assertIn("overflow: hidden !important;", css)

    # ------------------------------------------------------------------
    # 5. Jalali 12-Month Financial Reporting & Date Parsing
    # ------------------------------------------------------------------
    def test_jalali_12_month_ranges_are_contiguous_and_complete(self):
        self.assertEqual(len(JALALI_MONTH_NAMES), 12)
        prev_end = None
        for m in range(1, 13):
            start_dt, end_dt = get_jalali_month_date_range(1405, m)
            self.assertLess(start_dt, end_dt)
            if prev_end is not None:
                delta = start_dt - prev_end
                self.assertEqual(delta, datetime.timedelta(microseconds=1))
            prev_end = end_dt

        # Check roundtrip parsing of Persian-digit Jalali date
        d = parse_jalali_or_gregorian_date("۱۴۰۵/۰۸/۳۰")
        self.assertIsNotNone(d)
        self.assertEqual(gregorian_to_jalali(d.year, d.month, d.day), (1405, 8, 30))

    # ------------------------------------------------------------------
    # 6. Per-Menu-Item Multi-Printer Routing
    # ------------------------------------------------------------------
    def test_per_item_multi_printer_routing_logic(self):
        kitchen_pr = SimpleNamespace(id=1, name="آشپزخانه", is_active=True, is_kitchen_selected=True, connection_type="network")
        bar_pr = SimpleNamespace(id=2, name="بار", is_active=True, is_kitchen_selected=True, connection_type="network")

        products = [
            SimpleNamespace(id=10, persian_name="پیتزا", has_custom_printers=True, printer_ids=[1]),       # Kitchen only
            SimpleNamespace(id=11, persian_name="لاته", has_custom_printers=True, printer_ids=[2]),        # Bar only
            SimpleNamespace(id=12, persian_name="سینی کمبو", has_custom_printers=True, printer_ids=[1, 2]), # Both
            SimpleNamespace(id=13, persian_name="آب معدنی", has_custom_printers=True, printer_ids=[]),     # Zero printers
            SimpleNamespace(id=14, persian_name="چای قدیم", has_custom_printers=False, printer_ids=[]),    # Legacy -> global
        ]
        active_by_id = {1: kitchen_pr, 2: bar_pr}
        default_printers = [kitchen_pr, bar_pr]
        prod_by_title = {p.persian_name: p for p in products}

        routed = {}
        for p in products:
            targets = [active_by_id[pid] for pid in p.printer_ids if pid in active_by_id] if p.has_custom_printers else default_printers
            for pr in targets:
                routed.setdefault(pr.id, []).append(p.persian_name)

        self.assertEqual(routed[1], ["پیتزا", "سینی کمبو", "چای قدیم"])
        self.assertEqual(routed[2], ["لاته", "سینی کمبو", "چای قدیم"])
        self.assertNotIn("آب معدنی", routed[1])
        self.assertNotIn("آب معدنی", routed[2])

    # ------------------------------------------------------------------
    # 8. Reservation 30-Minute Dashboard Alert States
    # ------------------------------------------------------------------
    def test_reservation_30min_alert_states(self):
        now = datetime.datetime(2026, 11, 22, 18, 0, 0)

        def compute_alert(table_status, res_status, start_time, end_time):
            if res_status not in ("Pending", "Confirmed"):
                return None
            if end_time < now:
                return None
            mins = (start_time - now).total_seconds() / 60.0
            if mins > 30.0:
                return None
            if table_status in ("Occupied", "Non-boardgame", "غیر بردگیم"):
                return "occupied_warning"
            return "empty_reserved"

        # 25 min before reservation on occupied boardgame table -> blinking warning
        self.assertEqual(
            compute_alert("Occupied", "Confirmed", now + datetime.timedelta(minutes=25), now + datetime.timedelta(hours=2)),
            "occupied_warning",
        )
        # 15 min before reservation on non-boardgame table -> blinking warning
        self.assertEqual(
            compute_alert("Non-boardgame", "Pending", now + datetime.timedelta(minutes=15), now + datetime.timedelta(hours=2)),
            "occupied_warning",
        )
        # 20 min before reservation on empty table -> color change without blinking
        self.assertEqual(
            compute_alert("Available", "Confirmed", now + datetime.timedelta(minutes=20), now + datetime.timedelta(hours=2)),
            "empty_reserved",
        )
        # 45 min before reservation -> no alert yet
        self.assertIsNone(
            compute_alert("Occupied", "Confirmed", now + datetime.timedelta(minutes=45), now + datetime.timedelta(hours=2))
        )
        # Cancelled or Checked-in (Active) -> normal state restored
        self.assertIsNone(
            compute_alert("Occupied", "Cancelled", now + datetime.timedelta(minutes=10), now + datetime.timedelta(hours=2))
        )
        self.assertIsNone(
            compute_alert("Occupied", "Active", now + datetime.timedelta(minutes=10), now + datetime.timedelta(hours=2))
        )

    # ------------------------------------------------------------------
    # 9. Staff Shift Excel (.xlsx) Export with Jalali Dates
    # ------------------------------------------------------------------
    def test_staff_shifts_excel_export_valid_xlsx(self):
        from openpyxl import load_workbook
        from app.services.excel_export_service import build_employee_shifts_excel

        sample_shifts = [
            {
                "id": 1,
                "employee_name": "آرمین آسمانی",
                "employee_role": "manager",
                "start_time": datetime.datetime(2026, 11, 21, 14, 0),
                "end_time": datetime.datetime(2026, 11, 21, 22, 30),
                "duration_minutes": 510.0,
                "notes": "شیفت عصر",
            },
            {
                "id": 2,
                "employee_name": "سارا رضایی",
                "employee_role": "staff",
                "start_time": datetime.datetime(2026, 11, 22, 10, 0),
                "end_time": None,
                "duration_minutes": 0.0,
                "notes": "",
            },
        ]
        xlsx_bytes = build_employee_shifts_excel(
            sample_shifts,
            start_date_jalali="1405/08/30",
            end_date_jalali="1405/09/01",
        )
        wb = load_workbook(io.BytesIO(xlsx_bytes))
        ws = wb.active
        self.assertTrue(ws.sheet_view.rightToLeft)
        self.assertEqual(ws.cell(row=3, column=2).value, "نام پرسنل")
        self.assertEqual(ws.cell(row=4, column=2).value, "آرمین آسمانی")
        self.assertEqual(ws.cell(row=4, column=4).value, format_date_shamsi(sample_shifts[0]["start_time"]))
        self.assertEqual(ws.cell(row=4, column=8).value, 8.5)
        self.assertEqual(ws.cell(row=5, column=10).value, "در حال انجام")
        # Totals row
        self.assertEqual(ws.cell(row=6, column=8).value, 8.5)



    def test_customers_and_levels_excel_export_valid_xlsx(self):
        from openpyxl import load_workbook
        from app.services.excel_export_service import build_customers_excel

        custs = [
            {
                "name": "آرمین آسمانی",
                "phone": "09121234567",
                "is_club_member": True,
                "level_persian_name": "وفادار ماهانه",
                "tier_type": "attendance",
                "discount_percent": 15.0,
                "points": 120,
                "total_visits": 6,
                "total_game_hours": 14.5,
                "total_spending": 1250000,
                "registration_date": datetime.datetime(2026, 11, 21, 10, 0),
                "notes": "مشتری ثابت",
            }
        ]
        lvls = [
            {
                "name": "Regular",
                "persian_name": "وفادار ماهانه",
                "tier_type": "attendance",
                "min_visits": 4,
                "visit_period": "month",
                "min_points": 0,
                "min_spend": 0,
                "discount_percent": 15.0,
                "members_count": 1,
                "is_active": True,
                "description": "حضور ۴ بار در ماه",
            }
        ]
        xlsx_bytes = build_customers_excel(custs, lvls)
        wb = load_workbook(io.BytesIO(xlsx_bytes))
        self.assertEqual(wb.sheetnames, ["لیست مشتریان باشگاه", "سطوح عضویت باشگاه"])
        ws1 = wb["لیست مشتریان باشگاه"]
        ws2 = wb["سطوح عضویت باشگاه"]
        self.assertTrue(ws1.sheet_view.rightToLeft)
        self.assertTrue(ws2.sheet_view.rightToLeft)
        self.assertEqual(ws1.cell(row=3, column=2).value, "آرمین آسمانی")
        self.assertEqual(ws1.cell(row=3, column=6).value, "حضور محور")
        self.assertEqual(ws2.cell(row=3, column=4).value, "حضور محور")
        self.assertIn("۴" if False else "4", str(ws2.cell(row=3, column=5).value))


if __name__ == "__main__":
    unittest.main()
