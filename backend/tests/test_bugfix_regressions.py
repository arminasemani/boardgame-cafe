"""Regression tests for the BUG_HUNT_REPORT_2026-12-13 remediation.

Each test pins one of the in-scope fixes so it cannot silently regress. The
intentionally excluded UTC/time findings (H3/H4/H5/M10) are not covered here.
"""
import os
from pathlib import Path

# Must be set before app.core.config is imported.
os.environ.setdefault("LICENSE_ENFORCEMENT_ENABLED", "false")
os.environ.setdefault("ALLOW_SQLITE_FALLBACK", "true")

import unittest

from tests._orm_compat import install_compat
install_compat()

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import Base, engine, SessionLocal
from init_db import init_db
from app.models.invoice import Invoice
from app.models.order import Order, OrderItem, Product
from app.models.setting import AppSetting


def reset_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    init_db()


class _FakeRequest:
    """Minimal stand-in for a Starlette Request for IP-resolution tests."""

    def __init__(self, host, headers=None):
        self.client = type("C", (), {"host": host})()
        self.headers = headers or {}


class TestBugfixRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=True)

    def setUp(self):
        reset_test_db()
        from app.core.rate_limit import reset_all
        reset_all()
        r = self.client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # ---------------------------------------------------------------- C1
    def test_c1_license_disabled_in_dev_allows_data_apis(self):
        for path in ("/api/v1/tables", "/api/v1/settings"):
            r = self.client.get(path, headers=self.h)
            self.assertEqual(r.status_code, 200, f"{path} -> {r.status_code} {r.text}")

    # ---------------------------------------------------------------- C2
    def test_c2_production_default_secret_key_is_rejected(self):
        from app.core.config import (
            Settings,
            DEFAULT_INSECURE_SECRET_KEY,
            validate_production_settings,
        )

        bad = Settings(ENV="production", SECRET_KEY=DEFAULT_INSECURE_SECRET_KEY)
        with self.assertRaises(RuntimeError):
            validate_production_settings(bad)

        # A strong production key and the dev default outside production are fine.
        validate_production_settings(Settings(ENV="production", SECRET_KEY="a-strong-unique-secret"))
        validate_production_settings(Settings(ENV="development", SECRET_KEY=DEFAULT_INSECURE_SECRET_KEY))

    # ---------------------------------------------------------------- H1
    def test_h1_boardgame_webhook_requires_authentication(self):
        r = self.client.post(
            "/api/v1/boardgames/google-sheets/webhook",
            json={"action": "update", "qr_code": "X"},
        )
        self.assertEqual(r.status_code, 401, r.text)

    # ---------------------------------------------------------------- M2
    def test_m2_login_rate_limit_locks_out_after_repeated_failures(self):
        payload = {"username": "ghost-user", "password": "wrong-password"}
        for _ in range(10):
            r = self.client.post("/api/v1/auth/login", json=payload)
            self.assertEqual(r.status_code, 401, r.text)
        r = self.client.post("/api/v1/auth/login", json=payload)
        self.assertEqual(r.status_code, 429, r.text)

    # ---------------------------------------------------------------- M3
    def test_m3_forwarded_ip_is_used_only_from_trusted_proxy(self):
        from app.core.rate_limit import client_ip_from_request, login_rate_limit_key

        proxied = _FakeRequest("127.0.0.1", {"x-forwarded-for": "203.0.113.7, 10.0.0.1"})
        self.assertEqual(client_ip_from_request(proxied), "203.0.113.7")
        self.assertEqual(login_rate_limit_key(proxied, "Ali"), "203.0.113.7|ali")

        # An untrusted public direct peer must not be able to spoof the key via XFF.
        direct = _FakeRequest("8.8.8.8", {"x-forwarded-for": "203.0.113.7"})
        self.assertEqual(client_ip_from_request(direct), "8.8.8.8")

    # ---------------------------------------------------------------- M7
    def test_m7_non_boardgame_invoice_records_tax_fields(self):
        db = SessionLocal()
        try:
            for key, val in (("tax_enabled", "true"), ("tax_percent", "10")):
                row = db.query(AppSetting).filter(AppSetting.key == key).first()
                if row:
                    row.value = val
                else:
                    db.add(AppSetting(key=key, value=val, description=key))
            product = Product(name="Coffee", persian_name="قهوه", category="Drinks", price=50000.0)
            db.add(product)
            db.flush()
            order = Order(status="delivered", payment_status="unpaid", total_price=50000.0)
            db.add(order)
            db.flush()
            db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=1,
                             unit_price=50000.0, total_price=50000.0, is_paid=False))
            db.commit()
            order_id = order.id
        finally:
            db.close()

        r = self.client.post(f"/api/v1/orders/{order_id}/pay?payment_method=cash", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)

        db = SessionLocal()
        try:
            inv = (db.query(Invoice)
                   .filter(Invoice.is_non_boardgame.is_(True))
                   .order_by(Invoice.id.desc())
                   .first())
            self.assertIsNotNone(inv, "non-boardgame invoice was not created")
            self.assertTrue(inv.tax_enabled, "tax_enabled was not recorded on the invoice")
            self.assertAlmostEqual(float(inv.taxable_base), 50000.0, places=2)
            self.assertAlmostEqual(float(inv.tax_amount), 5000.0, places=2)
            self.assertAlmostEqual(float(inv.final_amount), 55000.0, places=2)
        finally:
            db.close()

    # ---------------------------------------------------------------- L3
    def test_l3_discount_edit_recomputes_tax_instead_of_dropping_it(self):
        db = SessionLocal()
        try:
            inv = Invoice(
                invoice_number="INV-TEST-L3",
                status="PAID",
                payment_status="paid",
                subtotal=100000.0,
                discount_amount=0.0,
                final_amount=110000.0,
                tax_enabled=True,
                tax_rate=10.0,
                taxable_base=100000.0,
                tax_amount=10000.0,
            )
            db.add(inv)
            db.commit()
            inv_id = inv.id
        finally:
            db.close()

        r = self.client.put(f"/api/v1/checkouts/{inv_id}", headers=self.h,
                            json={"discount_amount": 20000})
        self.assertEqual(r.status_code, 200, r.text)

        db = SessionLocal()
        try:
            inv = db.query(Invoice).filter(Invoice.id == inv_id).first()
            self.assertAlmostEqual(float(inv.taxable_base), 80000.0, places=2)
            self.assertAlmostEqual(float(inv.tax_amount), 8000.0, places=2)
            self.assertAlmostEqual(float(inv.final_amount), 88000.0, places=2)
        finally:
            db.close()

    # ---------------------------------------------------------------- L4
    def test_l4_points_award_rate_is_consistent(self):
        from app.core.config import Settings, DEFAULT_POINTS_AWARD_RATE

        # The unified code-level default...
        self.assertEqual(DEFAULT_POINTS_AWARD_RATE, 1.0)
        # ...matches the config field default when no .env overrides it...
        self.assertEqual(float(Settings(_env_file=None).POINTS_AWARD_RATE), 1.0)

        # ...and matches the value init_db seeds into the database.
        db = SessionLocal()
        try:
            row = db.query(AppSetting).filter(AppSetting.key == "points_award_rate").first()
            self.assertIsNotNone(row, "init_db did not seed points_award_rate")
            self.assertEqual(float(row.value), DEFAULT_POINTS_AWARD_RATE)
        finally:
            db.close()

    # ---------------------------------------------------------------- L5
    def test_l5_settings_do_not_expose_google_sheets_details(self):
        r = self.client.get("/api/v1/settings", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        for leaked in ("google_sheets_url", "google_sheets_sheet_name",
                       "google_sheets_sync_enabled", "google_sheets_sync_interval_seconds"):
            self.assertNotIn(leaked, body)

    # ---------------------------------------------------------------- M9
    def test_m9_backend_reads_the_repository_root_env(self):
        from app.core.config import settings

        env_file = settings.model_config.get("env_file")
        paths = [str(p) for p in (env_file if isinstance(env_file, (list, tuple)) else [env_file])]
        repo_root_env = str(Path(__file__).resolve().parents[2] / ".env")
        self.assertIn(repo_root_env, paths)


if __name__ == "__main__":
    unittest.main()
