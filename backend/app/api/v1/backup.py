import os
import json
import hashlib
from datetime import datetime, date, timezone
from typing import Optional, Dict, Any, List, Tuple, Set, Iterable

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Body, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import (
    text, inspect as sa_inspect, UniqueConstraint, Float, Numeric, DateTime, Date, Boolean,
)
from sqlalchemy.exc import IntegrityError

from app.api.deps import get_db, require_admin
from app.core.config import settings
from app.core.security import decode_access_token
from fastapi import Request
from app.models.user import User
from app.models.employee import Employee, EmployeeShift
from app.models.customer import MembershipLevel, Customer, CustomerPointsTransaction, CustomerVisit
from app.models.table import CafeTable, TableGroup
from app.models.shelf import Shelf, ShelfPosition
from app.models.boardgame import Boardgame, BoardgamePersonnel, GoogleSheetsSyncQueue
from app.models.session import GameSession, GameSessionSegment, SessionParticipant, Checkout
from app.models.reservation import Reservation
from app.models.order import Product, ProductPrinter, Order, OrderItem
from app.models.invoice import Invoice, InvoiceItem, Payment
from app.models.setting import AppSetting
from decimal import Decimal
from app.models.audit import AuditLog
from app.models.game_service import GameServiceItem, SessionGameService
from app.models.inventory import (
    InventoryItem, StockReceipt, StockReceiptLine,
    Recipe, RecipeIngredient, ShoppingListEntry,
    InventoryTransaction, InventoryBatch, InventoryBatchAllocation,
    InventoryDiscrepancy, InvoiceInventoryProcessing
)
from app.models.printer import KitchenPrinter, KitchenTicket, KitchenTicketDispatch
from app.models.payment_method import PaymentMethod
from app.models.staff_account import StaffAccountTransaction
from app.models.license import LicenseState, LicenseAuditLog
from app.services.audit_service import log_action

router = APIRouter()

BUNDLE_FORMAT_VERSION = "2.0"
SUPPORTED_MAJOR_VERSIONS = {"1", "2"}


def _resolve_backup_dir() -> str:
    """Resolve the backup directory once, independent of the process CWD (BK-16)."""
    configured = (getattr(settings, "BACKUP_DIR", "") or "").strip()
    if configured:
        return os.path.realpath(configured)
    # backend/app/api/v1/backup.py -> backend/
    backend_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    return os.path.realpath(os.path.join(backend_root, "backups"))


SAFE_BACKUP_DIR = _resolve_backup_dir()


def _resolve_safe_backup_path(raw_path: str) -> str:
    cleaned = raw_path.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="مسیر فایل پشتیبان نامعتبر است")
    if ".." in cleaned.replace("\\", "/").split("/"):
        raise HTTPException(status_code=400, detail="مسیر فایل غیرمجاز است (Path Traversal مجاز نیست)")
    os.makedirs(SAFE_BACKUP_DIR, exist_ok=True)
    if os.path.isabs(cleaned):
        candidate = os.path.realpath(cleaned)
    else:
        candidate = os.path.realpath(os.path.join(SAFE_BACKUP_DIR, cleaned))
    if not (candidate == SAFE_BACKUP_DIR or candidate.startswith(SAFE_BACKUP_DIR + os.sep)):
        raise HTTPException(
            status_code=400,
            detail="مسیر فایل پشتیبان باید صرفاً در پوشه مجاز backups سیستم قرار داشته باشد"
        )
    if not candidate.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="فایل پشتیبان باید دارای پسوند .json باشد")
    return candidate


# Single source of truth for export, wipe, sequence reset, status and tests (BK-04/BK-05).
MODELS_IN_ORDER = [
    ("users", User),
    ("employees", Employee),
    ("employee_shifts", EmployeeShift),
    ("membership_levels", MembershipLevel),
    ("table_groups", TableGroup),
    ("cafe_tables", CafeTable),
    ("customers", Customer),
    ("customer_visits", CustomerVisit),
    ("shelves", Shelf),
    ("shelf_positions", ShelfPosition),
    ("boardgames", Boardgame),
    ("boardgame_personnel", BoardgamePersonnel),
    ("google_sheets_sync_queue", GoogleSheetsSyncQueue),
    ("game_sessions", GameSession),
    ("game_session_segments", GameSessionSegment),
    ("session_participants", SessionParticipant),
    ("checkouts", Checkout),
    ("reservations", Reservation),
    ("products", Product),
    ("inventory_items", InventoryItem),
    ("stock_receipts", StockReceipt),
    ("stock_receipt_lines", StockReceiptLine),
    ("inventory_batches", InventoryBatch),
    ("recipes", Recipe),
    ("recipe_ingredients", RecipeIngredient),
    ("shopping_list_entries", ShoppingListEntry),
    ("game_service_items", GameServiceItem),
    ("session_game_services", SessionGameService),
    ("orders", Order),
    ("order_items", OrderItem),
    ("invoices", Invoice),
    ("invoice_items", InvoiceItem),
    ("customer_points_transactions", CustomerPointsTransaction),
    ("invoice_inventory_processings", InvoiceInventoryProcessing),
    ("inventory_transactions", InventoryTransaction),
    ("inventory_batch_allocations", InventoryBatchAllocation),
    ("inventory_discrepancies", InventoryDiscrepancy),
    ("payments", Payment),
    ("payment_methods", PaymentMethod),
    ("kitchen_printers", KitchenPrinter),
    ("product_printers", ProductPrinter),
    ("kitchen_tickets", KitchenTicket),
    ("kitchen_ticket_dispatches", KitchenTicketDispatch),
    ("staff_account_transactions", StaffAccountTransaction),
    ("settings", AppSetting),
    ("audit_logs", AuditLog),
    ("license_state", LicenseState),
    ("license_audit_logs", LicenseAuditLog),
]

TABLE_NAMES: List[str] = [name for name, _ in MODELS_IN_ORDER]


def registry_table_names() -> Set[str]:
    return {name for name, _ in MODELS_IN_ORDER}


