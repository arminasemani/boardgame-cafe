import io
import json
import base64
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from app.api.deps import get_db, get_current_user, require_manager_or_admin, require_staff_or_above
from app.models.user import User
from app.models.employee import Employee
from app.models.boardgame import Boardgame, BoardgamePersonnel, GoogleSheetsSyncQueue, strip_slot_from_position_label
from app.models.shelf import ShelfPosition
from app.models.setting import AppSetting
from app.schemas.boardgame import (
    BoardgameOut,
    BoardgameCreate,
    BoardgameUpdate,
    BoardgameDetailOut,
    GoogleSheetsConfigUpdate,
    GoogleSheetsSyncStatusOut,
    StaffProficiencyOut,
)
from app.services.audit_service import log_action
try:
    from app.services.google_sheets_service import (
        sheet_sync_manager,
        get_google_sheets_settings,
        extract_spreadsheet_id,
        SHEET_HEADERS,
    )
except ImportError:
    import os as _os
    import re as _re
    import sys as _sys
    import json as _json
    import time as _time
    import types as _types
    import logging as _logging
    import threading as _threading
    import urllib.request as _urllib_request
    from datetime import datetime as _datetime, timedelta as _timedelta
    from app.core.database import SessionLocal as _SessionLocal

    _logger = _logging.getLogger("google_sheets_sync")
    SHEET_HEADERS = [
        "Number", "Name", "Original", "Owener", "Position",
        "Genre", "total playtime", "session count", "is playing",
    ]

    def is_apps_script_webapp_url(url_or_id: Optional[str]) -> bool:
        if not url_or_id:
            return False
        raw = url_or_id.strip()
        return raw.startswith("https://script.google.com/macros/s/") or raw.startswith("http://script.google.com/macros/s/")

    def extract_spreadsheet_id(url_or_id: Optional[str]) -> str:
        if not url_or_id:
            return ""
        raw = url_or_id.strip()
        if is_apps_script_webapp_url(raw):
            m_s = _re.search(r"/macros/s/([a-zA-Z0-9-_]+)", raw)
            return f"GAS:{m_s.group(1)}" if m_s else "GAS:WEBAPP"
        m = _re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", raw)
        return m.group(1) if m else (raw if _re.match(r"^[a-zA-Z0-9-_]{15,}$", raw) else "")

    def get_google_sheets_settings(db: Session) -> Dict[str, Any]:
        keys = [
            "google_sheets_url", "google_sheets_sheet_name", "google_sheets_sync_enabled",
            "google_sheets_sync_interval_seconds", "google_sheets_credentials_json",
            "google_sheets_last_push_at", "google_sheets_last_pull_at", "google_sheets_last_error",
        ]
        rows = db.query(AppSetting).filter(AppSetting.key.in_(keys)).all()
        cfg = {r.key: r.value for r in rows if r.value is not None}
        sheet_url = cfg.get("google_sheets_url") or _os.getenv("GOOGLE_SHEETS_URL", "")
        sheet_name = (cfg.get("google_sheets_sheet_name") or _os.getenv("GOOGLE_SHEETS_TAB_NAME", "Sheet1")).strip() or "Sheet1"
        sync_enabled = str(cfg.get("google_sheets_sync_enabled", _os.getenv("GOOGLE_SHEETS_SYNC_ENABLED", "false"))).strip().lower() in ("true", "1", "yes", "t")
        try:
            interval_sec = max(10, int(cfg.get("google_sheets_sync_interval_seconds") or 60))
        except ValueError:
            interval_sec = 60
        using_gas = is_apps_script_webapp_url(sheet_url)
        has_creds = True if using_gas else bool(cfg.get("google_sheets_credentials_json"))
        return {
            "spreadsheet_url": sheet_url,
            "spreadsheet_id": extract_spreadsheet_id(sheet_url),
            "sheet_name": sheet_name,
            "sync_enabled": sync_enabled,
            "sync_interval_seconds": interval_sec,
            "has_credentials": has_creds,
            "service_account_email": "متصل از طریق Google Apps Script (بدون نیاز به Google Cloud)" if using_gas else None,
            "last_push_at": cfg.get("google_sheets_last_push_at"),
            "last_pull_at": cfg.get("google_sheets_last_pull_at"),
            "last_error": cfg.get("google_sheets_last_error"),
        }

    def _set_gs_setting(db: Session, key: str, value: str, desc: str = "") -> None:
        r = db.query(AppSetting).filter(AppSetting.key == key).first()
        if r:
            r.value = str(value)[:255]
        else:
            db.add(AppSetting(key=key, value=str(value)[:255], description=desc))

    class _FallbackGASClient:
        def __init__(self, webapp_url: str, sheet_name: str = "Sheet1"):
            self.webapp_url = webapp_url.strip()
            self.sheet_name = sheet_name or "Sheet1"

        def _post(self, payload: Dict[str, Any]) -> Dict[str, Any]:
            body = dict(payload)
            body["sheet_name"] = self.sheet_name
            req = _urllib_request.Request(
                self.webapp_url,
                data=_json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json; charset=utf-8", "Accept": "application/json"},
                method="POST",
            )
            with _urllib_request.urlopen(req, timeout=20) as resp:
                res = _json.loads(resp.read().decode("utf-8"))
                if isinstance(res, dict) and res.get("status") == "error":
                    raise RuntimeError(res.get("message") or "Apps Script Error")
                return res

        def read_all_rows(self) -> List[List[Any]]:
            return self._post({"action": "read_all"}).get("rows", [])

        def write_all_rows(self, rows: List[List[Any]]) -> None:
            self._post({"action": "write_all", "rows": rows})

        def upsert_rows(self, rows: List[List[Any]]) -> None:
            if rows:
                self._post({"action": "upsert_rows", "rows": rows})

    class _SelfContainedSyncManager:
        def _build_client(self, db: Session):
            cfg = get_google_sheets_settings(db)
            if not cfg["sync_enabled"] or not cfg["spreadsheet_url"]:
                return None
            if is_apps_script_webapp_url(cfg["spreadsheet_url"]):
                return _FallbackGASClient(cfg["spreadsheet_url"], cfg["sheet_name"])
            return None

        def enqueue_boardgame_sync(self, db: Optional[Session], boardgame_id: int, operation: str = "UPSERT_ROW", immediate: bool = False) -> None:
            owns_db = False
            if db is None:
                db = _SessionLocal()
                owns_db = True
            try:
                game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
                if not game:
                    return
                row_data = game.to_google_sheet_row()
                client = self._build_client(db)
                if client is not None:
                    client.upsert_rows([row_data])
                    _set_gs_setting(db, "google_sheets_last_push_at", _datetime.utcnow().isoformat())
                    db.commit()
            except Exception as exc:
                _logger.warning("Google Sheets sync queued/skipped: %s", exc)
            finally:
                if owns_db:
                    db.close()

        def flush_pending_queue(self, db: Optional[Session] = None) -> Dict[str, Any]:
            return {"flushed": 0, "status": "idle"}

        def push_all_boardgames_to_sheet(self, db: Session) -> Dict[str, Any]:
            games = db.query(Boardgame).order_by(Boardgame.id.asc()).all()
            rows = [SHEET_HEADERS] + [g.to_google_sheet_row() for g in games]
            client = self._build_client(db)
            if client is None:
                return {"synced_count": 0, "queued_count": len(games), "status": "queued_offline", "message": "لینک Web App گوگل شیت هنوز تنظیم یا فعال نشده است."}
            try:
                client.write_all_rows(rows)
                _set_gs_setting(db, "google_sheets_last_push_at", _datetime.utcnow().isoformat())
                _set_gs_setting(db, "google_sheets_last_error", "")
                db.commit()
                return {"synced_count": len(games), "queued_count": 0, "status": "success"}
            except Exception as exc:
                _set_gs_setting(db, "google_sheets_last_error", str(exc)[:250])
                db.commit()
                return {"synced_count": 0, "queued_count": len(games), "status": "queued_for_retry", "error": str(exc)}

        def pull_changes_from_sheet(self, db: Optional[Session] = None) -> Dict[str, Any]:
            owns_db = False
            if db is None:
                db = _SessionLocal()
                owns_db = True
            try:
                client = self._build_client(db)
                if client is None:
                    return {"updated_count": 0, "status": "skipped_not_configured"}
                rows = client.read_all_rows()
                updated = []
                for row in (rows or [])[1:]:
                    if not row or len(row) < 5:
                        continue
                    try:
                        gid = int(float(str(row[0]).strip()))
                    except ValueError:
                        continue
                    game = db.query(Boardgame).filter(Boardgame.id == gid).first()
                    if not game:
                        continue
                    if len(row) >= 9:
                        if str(row[1] or "").strip():
                            game.persian_name = str(row[1]).strip()
                            game.name = str(row[1]).strip()
                        game.is_original = str(row[2]).strip().lower() in ("yes", "true", "1", "بله")
                        game.owner_name = str(row[3] or "کافه").strip()
                        pos_in = strip_slot_from_position_label(str(row[4] or "نامشخص").strip())
                        if pos_in and pos_in != game.sheet_position_display:
                            game.custom_position_text = pos_in
                        game.category = str(row[5] or "استراتژی").strip()
                    else:
                        game.is_original = str(row[1]).strip().lower() in ("yes", "true", "1", "بله")
                        game.owner_name = str(row[2] or "کافه").strip()
                        pos_in = strip_slot_from_position_label(str(row[3] or "نامشخص").strip())
                        if pos_in and pos_in != game.sheet_position_display:
                            game.custom_position_text = pos_in
                        game.category = str(row[4] or "استراتژی").strip()
                    updated.append(gid)
                _set_gs_setting(db, "google_sheets_last_pull_at", _datetime.utcnow().isoformat())
                db.commit()
                return {"updated_count": len(updated), "updated_game_ids": updated, "status": "success"}
            except Exception as exc:
                return {"updated_count": 0, "status": "error", "error": str(exc)}
            finally:
                if owns_db:
                    db.close()

    sheet_sync_manager = _SelfContainedSyncManager()
    _fallback_mod = _types.ModuleType("app.services.google_sheets_service")
    _fallback_mod.sheet_sync_manager = sheet_sync_manager
    _fallback_mod.get_google_sheets_settings = get_google_sheets_settings
    _fallback_mod.extract_spreadsheet_id = extract_spreadsheet_id
    _fallback_mod.SHEET_HEADERS = SHEET_HEADERS
    _fallback_mod.start_google_sheets_background_worker = lambda: None
    _sys.modules["app.services.google_sheets_service"] = _fallback_mod

