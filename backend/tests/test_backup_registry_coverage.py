import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - ensure all models are registered on Base.metadata
from app.core.database import Base
from app.api.v1 import backup as backup_module


class BackupRegistryCoverageTests(unittest.TestCase):
    def test_registry_covers_every_metadata_table(self):
        """BK-30: the backup registry must cover every table in the DB schema."""
        coverage = backup_module.verify_registry_coverage()
        self.assertTrue(
            coverage["ok"],
            f"missing_from_registry={coverage['missing_from_registry']} "
            f"unknown_in_registry={coverage['unknown_in_registry']}",
        )

    def test_new_tables_are_registered(self):
        names = backup_module.registry_table_names()
        for tbl in (
            "staff_account_transactions",
            "product_printers",
            "license_state",
            "license_audit_logs",
        ):
            self.assertIn(tbl, names)

    def test_decimal_round_trips_exactly(self):
        """BK-06: Decimal must serialize as a string and restore with full precision."""
        original = Decimal("0.100")
        serialized = backup_module.serialize_val(original)
        self.assertIsInstance(serialized, str)
        self.assertEqual(serialized, "0.100")

        from app.models.inventory import InventoryBatch
        col = InventoryBatch.__table__.columns["original_quantity"]
        restored = backup_module.deserialize_val(col, serialized)
        self.assertEqual(restored, original)


class BackupBundleIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_checksum_detects_tampering(self):
        bundle = backup_module.dump_all_data(self.db)
        self.assertEqual(bundle["bundle_format_version"], "2.0")
        self.assertTrue(bundle["checksum"]["value"])

        tampered = dict(bundle)
        tampered["checksum"] = {"algorithm": "sha256", "value": "deadbeef"}
        with self.assertRaises(ValueError):
            backup_module.restore_all_data(
                self.db, tampered, wipe_existing=False, create_safety_backup=False
            )

    def test_unsupported_version_is_rejected(self):
        with self.assertRaises(ValueError):
            backup_module.restore_all_data(
                self.db,
                {"bundle_format_version": "9.0", "data": {}},
                wipe_existing=False,
                create_safety_backup=False,
            )

    def test_v1_bundle_without_checksum_is_accepted(self):
        v1 = {
            "version": "1.0",
            "data": {
                "users": [
                    {
                        "id": 1,
                        "username": "admin",
                        "hashed_password": "x",
                        "full_name": "Admin",
                        "role": "admin",
                        "is_active": True,
                    }
                ]
            },
        }
        report = backup_module.restore_all_data(
            self.db, v1, wipe_existing=True, create_safety_backup=False
        )
        self.assertEqual(report["inserted_counts"]["users"], 1)
        self.assertFalse(report["checksum_verified"])
        self.assertIn("boardgames", report["absent_in_bundle"])

    def test_dry_run_does_not_persist(self):
        bundle = backup_module.dump_all_data(self.db)
        bundle["data"]["users"] = [
            {
                "id": 42,
                "username": "dryrun",
                "hashed_password": "x",
                "full_name": "Dry Run",
                "role": "admin",
                "is_active": True,
            }
        ]
        bundle["counts"]["users"] = 1
        bundle["checksum"]["value"] = backup_module._compute_checksum(bundle["data"])
        report = backup_module.restore_all_data(
            self.db, bundle, wipe_existing=True, dry_run=True, create_safety_backup=False
        )
        self.assertTrue(report["dry_run"])
        self.assertEqual(self.db.query(backup_module.User).count(), 0)


if __name__ == "__main__":
    unittest.main()