def verify_registry_coverage() -> Dict[str, Any]:
    """Compare the backup registry against the live SQLAlchemy metadata (BK-30)."""
    from app.core.database import Base

    metadata_tables = set(Base.metadata.tables.keys()) - {"alembic_version"}
    registered = registry_table_names()
    return {
        "ok": registered == metadata_tables,
        "missing_from_registry": sorted(metadata_tables - registered),
        "unknown_in_registry": sorted(registered - metadata_tables),
    }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def serialize_val(val: Any) -> Any:
    if isinstance(val, Decimal):
        # Serialize as string to preserve exact precision (BK-06).
        return str(val)
    elif isinstance(val, datetime):
        if getattr(val, "tzinfo", None) is not None:
            val = val.astimezone(timezone.utc).replace(tzinfo=None)
        iso = val.isoformat()
        return iso if (iso.endswith("Z") or "+" in iso) else iso + "Z"
    elif isinstance(val, date):
        return val.isoformat()
    return val


def row_to_dict(row: Any) -> Dict[str, Any]:
    d = {col.name: serialize_val(getattr(row, col.name)) for col in row.__table__.columns}
    if isinstance(row, Boardgame):
        p_list = list(row.personnel or [])
        p_ids = list(row.personnel_ids or [])
        d["personnel_ids"] = p_ids
        d["personnel"] = p_list
        d["personnel_json"] = json.dumps(p_list, ensure_ascii=False)
    return d


def deserialize_val(col: Any, val: Any) -> Any:
    if val is None:
        return None
    col_type = getattr(col, "type", None)
    if isinstance(col_type, Float):
        try:
            return float(val)
        except Exception:
            return val
    if isinstance(col_type, Numeric):
        try:
            return Decimal(str(val))
        except Exception:
            return val
    if isinstance(col_type, DateTime):
        try:
            if isinstance(val, datetime):
                dt = val
            elif isinstance(val, date):
                dt = datetime.combine(val, datetime.min.time())
            else:
                val_str = str(val).strip()
                if val_str.endswith("Z"):
                    val_str = val_str[:-1] + "+00:00"
                dt = datetime.fromisoformat(val_str)
            if isinstance(dt, datetime) and getattr(dt, "tzinfo", None) is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt
        except Exception:
            return val
    if isinstance(col_type, Date):
        try:
            if isinstance(val, date):
                return val
            return date.fromisoformat(str(val).strip()[:10])
        except Exception:
            return val
    if isinstance(col_type, Boolean):
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return bool(val)
        if isinstance(val, str):
            return val.lower() in ("true", "1", "yes", "t")
        return bool(val)
    return val


def dict_to_row(model_cls: Any, d: Dict[str, Any]) -> Any:
    valid_data = {}
    for col in model_cls.__table__.columns:
        if col.name in d:
            valid_data[col.name] = deserialize_val(col, d[col.name])
    return model_cls(**valid_data)


def _compute_checksum(data_section: Dict[str, Any]) -> str:
    canonical = json.dumps(
        data_section, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _current_alembic_revision(db: Session) -> Optional[str]:
    try:
        row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).first()
        return row[0] if row else None
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        return None


def _database_dialect(db: Session) -> Optional[str]:
    try:
        return db.bind.dialect.name if db.bind is not None else None
    except Exception:
        return None


def dump_all_data(db: Session) -> Dict[str, Any]:
    backup_data: Dict[str, List[Dict[str, Any]]] = {}
    counts: Dict[str, int] = {}
    for tbl_name, model_cls in MODELS_IN_ORDER:
        rows = db.query(model_cls).all()
        backup_data[tbl_name] = [row_to_dict(r) for r in rows]
        counts[tbl_name] = len(rows)

    # تضمین حضور کامل پرسنل آموزش‌دهنده بازی‌ها در جدول boardgame_personnel فایل پشتیبان
    existing_bp_pairs = {
        (bp.get("boardgame_id"), bp.get("user_id"), bp.get("employee_id"))
        for bp in backup_data.get("boardgame_personnel", [])
    }
    next_bp_id = max([int(bp.get("id") or 0) for bp in backup_data.get("boardgame_personnel", [])] + [0]) + 1
    for bg_dict in backup_data.get("boardgames", []):
        bg_id = bg_dict.get("id")
        for p_item in (bg_dict.get("personnel") or []):
            if not isinstance(p_item, dict):
                continue
            uid = p_item.get("user_id")
            eid = p_item.get("employee_id")
            if (bg_id, uid, eid) not in existing_bp_pairs:
                backup_data.setdefault("boardgame_personnel", []).append({
                    "id": next_bp_id,
                    "boardgame_id": bg_id,
                    "user_id": uid,
                    "employee_id": eid,
                    "personnel_name": p_item.get("full_name") or p_item.get("username") or "",
                    "role_note": "آموزش‌دهنده (Game Master)",
                    "created_at": _utc_now_iso(),
                    "provenance": "reconstructed",
                })
                existing_bp_pairs.add((bg_id, uid, eid))
                next_bp_id += 1
    counts["boardgame_personnel"] = len(backup_data.get("boardgame_personnel", []))

    checksum = _compute_checksum(backup_data)
    created_at = _utc_now_iso()
    return {
        "bundle_format_version": BUNDLE_FORMAT_VERSION,
        "app_version": getattr(settings, "VERSION", None),
        "alembic_revision": _current_alembic_revision(db),
        "created_at": created_at,
        "database_dialect": _database_dialect(db),
        "system": "Boardgame Cafe ERP Backup",
        "checksum": {"algorithm": "sha256", "value": checksum},
        "counts": counts,
        "data": backup_data,
        # Legacy aliases kept for older consumers / frontend compatibility.
        "version": BUNDLE_FORMAT_VERSION,
        "timestamp": created_at,
    }


def extract_data_section(bundle: Any) -> Dict[str, Any]:
    if not isinstance(bundle, dict):
        raise ValueError("محتوای فایل پشتیبان باید یک آبجکت JSON معتبر باشد")

    if "data" in bundle and isinstance(bundle["data"], dict):
        return bundle["data"]
    elif "backup_bundle" in bundle and isinstance(bundle["backup_bundle"], dict):
        if "data" in bundle["backup_bundle"] and isinstance(bundle["backup_bundle"]["data"], dict):
            return bundle["backup_bundle"]["data"]
        return bundle["backup_bundle"]
    elif "backup_data" in bundle and isinstance(bundle["backup_data"], dict):
        if "data" in bundle["backup_data"] and isinstance(bundle["backup_data"]["data"], dict):
            return bundle["backup_data"]["data"]
        return bundle["backup_data"]
    elif "tables" in bundle and isinstance(bundle["tables"], dict):
        return bundle["tables"]

    known_tables = registry_table_names()
    if any(k in known_tables for k in bundle.keys()):
        return bundle

    if "detail" in bundle:
        detail_msg = bundle["detail"]
        if "Not authenticated" in str(detail_msg) or "احراز هویت" in str(detail_msg):
            raise ValueError("این فایل حاوی پیام خطای عدم احراز هویت سرور است (Not authenticated) و فایل پشتیبان واقعی نیست.")
        raise ValueError(f"این فایل حاوی پیام خطای سیستم است: {detail_msg}")

    raise ValueError(f"ساختار فایل پشتیبان نامعتبر است (کلیدهای موجود: {list(bundle.keys())})")


