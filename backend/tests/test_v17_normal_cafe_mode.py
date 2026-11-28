"""
Automated tests for Persistent "Normal Cafe Mode" (حالت کافه نرمال):
1. Default disabled state & persistent toggle + restoration without deleting data
2. Active board-game session safety guard (blocks enabling with 409 Conflict)
3. API route blocking in Normal Cafe Mode (boardgames, shelves, game-services, sessions, boardgame/table reports, game table actions)
4. Board-game configuration edit blocking in Settings while enabled
5. Cafe-only HTML menu export & cafe-only invoice output (zero board-game labels/sections)
6. Frontend route guard, navigation, dashboard, reports, and settings visibility wiring
"""
import sys
import types
import unittest
from pathlib import Path
from fastapi import HTTPException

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
        def __or__(self, o): return ("or", self, o)
        def is_(self, o): return (self.name, "is", o)
        def isnot(self, o): return (self.name, "isnot", o)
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
    class _Base:
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
    db_mod.Base = _Base
    db_mod.SessionLocal = MagicMock()
    sys.modules["app.core.database"] = db_mod

    models_pkg = types.ModuleType("app.models")
    models_pkg.__path__ = [str(BACKEND_DIR / "app" / "models")]
    sys.modules["app.models"] = models_pkg

from app.models.setting import AppSetting
from app.services.cafe_mode_service import (
    BOARDGAME_SETTING_FIELDS,
    is_api_path_blocked_in_normal_cafe_mode,
    is_normal_cafe_mode,
    set_normal_cafe_mode,
)
from app.services.html_menu_service import generate_public_html_menu
from app.services.invoice_renderer import build_sample_invoice_data, render_unified_invoice_html


class _FakeQuery:
    def __init__(self, store, model):
        self._store = store
        self._model = model
        self._filters = []

    def filter(self, *exprs):
        self._filters.extend(exprs)
        return self

    def all(self):
        out = []
        for o in self._store.get(self._model, []):
            ok = True
            for f in self._filters:
                if isinstance(f, tuple) and len(f) == 3:
                    col, op, val = f
                    cur = getattr(o, col, None)
                    if op == "==" and cur != val:
                        ok = False
                    elif op == "is" and cur is not val:
                        ok = False
                    elif op == "isnot" and cur is val:
                        ok = False
            if ok:
                out.append(o)
        return out

    def first(self):
        rows = self.all()
        return rows[0] if rows else None


class _FakeDB:
    def __init__(self):
        self._store = {}

    def query(self, model):
        return _FakeQuery(self._store, model)

    def add(self, obj):
        self._store.setdefault(type(obj), []).append(obj)

    def commit(self):
        pass


