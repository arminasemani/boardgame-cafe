"""Regression tests for the invoice edit ↔ boardgame team share split bug.

Editing the player list must keep the persisted ``is_non_boardgame`` flag in
sync with the invoice items, and the dashboard must use that single flag for
both the café-share and game-share components.
"""
import unittest

from tests._orm_compat import install_compat
install_compat()

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import Base, engine
from init_db import init_db
from app.services.dashboard_service import clear_dashboard_cache


def reset_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    init_db()


class TestInvoiceBoardgameShareSplit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=True)

    def setUp(self):
        reset_test_db()
        r = self.client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
        self.assertEqual(r.status_code, 200)
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}"}

        self.table = self.client.get("/api/v1/tables", headers=self.h).json()[0]
        self.boardgame = self.client.post("/api/v1/boardgames", headers=self.h, json={
            "name": "Catan", "persian_name": "کاتان", "category": "Strategy",
            "min_players": 2, "max_players": 4, "average_playtime": 60,
            "difficulty": "Medium", "total_copies": 2,
        }).json()
        self.product = self.client.post("/api/v1/products", headers=self.h, json={
            "name": "Latte", "persian_name": "لاته", "category": "Drink", "price": 100000,
        }).json()

    def _dashboard(self):
        clear_dashboard_cache()
        return self.client.get("/api/v1/reports/dashboard", headers=self.h).json()

    def _create_manual(self, *, is_non_boardgame: bool, with_player: bool):
        payload = {
            "is_non_boardgame": is_non_boardgame,
            "table_id": self.table["id"],
            "boardgame_id": self.boardgame["id"],
            "payment_method": "card",
            "payment_status": "paid",
            "status": "PAID",
            "cafe_items": [{
                "product_id": self.product["id"],
                "quantity": 1,
                "unit_price": 100000,
                "price_at_time_of_invoice": 100000,
            }],
        }
        if with_player:
            payload["players"] = [{
                "name": "P1", "membershipStatus": "non_member",
                "duration": 60, "durationUnit": "minutes",
                "hourlyRate": 80000, "discountType": "percent", "discount": 0,
            }]
        r = self.client.post("/api/v1/invoices/manual", headers=self.h, json=payload)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_add_player_to_non_boardgame_invoice_counts_cafe_and_game_share(self):
        inv = self._create_manual(is_non_boardgame=True, with_player=False)
        self.assertTrue(inv["is_non_boardgame"])

        r = self.client.put(f"/api/v1/invoices/{inv['id']}", headers=self.h, json={
            "players": [{
                "name": "P1", "membershipStatus": "non_member",
                "duration": 60, "durationUnit": "minutes",
                "hourlyRate": 80000, "discountType": "percent", "discount": 0,
            }],
        })
        self.assertEqual(r.status_code, 200, r.text)
        updated = r.json()
        self.assertFalse(updated["is_non_boardgame"])
        self.assertEqual(updated["game_service_fee"], 80000.0)

        # 100,000 café × 15% + 80,000 game × 80% = 15,000 + 64,000
        self.assertEqual(self._dashboard()["boardgame_team_share"], 79000.0)

    def test_remove_all_players_converts_invoice_to_non_boardgame(self):
        inv = self._create_manual(is_non_boardgame=False, with_player=True)
        self.assertFalse(inv["is_non_boardgame"])

        r = self.client.put(f"/api/v1/invoices/{inv['id']}", headers=self.h, json={"players": []})
        self.assertEqual(r.status_code, 200, r.text)
        updated = r.json()
        self.assertTrue(updated["is_non_boardgame"])
        self.assertEqual(updated["game_service_fee"], 0.0)
        self.assertEqual(updated["players"], [])

        self.assertEqual(self._dashboard()["boardgame_team_share"], 0.0)

    def test_legacy_player_fields_cannot_leave_invoice_classified_as_boardgame(self):
        inv = self._create_manual(is_non_boardgame=False, with_player=True)

        r = self.client.put(f"/api/v1/invoices/{inv['id']}", headers=self.h, json={"game_service_items": []})
        self.assertEqual(r.status_code, 200, r.text)
        updated = r.json()
        self.assertTrue(updated["is_non_boardgame"])
        self.assertEqual(updated["game_service_fee"], 0.0)

        detail = self.client.get(f"/api/v1/invoices/{inv['id']}", headers=self.h).json()
        self.assertEqual(detail["players"], [])
        self.assertEqual(self._dashboard()["boardgame_team_share"], 0.0)


if __name__ == "__main__":
    unittest.main()
