"""Regression tests for the time/UTC findings (H3, H4, H5, M10).

Storage convention: every persisted datetime is naive UTC. Business days,
reports, printed receipts/exports and reservation comparisons convert to
Asia/Tehran (permanent GMT+03:30) at the edges.
"""
import os
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("LICENSE_ENFORCEMENT_ENABLED", "false")
os.environ.setdefault("ALLOW_SQLITE_FALLBACK", "true")

import unittest

from tests._orm_compat import install_compat

install_compat()

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import Base, engine, SessionLocal
from init_db import init_db
from app.models.audit import AuditLog
from app.models.invoice import Invoice
from app.models.reservation import Reservation
from app.models.user import User
from app.core.jalali import (
    format_date_shamsi_local,
    format_datetime_shamsi,
    format_datetime_shamsi_local,
    get_jalali_month_date_range,
    gregorian_to_jalali,
)
from app.core.time_utils import (
    now_utc_naive,
    tehran_date_of,
    tehran_day_bounds_utc_naive,
    tehran_day_start_utc_naive,
    tehran_local_to_utc_naive,
    tehran_month_bounds_utc_naive,
    to_tehran_naive,
)

_ASCII_TO_PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def reset_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    init_db()


def _paid_invoice(number, created_at, amount):
    return Invoice(
        invoice_number=number,
        status="PAID",
        payment_status="paid",
        payment_method="cash",
        subtotal=amount,
        game_service_fee=0.0,
        orders_fee=amount,
        discount_amount=0.0,
        final_amount=amount,
        tax_enabled=False,
        tax_amount=0.0,
        taxable_base=0.0,
        is_non_boardgame=False,
        created_at=created_at,
    )


class TestTimeUtcRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=True)

    def setUp(self):
        reset_test_db()
        from app.services.dashboard_service import clear_dashboard_cache

        clear_dashboard_cache()
        r = self.client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # ------------------------------------------------------------ helpers
    def test_time_helpers_tehran_day_boundaries(self):
        # 2026-12-12 22:30 UTC == 2026-12-13 02:00 Tehran
        utc = datetime(2026, 12, 12, 22, 30)
        self.assertEqual(tehran_date_of(utc), date(2026, 12, 13))
        self.assertEqual(tehran_day_start_utc_naive(utc), datetime(2026, 12, 12, 20, 30))

        start, end = tehran_day_bounds_utc_naive(date(2026, 12, 13))
        self.assertEqual(start, datetime(2026, 12, 12, 20, 30))
        self.assertEqual(end, datetime(2026, 12, 13, 20, 29, 59, 999999))

        # Local formatters roll the calendar day at Tehran midnight, not UTC midnight.
        self.assertEqual(
            format_datetime_shamsi_local(utc),
            format_datetime_shamsi(datetime(2026, 12, 13, 2, 0)),
        )
        self.assertEqual(
            format_date_shamsi_local(utc),
            format_date_shamsi_local(datetime(2026, 12, 13, 2, 0)),
        )
        self.assertNotEqual(format_datetime_shamsi_local(utc), format_datetime_shamsi(utc))

        # Jalali month bounds are the Tehran-shifted calendar month.
        m_start, m_end = tehran_month_bounds_utc_naive(1405, 9)
        raw_start, raw_end = get_jalali_month_date_range(1405, 9)
        self.assertEqual(m_start, raw_start - timedelta(hours=3, minutes=30))
        self.assertEqual(m_end, raw_end - timedelta(hours=3, minutes=30))

        # Input parsing: aware +03:30 and naive Tehran both map to the same UTC instant.
        aware = datetime(2026, 12, 20, 18, 0, tzinfo=timezone(timedelta(hours=3, minutes=30)))
        self.assertEqual(tehran_local_to_utc_naive(aware), datetime(2026, 12, 20, 14, 30))
        self.assertEqual(
            tehran_local_to_utc_naive(datetime(2026, 12, 20, 18, 0)),
            datetime(2026, 12, 20, 14, 30),
        )
        self.assertEqual(
            to_tehran_naive(datetime(2026, 12, 20, 14, 30)),
            datetime(2026, 12, 20, 18, 0),
        )

    # ------------------------------------------------------------ H3
    def test_h3_dashboard_today_uses_tehran_midnight(self):
        now = now_utc_naive()
        today_start = tehran_day_start_utc_naive(now)
        late_night = today_start + timedelta(minutes=60)  # Tehran 01:00 today
        yesterday_late = today_start - timedelta(minutes=60)  # Tehran 23:00 yesterday

        db = SessionLocal()
        try:
            db.add(_paid_invoice("INV-H3-TODAY", late_night, 100000.0))
            db.add(_paid_invoice("INV-H3-YESTERDAY", yesterday_late, 50000.0))
            db.commit()
        finally:
            db.close()

        from app.services.dashboard_service import (
            clear_dashboard_cache,
            compute_dashboard_stats,
        )

        clear_dashboard_cache()
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.username == "admin").first()
            stats = compute_dashboard_stats(db, admin)
        finally:
            db.close()

        self.assertAlmostEqual(float(stats.today_revenue), 100000.0, places=2)
        self.assertAlmostEqual(float(stats.today_cafe_sales), 100000.0, places=2)

    # ------------------------------------------------------------ H4
    def test_h4_invoice_receipt_uses_tehran_wall_clock(self):
        from app.services.kitchen_printer_service import format_invoice_receipt_text

        utc = datetime(2026, 12, 12, 22, 30)  # Tehran 2026-12-13 02:00
        inv = SimpleNamespace(
            invoice_number="INV-H4",
            created_at=utc,
            items=[],
            subtotal=100000.0,
            discount_amount=0.0,
            final_amount=100000.0,
            payment_method="cash",
            payments=[],
        )
        text = format_invoice_receipt_text(inv)
        expected_fa = format_datetime_shamsi(datetime(2026, 12, 13, 2, 0)).translate(_ASCII_TO_PERSIAN)
        utc_fa = format_datetime_shamsi(utc).translate(_ASCII_TO_PERSIAN)
        self.assertIn(expected_fa, text)
        self.assertNotIn(utc_fa, text)

    def test_h4_kitchen_snapshot_uses_tehran_wall_clock(self):
        from app.services.receipt_renderer import (
            build_kitchen_receipt_snapshot,
            format_jalali_date_and_time,
        )

        utc = datetime(2026, 12, 12, 22, 30)  # Tehran 2026-12-13 02:00
        date_fa, time_fa = format_jalali_date_and_time(utc)
        jy, jm, jd = gregorian_to_jalali(2026, 12, 13)
        self.assertEqual(date_fa, f"{jy} - {jm} - {jd}".translate(_ASCII_TO_PERSIAN))
        self.assertEqual(time_fa, "۰۲:۰۰")

        snap = build_kitchen_receipt_snapshot(
            ticket_number="KT-H4",
            items=[{"title": "قهوه", "quantity": 1}],
            created_at=utc,
        )
        self.assertEqual(snap["time_fa"], "۰۲:۰۰")
        self.assertEqual(snap["jalali_date_fa"], date_fa)

    def test_h4_invoice_excel_export_uses_tehran_time(self):
        from app.services.excel_export_service import _extract_invoice_and_items_data

        inv = SimpleNamespace(
            invoice_number="INV-H4-XLS",
            created_at=datetime(2026, 12, 12, 22, 30),
            customer=None,
            table=None,
            table_id=None,
            game_service_fee=0.0,
            orders_fee=100000.0,
            discount_amount=0.0,
            payment_method="cash",
            payments=[],
            final_amount=100000.0,
            items=[],
        )
        rows, _ = _extract_invoice_and_items_data([inv])
        self.assertEqual(rows[0]["date"], "2026-12-13")
        self.assertEqual(rows[0]["time"], "02:00")

    def test_h4_employee_shift_excel_uses_tehran_time(self):
        from openpyxl import load_workbook
        from app.services.excel_export_service import build_employee_shifts_excel

        shifts = [
            {
                "id": 1,
                "employee_name": "کارمند تست",
                "employee_role": "staff",
                "start_time": datetime(2026, 12, 12, 22, 30),  # Tehran 2026-12-13 02:00
                "end_time": datetime(2026, 12, 13, 2, 30),  # Tehran 2026-12-13 06:00
                "duration_minutes": 240.0,
            }
        ]
        data = build_employee_shifts_excel(shifts)
        wb = load_workbook(io_bytes(data))
        ws = wb.active
        jy, jm, jd = gregorian_to_jalali(2026, 12, 13)
        expected_date = f"{jy:04d}/{jm:02d}/{jd:02d}"
        row = [c.value for c in ws[4]]
        self.assertEqual(row[3], expected_date)
        self.assertEqual(row[4], "02:00")
        self.assertEqual(row[5], expected_date)
        self.assertEqual(row[6], "06:00")

    def test_h4_audit_export_uses_tehran_time(self):
        utc = datetime(2026, 12, 12, 22, 30)
        db = SessionLocal()
        try:
            db.add(
                AuditLog(
                    username="admin",
                    action="TEST_H4",
                    entity="Test",
                    entity_id="1",
                    details="h4 audit",
                    created_at=utc,
                )
            )
            db.commit()
        finally:
            db.close()

        r = self.client.get("/api/v1/audit/export", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        text = r.content.decode("utf-8")
        expected = format_datetime_shamsi(datetime(2026, 12, 13, 2, 0))
        self.assertIn(expected, text)
        self.assertIn("2026-12-13 02:00:00", text)

    # ------------------------------------------------------------ H5
    def test_h5_financial_report_buckets_use_tehran_days(self):
        now = now_utc_naive()
        today_tehran = tehran_date_of(now)
        prev_day = today_tehran - timedelta(days=1)
        today_start = tehran_day_start_utc_naive(now)
        late_night = today_start + timedelta(minutes=60)  # Tehran 01:00 today
        yesterday_late = tehran_day_bounds_utc_naive(prev_day)[1] - timedelta(minutes=30)  # 23:30

        db = SessionLocal()
        try:
            db.add(_paid_invoice("INV-H5-TODAY", late_night, 120000.0))
            db.add(_paid_invoice("INV-H5-YESTERDAY", yesterday_late, 80000.0))
            db.commit()
        finally:
            db.close()

        r = self.client.get("/api/v1/reports/financial?days=7", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        buckets = {b["date"]: b for b in body["daily_revenue_last_7_days"]}

        self.assertIn(today_tehran.isoformat(), buckets)
        self.assertAlmostEqual(float(buckets[today_tehran.isoformat()]["revenue"]), 120000.0, places=2)
        self.assertEqual(int(buckets[today_tehran.isoformat()]["invoice_count"]), 1)
        self.assertIn(prev_day.isoformat(), buckets)
        self.assertAlmostEqual(float(buckets[prev_day.isoformat()]["revenue"]), 80000.0, places=2)
        self.assertEqual(int(buckets[prev_day.isoformat()]["invoice_count"]), 1)

        # The Jalali month bucket containing today also includes the late-night invoice.
        jy, jm, _ = gregorian_to_jalali(today_tehran.year, today_tehran.month, today_tehran.day)
        month_row = [m for m in body["monthly_revenue_jalali"] if m["month_number"] == jm][0]
        self.assertGreaterEqual(float(month_row["revenue"]), 120000.0)

    # ------------------------------------------------------------ M10
    def test_m10_reservation_api_stores_utc_naive(self):
        payload = {
            "customer_name": "UTC Test",
            "customer_phone": "09120000001",
            "table_id": 1,
            "number_of_people": 2,
            "reservation_date": "2026-12-20",
            "start_time": "2026-12-20T18:00:00+03:30",
            "end_time": "2026-12-20T20:00:00+03:30",
            "status": "Confirmed",
        }
        r = self.client.post("/api/v1/reservations", json=payload, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()

        # Response carries an explicit UTC marker for the same instant.
        self.assertTrue(body["start_time"].endswith("Z"), body["start_time"])
        self.assertTrue(body["end_time"].endswith("Z"), body["end_time"])
        self.assertTrue(body["created_at"].endswith("Z"), body["created_at"])
        self.assertEqual(
            datetime.fromisoformat(body["start_time"].replace("Z", "+00:00")).replace(tzinfo=None),
            datetime(2026, 12, 20, 14, 30),
        )

        # Stored value is naive UTC (the shared storage convention).
        db = SessionLocal()
        try:
            row = db.query(Reservation).filter(Reservation.id == body["id"]).first()
            self.assertEqual(row.start_time, datetime(2026, 12, 20, 14, 30))
            self.assertEqual(row.end_time, datetime(2026, 12, 20, 16, 30))
        finally:
            db.close()

        # A naive Tehran input is still interpreted as Tehran wall-clock.
        payload2 = dict(payload)
        payload2["table_id"] = 2
        payload2["start_time"] = "2026-12-20T18:00:00"
        payload2["end_time"] = "2026-12-20T20:00:00"
        r2 = self.client.post("/api/v1/reservations", json=payload2, headers=self.h)
        self.assertEqual(r2.status_code, 200, r2.text)
        db = SessionLocal()
        try:
            row2 = db.query(Reservation).filter(Reservation.id == r2.json()["id"]).first()
            self.assertEqual(row2.start_time, datetime(2026, 12, 20, 14, 30))
        finally:
            db.close()

    def test_m10_reservation_conflicts_and_upcoming_use_utc(self):
        from app.api.v1.tables import _build_reservation_map, _reservation_payload

        now = now_utc_naive()
        db = SessionLocal()
        try:
            res = Reservation(
                customer_name="Soon",
                customer_phone="09120000002",
                table_id=3,
                number_of_people=2,
                reservation_date=tehran_date_of(now),
                start_time=now + timedelta(minutes=15),
                end_time=now + timedelta(hours=2),
                status="Confirmed",
            )
            db.add(res)
            db.commit()
            db.refresh(res)

            mapping = _build_reservation_map(db, now, now + timedelta(hours=6))
            self.assertIn(3, mapping)

            payload, in_alert = _reservation_payload(res, now)
            self.assertTrue(payload["start_time"].endswith("Z"))
            self.assertTrue(payload["end_time"].endswith("Z"))
            self.assertAlmostEqual(payload["minutes_until_start"], 15.0, places=1)
            self.assertTrue(in_alert)
        finally:
            db.close()

        # Overlapping booking on the same table is rejected.
        overlap = {
            "customer_name": "Overlap",
            "customer_phone": "09120000003",
            "table_id": 3,
            "number_of_people": 2,
            "reservation_date": tehran_date_of(now).isoformat(),
            "start_time": (now + timedelta(minutes=30)).isoformat() + "Z",
            "end_time": (now + timedelta(hours=1)).isoformat() + "Z",
            "status": "Confirmed",
        }
        r = self.client.post("/api/v1/reservations", json=overlap, headers=self.h)
        self.assertEqual(r.status_code, 400, r.text)

    def test_m10_reservation_migration_shifts_existing_rows(self):
        import importlib.util
        import pathlib

        import sqlalchemy as sa

        path = (
            pathlib.Path(__file__).resolve().parents[1]
            / "alembic"
            / "versions"
            / "024_reservations_utc.py"
        )
        spec = importlib.util.spec_from_file_location("migration_024_reservations_utc", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        engine_ = sa.create_engine("sqlite:///:memory:")
        with engine_.begin() as conn:
            conn.execute(
                sa.text(
                    "CREATE TABLE reservations "
                    "(id INTEGER PRIMARY KEY, start_time DATETIME, end_time DATETIME, created_at DATETIME)"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO reservations VALUES "
                    "(1, '2026-12-20 18:00:00', '2026-12-20 20:00:00', '2026-12-19 10:00:00')"
                )
            )
            mod._shift(conn, "utc")
            row = conn.execute(
                sa.text("SELECT start_time, end_time, created_at FROM reservations WHERE id=1")
            ).fetchone()

        self.assertEqual(str(row[0]), "2026-12-20 14:30:00")
        self.assertEqual(str(row[1]), "2026-12-20 16:30:00")
        self.assertEqual(str(row[2]), "2026-12-19 06:30:00")


def io_bytes(data: bytes):
    import io

    return io.BytesIO(data)


if __name__ == "__main__":
    unittest.main()
