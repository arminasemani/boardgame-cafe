import os
import json
from datetime import datetime, date, timezone
from typing import Optional, Dict, Any, List, Tuple, Set
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Response, Body, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text, inspect as sa_inspect

from app.api.deps import get_db, require_admin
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
from app.models.order import Product, Order, OrderItem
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
from app.services.audit_service import log_action

router = APIRouter()

SAFE_BACKUP_DIR = os.path.realpath(os.path.join(os.getcwd(), "backups"))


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
    ("kitchen_tickets", KitchenTicket),
    ("kitchen_ticket_dispatches", KitchenTicketDispatch),
    ("settings", AppSetting),
    ("audit_logs", AuditLog),
]

def serialize_val(val: Any) -> Any:
    if isinstance(val, Decimal):
        return float(val)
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
    col_type = str(getattr(col, "type", getattr(col, "col_type", ""))).lower()
    if "numeric" in col_type or "decimal" in col_type:
        try:
            return Decimal(str(val))
        except Exception:
            return val
    elif "datetime" in col_type or "timestamp" in col_type:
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
    elif "date" in col_type:
        try:
            if isinstance(val, date):
                return val
            val_str = str(val).strip()[:10]
            return date.fromisoformat(val_str)
        except Exception:
            return val
    elif "boolean" in col_type or "bool" in col_type:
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