def _extract_bundle_meta(bundle: Any) -> Dict[str, Any]:
    """Return the dict that carries bundle-level metadata (version/checksum/counts)."""
    if not isinstance(bundle, dict):
        return {}
    meta_keys = ("bundle_format_version", "checksum", "created_at", "alembic_revision")
    if any(k in bundle for k in meta_keys):
        return bundle
    for key in ("backup_bundle", "backup_data"):
        inner = bundle.get(key)
        if isinstance(inner, dict) and any(k in inner for k in meta_keys):
            return inner
    return bundle


def _bundle_format_version(meta: Dict[str, Any]) -> str:
    version = meta.get("bundle_format_version") or meta.get("version") or "1.0"
    return str(version)


def _validate_bundle(meta: Dict[str, Any], data_section: Dict[str, Any]) -> Dict[str, Any]:
    """Validate format version, checksum and declared counts before any write (BK-07/BK-08)."""
    version = _bundle_format_version(meta)
    major = version.split(".")[0]
    if major not in SUPPORTED_MAJOR_VERSIONS:
        raise ValueError(
            f"نسخه فرمت فایل پشتیبان پشتیبانی نمی‌شود: {version}. "
            f"نسخه‌های مجاز: {', '.join(sorted(SUPPORTED_MAJOR_VERSIONS))}"
        )

    result: Dict[str, Any] = {
        "bundle_format_version": version,
        "checksum_verified": False,
        "counts_verified": False,
        "warnings": [],
    }

    if major == "2":
        checksum = meta.get("checksum")
        if isinstance(checksum, dict):
            expected = checksum.get("value")
        elif checksum:
            expected = str(checksum)
        else:
            expected = None
        if expected:
            actual = _compute_checksum(data_section)
            if actual != expected:
                raise ValueError(
                    "صحت فایل پشتیبان تأیید نشد (Checksum mismatch). "
                    "فایل ممکن است ناقص، خراب یا دست‌کاری شده باشد."
                )
            result["checksum_verified"] = True
        else:
            result["warnings"].append("checksum_missing")

        counts = meta.get("counts")
        if isinstance(counts, dict):
            mismatches = []
            for tbl, declared in counts.items():
                actual_cnt = len(data_section.get(tbl) or [])
                try:
                    declared_int = int(declared)
                except Exception:
                    continue
                if declared_int != actual_cnt:
                    mismatches.append(f"{tbl}: declared={declared_int}, actual={actual_cnt}")
            if mismatches:
                raise ValueError(
                    "تعداد رکوردهای فایل پشتیبان با محتوای آن مطابقت ندارد: " + "; ".join(mismatches[:10])
                )
            result["counts_verified"] = True
    return result


def _collect_fk_rules_for_table(model_cls: Any, tbl_name: str, db_inspector: Any = None) -> List[Tuple[str, str, bool]]:
    """
    بازگرداندن لیست قوانین کلید خارجی به فرمت `(col_name, target_table_name, is_nullable)`
    با ترکیب تعریف مدل‌های SQLAlchemy و محدودیت‌های واقعی دیتابیس PostgreSQL.
    """
    rules_map: Dict[str, Tuple[str, str, bool]] = {}
    cols_by_name = {col.name: col for col in model_cls.__table__.columns}

    for col in model_cls.__table__.columns:
        if col.foreign_keys:
            fk = next(iter(col.foreign_keys))
            target_tbl = fk.column.table.name
            rules_map[col.name] = (col.name, target_tbl, bool(col.nullable))

    if db_inspector is not None:
        try:
            for fk_info in db_inspector.get_foreign_keys(tbl_name):
                referred_tbl = fk_info.get("referred_table")
                constrained_cols = fk_info.get("constrained_columns") or []
                if referred_tbl and len(constrained_cols) == 1:
                    c_name = constrained_cols[0]
                    if c_name not in rules_map and c_name in cols_by_name:
                        is_null = bool(cols_by_name[c_name].nullable)
                        rules_map[c_name] = (c_name, referred_tbl, is_null)
        except Exception:
            pass

    if tbl_name == "customer_points_transactions":
        if "session_id" not in rules_map and "session_id" in cols_by_name:
            rules_map["session_id"] = ("session_id", "game_sessions", True)
        if "order_id" not in rules_map and "order_id" in cols_by_name:
            rules_map["order_id"] = ("order_id", "orders", True)

    return list(rules_map.values())


def _unique_constraints_for_table(model_cls: Any) -> List[Dict[str, Any]]:
    """Derive single/composite unique constraints from SQLAlchemy metadata (BK-10)."""
    table = model_cls.__table__
    constraints: List[Dict[str, Any]] = []
    seen: Set[Tuple[str, ...]] = set()

    for col in table.columns:
        if col.unique:
            key = (col.name,)
            constraints.append({"columns": key, "nullable": bool(col.nullable)})
            seen.add(key)

    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint):
            cols = tuple(c.name for c in constraint.columns)
            if not cols or cols in seen:
                continue
            nullable = all(table.columns[c].nullable for c in cols)
            constraints.append({"columns": cols, "nullable": nullable})
            seen.add(cols)
    return constraints


def _normalize_id(val: Any) -> Any:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    try:
        return int(float(str(val).strip()))
    except Exception:
        return val


def _atomic_write_json(path: str, payload: Any) -> None:
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


