"""
سرویس یکپارچه‌سازی دوطرفه و لحظه‌ای (Two-Way Real-Time Sync) با Google Sheets
ویژه بخش بازی‌ها (Boardgames) سامانه مدیریت کافه بردگیم.

پشتیبانی از ۲ روش اتصال (به انتخاب کاربر):
- روش اول (بدون نیاز به Google Cloud Console یا فایل `credentials.json`):
  اتصال از طریق **Google Apps Script Web App (`https://script.google.com/macros/s/.../exec`)**.
  کافی است اسکریپت آماده را در منوی `Extensions -> Apps Script` داخل خود شیت قرار داده و لینک Web App را در تنظیمات برنامه وارد کنید.
- روش دوم (کلاسیک):
  اتصال از طریق **Google Sheets API v4 و Service Account (`credentials.json`)**.

ویژگی‌های معماری:
1. ستون‌های دقیق و استاندارد شیت به ترتیب درخواستی:
   Number(int), Name(string), Original(yes/no), Owener(string), Position(string - فقط قفسه و طبقه),
   Genre(string), total playtime(minute), session count(int), is playing(yes/no)
2. مدیریت Rate Limit و Debounce:
   - تجمیع آپدیت‌های مکرر (Coalescing & Debouncing) در حافظه و ارسال دسته‌ای در یک درخواست واحد
   - محدودکننده نرخ ارسال برای جلوگیری از خطای `429 Too Many Requests` گوگل
3. صف پایدار خطا و قطعی اینترنت (`GoogleSheetsSyncQueue`):
   - در صورت قطع بودن اینترنت یا خطای شبکه، هیچ‌یک از عملیات اصلی کافه متوقف یا با خطا مواجه نمی‌شود و تغییرات در جدول `google_sheets_sync_queue` ذخیره شده و با الگوریتم Exponential Backoff در پس‌زمینه ارسال می‌شوند.
"""
import os
import re
import json
import time
import base64
import logging
import threading
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from app.core.database import SessionLocal
from app.models.boardgame import Boardgame, GoogleSheetsSyncQueue, strip_slot_from_position_label
from app.models.shelf import Shelf, ShelfPosition
from app.models.setting import AppSetting

logger = logging.getLogger("google_sheets_sync")

# ستون‌های دقیق شیت طبق نیازمندی
SHEET_HEADERS: List[str] = [
    "Number",
    "Name",
    "Original",
    "Owener",
    "Position",
    "Genre",
    "total playtime",
    "session count",
    "is playing",
]

GOOGLE_SHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

_PERSIAN_TO_EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _normalize_digits(s: str) -> str:
    return (s or "").translate(_PERSIAN_TO_EN_DIGITS)


def is_apps_script_webapp_url(url_or_id: Optional[str]) -> bool:
    """بررسی اینکه آیا آدرس واردشده یک لینک Web App از Google Apps Script است یا خیر."""
    if not url_or_id:
        return False
    raw = url_or_id.strip()
    return raw.startswith("https://script.google.com/macros/s/") or raw.startswith("http://script.google.com/macros/s/")


def extract_spreadsheet_id(url_or_id: Optional[str]) -> str:
    """استخراج شناسه یکتای Spreadsheet یا شناسه Web App از آدرس واردشده."""
    if not url_or_id:
        return ""
    raw = url_or_id.strip()
    if is_apps_script_webapp_url(raw):
        m_script = re.search(r"/macros/s/([a-zA-Z0-9-_]+)", raw)
        return f"GAS:{m_script.group(1)}" if m_script else "GAS:WEBAPP"
    match = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", raw)
    if match:
        return match.group(1)
    if re.match(r"^[a-zA-Z0-9-_]{15,}$", raw):
        return raw
    return ""