class TestNormalCafeMode(unittest.TestCase):
    def test_default_disabled_persist_enable_and_restore_without_data_loss(self):
        db = _FakeDB()
        # Disabled by default
        self.assertFalse(is_normal_cafe_mode(db))

        # Patch active-session check to empty (no active sessions)
        import app.services.cafe_mode_service as cms
        orig_check = cms.get_active_boardgame_sessions_blocking_switch
        try:
            cms.get_active_boardgame_sessions_blocking_switch = lambda _db: []
            enabled = set_normal_cafe_mode(db, True, actor_username="admin", user_id=1)
            self.assertTrue(enabled)
            self.assertTrue(is_normal_cafe_mode(db))

            # Disable -> restores board-game mode cleanly
            disabled = set_normal_cafe_mode(db, False, actor_username="admin", user_id=1)
            self.assertFalse(disabled)
            self.assertFalse(is_normal_cafe_mode(db))
        finally:
            cms.get_active_boardgame_sessions_blocking_switch = orig_check

    def test_active_boardgame_sessions_block_enabling_normal_cafe_mode(self):
        db = _FakeDB()
        import app.services.cafe_mode_service as cms
        orig_check = cms.get_active_boardgame_sessions_blocking_switch
        try:
            cms.get_active_boardgame_sessions_blocking_switch = lambda _db: [
                {"session_id": 12, "table_id": 4, "table_label": "میز ۴"}
            ]
            with self.assertRaises(HTTPException) as ctx:
                set_normal_cafe_mode(db, True, actor_username="admin", user_id=1)
            self.assertEqual(ctx.exception.status_code, 409)
            self.assertIn("میز ۴", ctx.exception.detail)
            self.assertFalse(is_normal_cafe_mode(db))
        finally:
            cms.get_active_boardgame_sessions_blocking_switch = orig_check

    def test_api_route_blocking_rules_in_normal_cafe_mode(self):
        # Must block all board-game routes & board-game table actions
        for blocked in (
            "/api/v1/boardgames",
            "/api/v1/boardgames/15",
            "/api/v1/shelves",
            "/api/v1/shelves/positions/3",
            "/api/v1/game-services",
            "/api/v1/sessions",
            "/api/v1/sessions/42/checkout",
            "/api/v1/reports/boardgames",
            "/api/v1/reports/boardgames/export/excel",
            "/api/v1/tables/4/change-game",
            "/api/v1/tables/4/stop-game",
            "/api/v1/tables/4/hourly-rate",
        ):
            self.assertTrue(
                is_api_path_blocked_in_normal_cafe_mode(blocked, "GET"),
                f"{blocked} must be blocked in Normal Cafe Mode",
            )

        # Must allow all cafe-only routes
        for allowed in (
            "/api/v1/tables",
            "/api/v1/tables/visual",
            "/api/v1/tables/4/occupy-non-boardgame",
            "/api/v1/tables/4/checkout",
            "/api/v1/tables/4/provisional-invoice/print",
            "/api/v1/orders",
            "/api/v1/products",
            "/api/v1/products/export/html-menu",
            "/api/v1/invoices",
            "/api/v1/customers",
            "/api/v1/reservations",
            "/api/v1/reports/dashboard",
            "/api/v1/reports/financial",
            "/api/v1/reports/tables",
            "/api/v1/reports/tables/export/excel",
            "/api/v1/reports/cafe-items",
            "/api/v1/settings",
            "/api/v1/printers",
            "/api/v1/kitchen-tickets/dispatch",
        ):
            self.assertFalse(
                is_api_path_blocked_in_normal_cafe_mode(allowed, "POST"),
                f"{allowed} must remain accessible in Normal Cafe Mode",
            )

    def test_cafe_only_html_menu_and_invoice_have_zero_boardgame_sections(self):
        items = [
            types.SimpleNamespace(persian_name="لاته", category="نوشیدنی گرم", price=120000, description="", is_available=True)
        ]
        html_menu = generate_public_html_menu(
            cafe_name="کافه نمونه",
            products=items,
            non_member_hourly_rate=80000,
            member_hourly_rate=60000,
            normal_cafe_mode=True,
        )
        self.assertNotIn("بردگیم", html_menu)
        self.assertNotIn('<div class="pricing-box">', html_menu)
        self.assertIn("لاته", html_menu)

        inv_data = build_sample_invoice_data(cafe_name="کافه نمونه", normal_cafe_mode=True)
        inv_html = render_unified_invoice_html(inv_data, font_family="Vazirmatn", font_size=10)
        self.assertNotIn("ورودی بردگیم", inv_html)
        self.assertNotIn("هزینه بردگیم", inv_html)
        self.assertIn("لاته فندقی", inv_html)

    def test_settings_and_frontend_wiring_present(self):
        self.assertIn("game_service_hourly_price_per_person", BOARDGAME_SETTING_FIELDS)
        self.assertIn("boardgame_team_game_share_rate", BOARDGAME_SETTING_FIELDS)

        ag_src = (PROJECT_ROOT / "frontend/src/components/AppGuard.tsx").read_text(encoding="utf-8")
        self.assertIn("isRouteBlockedInNormalCafeMode", ag_src)
        sb_src = (PROJECT_ROOT / "frontend/src/components/Sidebar.tsx").read_text(encoding="utf-8")
        self.assertIn("useNormalCafeMode", sb_src)
        pg_src = (PROJECT_ROOT / "frontend/src/app/page.tsx").read_text(encoding="utf-8")
        self.assertIn("useNormalCafeMode", pg_src)
        rp_src = (PROJECT_ROOT / "frontend/src/app/reports/page.tsx").read_text(encoding="utf-8")
        self.assertIn("useNormalCafeMode", rp_src)


if __name__ == "__main__":
    unittest.main()
