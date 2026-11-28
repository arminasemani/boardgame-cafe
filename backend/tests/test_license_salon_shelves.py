"""
Automated unit tests for:
1. Cryptographic License System (valid, expired, invalid signature, clock rollback & recovery, access restriction)
2. New Staff Role: سالن دار ('salon') RBAC (allowed Dashboard/Reservation actions vs denied item removal & admin APIs)
3. Shelf Empty-Position Deletion, Occupied-Position Protection & Gapless 1-Based Resequencing
"""
import base64
import datetime
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException

# Ensure project root and backend are importable
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from tools.license_generator import issue_license, verify_license_token


# ---------------------------------------------------------------------------
# Lightweight in-memory SQLAlchemy-free stub harness so tests run cleanly in
# any Python 3.11 environment (even without sqlalchemy/postgres installed).
# ---------------------------------------------------------------------------
def _install_minimal_stubs_if_needed():
    try:
        import sqlalchemy  # noqa: F401
        return
    except ImportError:
        pass

    sa_mod = types.ModuleType("sqlalchemy")
    sa_orm = types.ModuleType("sqlalchemy.orm")
    sa_ext = types.ModuleType("sqlalchemy.ext")
    sa_dec = types.ModuleType("sqlalchemy.ext.declarative")

    class _DummyCol:
        def __init__(self, *args, **kwargs):
            self.name = None
        def __set_name__(self, owner, name):
            self.owner = owner
            self.name = name
        def __eq__(self, other):
            return (self.name, "==", other)
        def __ne__(self, other):
            return (self.name, "!=", other)
        def isnot(self, other):
            return (self.name, "isnot", other)
        def in_(self, other):
            return (self.name, "in", other)
        def asc(self):
            return (self.name, "asc")
        def desc(self):
            return (self.name, "desc")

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

    # Minimal app.core.database & app.core.security stubs
    db_mod = types.ModuleType("app.core.database")
    class _Base:
        def __init__(self, **kwargs):
            for k, v in type(self).__dict__.items():
                if isinstance(v, _DummyCol):
                    setattr(self, k, None)
            for k, v in kwargs.items():
                setattr(self, k, v)
    db_mod.Base = _Base
    db_mod.SessionLocal = MagicMock()
    sys.modules["app.core.database"] = db_mod

    sec_mod = types.ModuleType("app.core.security")
    sec_mod.decode_access_token = lambda tok: {"sub": "admin"}
    sys.modules["app.core.security"] = sec_mod

    audit_mod = types.ModuleType("app.services.audit_service")
    audit_mod.log_action = lambda *a, **kw: None
    sys.modules["app.services.audit_service"] = audit_mod

    # Prevent app.models.__init__ from eagerly importing untouched models not mirrored in sandbox
    models_pkg = types.ModuleType("app.models")
    models_pkg.__path__ = [str(BACKEND_DIR / "app" / "models")]
    sys.modules["app.models"] = models_pkg

    api_v1_pkg = types.ModuleType("app.api.v1")
    api_v1_pkg.__path__ = [str(BACKEND_DIR / "app" / "api" / "v1")]
    sys.modules["app.api.v1"] = api_v1_pkg

    from pydantic import BaseModel as _PydanticBase
    schemas_shelf = types.ModuleType("app.schemas.shelf")
    for name in ("ShelfOut", "ShelfCreate", "ShelfPositionOut", "AddShelfSlotRequest"):
        setattr(schemas_shelf, name, type(name, (_PydanticBase,), {}))
    sys.modules["app.schemas.shelf"] = schemas_shelf


_install_minimal_stubs_if_needed()

from app.models.license import LicenseAuditLog, LicenseState
from app.services.license_service import (
    activate_license,
    evaluate_license_status,
    is_path_license_exempt,
    load_public_key,
    verify_signed_token,
)
from app.api.deps import RoleChecker, require_salon_or_above, require_staff_or_above