def _write_safety_backup(db: Session) -> str:
    os.makedirs(SAFE_BACKUP_DIR, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    path = os.path.join(SAFE_BACKUP_DIR, f"pre_restore_{ts}.json")
    _atomic_write_json(path, dump_all_data(db))
    return path


def _normalize_license_anti_rollback(db: Session) -> List[Tuple[str, datetime]]:
    """
    License anti-rollback state is installation-local and must not be carried over
    from a backup file (BK-03). A restored stale/foreign watermark or a latched
    `clock_tampered` flag would lock the installation and reject the existing
    license. Keep the license identity (token/id/dates) but reset the local
    watermark to "now" and clear the tamper latch.
    """
    updates: List[Tuple[str, datetime]] = []
    try:
        from app.models.license import LicenseState
        from app.services import license_service

        now_utc = datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None)
        for state in db.query(LicenseState).all():
            state.last_seen_utc = now_utc
            state.watermark_mac = license_service._compute_watermark_mac(
                state.installation_id, now_utc, False
            )
            state.clock_tampered = False
            state.tamper_detected_at = None
            state.tamper_reason = None
            updates.append((state.installation_id, now_utc))
        db.flush()
    except Exception:
        pass
    return updates


def _write_license_mirror_after_restore(updates: List[Tuple[str, datetime]]) -> None:
    if not updates:
        return
    try:
        from app.services import license_service

        for installation_id, ts in updates:
            license_service._write_clock_mirror(
                settings.LICENSE_CLOCK_STATE_PATH, installation_id, ts, False
            )
        license_service.invalidate_license_cache()
    except Exception:
        pass


def _reset_sequences(db: Session, table_names: Iterable[str]) -> List[str]:
    """Advance identity sequences so post-restore inserts never collide (BK-05/BK-26)."""
    errors: List[str] = []
    dialect = _database_dialect(db) or ""

    sqlite_has_sequence = False
    if dialect == "sqlite":
        try:
            sqlite_has_sequence = db.execute(
                text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'")
            ).first() is not None
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass

    for tbl_name in table_names:
        try:
            if dialect == "postgresql":
                seq_query = text(f"""
                    DO $$
                    DECLARE
                        seq_name text;
                        max_id bigint;
                    BEGIN
                        seq_name := pg_get_serial_sequence('{tbl_name}', 'id');
                        IF seq_name IS NOT NULL THEN
                            EXECUTE 'SELECT max(id) FROM {tbl_name}' INTO max_id;
                            IF max_id IS NOT NULL THEN
                                PERFORM setval(seq_name, max_id, true);
                            ELSE
                                PERFORM setval(seq_name, 1, false);
                            END IF;
                        END IF;
                    END $$;
                """)
                db.execute(seq_query)
                db.commit()
            elif dialect == "sqlite":
                # Only tables created with AUTOINCREMENT have a sqlite_sequence row.
                if not sqlite_has_sequence:
                    continue
                db.execute(
                    text(f"UPDATE sqlite_sequence SET seq = "
                         f"(SELECT COALESCE(MAX(id), 0) FROM {tbl_name}) WHERE name = :n"),
                    {"n": tbl_name},
                )
                db.commit()
        except Exception as exc:
            errors.append(f"{tbl_name}: {exc}")
            try:
                db.rollback()
            except Exception:
                pass
    return errors


def _load_existing_unique_keys(db: Session, model_cls: Any, constraints: List[Dict[str, Any]]) -> Set[Tuple[Tuple[str, ...], Tuple[Any, ...]]]:
    """Preload unique values already in the DB so merge mode cannot raise IntegrityError."""
    keys: Set[Tuple[Tuple[str, ...], Tuple[Any, ...]]] = set()
    table = model_cls.__table__
    for uc in constraints:
        cols = uc["columns"]
        try:
            col_objs = [table.columns[c] for c in cols]
            for row in db.query(*col_objs).all():
                vals = tuple(row)
                if any(v is None for v in vals):
                    continue
                keys.add((cols, vals))
        except Exception:
            pass
    return keys