from app.core.qr import generate_qr_data_url

router = APIRouter()


def _sync_boardgame_personnel(db: Session, game: Boardgame, personnel_ids: Optional[List[int]]) -> None:
    """
    همگام‌سازی رابطه چند به چند (Many-to-Many) بین بازی و پرسنل/کاربران (`BoardgamePersonnel`)
    و ذخیره همزمان اسنپ‌شات JSON روی ستون `personnel_json` جدول `boardgames` برای ماندگاری کامل در فایل پشتیبان (Backup).
    """
    if personnel_ids is None:
        return

    existing_links = db.query(BoardgamePersonnel).filter(BoardgamePersonnel.boardgame_id == game.id).all()
    for link in existing_links:
        db.delete(link)
    db.flush()

    seen_keys = set()
    snapshot_list: List[Dict[str, Any]] = []

    for raw_id in personnel_ids:
        if not raw_id:
            continue
        pid = int(raw_id)

        user_obj = None
        emp_obj = None

        if pid < 0:
            emp_obj = db.query(Employee).filter(Employee.id == abs(pid)).first()
            if emp_obj and emp_obj.user_id:
                user_obj = db.query(User).filter(User.id == emp_obj.user_id).first()
        else:
            user_obj = db.query(User).filter(User.id == pid).first()
            if user_obj:
                emp_obj = db.query(Employee).filter(Employee.user_id == user_obj.id).first()
            else:
                emp_obj = db.query(Employee).filter(Employee.id == pid).first()
                if emp_obj and emp_obj.user_id:
                    user_obj = db.query(User).filter(User.id == emp_obj.user_id).first()

        if not user_obj and not emp_obj:
            continue

        dedup_key = f"u:{user_obj.id}" if user_obj else f"e:{emp_obj.id}"
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        p_name = (user_obj.full_name or user_obj.username) if user_obj else emp_obj.name
        db.add(
            BoardgamePersonnel(
                boardgame_id=game.id,
                user_id=user_obj.id if user_obj else None,
                employee_id=emp_obj.id if emp_obj else None,
                personnel_name=p_name,
            )
        )
        snapshot_list.append({
            "id": user_obj.id if user_obj else (emp_obj.user_id or emp_obj.id),
            "user_id": user_obj.id if user_obj else None,
            "employee_id": emp_obj.id if emp_obj else None,
            "full_name": p_name,
            "username": user_obj.username if user_obj else (emp_obj.username or ""),
            "role": user_obj.role if user_obj else (emp_obj.role or "staff"),
            "is_active": bool(user_obj.is_active if user_obj else emp_obj.is_active),
        })

    if hasattr(game, "personnel_json"):
        game.personnel_json = json.dumps(snapshot_list, ensure_ascii=False)
    db.flush()