class _FakeQuery:
    def __init__(self, store, model):
        self._store = store
        self._model = model
        self._filters = []

    def filter(self, *exprs):
        self._filters.extend(exprs)
        return self

    def order_by(self, *args):
        return self

    def _matches(self, obj):
        for expr in self._filters:
            if isinstance(expr, tuple) and len(expr) == 3:
                col, op, val = expr
                cur = getattr(obj, col, None)
                if op == "==" and cur != val:
                    return False
                if op == "!=" and cur == val:
                    return False
                if op == "isnot" and cur is val:
                    return False
                if op == "in" and cur not in val:
                    return False
        return True

    def all(self):
        if hasattr(self._model, "owner") and hasattr(self._model, "name"):
            rows = [o for o in self._store.get(self._model.owner, []) if self._matches(o)]
            return [(getattr(o, self._model.name, None),) for o in rows]
        return [o for o in self._store.get(self._model, []) if self._matches(o)]

    def first(self):
        items = self.all()
        return items[0] if items else None

    def count(self):
        return len(self.all())


class _FakeDB:
    def __init__(self):
        self._store = {}
        self._seq = 1

    def query(self, model):
        return _FakeQuery(self._store, model)

    def add(self, obj):
        cls = type(obj)
        if getattr(obj, "id", None) is None:
            obj.id = self._seq
            self._seq += 1
        self._store.setdefault(cls, []).append(obj)

    def delete(self, obj):
        cls = type(obj)
        if obj in self._store.get(cls, []):
            self._store[cls].remove(obj)

    def flush(self):
        pass

    def commit(self):
        pass

    def refresh(self, obj):
        pass