def restore_all_data(
    db: Session,
    raw_bundle: Any,
    wipe_existing: bool = True,
    dry_run: bool = False,
    create_safety_backup: bool = True,
) -> Dict[str, Any]:
    meta = _extract_bundle_meta(raw_bundle)
    data_section = extract_data_section(raw_bundle)
    validation = _validate_bundle(meta, data_section)

    if wipe_existing and not data_section.get("users"):
        raise ValueError("فایل پشتیبان فاقد اطلاعات کاربران (users) است؛ برای جلوگیری از قفل شدن سیستم، بازیابی متوقف شد.")

    report: Dict[str, Any] = {
        "bundle_format_version": validation["bundle_format_version"],
        "checksum_verified": validation["checksum_verified"],
        "counts_verified": validation["counts_verified"],
        "warnings": list(validation["warnings"]),
        "dry_run": dry_run,
        "wipe_existing": wipe_existing,
        "pre_restore_backup": None,
        "pre_restore_backup_error": None,
        "tables": {},
        "inserted_counts": {},
        "absent_in_bundle": [],
        "ignored_unknown_tables": [],
        "defaulted_columns": {},
        "unknown_columns": {},
        "sequence_reset_errors": [],
    }

    registered = registry_table_names()
    report["ignored_unknown_tables"] = sorted(
        k for k in data_section.keys() if k not in registered
    )
    report["absent_in_bundle"] = sorted(
        name for name in TABLE_NAMES if name not in data_section
    )

    if not dry_run and create_safety_backup and wipe_existing:
        try:
            report["pre_restore_backup"] = _write_safety_backup(db)
        except Exception as exc:
            report["pre_restore_backup_error"] = str(exc)

    db.expunge_all()

    try:
        if db.bind is not None:
            BoardgamePersonnel.__table__.create(bind=db.bind, checkfirst=True)
            GoogleSheetsSyncQueue.__table__.create(bind=db.bind, checkfirst=True)
    except Exception:
        db.rollback()

    try:
        db.execute(text("SET session_replication_role = 'replica';"))
    except Exception:
        db.rollback()

    try:
        db_inspector = None
        try:
            if db.bind is not None:
                db_inspector = sa_inspect(db.bind)
        except Exception:
            db_inspector = None

        # Precompute FK rules BEFORE the wipe transaction. On SQLite the inspector
        # issues PRAGMA statements that can end an in-flight transaction, which would
        # silently roll back the wipe if called between DELETE and INSERT.
        fk_rules_cache: Dict[str, List[Tuple[str, str, bool]]] = {
            tbl_name: _collect_fk_rules_for_table(model_cls, tbl_name, db_inspector=db_inspector)
            for tbl_name, model_cls in MODELS_IN_ORDER
        }

        # IMPORTANT: Keep wipe + insert in a single atomic transaction so if any unexpected error occurs,
        # db.rollback() restores the previous database state intact.
        if wipe_existing:
            try:
                db.query(CafeTable).update({CafeTable.current_session_id: None}, synchronize_session=False)
                db.query(InventoryTransaction).update({InventoryTransaction.original_transaction_id: None}, synchronize_session=False)
                db.query(InventoryBatchAllocation).update({InventoryBatchAllocation.reversal_transaction_id: None}, synchronize_session=False)
                db.flush()
            except Exception:
                pass

            # License state is installation-bound. If the bundle predates the
            # license feature (no rows), keep the current installation's license
            # instead of wiping it and ending up unlicensed.
            preserve_tables: Set[str] = set()
            if not data_section.get("license_state"):
                preserve_tables.add("license_state")
            if not data_section.get("license_audit_logs"):
                preserve_tables.add("license_audit_logs")

            for tbl, model in reversed(MODELS_IN_ORDER):
                if tbl in preserve_tables:
                    continue
                db.query(model).delete(synchronize_session=False)
            db.flush()
            db.expunge_all()

        # Build employee_id -> user_id fallback map from backup data in case historical records stored employee_id in user FK columns
        backup_user_ids: Set[Any] = {
            _normalize_id(u.get("id"))
            for u in (data_section.get("users") or [])
            if isinstance(u, dict) and _normalize_id(u.get("id")) is not None
        }
        emp_id_to_user_id: Dict[Any, Any] = {}
        for emp_rec in (data_section.get("employees") or []):
            if isinstance(emp_rec, dict):
                eid = _normalize_id(emp_rec.get("id"))
                uid = _normalize_id(emp_rec.get("user_id"))
                if eid is not None and uid is not None and uid in backup_user_ids:
                    emp_id_to_user_id[eid] = uid

        valid_ids_by_table: Dict[str, Set[Any]] = {}
        if not wipe_existing:
            for tbl_name, model_cls in MODELS_IN_ORDER:
                if hasattr(model_cls, "id"):
                    valid_ids_by_table[tbl_name] = {r[0] for r in db.query(model_cls.id).all()}
                else:
                    valid_ids_by_table[tbl_name] = set()
        else:
            for tbl_name, _ in MODELS_IN_ORDER:
                valid_ids_by_table[tbl_name] = set()

        table_session_links: Dict[Any, Any] = {}
        tx_orig_links: Dict[Any, Any] = {}
        alloc_reversal_links: Dict[Any, Any] = {}
        seen_bg_personnel_pairs: Set[Tuple[Any, Any, Any]] = set()

        for tbl_name, model_cls in MODELS_IN_ORDER:
            records = data_section.get(tbl_name, [])
            table_stats = {"inserted": 0, "skipped": 0, "nullified_fk": 0, "remapped_fk": 0}
            if not isinstance(records, list):
                report["tables"][tbl_name] = table_stats
                report["inserted_counts"][tbl_name] = 0
                continue

            fk_rules = fk_rules_cache.get(tbl_name, [])
            unique_constraints = _unique_constraints_for_table(model_cls)
            seen_pks: Set[Any] = set(valid_ids_by_table.get(tbl_name, set()))
            seen_unique_keys: Set[Tuple[Tuple[str, ...], Tuple[Any, ...]]] = set()
            if not wipe_existing and unique_constraints:
                seen_unique_keys |= _load_existing_unique_keys(db, model_cls, unique_constraints)

            model_cols = {c.name for c in model_cls.__table__.columns}
            if records and isinstance(records[0], dict):
                first_keys = set(records[0].keys())
                unknown = sorted(k for k in first_keys if k not in model_cols and k not in ("personnel", "personnel_ids", "personnel_json"))
                if unknown:
                    report["unknown_columns"][tbl_name] = unknown
                missing = sorted(
                    c.name for c in model_cls.__table__.columns
                    if c.name not in first_keys and c.name != "id"
                )
                if missing:
                    report["defaulted_columns"][tbl_name] = missing

            inserted_for_table = 0

            for rec in records:
                if not isinstance(rec, dict):
                    table_stats["skipped"] += 1
                    continue
                rec_copy = dict(rec)

                # Normalize primary key and skip duplicate primary keys
                pk_val = _normalize_id(rec_copy.get("id")) if "id" in rec_copy else None
                if pk_val is not None:
                    if pk_val in seen_pks:
                        table_stats["skipped"] += 1
                        continue
                    rec_copy["id"] = pk_val

                # Defer circular / self-referential foreign keys until after target rows are inserted
                if tbl_name == "cafe_tables" and rec_copy.get("current_session_id"):
                    if pk_val is not None:
                        table_session_links[pk_val] = _normalize_id(rec_copy["current_session_id"])
                    rec_copy["current_session_id"] = None
                elif tbl_name == "inventory_transactions" and rec_copy.get("original_transaction_id"):
                    if pk_val is not None:
                        tx_orig_links[pk_val] = _normalize_id(rec_copy["original_transaction_id"])
                    rec_copy["original_transaction_id"] = None
                elif tbl_name == "inventory_batch_allocations" and rec_copy.get("reversal_transaction_id"):
                    rev_id = _normalize_id(rec_copy["reversal_transaction_id"])
                    if rev_id not in valid_ids_by_table.get("inventory_transactions", set()):
                        if pk_val is not None and rev_id is not None:
                            alloc_reversal_links[pk_val] = rev_id
                        rec_copy["reversal_transaction_id"] = None

                # Validate and self-heal all foreign key references on this row
                skip_row = False
                for col_name, target_tbl, is_nullable in fk_rules:
                    if col_name not in rec_copy:
                        continue
                    raw_fk_val = rec_copy.get(col_name)
                    if raw_fk_val is None or (isinstance(raw_fk_val, str) and not raw_fk_val.strip()):
                        rec_copy[col_name] = None
                        if not is_nullable:
                            target_ids = valid_ids_by_table.get(target_tbl, set())
                            if target_tbl in ("cafe_tables", "boardgames", "users") and target_ids:
                                rec_copy[col_name] = min(target_ids)
                            else:
                                skip_row = True
                                break
                        continue

                    fk_val = _normalize_id(raw_fk_val)
                    rec_copy[col_name] = fk_val
                    target_ids = valid_ids_by_table.get(target_tbl, set())

                    if fk_val not in target_ids:
                        # 1. If referencing users.id, check if fk_val was an employee.id that maps to a valid user.id
                        if target_tbl == "users" and fk_val in emp_id_to_user_id and emp_id_to_user_id[fk_val] in target_ids:
                            rec_copy[col_name] = emp_id_to_user_id[fk_val]
                            table_stats["remapped_fk"] += 1
                            continue

                        # 1b. Special handling for boardgame_personnel: if user_id is actually an employee.id, move it to employee_id
                        if tbl_name == "boardgame_personnel" and col_name == "user_id":
                            if fk_val in valid_ids_by_table.get("employees", set()) and not rec_copy.get("employee_id"):
                                rec_copy["employee_id"] = fk_val
                            rec_copy["user_id"] = None
                            table_stats["remapped_fk"] += 1
                            continue

                        # 2. If the foreign key column is nullable, nullify the dangling reference (e.g. deleted user/order/invoice/table)
                        if is_nullable:
                            rec_copy[col_name] = None
                            table_stats["nullified_fk"] += 1
                            continue

                        # 3. If the foreign key column is NOT nullable:
                        # Preserve core session/reservation history by falling back to an existing table/boardgame/user if available
                        if tbl_name in ("game_sessions", "reservations", "game_session_segments") and target_tbl in ("cafe_tables", "boardgames") and target_ids:
                            rec_copy[col_name] = min(target_ids)
                        elif target_tbl == "users" and target_ids:
                            rec_copy[col_name] = min(target_ids)
                        else:
                            # Orphaned child record whose required parent no longer exists in the backup
                            skip_row = True
                            break

                if skip_row:
                    table_stats["skipped"] += 1
                    continue

                if tbl_name == "boardgame_personnel":
                    bg_id_val = _normalize_id(rec_copy.get("boardgame_id"))
                    uid_val = _normalize_id(rec_copy.get("user_id"))
                    eid_val = _normalize_id(rec_copy.get("employee_id"))
                    p_name_val = str(rec_copy.get("personnel_name") or "").strip()

                    # If both user_id and employee_id are None, try matching by personnel_name
                    if uid_val is None and eid_val is None and p_name_val:
                        matched_u = db.query(User).filter((User.full_name == p_name_val) | (User.username == p_name_val)).first()
                        if matched_u:
                            uid_val = matched_u.id
                            rec_copy["user_id"] = uid_val
                        else:
                            matched_e = db.query(Employee).filter(Employee.name == p_name_val).first()
                            if matched_e:
                                eid_val = matched_e.id
                                rec_copy["employee_id"] = eid_val

                    pair_key = (bg_id_val, uid_val, eid_val if uid_val is None else None)
                    if pair_key in seen_bg_personnel_pairs:
                        table_stats["skipped"] += 1
                        continue
                    seen_bg_personnel_pairs.add(pair_key)

                # Generic unique-constraint handling derived from metadata (BK-10)
                unique_skip = False
                for uc in unique_constraints:
                    cols = uc["columns"]
                    if not all(c in rec_copy for c in cols):
                        continue
                    vals: List[Any] = []
                    for c in cols:
                        v = rec_copy.get(c)
                        if isinstance(v, str):
                            v = v.strip()
                        vals.append(v)

                    has_empty = any(isinstance(v, str) and v == "" for v in vals)
                    if has_empty:
                        if uc["nullable"] and len(cols) == 1:
                            rec_copy[cols[0]] = None
                            continue
                        unique_skip = True
                        break

                    # NULLs are distinct under unique constraints, so skip the check.
                    if any(v is None for v in vals):
                        continue

                    key = (cols, tuple(vals))
                    if key in seen_unique_keys:
                        if uc["nullable"] and len(cols) == 1:
                            rec_copy[cols[0]] = None
                            continue
                        unique_skip = True
                        break
                    seen_unique_keys.add(key)

                if unique_skip:
                    table_stats["skipped"] += 1
                    continue

                row = dict_to_row(model_cls, rec_copy)
                db.add(row)
                inserted_for_table += 1
                table_stats["inserted"] += 1
                if pk_val is not None:
                    seen_pks.add(pk_val)
                    valid_ids_by_table[tbl_name].add(pk_val)

            db.flush()
            if hasattr(model_cls, "id") and inserted_for_table > 0 and len(valid_ids_by_table[tbl_name]) < inserted_for_table:
                valid_ids_by_table[tbl_name] = {r[0] for r in db.query(model_cls.id).all()}
            report["tables"][tbl_name] = table_stats
            report["inserted_counts"][tbl_name] = inserted_for_table

        # بازیابی خودکار پرسنل آموزش‌دهنده بردگیم‌ها از فیلدهای درون boardgames (در صورتی که جدول boardgame_personnel در بک‌آپ خالی بوده یا مستقیم روی بازی ذخیره شده باشد)
        valid_user_set = valid_ids_by_table.get("users", set())
        valid_emp_set = valid_ids_by_table.get("employees", set())
        extra_bp_inserted = 0

        for bg_rec in (data_section.get("boardgames") or []):
            if not isinstance(bg_rec, dict):
                continue
            bg_id = _normalize_id(bg_rec.get("id"))
            if not bg_id or bg_id not in valid_ids_by_table.get("boardgames", set()):
                continue

            raw_p_list = bg_rec.get("personnel") or []
            if not raw_p_list and bg_rec.get("personnel_json"):
                try:
                    parsed_pj = json.loads(bg_rec["personnel_json"])
                    if isinstance(parsed_pj, list):
                        raw_p_list = parsed_pj
                except Exception:
                    raw_p_list = []

            raw_p_ids = bg_rec.get("personnel_ids") or []

            # ۱. بازیابی از لیست آبجکت‌های personnel / personnel_json
            for p_obj in raw_p_list:
                if not isinstance(p_obj, dict):
                    continue
                uid = _normalize_id(p_obj.get("user_id") or p_obj.get("id"))
                eid = _normalize_id(p_obj.get("employee_id"))
                p_name = str(p_obj.get("full_name") or p_obj.get("username") or "").strip()

                if uid not in valid_user_set:
                    if uid in emp_id_to_user_id and emp_id_to_user_id[uid] in valid_user_set:
                        uid = emp_id_to_user_id[uid]
                    elif uid in valid_emp_set and not eid:
                        eid = uid
                        uid = None
                    else:
                        uid = None
                if eid not in valid_emp_set:
                    eid = None

                if uid is None and eid is None and p_name:
                    mu = db.query(User).filter((User.full_name == p_name) | (User.username == p_name)).first()
                    if mu:
                        uid = mu.id
                    else:
                        me = db.query(Employee).filter(Employee.name == p_name).first()
                        if me:
                            eid = me.id

                if uid is None and eid is None and not p_name:
                    continue

                pair_key = (bg_id, uid, eid if uid is None else None)
                if pair_key in seen_bg_personnel_pairs:
                    continue
                seen_bg_personnel_pairs.add(pair_key)
                db.add(
                    BoardgamePersonnel(
                        boardgame_id=bg_id,
                        user_id=uid,
                        employee_id=eid,
                        personnel_name=p_name or None,
                    )
                )
                extra_bp_inserted += 1

            # ۲. بازیابی از آرایه personnel_ids
            for raw_pid in raw_p_ids:
                pid = _normalize_id(raw_pid)
                if not pid:
                    continue
                uid = None
                eid = None
                p_name = None
                if isinstance(pid, int) and pid < 0 and abs(pid) in valid_emp_set:
                    eid = abs(pid)
                    emp_row = db.query(Employee).filter(Employee.id == eid).first()
                    if emp_row:
                        p_name = emp_row.name
                        if emp_row.user_id and emp_row.user_id in valid_user_set:
                            uid = emp_row.user_id
                elif pid in valid_user_set:
                    uid = pid
                    u_row = db.query(User).filter(User.id == uid).first()
                    if u_row:
                        p_name = u_row.full_name or u_row.username
                elif pid in valid_emp_set:
                    eid = pid
                    emp_row = db.query(Employee).filter(Employee.id == eid).first()
                    if emp_row:
                        p_name = emp_row.name
                        if emp_row.user_id and emp_row.user_id in valid_user_set:
                            uid = emp_row.user_id

                if uid is None and eid is None:
                    continue
                pair_key = (bg_id, uid, eid if uid is None else None)
                if pair_key in seen_bg_personnel_pairs:
                    continue
                seen_bg_personnel_pairs.add(pair_key)
                db.add(
                    BoardgamePersonnel(
                        boardgame_id=bg_id,
                        user_id=uid,
                        employee_id=eid,
                        personnel_name=p_name,
                    )
                )
                extra_bp_inserted += 1

        if extra_bp_inserted > 0:
            db.flush()
            report["inserted_counts"]["boardgame_personnel"] = (
                report["inserted_counts"].get("boardgame_personnel", 0) + extra_bp_inserted
            )
            if "boardgame_personnel" in report["tables"]:
                report["tables"]["boardgame_personnel"]["inserted"] += extra_bp_inserted

        # همگام‌سازی ستون personnel_json روی تمام بازی‌ها پس از بازیابی
        for bg_obj in db.query(Boardgame).all():
            if hasattr(bg_obj, "personnel_json"):
                bg_obj.personnel_json = json.dumps(bg_obj.personnel or [], ensure_ascii=False)
        db.flush()

        if table_session_links:
            valid_session_ids = valid_ids_by_table.get("game_sessions", set())
            for t_id, s_id in table_session_links.items():
                if s_id in valid_session_ids:
                    t_row = db.query(CafeTable).filter(CafeTable.id == t_id).first()
                    if t_row:
                        t_row.current_session_id = s_id
            db.flush()

        if tx_orig_links:
            valid_tx_ids = valid_ids_by_table.get("inventory_transactions", set())
            for tx_id, orig_id in tx_orig_links.items():
                if orig_id in valid_tx_ids:
                    tx_row = db.query(InventoryTransaction).filter(InventoryTransaction.id == tx_id).first()
                    if tx_row:
                        tx_row.original_transaction_id = orig_id
            db.flush()

        if alloc_reversal_links:
            valid_tx_ids = valid_ids_by_table.get("inventory_transactions", set())
            for alloc_id, rev_id in alloc_reversal_links.items():
                if rev_id in valid_tx_ids:
                    a_row = db.query(InventoryBatchAllocation).filter(InventoryBatchAllocation.id == alloc_id).first()
                    if a_row:
                        a_row.reversal_transaction_id = rev_id
            db.flush()

        # Restore license identity but reset installation-local anti-rollback state
        # so the previous license keeps working instead of latching "clock tampered".
        license_mirror_updates: List[Tuple[str, datetime]] = []
        if not dry_run:
            license_mirror_updates = _normalize_license_anti_rollback(db)

        if dry_run:
            db.rollback()
            return report

        db.commit()
        _write_license_mirror_after_restore(license_mirror_updates)

        try:
            from app.services.settings_service import invalidate_settings_cache
            invalidate_settings_cache()
        except Exception:
            pass

        report["sequence_reset_errors"] = _reset_sequences(db, TABLE_NAMES)

        return report

    except Exception:
        db.rollback()
        raise
    finally:
        try:
            db.execute(text("SET session_replication_role = 'origin';"))
            db.commit()
        except Exception:
            db.rollback()


