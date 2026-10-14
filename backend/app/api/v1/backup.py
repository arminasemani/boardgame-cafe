import os
import json
from datetime import datetime, date, timezone
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Response, Body, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.api.deps import get_db, require_admin
from app.core.security import decode_access_token
from fastapi import Request
from app.models.user import User
from app.models.employee import Employee, EmployeeShift
from app.models.customer import MembershipLevel, Customer, CustomerPointsTransaction, CustomerVisit
from app.models.table import CafeTable, TableGroup
from app.models.shelf import Shelf, ShelfPosition
from app.models.boardgame import Boardgame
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
    # If relative filename provided, place inside SAFE_BACKUP_DIR; if absolute, must reside inside SAFE_BACKUP_DIR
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
    ("customer_points_transactions", CustomerPointsTransaction),
    ("customer_visits", CustomerVisit),
    ("shelves", Shelf),
    ("shelf_positions", ShelfPosition),
    ("boardgames", Boardgame),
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
    return {col.name: serialize_val(getattr(row, col.name)) for col in row.__table__.columns}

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

def restore_all_data(db: Session, raw_bundle: Any, wipe_existing: bool = True) -> Dict[str, int]:
    data_section = extract_data_section(raw_bundle)
    if wipe_existing and not data_section.get("users"):
        raise ValueError("فایل پشتیبان فاقد اطلاعات کاربران (users) است؛ برای جلوگیری از قفل شدن سیستم، بازیابی متوقف شد.")

    db.expunge_all()

    try:
        db.execute(text("SET session_replication_role = 'replica';"))
        db.commit()
    except Exception:
        db.rollback()

    try:
        # IMPORTANT: Do NOT commit TRUNCATE/DELETE separately before inserting backup rows!
        # Keeping wipe + insert in a single atomic transaction ensures that if any insert fails,
        # db.rollback() restores the previous database state intact instead of leaving tables empty.
        if wipe_existing:
            for tbl, model in reversed(MODELS_IN_ORDER):
                db.query(model).delete()
            db.flush()

        restored_counts = {}
        table_session_links = {}
        tx_orig_links = {}

        for tbl_name, model_cls in MODELS_IN_ORDER:
            records = data_section.get(tbl_name, [])
            for rec in records:
                if tbl_name == "cafe_tables" and "current_session_id" in rec and rec["current_session_id"]:
                    table_session_links[rec["id"]] = rec["current_session_id"]
                    rec_copy = dict(rec)
                    rec_copy["current_session_id"] = None
                    row = dict_to_row(model_cls, rec_copy)
                elif tbl_name == "inventory_transactions" and "original_transaction_id" in rec and rec["original_transaction_id"]:
                    tx_orig_links[rec["id"]] = rec["original_transaction_id"]
                    rec_copy = dict(rec)
                    rec_copy["original_transaction_id"] = None
                    row = dict_to_row(model_cls, rec_copy)
                else:
                    row = dict_to_row(model_cls, rec)
                db.add(row)

            db.flush()
            restored_counts[tbl_name] = len(records)

        if table_session_links:
            for t_id, s_id in table_session_links.items():
                t_row = db.query(CafeTable).filter(CafeTable.id == t_id).first()
                if t_row:
                    t_row.current_session_id = s_id
            db.flush()

        if tx_orig_links:
            for tx_id, orig_id in tx_orig_links.items():
                tx_row = db.query(InventoryTransaction).filter(InventoryTransaction.id == tx_id).first()
                if tx_row:
                    tx_row.original_transaction_id = orig_id
            db.flush()

        db.commit()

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