def dump_all_data(db: Session) -> Dict[str, Any]:
    backup_data = {}
    counts = {}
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
                    "created_at": datetime.utcnow().isoformat() + "Z",
                })
                existing_bp_pairs.add((bg_id, uid, eid))
                next_bp_id += 1
    counts["boardgame_personnel"] = len(backup_data.get("boardgame_personnel", []))

    return {
        "version": "1.0",
        "timestamp": datetime.utcnow().isoformat(),
        "system": "Boardgame Cafe ERP Backup",
        "counts": counts,
        "data": backup_data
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

    known_tables = {tbl for tbl, _ in MODELS_IN_ORDER}
    if any(k in known_tables for k in bundle.keys()):
        return bundle

    if "detail" in bundle:
        detail_msg = bundle["detail"]
        if "Not authenticated" in str(detail_msg) or "احراز هویت" in str(detail_msg):
            raise ValueError("این فایل حاوی پیام خطای عدم احراز هویت سرور است (Not authenticated) و فایل پشتیبان واقعی نیست.")
        raise ValueError(f"این فایل حاوی پیام خطای سیستم است: {detail_msg}")

    raise ValueError(f"ساختار فایل پشتیبان نامعتبر است (کلیدهای موجود: {list(bundle.keys())})")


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


def _normalize_id(val: Any) -> Any:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    try:
        return int(float(str(val).strip()))
    except Exception:
        return val


def restore_all_data(db: Session, raw_bundle: Any, wipe_existing: bool = True) -> Dict[str, int]:
    data_section = extract_data_section(raw_bundle)
    if wipe_existing and not data_section.get("users"):
        raise ValueError("فایل پشتیبان فاقد اطلاعات کاربران (users) است؛ برای جلوگیری از قفل شدن سیستم، بازیابی متوقف شد.")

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

            for tbl, model in reversed(MODELS_IN_ORDER):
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

        restored_counts: Dict[str, int] = {}
        table_session_links: Dict[Any, Any] = {}
        tx_orig_links: Dict[Any, Any] = {}
        alloc_reversal_links: Dict[Any, Any] = {}
        seen_bg_personnel_pairs: Set[Tuple[Any, Any, Any]] = set()

        for tbl_name, model_cls in MODELS_IN_ORDER:
            records = data_section.get(tbl_name, [])
            if not isinstance(records, list):
                restored_counts[tbl_name] = 0
                continue

            fk_rules = _collect_fk_rules_for_table(model_cls, tbl_name, db_inspector=db_inspector)
            seen_pks: Set[Any] = set(valid_ids_by_table.get(tbl_name, set()))
            seen_unique_vals: Dict[str, Set[Any]] = {
                "key": set(),
                "username": set(),
                "email": set(),
                "phone": set(),
                "qr_code_identifier": set(),
                "code": set(),
                "ticket_number": set(),
                "invoice_number": set(),
                "receipt_number": set(),
                "batch_number": set(),
                "transaction_number": set(),
            }
            inserted_for_table = 0

            for rec in records:
                if not isinstance(rec, dict):
                    continue
                rec_copy = dict(rec)

                # Normalize primary key and skip duplicate primary keys
                pk_val = _normalize_id(rec_copy.get("id")) if "id" in rec_copy else None
                if pk_val is not None:
                    if pk_val in seen_pks:
                        continue
                    rec_copy["id"] = pk_val

                # Sanitize empty strings in nullable unique columns (e.g. customers.phone, users.email)
                if tbl_name == "customers" and "phone" in rec_copy:
                    p_str = str(rec_copy["phone"]).strip() if rec_copy["phone"] is not None else ""
                    if not p_str or p_str in seen_unique_vals["phone"]:
                        rec_copy["phone"] = None
                    else:
                        seen_unique_vals["phone"].add(p_str)
                elif tbl_name == "users" and "email" in rec_copy:
                    e_str = str(rec_copy["email"]).strip() if rec_copy["email"] is not None else ""
                    if not e_str or e_str in seen_unique_vals["email"]:
                        rec_copy["email"] = None
                    else:
                        seen_unique_vals["email"].add(e_str)
                elif tbl_name == "settings" and "key" in rec_copy:
                    k_str = str(rec_copy.get("key") or "").strip()
                    if not k_str or k_str in seen_unique_vals["key"]:
                        continue
                    seen_unique_vals["key"].add(k_str)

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
                            continue

                        # 1b. Special handling for boardgame_personnel: if user_id is actually an employee.id, move it to employee_id
                        if tbl_name == "boardgame_personnel" and col_name == "user_id":
                            if fk_val in valid_ids_by_table.get("employees", set()) and not rec_copy.get("employee_id"):
                                rec_copy["employee_id"] = fk_val
                            rec_copy["user_id"] = None
                            continue

                        # 2. If the foreign key column is nullable, nullify the dangling reference (e.g. deleted user/order/invoice/table)
                        if is_nullable:
                            rec_copy[col_name] = None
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
                        continue
                    seen_bg_personnel_pairs.add(pair_key)

                row = dict_to_row(model_cls, rec_copy)
                db.add(row)
                inserted_for_table += 1
                if pk_val is not None:
                    seen_pks.add(pk_val)
                    valid_ids_by_table[tbl_name].add(pk_val)

            db.flush()
            if hasattr(model_cls, "id") and inserted_for_table > 0 and len(valid_ids_by_table[tbl_name]) < inserted_for_table:
                valid_ids_by_table[tbl_name] = {r[0] for r in db.query(model_cls.id).all()}
            restored_counts[tbl_name] = inserted_for_table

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
            restored_counts["boardgame_personnel"] = restored_counts.get("boardgame_personnel", 0) + extra_bp_inserted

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

        db.commit()

        try:
            from app.services.settings_service import invalidate_settings_cache
            invalidate_settings_cache()
        except Exception:
            pass

        for tbl_name, _ in MODELS_IN_ORDER:
            try:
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
            except Exception:
                db.rollback()

        return restored_counts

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


@router.get("/status")
def get_backup_status(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    counts = {}
    for tbl_name, model_cls in MODELS_IN_ORDER:
        counts[tbl_name] = db.query(model_cls).count()
    return {
        "status": "ready",
        "backup_dir": SAFE_BACKUP_DIR,
        "counts": counts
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
        with open(resolved_path, "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False, indent=2)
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
        "timestamp": bundle["timestamp"],
        "counts": bundle["counts"],
        "data": bundle["data"],
        "backup_bundle": bundle
    }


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
    content = json.dumps(bundle, ensure_ascii=False, indent=2)
    filename = f"boardgame_cafe_backup_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"

    log_action(
        db,
        username=user.username,
        action="BACKUP_DOWNLOAD",
        entity="SystemDatabase",
        details=f"دانلود مستقیم فایل پشتیبان دیتابیس ({filename})",
        user_id=user.id
    )

    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.post("/import")
def import_backup(
    payload: ImportRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    admin_username = str(admin.username or "مدیر")
    admin_id = getattr(admin, "id", None)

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

    try:
        counts = restore_all_data(db, bundle, wipe_existing=payload.wipe_existing)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"خطا در بازیابی داده‌ها: {str(e)}")

    try:
        valid_user_id = None
        if admin_id and db.query(User.id).filter(User.id == admin_id).first():
            valid_user_id = admin_id
        else:
            first_user = db.query(User.id).first()
            if first_user:
                valid_user_id = first_user[0]

        log_action(
            db,
            username=admin_username,
            action="BACKUP_RESTORE",
            entity="SystemDatabase",
            details=f"بازیابی کامل اطلاعات پایگاه داده از {source_desc}",
            user_id=valid_user_id
        )
    except Exception:
        pass

    return {
        "success": True,
        "message": f"اطلاعات کلیه دیتابیس‌ها با موفقیت از {source_desc} بازیابی شد.",
        "restored_counts": counts
    }


@router.post("/upload")
async def upload_backup_file(
    file: UploadFile = File(...),
    wipe_existing: bool = Query(True),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin)
):
    admin_username = str(admin.username or "مدیر")
    admin_id = getattr(admin, "id", None)

    try:
        content = await file.read()
        raw_json = json.loads(content.decode("utf-8-sig"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"فایل ارسالی یک JSON معتبر نیست: {str(e)}")

    try:
        counts = restore_all_data(db, raw_json, wipe_existing=wipe_existing)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"خطا در بازیابی پایگاه داده: {str(e)}")

    try:
        valid_user_id = None
        if admin_id and db.query(User.id).filter(User.id == admin_id).first():
            valid_user_id = admin_id
        else:
            first_user = db.query(User.id).first()
            if first_user:
                valid_user_id = first_user[0]

        log_action(
            db,
            username=admin_username,
            action="BACKUP_UPLOAD_RESTORE",
            entity="SystemDatabase",
            details=f"بارگذاری و بازیابی فایل پشتیبان {file.filename}",
            user_id=valid_user_id
        )
    except Exception:
        pass

    return {
        "success": True,
        "message": f"فایل پشتیبان '{file.filename}' با موفقیت بازیابی شد.",
        "restored_counts": counts
    }
