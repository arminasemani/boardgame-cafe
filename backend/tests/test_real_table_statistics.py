"""Regression tests for real/non-real table statistics."""
import io
import unittest

from tests._orm_compat import install_compat
install_compat()

import openpyxl
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import Base, engine, SessionLocal
from init_db import init_db
from app.api.v1 import backup as backup_module
from app.models.table import CafeTable
from app.services.dashboard_service import clear_dashboard_cache


def reset_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    init_db()


class TestRealTableStatistics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=True)

    def setUp(self):
        reset_test_db()
        r = self.client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123"},
        )
        self.assertEqual(r.status_code, 200)
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def _dashboard(self, clear_cache=True):
        if clear_cache:
            clear_dashboard_cache()
        r = self.client.get("/api/v1/reports/dashboard", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_dashboard_excludes_non_real_tables_and_invalidates_cache(self):
        self.assertEqual(self._dashboard()["total_tables_count"], 10)

        r = self.client.put("/api/v1/tables/1", headers=self.h, json={"is_real": False})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["is_real"])

        # No explicit cache clear: the dashboard fingerprint must notice the flag change.
        dashboard = self._dashboard(clear_cache=False)
        self.assertEqual(dashboard["total_tables_count"], 9)
        self.assertEqual(dashboard["available_tables_count"], 9)

        # The table still exists operationally.
        all_tables = self.client.get("/api/v1/tables", headers=self.h).json()
        self.assertEqual(len(all_tables), 10)
        self.assertFalse(next(t for t in all_tables if t["id"] == 1)["is_real"])

    def test_dashboard_active_counts_and_table_report_use_real_tables_only(self):
        r1 = self.client.put(
            "/api/v1/tables/1",
            headers=self.h,
            json={"status": "Occupied"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)

        r2 = self.client.put(
            "/api/v1/tables/2",
            headers=self.h,
            json={"status": "Occupied", "is_real": False},
        )
        self.assertEqual(r2.status_code, 200, r2.text)

        dashboard = self._dashboard()
        self.assertEqual(dashboard["total_tables_count"], 9)
        self.assertEqual(dashboard["active_tables_count"], 1)
        self.assertEqual(dashboard["available_tables_count"], 8)

        report = self.client.get("/api/v1/reports/tables", headers=self.h)
        self.assertEqual(report.status_code, 200, report.text)
        payload = report.json()
        self.assertEqual(payload["overall_utilization_percentage"], 11.1)
        self.assertEqual(len(payload["sessions_per_table"]), 9)
        self.assertNotIn(2, [row["table_number"] for row in payload["sessions_per_table"]])

        excel = self.client.get("/api/v1/reports/tables/export/excel", headers=self.h)
        self.assertEqual(excel.status_code, 200, excel.text)
        workbook = openpyxl.load_workbook(io.BytesIO(excel.content))
        sheet = workbook["کارکرد تمام میزها"]
        self.assertEqual(sheet.max_row, 10)  # header + 9 real tables

    def test_normal_cafe_mode_non_boardgame_count_excludes_non_real_tables(self):
        r = self.client.put(
            "/api/v1/settings",
            headers=self.h,
            json={"normal_cafe_mode": True},
        )
        self.assertEqual(r.status_code, 200, r.text)

        r1 = self.client.put(
            "/api/v1/tables/1",
            headers=self.h,
            json={"status": "Non-boardgame"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        r2 = self.client.put(
            "/api/v1/tables/2",
            headers=self.h,
            json={"status": "Non-boardgame", "is_real": False},
        )
        self.assertEqual(r2.status_code, 200, r2.text)

        dashboard = self._dashboard()
        self.assertEqual(dashboard["non_boardgame_tables_count"], 1)
        self.assertEqual(dashboard["active_tables_count"], 1)
        self.assertEqual(dashboard["total_tables_count"], 9)

    def test_explicit_null_is_real_is_ignored(self):
        r = self.client.put(
            "/api/v1/tables/1",
            headers=self.h,
            json={"is_real": None},
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["is_real"])

    def test_old_backup_without_is_real_restores_as_real(self):
        db = SessionLocal()
        try:
            row = backup_module.dict_to_row(
                CafeTable,
                {"table_number": 99, "capacity": 4},
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            self.assertTrue(row.is_real)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