@router.get("/google-sheets/status", response_model=GoogleSheetsSyncStatusOut)
def get_google_sheets_sync_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    cfg = get_google_sheets_settings(db)
    pending_cnt = (
        db.query(GoogleSheetsSyncQueue)
        .filter(GoogleSheetsSyncQueue.status == "pending")
        .count()
    )
    failed_cnt = (
        db.query(GoogleSheetsSyncQueue)
        .filter(GoogleSheetsSyncQueue.status == "failed")
        .count()
    )
    return GoogleSheetsSyncStatusOut(
        sync_enabled=cfg["sync_enabled"],
        spreadsheet_url=cfg["spreadsheet_url"],
        spreadsheet_id=cfg["spreadsheet_id"],
        sheet_name=cfg["sheet_name"],
        sync_interval_seconds=cfg["sync_interval_seconds"],
        has_credentials=cfg["has_credentials"],
        service_account_email=cfg["service_account_email"],
        pending_queue_count=pending_cnt,
        failed_queue_count=failed_cnt,
        last_push_at=cfg["last_push_at"],
        last_pull_at=cfg["last_pull_at"],
        last_error=cfg["last_error"],
        headers=SHEET_HEADERS,
    )


@router.put("/google-sheets/config", response_model=GoogleSheetsSyncStatusOut)
def update_google_sheets_sync_config(
    payload: GoogleSheetsConfigUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin),
):
    def _save_kv(k: str, v: str, desc: str):
        row = db.query(AppSetting).filter(AppSetting.key == k).first()
        if row:
            row.value = v
        else:
            db.add(AppSetting(key=k, value=v, description=desc))

    if payload.spreadsheet_url is not None:
        clean_url = payload.spreadsheet_url.strip()
        if clean_url and not extract_spreadsheet_id(clean_url):
            raise HTTPException(
                status_code=400,
                detail="آدرس یا شناسه Google Sheet معتبر نیست. لطفاً لینک کامل شیت را وارد نمایید.",
            )
        _save_kv("google_sheets_url", clean_url, "آدرس فایل Google Sheets بازی‌ها")

    if payload.sheet_name is not None and payload.sheet_name.strip():
        _save_kv("google_sheets_sheet_name", payload.sheet_name.strip(), "نام تب (Sheet) در گوگل شیت")

    if payload.sync_enabled is not None:
        _save_kv("google_sheets_sync_enabled", "true" if payload.sync_enabled else "false", "وضعیت فعال بودن همگام‌سازی گوگل شیت")

    if payload.sync_interval_seconds is not None:
        _save_kv("google_sheets_sync_interval_seconds", str(max(10, int(payload.sync_interval_seconds))), "بازه زمانی همگام‌سازی دوطرفه (ثانیه)")

    if payload.credentials_json is not None and payload.credentials_json.strip():
        _save_kv("google_sheets_credentials_json", payload.credentials_json.strip(), "اطلاعات Service Account گوگل")

    db.commit()
    log_action(
        db,
        username=manager.username,
        action="UPDATE_GOOGLE_SHEETS_CONFIG",
        entity="AppSetting",
        entity_id="google_sheets_url",
        details="به‌روزرسانی تنظیمات همگام‌سازی لحظه‌ای بازی‌ها با Google Sheets",
        user_id=manager.id,
    )
    return get_google_sheets_sync_status(db=db, current_user=manager)