class ExportRequest(BaseModel):
    file_path: Optional[str] = None


class ImportRequest(BaseModel):
    file_path: Optional[str] = None
    backup_data: Optional[Any] = None
    wipe_existing: bool = True
    create_safety_backup: bool = True


def _load_bundle_from_request(payload: ImportRequest) -> Tuple[Any, str]:
    bundle = payload.backup_data
    source_desc = "داده‌های ارسالی"

    if payload.file_path and payload.file_path.strip():
        target_path = _resolve_safe_backup_path(payload.file_path)
        if not os.path.exists(target_path):
            raise HTTPException(status_code=404, detail=f"فایل پشتیبان در مسیر '{target_path}' یافت نشد")
        try:
            with open(target_path, "r", encoding="utf-8-sig") as f:
                bundle = json.load(f)
            source_desc = f"فایل {target_path}"
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"خطا در خواندن فایل JSON: {str(e)}")

    if not bundle:
        raise HTTPException(status_code=400, detail="هیچ داده یا مسیر فایلی برای بازیابی ارائه نشده است")
    return bundle, source_desc


def _log_restore(db: Session, admin: User, action: str, details: str) -> None:
    try:
        admin_id = getattr(admin, "id", None)
        valid_user_id = None
        if admin_id and db.query(User.id).filter(User.id == admin_id).first():
            valid_user_id = admin_id
        else:
            first_user = db.query(User.id).first()
            if first_user:
                valid_user_id = first_user[0]

        log_action(
            db,
            username=str(admin.username or "مدیر"),
            action=action,
            entity="SystemDatabase",
            details=details,
            user_id=valid_user_id,
        )
    except Exception:
        pass