class TestLicenseSystem(unittest.TestCase):
    def setUp(self):
        self.priv_key = Ed25519PrivateKey.generate()
        self.pub_key = self.priv_key.public_key()
        self.pub_b64 = base64.b64encode(
            self.pub_key.public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
        ).decode("ascii")
        self.tmpdir = tempfile.TemporaryDirectory()
        self.mirror_path = os.path.join(self.tmpdir.name, "clock_state.json")
        self.db = _FakeDB()
        self.base_now = datetime.datetime(2026, 11, 22, 12, 0, 0)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_valid_license_activation_and_evaluation(self):
        token = issue_license(
            self.priv_key,
            customer_id="CAFE-101",
            customer_name="کافه بردگیم تستی",
            issued_at="2026-11-22T10:00:00Z",
            expires_at="2027-11-22T10:00:00Z",
        )
        ok, status_data, err = activate_license(
            self.db,
            license_token=token,
            actor_username="admin",
            now_fn=lambda: self.base_now,
            monotonic_fn=lambda: 100.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertTrue(ok, f"Expected activation success, got error: {err}")
        self.assertTrue(status_data["is_valid"])
        self.assertEqual(status_data["status"], "active")
        self.assertEqual(status_data["status_label_fa"], "فعال")
        self.assertEqual(status_data["customer_name"], "کافه بردگیم تستی")
        self.assertEqual(status_data["days_remaining"], 365)
        self.assertTrue(status_data["expires_at_jalali"])

    def test_expired_license_rejected_and_blocks_after_expiry(self):
        token = issue_license(
            self.priv_key,
            customer_id="CAFE-102",
            customer_name="کافه منقضی",
            issued_at="2026-11-01T00:00:00Z",
            expires_at="2026-11-30T00:00:00Z",
        )
        # Activate while valid
        ok, _, _ = activate_license(
            self.db,
            license_token=token,
            actor_username="admin",
            now_fn=lambda: datetime.datetime(2026, 11, 22, 12, 0, 0),
            monotonic_fn=lambda: 100.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertTrue(ok)

        # Advance time past expiry
        expired_status = evaluate_license_status(
            self.db,
            now_fn=lambda: datetime.datetime(2026, 12, 5, 12, 0, 0),
            monotonic_fn=lambda: 200.0,
            boot_wall_utc=datetime.datetime(2026, 11, 22, 12, 0, 0),
            boot_monotonic=100.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertFalse(expired_status["is_valid"])
        self.assertEqual(expired_status["status"], "expired")
        self.assertEqual(expired_status["status_label_fa"], "منقضی شده")
        self.assertEqual(expired_status["days_remaining"], 0)

    def test_invalid_signature_rejected(self):
        other_priv = Ed25519PrivateKey.generate()
        bad_token = issue_license(
            other_priv,
            customer_id="CAFE-103",
            customer_name="امضای جعلی",
            issued_at="2026-11-22T10:00:00Z",
            expires_at="2027-11-22T10:00:00Z",
        )
        ok, status_data, err = activate_license(
            self.db,
            license_token=bad_token,
            actor_username="admin",
            now_fn=lambda: self.base_now,
            monotonic_fn=lambda: 100.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertFalse(ok)
        self.assertIn("امضای دیجیتال", err)
        self.assertFalse(status_data["is_valid"])

    def test_clock_rollback_detection_and_authorized_recovery(self):
        token1 = issue_license(
            self.priv_key,
            customer_id="CAFE-104",
            customer_name="کافه ضدتقلب",
            issued_at="2026-11-20T00:00:00Z",
            expires_at="2026-12-20T00:00:00Z",
        )
        ok, _, _ = activate_license(
            self.db,
            license_token=token1,
            actor_username="admin",
            now_fn=lambda: datetime.datetime(2026, 11, 25, 12, 0, 0),
            monotonic_fn=lambda: 100.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertTrue(ok)

        # Roll system clock back by 3 days -> must detect and latch clock_tampered
        tampered = evaluate_license_status(
            self.db,
            now_fn=lambda: datetime.datetime(2026, 11, 22, 12, 0, 0),
            monotonic_fn=lambda: 160.0,
            boot_wall_utc=datetime.datetime(2026, 11, 25, 12, 0, 0),
            boot_monotonic=100.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertFalse(tampered["is_valid"])
        self.assertEqual(tampered["status"], "clock_tampered")
        self.assertTrue(tampered["clock_tampered"])

        # Simply setting the clock forward again must NOT unlock it
        still_locked = evaluate_license_status(
            self.db,
            now_fn=lambda: datetime.datetime(2026, 11, 26, 12, 0, 0),
            monotonic_fn=lambda: 200.0,
            boot_wall_utc=datetime.datetime(2026, 11, 25, 12, 0, 0),
            boot_monotonic=100.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertFalse(still_locked["is_valid"])
        self.assertEqual(still_locked["status"], "clock_tampered")

        # Re-activating the exact same license without recovery must fail
        ok_same, _, _ = activate_license(
            self.db,
            license_token=token1,
            actor_username="admin",
            now_fn=lambda: datetime.datetime(2026, 11, 26, 12, 0, 0),
            monotonic_fn=lambda: 200.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertFalse(ok_same)

        # Authorized recovery with newly issued signed license unlocks system
        recovery_token = issue_license(
            self.priv_key,
            customer_id="CAFE-104",
            customer_name="کافه ضدتقلب",
            issued_at="2026-11-26T10:00:00Z",
            expires_at="2027-11-26T10:00:00Z",
            recovery_nonce="REC-20261126",
        )
        ok_rec, rec_status, rec_err = activate_license(
            self.db,
            license_token=recovery_token,
            actor_username="admin",
            now_fn=lambda: datetime.datetime(2026, 11, 26, 12, 0, 0),
            monotonic_fn=lambda: 200.0,
            public_key_override=self.pub_b64,
            clock_state_path=self.mirror_path,
        )
        self.assertTrue(ok_rec, f"Expected recovery success, got: {rec_err}")
        self.assertTrue(rec_status["is_valid"])
        self.assertEqual(rec_status["status"], "active")
        self.assertFalse(rec_status["clock_tampered"])

    def test_access_restriction_exempt_paths(self):
        # Allowed even when expired/invalid
        self.assertTrue(is_path_license_exempt("/api/v1/license/status", "GET"))
        self.assertTrue(is_path_license_exempt("/api/v1/license/activate", "POST"))
        self.assertTrue(is_path_license_exempt("/api/v1/auth/login", "POST"))
        self.assertTrue(is_path_license_exempt("/api/v1/auth/me", "GET"))
        self.assertTrue(is_path_license_exempt("/health", "GET"))
        self.assertTrue(is_path_license_exempt("/api/v1/tables", "OPTIONS"))

        # Denied when expired/invalid
        for blocked in (
            "/api/v1/tables",
            "/api/v1/sessions",
            "/api/v1/orders",
            "/api/v1/reservations",
            "/api/v1/customers",
            "/api/v1/reports/income",
            "/api/v1/employees",
            "/api/v1/settings",
            "/api/v1/shelves",
        ):
            self.assertFalse(is_path_license_exempt(blocked, "GET"), f"{blocked} must NOT be exempt")


class TestSalonRoleRBAC(unittest.TestCase):
    def _user(self, role: str):
        u = types.SimpleNamespace(id=1, username=f"user_{role}", role=role, is_active=True)
        return u

    def test_salon_allowed_on_salon_endpoints_and_denied_on_staff_endpoints(self):
        salon_user = self._user("salon")
        staff_user = self._user("staff")
        manager_user = self._user("manager")
        admin_user = self._user("admin")

        # require_salon_or_above allows all 4 roles
        for u in (salon_user, staff_user, manager_user, admin_user):
            self.assertEqual(require_salon_or_above(u), u)

        # require_staff_or_above allows staff/manager/admin but DENIES salon with 403
        for u in (staff_user, manager_user, admin_user):
            self.assertEqual(require_staff_or_above(u), u)

        with self.assertRaises(HTTPException) as ctx:
            require_staff_or_above(salon_user)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_orders_and_restricted_routers_enforce_salon_restrictions(self):
        orders_src = (BACKEND_DIR / "app/api/v1/orders.py").read_text(encoding="utf-8")
        # update_order_item explicitly blocks salon from decreasing or zeroing quantity
        self.assertIn('if current_user.role == "salon" and (item_in.quantity <= 0 or item_in.quantity < old_qty):', orders_src)
        # delete_order_item remains require_staff_or_above (blocks salon)
        del_idx = orders_src.index("def delete_order_item(")
        del_sig = orders_src[del_idx:orders_src.index("):", del_idx)]
        self.assertIn("require_staff_or_above", del_sig)
        self.assertNotIn("require_salon_or_above", del_sig)

        # customers.py allows salon ONLY on list_customers (sanitized), create_customer, and list_membership_levels;
        # all modification/detail/export endpoints remain strictly restricted
        cust_src = (BACKEND_DIR / "app/api/v1/customers.py").read_text(encoding="utf-8")
        self.assertNotIn("Depends(get_current_user)", cust_src)
        self.assertIn("_sanitize_customer_for_salon", cust_src)
        for denied_fn in (
            "def export_customers_excel(",
            "def get_customer_profile(",
            "def update_customer(",
            "def delete_customer(",
            "def add_customer_visit(",
            "def adjust_customer_points(",
            "def upgrade_customer_subscription(",
            "def remove_paid_membership_level(",
        ):
            idx = cust_src.index(denied_fn)
            sig = cust_src[idx:cust_src.index("):", idx)]
            self.assertNotIn("require_salon_or_above", sig, f"{denied_fn} must deny salon")

        # reports.py redacts today_revenue & boardgame_team_share for salon
        rep_src = (BACKEND_DIR / "app/api/v1/reports.py").read_text(encoding="utf-8")
        self.assertIn('today_revenue=0.0 if is_salon else eff_today_rev', rep_src)
        self.assertIn('boardgame_team_share=(float(boardgame_team_share) if (is_admin and not normal_mode) else 0.0)', rep_src)

        # sessions.py allows salon to register guest to club during checkout
        sess_src = (BACKEND_DIR / "app/api/v1/sessions.py").read_text(encoding="utf-8")
        rg_idx = sess_src.index("def register_guest_to_club(")
        rg_sig = sess_src[rg_idx:sess_src.index("):", rg_idx)]
        self.assertIn("require_salon_or_above", rg_sig)

        # settings.py, license.py, printers.py, payment_methods.py mutations require_admin ONLY
        for admin_only_file in ("settings.py", "license.py", "printers.py", "payment_methods.py"):
            src_txt = (BACKEND_DIR / "app/api/v1" / admin_only_file).read_text(encoding="utf-8")
            self.assertNotIn("Depends(require_manager_or_admin)", src_txt, f"{admin_only_file} must use require_admin")

        # shelves.py has NO get_current_user or require_salon_or_above
        shelves_src = (BACKEND_DIR / "app/api/v1/shelves.py").read_text(encoding="utf-8")
        self.assertNotIn("Depends(get_current_user)", shelves_src)
        self.assertNotIn("require_salon_or_above", shelves_src)


    def test_employee_and_user_schemas_accept_salon_role(self):
        from app.schemas.employee import EmployeeCreate, EmployeeUpdate
        from app.schemas.user import UserCreate, UserUpdate

        emp_create = EmployeeCreate(name="علی سالن‌دار", phone="09123456789", role="salon")
        self.assertEqual(emp_create.role, "salon")
        emp_update = EmployeeUpdate(role="salon")
        self.assertEqual(emp_update.role, "salon")

        user_create = UserCreate(username="salon1", full_name="علی سالن‌دار", role="salon", password="secret")
        self.assertEqual(user_create.role, "salon")
        user_update = UserUpdate(role="salon")
        self.assertEqual(user_update.role, "salon")


class TestShelfEmptyPositionDeletionAndResequencing(unittest.TestCase):
    def test_empty_position_with_stale_flag_deleted_and_resequenced_while_occupied_blocked(self):
        """
        Verifies the exact logic in shelves.py:
        1. Empty position with stale is_occupied=True CAN be deleted.
        2. Occupied position (Boardgame.shelf_position_id == pos.id) raises 400 and preserves boardgame.
        3. Remaining positions on the same shelf/level are renumbered 1..N with zero gaps.
        """
        # Import Shelf, ShelfPosition, Boardgame models and test delete_shelf_position directly
        from app.models.shelf import Shelf, ShelfPosition
        from app.models.boardgame import Boardgame
        from app.api.v1.shelves import delete_shelf_position

        db = _FakeDB()
        shelf = Shelf(id=1, name="قفسه A", description="تست")
        db.add(shelf)

        # Level 1 has 4 positions:
        # pos 1 (id=10): occupied by game G1
        # pos 2 (id=11): EMPTY, but has stale is_occupied=True!
        # pos 3 (id=12): EMPTY, is_occupied=False
        # pos 4 (id=13): occupied by game G2
        p1 = ShelfPosition(id=10, shelf_id=1, level=1, position=1, label="قفسه A ← طبقه 1 ← جایگاه 1", is_occupied=True)
        p2 = ShelfPosition(id=11, shelf_id=1, level=1, position=2, label="قفسه A ← طبقه 1 ← جایگاه 2", is_occupied=True)
        p3 = ShelfPosition(id=12, shelf_id=1, level=1, position=3, label="قفسه A ← طبقه 1 ← جایگاه 3", is_occupied=False)
        p4 = ShelfPosition(id=13, shelf_id=1, level=1, position=4, label="قفسه A ← طبقه 1 ← جایگاه 4", is_occupied=True)
        for p in (p1, p2, p3, p4):
            db.add(p)

        g1 = Boardgame(id=100, name="Catan", persian_name="کاتان", shelf_position_id=10)
        g2 = Boardgame(id=101, name="Azul", persian_name="آزول", shelf_position_id=13)
        db.add(g1)
        db.add(g2)

        manager = types.SimpleNamespace(id=1, username="admin", role="admin")

        # 1. Attempting to delete genuinely occupied position (id=10) must raise 400 and keep g1 intact
        with self.assertRaises(HTTPException) as ctx:
            delete_shelf_position(position_id=10, shelf_id=None, db=db, manager=manager)
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("نمی‌توان جایگاهی که دارای بردگیم است را حذف کرد", ctx.exception.detail)
        self.assertEqual(g1.shelf_position_id, 10)
        self.assertEqual(len(db.query(ShelfPosition).all()), 4)

        # 2. Deleting empty position id=11 (even though stale is_occupied=True!) must SUCCEED
        #    and resequence remaining positions [p1, p3, p4] -> positions [1, 2, 3] with zero gaps!
        res = delete_shelf_position(position_id=11, shelf_id=None, db=db, manager=manager)
        self.assertIn("با موفقیت حذف شد", res["message"])

        remaining = sorted(db.query(ShelfPosition).all(), key=lambda x: x.position)
        self.assertEqual([s.id for s in remaining], [10, 12, 13])
        self.assertEqual([s.position for s in remaining], [1, 2, 3])
        self.assertEqual(remaining[0].label, "قفسه A ← طبقه 1 ← جایگاه 1")
        self.assertEqual(remaining[1].label, "قفسه A ← طبقه 1 ← جایگاه 2")
        self.assertEqual(remaining[2].label, "قفسه A ← طبقه 1 ← جایگاه 3")

        # Referential integrity preserved: g1 still points to p1 (id=10), g2 still points to p4 (id=13, now pos 3)
        self.assertEqual(g1.shelf_position_id, 10)
        self.assertEqual(g2.shelf_position_id, 13)


if __name__ == "__main__":
    unittest.main()