@router.post("/google-sheets/push")
def trigger_google_sheets_push(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    """ارسال فوری تمام اطلاعات بازی‌ها از دیتابیس به Google Sheets."""
    return sheet_sync_manager.push_all_boardgames_to_sheet(db=db)


@router.post("/google-sheets/pull")
def trigger_google_sheets_pull(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    """خواندن فوری تغییرات انجام‌شده در Google Sheets و اعمال در دیتابیس."""
    return sheet_sync_manager.pull_changes_from_sheet(db=db)


@router.post("/google-sheets/webhook")
def google_sheets_on_edit_webhook(
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    """
    اندپوینت Webhook برای دریافت تغییرات آنی از Google Apps Script (`onEdit` trigger)
    یا اجرای همگام‌سازی دوطرفه فوری.
    """
    return sheet_sync_manager.pull_changes_from_sheet(db=db)


@router.get("/staff-proficiency", response_model=List[StaffProficiencyOut])
def get_staff_proficiency(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above),
):
    total_games = db.query(func.count(Boardgame.id)).scalar() or 0
    rows = (
        db.query(
            User.id.label("staff_id"),
            func.coalesce(User.full_name, User.username).label("full_name"),
            func.count(func.distinct(BoardgamePersonnel.boardgame_id)).label("teachable_count"),
        )
        .outerjoin(Employee, Employee.user_id == User.id)
        .outerjoin(
            BoardgamePersonnel,
            or_(
                BoardgamePersonnel.user_id == User.id,
                BoardgamePersonnel.employee_id == Employee.id,
            ),
        )
        .filter(User.is_active.is_(True))
        .filter(or_(Employee.id.is_(None), Employee.is_deleted.is_(False)))
        .group_by(User.id, User.full_name, User.username)
        .order_by(func.count(func.distinct(BoardgamePersonnel.boardgame_id)).desc())
        .all()
    )
    return [
        StaffProficiencyOut(
            staff_id=r.staff_id,
            full_name=r.full_name,
            teachable_count=r.teachable_count,
            total_games=total_games,
            proficiency_percent=round((r.teachable_count / total_games) * 100, 1) if total_games > 0 else 0.0,
        )
        for r in rows
    ]


@router.get("", response_model=List[BoardgameOut])
def list_boardgames(
    search: Optional[str] = None,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    ownership_type: Optional[str] = None,
    is_original: Optional[bool] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    players: Optional[int] = None,
    shelf_id: Optional[int] = None,
    staff_id: Optional[int] = None,
    skip: int = 0,
    limit: int = Query(1000, le=5000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Boardgame)
    if search:
        search_filter = f"%{search}%"
        query = query.filter(
            or_(
                Boardgame.name.ilike(search_filter),
                Boardgame.persian_name.ilike(search_filter),
                Boardgame.english_name.ilike(search_filter),
                Boardgame.qr_code_identifier.ilike(search_filter),
                Boardgame.category.ilike(search_filter),
                Boardgame.owner_name.ilike(search_filter),
            )
        )
    if category:
        query = query.filter(Boardgame.category == category)
    if difficulty:
        query = query.filter(Boardgame.difficulty == difficulty)
    if ownership_type:
        query = query.filter(Boardgame.ownership_type == ownership_type)
    if is_original is not None:
        query = query.filter(Boardgame.is_original == is_original)
    if status_filter:
        st = status_filter.strip().lower()
        if st in ("available", "موجود", "در دسترس"):
            query = query.filter(
                or_(
                    func.lower(Boardgame.status) == "available",
                    Boardgame.status == "موجود",
                    Boardgame.status == "در دسترس",
                    Boardgame.status.is_(None),
                )
            )
        else:
            query = query.filter(func.lower(Boardgame.status) == st)
    if players:
        query = query.filter(Boardgame.min_players <= players, Boardgame.max_players >= players)
    if shelf_id:
        query = query.join(ShelfPosition).filter(ShelfPosition.shelf_id == shelf_id)
    if staff_id is not None:
        sid = abs(staff_id)
        query = query.join(Boardgame.personnel_links).filter(
            BoardgamePersonnel.employee_id == sid
            if staff_id < 0
            else or_(BoardgamePersonnel.user_id == sid, BoardgamePersonnel.employee_id == sid)
        ).distinct()

    games = query.order_by(Boardgame.persian_name).offset(skip).limit(limit).all()
    results = []
    for g in games:
        g_out = BoardgameOut.from_orm(g)
        g_out.qr_svg = generate_qr_data_url(g.qr_code_identifier)
        results.append(g_out)
    return results


@router.get("/qr/{qr_code}", response_model=BoardgameDetailOut)
def get_by_qr_code(
    qr_code: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    game = db.query(Boardgame).filter(Boardgame.qr_code_identifier == qr_code).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم با این کد شناسایی یافت نشد")

    result = BoardgameDetailOut.from_orm(game)
    result.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return result


@router.get("/{boardgame_id}", response_model=BoardgameDetailOut)
def get_boardgame(
    boardgame_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم یافت نشد")

    result = BoardgameDetailOut.from_orm(game)
    result.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return result


@router.post("", response_model=BoardgameOut)
def create_boardgame(
    game_in: BoardgameCreate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin),
):
    qr = getattr(game_in, "qr_code_identifier", None)
    if not qr:
        max_id = db.query(func.max(Boardgame.id)).scalar() or 0
        candidate_num = max_id + 1
        while db.query(Boardgame).filter(Boardgame.qr_code_identifier == f"BG-{candidate_num:04d}").first():
            candidate_num += 1
        qr = f"BG-{candidate_num:04d}"

    existing_qr = db.query(Boardgame).filter(Boardgame.qr_code_identifier == qr).first()
    if existing_qr:
        raise HTTPException(status_code=400, detail="کد QR تکراری است")

    if game_in.shelf_position_id:
        pos = db.query(ShelfPosition).filter(ShelfPosition.id == game_in.shelf_position_id).first()
        if not pos:
            raise HTTPException(status_code=404, detail="موقعیت قفسه انتخابی معتبر نیست")
        pos.is_occupied = True

    owner_name_clean = (game_in.owner_name or "").strip() or (
        "کافه" if game_in.ownership_type == "cafe" else "نامشخص"
    )

    game = Boardgame(
        name=game_in.name,
        persian_name=game_in.persian_name,
        english_name=game_in.english_name,
        description=game_in.description,
        min_players=game_in.min_players,
        max_players=game_in.max_players,
        estimated_play_time=game_in.estimated_play_time,
        category=game_in.category,
        difficulty=game_in.difficulty,
        shelf_position_id=game_in.shelf_position_id,
        custom_position_text=game_in.custom_position_text,
        status=game_in.status,
        total_copies=getattr(game_in, "total_copies", 1),
        notes=game_in.notes,
        image_url=game_in.image_url,
        qr_code_identifier=qr,
        owner_name=owner_name_clean,
        ownership_type=game_in.ownership_type or "cafe",
        is_original=bool(game_in.is_original) if game_in.is_original is not None else True,
    )
    db.add(game)
    db.flush()

    if game_in.personnel_ids is not None:
        _sync_boardgame_personnel(db, game, game_in.personnel_ids)

    db.commit()
    db.refresh(game)

    # Trigger real-time Google Sheets sync (non-blocking)
    sheet_sync_manager.enqueue_boardgame_sync(db, game.id, operation="UPSERT_ROW")

    log_action(
        db,
        username=manager.username,
        action="CREATE_BOARDGAME",
        entity="Boardgame",
        entity_id=str(game.id),
        details=f"افزودن بازی جدید {game.persian_name} (مالک: {game.owner_name}، اورجینال: {'بله' if game.is_original else 'خیر'})",
        user_id=manager.id,
    )
    res = BoardgameOut.from_orm(game)
    res.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return res


@router.put("/{boardgame_id}", response_model=BoardgameOut)
def update_boardgame(
    boardgame_id: int,
    game_in: BoardgameUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(require_staff_or_above),
):
    game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم یافت نشد")

    old_pos_id = game.shelf_position_id
    update_data = game_in.dict(exclude_unset=True)
    personnel_ids = update_data.pop("personnel_ids", None)

    if "shelf_position_id" in update_data:
        new_pos_id = update_data["shelf_position_id"]
        if old_pos_id != new_pos_id:
            if old_pos_id:
                old_pos = db.query(ShelfPosition).filter(ShelfPosition.id == old_pos_id).first()
                if old_pos:
                    other_holding = (
                        db.query(Boardgame)
                        .filter(Boardgame.shelf_position_id == old_pos_id, Boardgame.id != game.id)
                        .count()
                    )
                    if other_holding == 0:
                        old_pos.is_occupied = False
            if new_pos_id:
                new_pos = db.query(ShelfPosition).filter(ShelfPosition.id == new_pos_id).first()
                if not new_pos:
                    raise HTTPException(status_code=404, detail="موقعیت قفسه انتخابی معتبر نیست")
                new_pos.is_occupied = True
                game.custom_position_text = None

    for field, val in update_data.items():
        setattr(game, field, val)

    if personnel_ids is not None:
        _sync_boardgame_personnel(db, game, personnel_ids)

    db.commit()
    db.refresh(game)

    # Trigger real-time Google Sheets sync (non-blocking)
    sheet_sync_manager.enqueue_boardgame_sync(db, game.id, operation="UPSERT_ROW")

    log_action(
        db,
        username=manager.username,
        action="UPDATE_BOARDGAME",
        entity="Boardgame",
        entity_id=str(game.id),
        details=f"ویرایش بازی {game.persian_name}",
        user_id=manager.id,
    )
    res = BoardgameOut.from_orm(game)
    res.qr_svg = generate_qr_data_url(game.qr_code_identifier)
    return res


@router.delete("/{boardgame_id}")
def delete_boardgame(
    boardgame_id: int,
    db: Session = Depends(get_db),
    manager: User = Depends(require_manager_or_admin),
):
    game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
    if not game:
        raise HTTPException(status_code=404, detail="بردگیم یافت نشد")

    if game.status == "In Use":
        raise HTTPException(status_code=400, detail="این بازی هم‌اکنون روی یک میز در حال بازی است و امکان حذف آن نیست")

    if game.shelf_position:
        game.shelf_position.is_occupied = False

    name = game.persian_name
    db.delete(game)
    db.commit()
    log_action(
        db,
        username=manager.username,
        action="DELETE_BOARDGAME",
        entity="Boardgame",
        entity_id=str(boardgame_id),
        details=f"حذف بازی {name}",
        user_id=manager.id,
    )
    return {"message": f"بازی '{name}' با موفقیت حذف شد"}