def get_google_sheets_settings(db: Session) -> Dict[str, Any]:
    """خواندن تنظیمات اتصال به گوگل شیت (Apps Script یا Service Account) از دیتابیس و متغیرهای محیطی."""
    keys = [
        "google_sheets_url",
        "google_sheets_sheet_name",
        "google_sheets_sync_enabled",
        "google_sheets_sync_interval_seconds",
        "google_sheets_credentials_json",
        "google_sheets_last_push_at",
        "google_sheets_last_pull_at",
        "google_sheets_last_error",
    ]
    rows = db.query(AppSetting).filter(AppSetting.key.in_(keys)).all()
    cfg = {r.key: r.value for r in rows if r.value is not None}

    sheet_url = cfg.get("google_sheets_url") or os.getenv("GOOGLE_SHEETS_URL", "")
    sheet_name = (cfg.get("google_sheets_sheet_name") or os.getenv("GOOGLE_SHEETS_TAB_NAME", "Sheet1")).strip() or "Sheet1"
    sync_enabled_str = cfg.get("google_sheets_sync_enabled", os.getenv("GOOGLE_SHEETS_SYNC_ENABLED", "false"))
    sync_enabled = str(sync_enabled_str).strip().lower() in ("true", "1", "yes", "t")

    try:
        interval_sec = max(10, int(cfg.get("google_sheets_sync_interval_seconds") or os.getenv("GOOGLE_SHEETS_SYNC_INTERVAL", "60")))
    except ValueError:
        interval_sec = 60

    using_apps_script = is_apps_script_webapp_url(sheet_url)
    creds_dict, creds_source = load_service_account_credentials(cfg.get("google_sheets_credentials_json"))
    spreadsheet_id = extract_spreadsheet_id(sheet_url)

    # اگر لینک Apps Script Web App وارد شده باشد، نیازی به فایل credentials.json نیست!
    has_creds = True if using_apps_script else (creds_dict is not None)
    auth_mode_email = (
        "متصل از طریق Google Apps Script (بدون نیاز به Google Cloud)"
        if using_apps_script
        else (creds_dict.get("client_email") if creds_dict else None)
    )

    return {
        "spreadsheet_url": sheet_url,
        "spreadsheet_id": spreadsheet_id,
        "sheet_name": sheet_name,
        "sync_enabled": sync_enabled,
        "sync_interval_seconds": interval_sec,
        "has_credentials": has_creds,
        "credentials_source": "apps_script_webapp" if using_apps_script else creds_source,
        "service_account_email": auth_mode_email,
        "last_push_at": cfg.get("google_sheets_last_push_at"),
        "last_pull_at": cfg.get("google_sheets_last_pull_at"),
        "last_error": cfg.get("google_sheets_last_error"),
    }


def _set_setting(db: Session, key: str, value: str, description: str = "") -> None:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.value = str(value)[:255]
    else:
        db.add(AppSetting(key=key, value=str(value)[:255], description=description))