@router.get("/status")
def get_backup_status(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    counts = {}
    for tbl_name, model_cls in MODELS_IN_ORDER:
        counts[tbl_name] = db.query(model_cls).count()
    coverage = verify_registry_coverage()
    return {
        "status": "ready",
        "backup_dir": SAFE_BACKUP_DIR,
        "bundle_format_version": BUNDLE_FORMAT_VERSION,
        "table_count": len(MODELS_IN_ORDER),
        "registry_coverage": coverage,
        "counts": counts,
    }


@router.post("/export")
def export_backup(
    payload: Optional[ExportRequest] = None,
    file_path: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    target_path = (payload.file_path if payload and payload.file_path else None) or file_path

    bundle = dump_all_data(db)

    file_saved = False
    resolved_path = None
    if target_path and target_path.strip():
        resolved_path = _resolve_safe_backup_path(target_path)
        parent_dir = os.path.dirname(resolved_path)
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
        _atomic_write_json(resolved_path, bundle)
        file_saved = True

    log_action(
        db,
        username=admin.username,
        action="BACKUP_EXPORT",
        entity="SystemDatabase",
        details=f"تهیه نسخه پشتیبان از پایگاه داده (مسیر: {resolved_path or 'دانلود مستقیم'})",
        user_id=admin.id
    )

    return {
        "success": True,
        "message": f"پشتیبان‌گیری با موفقیت انجام شد{f' و در مسیر {resolved_path} ذخیره شد' if file_saved else ''}",
        "file_path": resolved_path,
        "file_saved": file_saved,
        "timestamp": bundle["created_at"],
        "bundle_format_version": bundle["bundle_format_version"],
        "checksum": bundle["checksum"],
        "counts": bundle["counts"],
        "backup_bundle": bundle,
    }


def _stream_bundle_json(bundle: Dict[str, Any]) -> Iterable[bytes]:
    yield b"{"
    first = True
    for key, value in bundle.items():
        if key == "data":
            continue
        if not first:
            yield b","
        first = False
        yield (json.dumps(key, ensure_ascii=False) + ":" + json.dumps(value, ensure_ascii=False)).encode("utf-8")
    if not first:
        yield b","
    yield b'"data":{'
    first_tbl = True
    for tbl, rows in (bundle.get("data") or {}).items():
        if not first_tbl:
            yield b","
        first_tbl = False
        yield (json.dumps(tbl, ensure_ascii=False) + ":" + json.dumps(rows, ensure_ascii=False)).encode("utf-8")
    yield b"}}"


@router.get("/download")
def download_backup_file(
    request: Request,
    token: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    auth_header = request.headers.get("Authorization") or request.headers.get("authorization")
    raw_token = token
    if not raw_token and auth_header:
        parts = auth_header.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            raw_token = parts[1]
        elif len(parts) == 1:
            raw_token = parts[0]

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="احراز هویت الزامی است. لطفاً توکن دسترسی معتبر ارسال نمایید."
        )

    payload = decode_access_token(raw_token)
    if not payload or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="توکن دسترسی نامعتبر یا منقضی شده است."
        )

    user = db.query(User).filter(User.username == payload.get("sub")).first()
    if not user or not user.is_active or user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="فقط مدیرکل (Super Admin) دسترسی مجاز برای دانلود فایل پشتیبان کل پایگاه داده را دارد."
        )

    bundle = dump_all_data(db)
    filename = f"boardgame_cafe_backup_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"

    log_action(
        db,
        username=user.username,
        action="BACKUP_DOWNLOAD",
        entity="SystemDatabase",
        details=f"دانلود مستقیم فایل پشتیبان دیتابیس ({filename})",
        user_id=user.id
    )

    return StreamingResponse(
        _stream_bundle_json(bundle),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.post("/validate")
def validate_backup(
    payload: ImportRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    bundle, source_desc = _load_bundle_from_request(payload)
    try:
        report = restore_all_data(
            db,
            bundle,
            wipe_existing=payload.wipe_existing,
            dry_run=True,
            create_safety_backup=False,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"فایل پشتیبان معتبر نیست: {str(e)}")

    return {
        "success": True,
        "valid": True,
        "message": f"فایل پشتیبان از {source_desc} بدون خطا قابل بازیابی است (پیش‌نمایش بدون تغییر داده‌ها).",
        "restore_report": report,
    }


@router.post("/import")
def import_backup(
    payload: ImportRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    bundle, source_desc = _load_bundle_from_request(payload)

    try:
        report = restore_all_data(
            db,
            bundle,
            wipe_existing=payload.wipe_existing,
            create_safety_backup=payload.create_safety_backup,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"خطا در بازیابی داده‌ها: {str(e)}")

    _log_restore(db, admin, "BACKUP_RESTORE", f"بازیابی کامل اطلاعات پایگاه داده از {source_desc}")

    return {
        "success": True,
        "message": f"اطلاعات کلیه دیتابیس‌ها با موفقیت از {source_desc} بازیابی شد.",
        "restored_counts": report["inserted_counts"],
        "restore_report": report,
    }


@router.post("/upload")
async def upload_backup_file(
    file: UploadFile = File(...),
    wipe_existing: bool = Query(True),
    create_safety_backup: bool = Query(True),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    try:
        content = await file.read()
        raw_json = json.loads(content.decode("utf-8-sig"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"فایل ارسالی یک JSON معتبر نیست: {str(e)}")

    try:
        report = restore_all_data(
            db,
            raw_json,
            wipe_existing=wipe_existing,
            create_safety_backup=create_safety_backup,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"خطا در بازیابی پایگاه داده: {str(e)}")

    _log_restore(db, admin, "BACKUP_UPLOAD_RESTORE", f"بارگذاری و بازیابی فایل پشتیبان {file.filename}")

    return {
        "success": True,
        "message": f"فایل پشتیبان '{file.filename}' با موفقیت بازیابی شد.",
        "restored_counts": report["inserted_counts"],
        "restore_report": report,
    }
