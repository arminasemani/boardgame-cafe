import datetime
import json
import re
from typing import List, Dict, Any, Optional
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Float, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from app.core.database import Base


class BoardgamePersonnel(Base):
    """
    جدول واسط چند به چند (Many-to-Many) بین بازی‌ها (Boardgames) و پرسنل/کاربران (Users / Employees)
    برای مشخص کردن پرسنلی که توانایی ارائه و آموزش هر بازی به مشتریان را دارند.
    """
    __tablename__ = "boardgame_personnel"

    id = Column(Integer, primary_key=True, index=True)
    boardgame_id = Column(Integer, ForeignKey("boardgames.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=True, index=True)
    personnel_name = Column(String(100), nullable=True)
    role_note = Column(String(100), nullable=True, default="آموزش‌دهنده (Game Master)")
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("boardgame_id", "user_id", name="uq_boardgame_user_personnel"),
    )

    boardgame = relationship("Boardgame", back_populates="personnel_links")
    user = relationship("User", back_populates="boardgame_links")
    employee = relationship("Employee", back_populates="boardgame_links")


def strip_slot_from_position_label(raw_label: Optional[str]) -> str:
    """حذف بخش «جایگاه X» از متن موقعیت برای ارسال صرفاً «قفسه و طبقه» به گوگل شیت."""
    if not raw_label:
        return ""
    cleaned = re.sub(
        r"\s*(?:←|->|-|–|—|/|\|)?\s*جایگاه\s*[۰-۹0-9]+.*$",
        "",
        str(raw_label),
    ).strip()
    return cleaned


class Boardgame(Base):
    __tablename__ = "boardgames"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    persian_name = Column(String(100), nullable=False, index=True)
    english_name = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    min_players = Column(Integer, default=2, nullable=False)
    max_players = Column(Integer, default=4, nullable=False)
    estimated_play_time = Column(Integer, default=45, nullable=False)  # in minutes
    category = Column(String(50), nullable=False, default="استراتژی")   # استراتژی, دورهمی, خانوادگی, کارتی, معمایی (Genre)
    difficulty = Column(String(30), nullable=False, default="متوسط")    # آسان, متوسط, سخت, بسیار پیچیده
    shelf_position_id = Column(Integer, ForeignKey("shelf_positions.id", ondelete="SET NULL"), nullable=True)
    custom_position_text = Column(String(100), nullable=True)           # متن موقعیت آزاد (در صورت ویرایش مستقیم از گوگل شیت)
    status = Column(String(30), default="Available", nullable=False)   # Available, In Use, Reserved, Maintenance, Missing
    total_copies = Column(Integer, default=1, nullable=False)           # Physical copies in café inventory
    notes = Column(String(500), nullable=True)
    image_url = Column(String(255), nullable=True)
    qr_code_identifier = Column(String(50), unique=True, index=True, nullable=False)

    # Ownership & Authenticity Fields (بخش اول: فیلدهای مالکیت و اصالت)
    owner_name = Column(String(100), nullable=False, default="کافه")
    ownership_type = Column(
        String(30),
        nullable=False,
        default="cafe"
    )  # cafe (کافه), personnel (پرسنل), club_member (عضو باشگاه), external (شخص خارجی)
    is_original = Column(Boolean, nullable=False, default=True)  # Original: بله (True -> yes) / خیر (False -> no)
    personnel_json = Column(Text, nullable=True)                 # JSON snapshot of trainer personnel for backup resilience

    # Usage stats
    times_played = Column(Integer, default=0, nullable=False)         # session count
    total_play_minutes = Column(Float, default=0.0, nullable=False)   # total playtime (minute)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # Relationships
    shelf_position = relationship("ShelfPosition", back_populates="boardgame")
    sessions = relationship("GameSession", back_populates="boardgame")
    reservations = relationship("Reservation", back_populates="boardgame")
    personnel_links = relationship(
        "BoardgamePersonnel",
        back_populates="boardgame",
        cascade="all, delete-orphan",
        passive_deletes=True
    )

    @property
    def estimated_time(self) -> int:
        return self.estimated_play_time or 0

    @estimated_time.setter
    def estimated_time(self, value: int) -> None:
        self.estimated_play_time = value

    @property
    def is_playing(self) -> bool:
        """آیا این بازی هم‌اکنون روی میزی در حال انجام است؟"""
        if (self.status or "").strip().lower() == "in use":
            return True
        for sess in (self.sessions or []):
            if getattr(sess, "status", None) == "active" and getattr(sess, "end_time", None) is None:
                return True
        return False

    @property
    def position_display(self) -> str:
        """مکان قرارگیری کامل بازی در کافه (برای نمایش در داخل نرم‌افزار)"""
        if self.shelf_position and getattr(self.shelf_position, "label", None):
            return self.shelf_position.label
        if self.custom_position_text:
            return self.custom_position_text
        return "نامشخص"

    @property
    def sheet_position_display(self) -> str:
        """
        موقعیت بازی برای ارسال به Google Sheets (صرفاً شامل قفسه و طبقه، بدون جایگاه):
        مثال: «قفسه A ← طبقه 2»
        """
        if self.shelf_position:
            shelf_obj = getattr(self.shelf_position, "shelf", None)
            lvl = getattr(self.shelf_position, "level", None)
            if shelf_obj and getattr(shelf_obj, "name", None) and lvl is not None:
                return f"{shelf_obj.name} ← طبقه {lvl}"
            lbl = getattr(self.shelf_position, "label", None)
            if lbl:
                stripped = strip_slot_from_position_label(lbl)
                if stripped:
                    return stripped
        if self.custom_position_text:
            stripped = strip_slot_from_position_label(self.custom_position_text)
            if stripped:
                return stripped
        return "نامشخص"

    @property
    def personnel(self) -> List[Dict[str, Any]]:
        """لیست پرسنل تخصیص‌یافته برای آموزش و ارائه این بازی"""
        result: List[Dict[str, Any]] = []
        for link in (self.personnel_links or []):
            u = link.user
            emp = link.employee
            if u:
                result.append({
                    "id": u.id,
                    "user_id": u.id,
                    "employee_id": emp.id if emp else None,
                    "full_name": u.full_name or u.username,
                    "username": u.username,
                    "role": u.role,
                    "is_active": u.is_active,
                })
            elif emp:
                result.append({
                    "id": emp.user_id or emp.id,
                    "user_id": emp.user_id,
                    "employee_id": emp.id,
                    "full_name": emp.name,
                    "username": emp.username or "",
                    "role": emp.role,
                    "is_active": emp.is_active,
                })
            elif link.personnel_name:
                result.append({
                    "id": link.user_id or link.employee_id or link.id,
                    "user_id": link.user_id,
                    "employee_id": link.employee_id,
                    "full_name": link.personnel_name,
                    "username": "",
                    "role": "staff",
                    "is_active": True,
                })
        if not result and self.personnel_json:
            try:
                parsed = json.loads(self.personnel_json)
                if isinstance(parsed, list):
                    for item in parsed:
                        if isinstance(item, dict) and item.get("full_name"):
                            result.append({
                                "id": int(item.get("id") or item.get("user_id") or item.get("employee_id") or 0),
                                "user_id": item.get("user_id"),
                                "employee_id": item.get("employee_id"),
                                "full_name": str(item.get("full_name")),
                                "username": str(item.get("username") or ""),
                                "role": str(item.get("role") or "staff"),
                                "is_active": bool(item.get("is_active", True)),
                            })
            except Exception:
                pass
        return result

    @property
    def personnel_ids(self) -> List[int]:
        ids: List[int] = []
        for link in (self.personnel_links or []):
            pid = link.user_id or link.employee_id
            if pid and pid not in ids:
                ids.append(pid)
        if not ids and self.personnel_json:
            try:
                parsed = json.loads(self.personnel_json)
                if isinstance(parsed, list):
                    for item in parsed:
                        if isinstance(item, dict):
                            pid = item.get("user_id") or item.get("id") or item.get("employee_id")
                            if pid and int(pid) not in ids:
                                ids.append(int(pid))
                        elif isinstance(item, int) and item not in ids:
                            ids.append(item)
            except Exception:
                pass
        return ids

    def to_google_sheet_row(self) -> List[Any]:
        """
        نگاشت دقیق به ردیف Google Sheets طبق فرمت ۹ ستونی درخواستی:
        Number(int), Name(string), Original(yes/no), Owener(string), Position(string - فقط قفسه و طبقه),
        Genre(string), total playtime(minute), session count(int), is playing(yes/no)
        """
        return [
            int(self.id),
            str(self.persian_name or self.name or ""),
            "yes" if bool(self.is_original) else "no",
            str(self.owner_name or "کافه"),
            str(self.sheet_position_display),
            str(self.category or "استراتژی"),
            int(round(float(self.total_play_minutes or 0.0))),
            int(self.times_played or 0),
            "yes" if self.is_playing else "no",
        ]


class GoogleSheetsSyncQueue(Base):
    """
    صف پایدار (Persistent Retry Queue) برای مدیریت خطاهای شبکه، قطعی اینترنت و Rate Limit گوگل شیت.
    در صورت بروز خطا در ارسال به Google Sheets، درخواست در این جدول ذخیره می‌شود تا بدون اختلال در سیستم اصلی،
    در پس‌زمینه مجدداً ارسال گردد.
    """
    __tablename__ = "google_sheets_sync_queue"

    id = Column(Integer, primary_key=True, index=True)
    boardgame_id = Column(Integer, ForeignKey("boardgames.id", ondelete="CASCADE"), nullable=True, index=True)
    operation = Column(String(30), nullable=False, default="UPSERT_ROW")  # UPSERT_ROW, DELETE_ROW, FULL_SYNC
    payload_json = Column(Text, nullable=False)  # JSON snapshot of row data
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending, processing, failed, completed
    retry_count = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    next_retry_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