def load_service_account_credentials(db_creds_raw: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], str]:
    """بارگذاری اطلاعات حساب سرویس گوگل (در صورت استفاده از روش دوم - Service Account)."""
    env_json = os.getenv("GOOGLE_SHEETS_CREDENTIALS_JSON", "").strip()
    if env_json:
        parsed = _parse_creds_str(env_json)
        if parsed:
            return parsed, "env:GOOGLE_SHEETS_CREDENTIALS_JSON"

    for env_key in ("GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_SHEETS_CREDENTIALS_FILE"):
        file_path = os.getenv(env_key, "").strip()
        if file_path and os.path.isfile(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and data.get("client_email"):
                    return data, f"file:{file_path}"
            except Exception as exc:
                logger.warning("Failed to load credentials from %s: %s", file_path, exc)

    for candidate_path in ("credentials.json", "backend/credentials.json", "/app/credentials.json"):
        if os.path.isfile(candidate_path):
            try:
                with open(candidate_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and data.get("client_email"):
                    return data, f"file:{candidate_path}"
            except Exception:
                pass

    if db_creds_raw:
        parsed = _parse_creds_str(db_creds_raw)
        if parsed:
            return parsed, "db:settings"

    return None, "none"


def _parse_creds_str(raw: str) -> Optional[Dict[str, Any]]:
    s = raw.strip()
    if not s:
        return None
    if os.path.isfile(s):
        try:
            with open(s, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("client_email"):
                return data
        except Exception:
            pass
    try:
        data = json.loads(s)
        if isinstance(data, dict) and data.get("client_email"):
            return data
    except Exception:
        try:
            decoded = base64.b64decode(s).decode("utf-8")
            data = json.loads(decoded)
            if isinstance(data, dict) and data.get("client_email"):
                return data
        except Exception:
            pass
    return None


class GoogleAppsScriptWebAppClient:
    """
    کلاینت ارتباط مستقیم با Google Apps Script Web App (`https://script.google.com/macros/s/.../exec`).
    """

    def __init__(self, webapp_url: str, sheet_name: str = "Sheet1", secret_token: str = ""):
        self.webapp_url = webapp_url.strip()
        self.sheet_name = sheet_name or "Sheet1"
        self.secret_token = (secret_token or "").strip()

    def _post_json(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        body_dict = dict(payload)
        body_dict["sheet_name"] = self.sheet_name
        if self.secret_token:
            body_dict["token"] = self.secret_token

        data_bytes = json.dumps(body_dict, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.webapp_url,
            data=data_bytes,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Accept": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw_resp = resp.read().decode("utf-8")
            res_json = json.loads(raw_resp)
            if isinstance(res_json, dict) and res_json.get("status") == "error":
                raise RuntimeError(res_json.get("message") or "خطا در اجرای Google Apps Script")
            return res_json

    def read_all_rows(self) -> List[List[Any]]:
        res = self._post_json({"action": "read_all"})
        return res.get("rows", [])

    def write_all_rows(self, rows: List[List[Any]]) -> None:
        self._post_json({"action": "write_all", "rows": rows})

    def upsert_rows(self, rows: List[List[Any]]) -> None:
        if not rows:
            return
        self._post_json({"action": "upsert_rows", "rows": rows})

    def batch_update_ranges(self, data_ranges: List[Dict[str, Any]]) -> None:
        rows_to_upsert: List[List[Any]] = []
        for item in data_ranges:
            vals = item.get("values") or []
            for r in vals:
                if r and str(r[0]).strip().lower() != "number":
                    rows_to_upsert.append(r)
        if rows_to_upsert:
            self.upsert_rows(rows_to_upsert)

    def append_rows(self, rows: List[List[Any]]) -> None:
        if rows:
            self.upsert_rows(rows)


class GoogleSheetsApiClient:
    """
    کلاینت ارتباط با Google Sheets API v4 با استفاده از Service Account (روش دوم).
    """

    def __init__(self, spreadsheet_id: str, sheet_name: str = "Sheet1", creds_dict: Optional[Dict[str, Any]] = None):
        self.spreadsheet_id = spreadsheet_id
        self.sheet_name = sheet_name or "Sheet1"
        self.creds_dict = creds_dict
        self._service = None

    def _get_google_service(self):
        if self._service is not None:
            return self._service
        if not self.creds_dict:
            raise RuntimeError("اطلاعات Service Account گوگل (credentials.json) تنظیم نشده است")

        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build

        credentials = Credentials.from_service_account_info(
            self.creds_dict,
            scopes=GOOGLE_SHEETS_SCOPES,
        )
        self._service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
        return self._service

    def _range_a1(self, cell_range: str) -> str:
        if "!" in cell_range:
            return cell_range
        return f"{self.sheet_name}!{cell_range}"

    def read_all_rows(self) -> List[List[Any]]:
        service = self._get_google_service()
        result = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=self.spreadsheet_id, range=self._range_a1("A1:I10000"))
            .execute()
        )
        return result.get("values", [])

    def write_all_rows(self, rows: List[List[Any]]) -> None:
        service = self._get_google_service()
        body = {
            "valueInputOption": "USER_ENTERED",
            "data": [
                {
                    "range": self._range_a1(f"A1:I{len(rows)}"),
                    "majorDimension": "ROWS",
                    "values": rows,
                }
            ],
        }
        service.spreadsheets().values().batchUpdate(
            spreadsheetId=self.spreadsheet_id,
            body=body,
        ).execute()

    def batch_update_ranges(self, data_ranges: List[Dict[str, Any]]) -> None:
        if not data_ranges:
            return
        service = self._get_google_service()
        body = {
            "valueInputOption": "USER_ENTERED",
            "data": data_ranges,
        }
        service.spreadsheets().values().batchUpdate(
            spreadsheetId=self.spreadsheet_id,
            body=body,
        ).execute()

    def append_rows(self, rows: List[List[Any]]) -> None:
        if not rows:
            return
        service = self._get_google_service()
        service.spreadsheets().values().append(
            spreadsheetId=self.spreadsheet_id,
            range=self._range_a1("A1:I1"),
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": rows},
        ).execute()


def format_boardgame_to_sheet_row(game: Boardgame, db: Optional[Session] = None) -> List[Any]:
    """
    تبدیل رکورد بازی دیتابیس به آرایه ۹ ستونی استاندارد گوگل شیت:
    [Number, Name, Original, Owener, Position (صرفاً قفسه و طبقه), Genre, total playtime, session count, is playing]
    """
    is_playing_now = game.is_playing
    if db is not None and not is_playing_now:
        from app.models.session import GameSession, GameSessionSegment
        active_seg = (
            db.query(GameSessionSegment)
            .join(GameSession, GameSessionSegment.session_id == GameSession.id)
            .filter(
                GameSessionSegment.boardgame_id == game.id,
                GameSessionSegment.end_time.is_(None),
                GameSession.status == "active",
            )
            .first()
        )
        if active_seg is not None:
            is_playing_now = True

    pos_for_sheet = getattr(game, "sheet_position_display", None) or strip_slot_from_position_label(game.position_display) or "نامشخص"

    return [
        int(game.id),
        str(getattr(game, "persian_name", None) or getattr(game, "name", None) or ""),
        "yes" if bool(getattr(game, "is_original", True)) else "no",
        str(getattr(game, "owner_name", None) or "کافه"),
        str(pos_for_sheet),
        str(game.category or "استراتژی"),
        int(round(float(game.total_play_minutes or 0.0))),
        int(game.times_played or 0),
        "yes" if is_playing_now else "no",
    ]


def parse_sheet_row_to_boardgame_dict(row: List[Any]) -> Optional[Dict[str, Any]]:
    """
    تبدیل یک ردیف خوانده‌شده از گوگل شیت به دیکشنری فیلدهای دیتابیس (برای همگام‌سازی معکوس Sheet -> DB).
    پشتیبانی هوشمند از ساختار ۹ ستونی جدید (با ستون Name در ستون دوم) و ساختار ۸ ستونی قدیمی.
    """
    if not row or len(row) == 0:
        return None
    raw_id = str(row[0]).strip()
    if not raw_id or raw_id.lower() == "number":
        return None
    try:
        game_id = int(float(raw_id))
    except ValueError:
        return None

    def _get_col(idx: int, default: str = "") -> str:
        return str(row[idx]).strip() if idx < len(row) and row[idx] is not None else default

    col1_lower = _get_col(1, "").lower()
    is_legacy_8col = (len(row) == 8 and col1_lower in ("yes", "no", "true", "false", "بله", "خیر"))

    if is_legacy_8col:
        game_name = None
        orig_str = col1_lower or "yes"
        owner_name = _get_col(2, "کافه") or "کافه"
        position_str = _get_col(3, "نامشخص")
        genre_str = _get_col(4, "استراتژی") or "استراتژی"
        playtime_raw = _get_col(5, "0")
        session_raw = _get_col(6, "0")
        playing_str = _get_col(7, "no").lower()
    else:
        game_name = _get_col(1, "") or None
        orig_str = _get_col(2, "yes").lower()
        owner_name = _get_col(3, "کافه") or "کافه"
        position_str = _get_col(4, "نامشخص")
        genre_str = _get_col(5, "استراتژی") or "استراتژی"
        playtime_raw = _get_col(6, "0")
        session_raw = _get_col(7, "0")
        playing_str = _get_col(8, "no").lower()

    is_original = orig_str in ("yes", "true", "1", "y", "بله", "اورجینال", "اصلی")

    try:
        total_playtime = max(0.0, float(playtime_raw or 0.0))
    except ValueError:
        total_playtime = 0.0

    try:
        session_count = max(0, int(float(session_raw or 0)))
    except ValueError:
        session_count = 0

    is_playing = playing_str in ("yes", "true", "1", "y", "بله", "در حال بازی")

    return {
        "id": game_id,
        "name": game_name,
        "is_original": is_original,
        "owner_name": owner_name,
        "position": position_str,
        "category": genre_str,
        "total_play_minutes": total_playtime,
        "times_played": session_count,
        "is_playing": is_playing,
    }


def apply_sheet_position_to_game(db: Session, game: Boardgame, pos_text: str) -> bool:
    """
    اعمال هوشمند موقعیت خوانده‌شده از گوگل شیت (که به فرمت «قفسه X ← طبقه Y» است) روی بازی:
    - اگر قفسه و طبقه بازی همان قفسه و طبقه فعلی باشد، جایگاه دقیق فعلی بازی در طبقه حفظ می‌شود.
    - اگر قفسه یا طبقه تغییر کرده باشد، بازی در اولین جایگاه خالی آن قفسه و طبقه قرار می‌گیرد.
    """
    clean_pos = (pos_text or "").strip()
    if not clean_pos:
        return False

    current_sheet_pos = getattr(game, "sheet_position_display", "") or ""
    current_full_pos = getattr(game, "position_display", "") or ""
    if clean_pos in (current_sheet_pos, current_full_pos):
        return False

    # ۱. بررسی تطابق با برچسب کامل جایگاه
    matched_exact = db.query(ShelfPosition).filter(ShelfPosition.label == clean_pos).first()
    if matched_exact:
        if game.shelf_position_id != matched_exact.id:
            if game.shelf_position:
                game.shelf_position.is_occupied = False
            game.shelf_position_id = matched_exact.id
            matched_exact.is_occupied = True
            game.custom_position_text = None
            return True
        return False

    # ۲. بررسی فرمت «قفسه X ← طبقه Y» (بدون شماره جایگاه)
    stripped_pos = strip_slot_from_position_label(clean_pos)
    m_lvl = re.match(r"^(.*?)\s*(?:←|->|-|–|—|/|\|)\s*طبقه\s*([۰-۹٠-٩0-9]+)\s*$", stripped_pos)
    if m_lvl:
        shelf_name = m_lvl.group(1).strip()
        try:
            lvl_num = int(_normalize_digits(m_lvl.group(2).strip()))
        except ValueError:
            lvl_num = None

        if shelf_name and lvl_num is not None:
            shelf_obj = db.query(Shelf).filter(Shelf.name == shelf_name).first()
            if shelf_obj:
                # اگر بازی هم‌اکنون در همین قفسه و طبقه قرار دارد، جایگاهش را تغییر نده
                if (
                    game.shelf_position
                    and game.shelf_position.shelf_id == shelf_obj.id
                    and game.shelf_position.level == lvl_num
                ):
                    return False

                avail_slot = (
                    db.query(ShelfPosition)
                    .filter(
                        ShelfPosition.shelf_id == shelf_obj.id,
                        ShelfPosition.level == lvl_num,
                        ShelfPosition.is_occupied == False,
                    )
                    .order_by(ShelfPosition.position.asc())
                    .first()
                )
                if not avail_slot:
                    max_p = (
                        db.query(func.max(ShelfPosition.position))
                        .filter(ShelfPosition.shelf_id == shelf_obj.id, ShelfPosition.level == lvl_num)
                        .scalar()
                    )
                    next_p = (max_p + 1) if max_p is not None else 1
                    avail_slot = ShelfPosition(
                        shelf_id=shelf_obj.id,
                        level=lvl_num,
                        position=next_p,
                        label=f"{shelf_obj.name} ← طبقه {lvl_num} ← جایگاه {next_p}",
                        is_occupied=True,
                    )
                    db.add(avail_slot)
                    db.flush()

                if game.shelf_position:
                    game.shelf_position.is_occupied = False
                game.shelf_position_id = avail_slot.id
                avail_slot.is_occupied = True
                game.custom_position_text = None
                return True

    # ۳. متن موقعیت سفارشی
    if game.custom_position_text != stripped_pos:
        if game.shelf_position:
            game.shelf_position.is_occupied = False
        game.shelf_position_id = None
        game.custom_position_text = stripped_pos
        return True

    return False


class RateLimitedSheetSyncManager:
    """
    مدیر همگام‌سازی لحظه‌ای و دوطرفه با پشتیبانی خودکار از هر دو روش:
    1. Google Apps Script Web App (بدون نیاز به Google Cloud)
    2. Google Sheets API v4 Service Account
    """

    def __init__(self, debounce_seconds: float = 1.5, min_api_interval_seconds: float = 2.0):
        self.debounce_seconds = debounce_seconds
        self.min_api_interval_seconds = min_api_interval_seconds
        self._lock = threading.Lock()
        self._pending_game_ids: set[int] = set()
        self._debounce_timer: Optional[threading.Timer] = None
        self._last_api_call_ts: float = 0.0
        self._row_hash_cache: Dict[int, str] = {}
        self._client_override: Optional[Any] = None

    def set_client_override(self, client: Any) -> None:
        self._client_override = client

    def _build_client(self, db: Session) -> Optional[Any]:
        if self._client_override is not None:
            return self._client_override
        cfg = get_google_sheets_settings(db)
        if not cfg["sync_enabled"] or not cfg["spreadsheet_url"]:
            return None

        if is_apps_script_webapp_url(cfg["spreadsheet_url"]):
            token_row = db.query(AppSetting).filter(AppSetting.key == "google_sheets_credentials_json").first()
            secret_tok = token_row.value.strip() if (token_row and token_row.value and not token_row.value.strip().startswith("{")) else ""
            return GoogleAppsScriptWebAppClient(
                webapp_url=cfg["spreadsheet_url"],
                sheet_name=cfg["sheet_name"],
                secret_token=secret_tok,
            )

        if not cfg["spreadsheet_id"]:
            return None
        creds_row = db.query(AppSetting).filter(AppSetting.key == "google_sheets_credentials_json").first()
        creds_dict, _ = load_service_account_credentials(creds_row.value if creds_row else None)
        if not creds_dict:
            return None
        return GoogleSheetsApiClient(
            spreadsheet_id=cfg["spreadsheet_id"],
            sheet_name=cfg["sheet_name"],
            creds_dict=creds_dict,
        )

    def _respect_rate_limit(self) -> None:
        now_ts = time.time()
        elapsed = now_ts - self._last_api_call_ts
        if elapsed < self.min_api_interval_seconds:
            time.sleep(self.min_api_interval_seconds - elapsed)
        self._last_api_call_ts = time.time()

    def enqueue_boardgame_sync(
        self,
        db: Optional[Session],
        boardgame_id: int,
        operation: str = "UPSERT_ROW",
        immediate: bool = False,
    ) -> None:
        try:
            owns_db = False
            if db is None:
                db = SessionLocal()
                owns_db = True
            try:
                game = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
                row_data = format_boardgame_to_sheet_row(game, db=db) if game else [boardgame_id]

                existing_q = (
                    db.query(GoogleSheetsSyncQueue)
                    .filter(
                        GoogleSheetsSyncQueue.boardgame_id == boardgame_id,
                        GoogleSheetsSyncQueue.status.in_(["pending", "failed"]),
                    )
                    .first()
                )
                now = datetime.utcnow()
                if existing_q:
                    existing_q.operation = operation
                    existing_q.payload_json = json.dumps(row_data, ensure_ascii=False)
                    existing_q.status = "pending"
                    existing_q.next_retry_at = now
                    existing_q.updated_at = now
                else:
                    db.add(
                        GoogleSheetsSyncQueue(
                            boardgame_id=boardgame_id,
                            operation=operation,
                            payload_json=json.dumps(row_data, ensure_ascii=False),
                            status="pending",
                            retry_count=0,
                            next_retry_at=now,
                            created_at=now,
                        )
                    )
                db.commit()
            finally:
                if owns_db:
                    db.close()

            if immediate:
                self.flush_pending_queue()
            else:
                self._schedule_debounced_flush(boardgame_id)
        except Exception as exc:
            logger.warning("Non-blocking warning while queueing boardgame #%s for Google Sheets: %s", boardgame_id, exc)

    def _schedule_debounced_flush(self, boardgame_id: int) -> None:
        with self._lock:
            self._pending_game_ids.add(boardgame_id)
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
            self._debounce_timer = threading.Timer(self.debounce_seconds, self._background_flush_worker)
            self._debounce_timer.daemon = True
            self._debounce_timer.start()

    def _background_flush_worker(self) -> None:
        try:
            self.flush_pending_queue()
        except Exception as exc:
            logger.warning("Background Google Sheets flush error: %s", exc)

    def flush_pending_queue(self, db: Optional[Session] = None) -> Dict[str, Any]:
        owns_db = False
        if db is None:
            db = SessionLocal()
            owns_db = True

        try:
            now = datetime.utcnow()
            pending_items = (
                db.query(GoogleSheetsSyncQueue)
                .filter(
                    GoogleSheetsSyncQueue.status.in_(["pending", "failed"]),
                    GoogleSheetsSyncQueue.next_retry_at <= now,
                )
                .order_by(GoogleSheetsSyncQueue.id.asc())
                .all()
            )
            if not pending_items:
                return {"flushed": 0, "status": "idle"}

            client = self._build_client(db)
            if client is None:
                return {"flushed": 0, "status": "skipped_not_configured", "queued": len(pending_items)}

            self._respect_rate_limit()

            if hasattr(client, "upsert_rows"):
                rows_to_upsert: List[List[Any]] = []
                processed_records: List[GoogleSheetsSyncQueue] = []
                for q_item in pending_items:
                    game = db.query(Boardgame).filter(Boardgame.id == q_item.boardgame_id).first() if q_item.boardgame_id else None
                    if game:
                        row_values = format_boardgame_to_sheet_row(game, db=db)
                    else:
                        try:
                            row_values = json.loads(q_item.payload_json)
                        except Exception:
                            processed_records.append(q_item)
                            continue
                    rows_to_upsert.append(row_values)
                    processed_records.append(q_item)

                if rows_to_upsert:
                    client.upsert_rows(rows_to_upsert)
                for q_item in processed_records:
                    db.delete(q_item)
                _set_setting(db, "google_sheets_last_push_at", datetime.utcnow().isoformat(), "آخرین ارسال موفق به گوگل شیت")
                _set_setting(db, "google_sheets_last_error", "", "آخرین خطای همگام‌سازی گوگل شیت")
                db.commit()
                return {"flushed": len(processed_records), "status": "success"}

            existing_rows = client.read_all_rows()
            id_to_row_num: Dict[int, int] = {}
            for r_idx, row in enumerate(existing_rows):
                if r_idx == 0:
                    continue
                if row and len(row) > 0:
                    try:
                        gid = int(float(str(row[0]).strip()))
                        id_to_row_num[gid] = r_idx + 1
                    except ValueError:
                        pass

            batch_updates: List[Dict[str, Any]] = []
            rows_to_append: List[List[Any]] = []
            sheet_name = getattr(client, "sheet_name", "Sheet1")

            if not existing_rows or existing_rows[0][:len(SHEET_HEADERS)] != SHEET_HEADERS:
                batch_updates.append(
                    {
                        "range": f"{sheet_name}!A1:I1",
                        "majorDimension": "ROWS",
                        "values": [SHEET_HEADERS],
                    }
                )

            processed_records = []
            for q_item in pending_items:
                game = db.query(Boardgame).filter(Boardgame.id == q_item.boardgame_id).first() if q_item.boardgame_id else None
                if game:
                    row_values = format_boardgame_to_sheet_row(game, db=db)
                else:
                    try:
                        row_values = json.loads(q_item.payload_json)
                    except Exception:
                        processed_records.append(q_item)
                        continue

                gid = int(row_values[0])
                row_hash = json.dumps(row_values, ensure_ascii=False)
                self._row_hash_cache[gid] = row_hash

                if gid in id_to_row_num:
                    r_num = id_to_row_num[gid]
                    batch_updates.append(
                        {
                            "range": f"{sheet_name}!A{r_num}:I{r_num}",
                            "majorDimension": "ROWS",
                            "values": [row_values],
                        }
                    )
                else:
                    rows_to_append.append(row_values)

                processed_records.append(q_item)

            if batch_updates:
                client.batch_update_ranges(batch_updates)
            if rows_to_append:
                if not existing_rows and not batch_updates:
                    client.write_all_rows([SHEET_HEADERS] + rows_to_append)
                else:
                    client.append_rows(rows_to_append)

            for q_item in processed_records:
                db.delete(q_item)

            _set_setting(db, "google_sheets_last_push_at", datetime.utcnow().isoformat(), "آخرین ارسال موفق به گوگل شیت")
            _set_setting(db, "google_sheets_last_error", "", "آخرین خطای همگام‌سازی گوگل شیت")
            db.commit()
            return {"flushed": len(processed_records), "status": "success"}

        except Exception as exc:
            err_msg = str(exc)
            logger.warning("Google Sheets push failed (kept in retry queue): %s", err_msg)
            try:
                now = datetime.utcnow()
                for q_item in (
                    db.query(GoogleSheetsSyncQueue)
                    .filter(GoogleSheetsSyncQueue.status.in_(["pending", "failed"]))
                    .all()
                ):
                    q_item.status = "failed"
                    q_item.retry_count = int(q_item.retry_count or 0) + 1
                    backoff_sec = min(900, (2 ** min(q_item.retry_count, 6)) * 15)
                    q_item.next_retry_at = now + timedelta(seconds=backoff_sec)
                    q_item.last_error = err_msg[:500]
                _set_setting(db, "google_sheets_last_error", err_msg[:250], "آخرین خطای همگام‌سازی گوگل شیت")
                db.commit()
            except Exception:
                db.rollback()
            return {"flushed": 0, "status": "queued_for_retry", "error": err_msg}
        finally:
            if owns_db:
                db.close()

    def push_all_boardgames_to_sheet(self, db: Session) -> Dict[str, Any]:
        client = self._build_client(db)
        games = db.query(Boardgame).order_by(Boardgame.id.asc()).all()
        rows: List[List[Any]] = [SHEET_HEADERS]
        for g in games:
            r = format_boardgame_to_sheet_row(g, db=db)
            rows.append(r)
            self._row_hash_cache[g.id] = json.dumps(r, ensure_ascii=False)

        if client is None:
            for g in games:
                self.enqueue_boardgame_sync(db, g.id, operation="UPSERT_ROW", immediate=False)
            return {
                "synced_count": 0,
                "queued_count": len(games),
                "status": "queued_offline",
                "message": "تنظیمات یا اتصال گوگل شیت هنوز برقرار نیست؛ تمام بازی‌ها در صف همگام‌سازی قرار گرفتند.",
            }

        try:
            self._respect_rate_limit()
            client.write_all_rows(rows)
            db.query(GoogleSheetsSyncQueue).delete()
            _set_setting(db, "google_sheets_last_push_at", datetime.utcnow().isoformat(), "آخرین ارسال موفق به گوگل شیت")
            _set_setting(db, "google_sheets_last_error", "", "آخرین خطای همگام‌سازی گوگل شیت")
            db.commit()
            return {
                "synced_count": len(games),
                "queued_count": 0,
                "status": "success",
                "message": f"تمامی {len(games)} بازی با موفقیت در Google Sheets همگام‌سازی شدند.",
            }
        except Exception as exc:
            err_msg = str(exc)
            for g in games:
                self.enqueue_boardgame_sync(db, g.id, operation="UPSERT_ROW", immediate=False)
            _set_setting(db, "google_sheets_last_error", err_msg[:250], "آخرین خطای همگام‌سازی گوگل شیت")
            db.commit()
            return {
                "synced_count": 0,
                "queued_count": len(games),
                "status": "queued_for_retry",
                "error": err_msg,
                "message": "خطا در ارتباط با گوگل شیت؛ تغییرات در صف پایدار ذخیره شدند تا در تلاش بعدی ارسال شوند.",
            }

    def pull_changes_from_sheet(self, db: Optional[Session] = None) -> Dict[str, Any]:
        owns_db = False
        if db is None:
            db = SessionLocal()
            owns_db = True

        try:
            client = self._build_client(db)
            if client is None:
                return {"updated_count": 0, "status": "skipped_not_configured"}

            self.flush_pending_queue(db=db)

            self._respect_rate_limit()
            rows = client.read_all_rows()
            if not rows or len(rows) <= 1:
                _set_setting(db, "google_sheets_last_pull_at", datetime.utcnow().isoformat(), "آخرین دریافت از گوگل شیت")
                db.commit()
                return {"updated_count": 0, "status": "empty_sheet"}

            updated_games: List[int] = []
            for row in rows[1:]:
                parsed = parse_sheet_row_to_boardgame_dict(row)
                if not parsed:
                    continue

                gid = parsed["id"]
                game = db.query(Boardgame).filter(Boardgame.id == gid).first()
                if not game:
                    continue

                changed = False

                if parsed.get("name") and parsed["name"] != (game.persian_name or "").strip():
                    game.persian_name = parsed["name"]
                    game.name = parsed["name"]
                    changed = True

                if bool(game.is_original) != bool(parsed["is_original"]):
                    game.is_original = bool(parsed["is_original"])
                    changed = True

                if (game.owner_name or "کافه").strip() != parsed["owner_name"]:
                    game.owner_name = parsed["owner_name"]
                    if parsed["owner_name"] in ("کافه", "cafe", "Cafe"):
                        game.ownership_type = "cafe"
                    changed = True

                if (game.category or "").strip() != parsed["category"]:
                    game.category = parsed["category"]
                    changed = True

                pos_text = parsed["position"].strip()
                if pos_text and apply_sheet_position_to_game(db, game, pos_text):
                    changed = True

                if abs(float(game.total_play_minutes or 0.0) - float(parsed["total_play_minutes"])) >= 1.0:
                    game.total_play_minutes = float(parsed["total_play_minutes"])
                    changed = True

                if int(game.times_played or 0) != int(parsed["times_played"]):
                    game.times_played = int(parsed["times_played"])
                    changed = True

                if parsed["is_playing"] != game.is_playing:
                    from app.models.session import GameSession
                    has_active_db_session = (
                        db.query(GameSession)
                        .filter(GameSession.boardgame_id == game.id, GameSession.status == "active", GameSession.end_time.is_(None))
                        .first()
                        is not None
                    )
                    if not has_active_db_session:
                        game.status = "In Use" if parsed["is_playing"] else "Available"
                        changed = True

                if changed:
                    updated_games.append(game.id)

            _set_setting(db, "google_sheets_last_pull_at", datetime.utcnow().isoformat(), "آخرین دریافت از گوگل شیت")
            _set_setting(db, "google_sheets_last_error", "", "آخرین خطای همگام‌سازی گوگل شیت")
            db.commit()
            return {
                "updated_count": len(updated_games),
                "updated_game_ids": updated_games,
                "status": "success",
            }
        except Exception as exc:
            err_msg = str(exc)
            logger.warning("Google Sheets pull failed: %s", err_msg)
            try:
                _set_setting(db, "google_sheets_last_error", err_msg[:250], "آخرین خطای همگام‌سازی گوگل شیت")
                db.commit()
            except Exception:
                db.rollback()
            return {"updated_count": 0, "status": "error", "error": err_msg}
        finally:
            if owns_db:
                db.close()


sheet_sync_manager = RateLimitedSheetSyncManager(debounce_seconds=1.5, min_api_interval_seconds=2.0)

_worker_thread: Optional[threading.Thread] = None
_worker_stop_event = threading.Event()
_SYNC_ADVISORY_LOCK_KEY = 0x42474353  # "BGCS"


def _try_acquire_sync_lock(db) -> bool:
    """Single-flight guard for the periodic sync tick (L6).

    On PostgreSQL a session-level advisory lock ensures only one process
    (worker/replica) runs the sync at a time. Non-Postgres dev databases are
    single-process, so the tick always proceeds.
    """
    try:
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            return bool(
                db.execute(
                    text("SELECT pg_try_advisory_lock(:k)"),
                    {"k": _SYNC_ADVISORY_LOCK_KEY},
                ).scalar()
            )
    except Exception:
        return True
    return True


def _release_sync_lock(db) -> None:
    try:
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT pg_advisory_unlock(:k)"),
                {"k": _SYNC_ADVISORY_LOCK_KEY},
            )
    except Exception:
        pass


def _periodic_sync_loop() -> None:
    while not _worker_stop_event.is_set():
        interval_sec = 60
        try:
            db = SessionLocal()
            try:
                cfg = get_google_sheets_settings(db)
                interval_sec = max(15, int(cfg.get("sync_interval_seconds") or 60))
                if cfg.get("sync_enabled") and cfg.get("spreadsheet_id") and cfg.get("has_credentials"):
                    if _try_acquire_sync_lock(db):
                        try:
                            sheet_sync_manager.flush_pending_queue(db=db)
                            sheet_sync_manager.pull_changes_from_sheet(db=db)
                        finally:
                            _release_sync_lock(db)
            finally:
                db.close()
        except Exception as exc:
            logger.debug("Periodic Google Sheets sync tick skipped: %s", exc)

        _worker_stop_event.wait(timeout=interval_sec)


def start_google_sheets_background_worker() -> None:
    global _worker_thread
    if _worker_thread is not None and _worker_thread.is_alive():
        return
    _worker_stop_event.clear()
    _worker_thread = threading.Thread(target=_periodic_sync_loop, name="google-sheets-sync-cron", daemon=True)
    _worker_thread.start()
