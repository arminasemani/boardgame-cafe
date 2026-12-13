from typing import Optional, List, Literal, Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from app.schemas.shelf import ShelfPositionOut


class BoardgamePersonnelOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    employee_id: Optional[int] = None
    full_name: str
    username: Optional[str] = ""
    role: Optional[str] = "staff"
    is_active: bool = True

    model_config = ConfigDict(from_attributes=True)


class BoardgameBase(BaseModel):
    name: str = Field(..., max_length=100)
    persian_name: str = Field(..., max_length=100)
    english_name: Optional[str] = None
    description: Optional[str] = None
    min_players: int = Field(default=2, ge=1)
    max_players: int = Field(default=4, ge=1)
    estimated_play_time: int = Field(default=45, ge=5)  # minutes
    category: str = "استراتژی"
    difficulty: str = "متوسط"
    shelf_position_id: Optional[int] = None
    custom_position_text: Optional[str] = None
    status: str = "Available"
    total_copies: int = Field(default=1, ge=1)
    notes: Optional[str] = None
    image_url: Optional[str] = None
    qr_code_identifier: Optional[str] = None

    # بخش اول: فیلدهای مالکیت و اصالت بازی
    owner_name: str = Field(default="کافه", max_length=100, description="نام مالک / صاحب بازی")
    ownership_type: Literal["cafe", "personnel", "club_member", "external"] = Field(
        default="cafe",
        description="نوع مالکیت: cafe (کافه)، personnel (پرسنل)، club_member (عضو باشگاه)، external (شخص خارجی)"
    )
    is_original: bool = Field(default=True, description="وضعیت اصالت بازی (Original: بله/خیر)")

    @field_validator("max_players")
    @classmethod
    def validate_players(cls, v, info: ValidationInfo):
        min_players = info.data.get("min_players")
        if min_players is not None and v < min_players:
            raise ValueError("حداکثر بازیکنان نمی‌تواند کمتر از حداقل باشد")
        return v


class BoardgameCreate(BoardgameBase):
    personnel_ids: Optional[List[int]] = Field(
        default=[],
        description="لیست شناسه‌های پرسنل/کاربران مجاز برای ارائه و آموزش بازی (Many-to-Many)"
    )


class BoardgameUpdate(BaseModel):
    name: Optional[str] = None
    persian_name: Optional[str] = None
    english_name: Optional[str] = None
    description: Optional[str] = None
    min_players: Optional[int] = Field(None, ge=1)
    max_players: Optional[int] = Field(None, ge=1)
    estimated_play_time: Optional[int] = Field(None, ge=5)
    category: Optional[str] = None
    difficulty: Optional[str] = None
    shelf_position_id: Optional[int] = None
    custom_position_text: Optional[str] = None
    status: Optional[str] = None
    total_copies: Optional[int] = Field(None, ge=1)
    notes: Optional[str] = None
    image_url: Optional[str] = None
    qr_code_identifier: Optional[str] = None

    # فیلدهای مالکیت، اصالت و پرسنل
    owner_name: Optional[str] = None
    ownership_type: Optional[Literal["cafe", "personnel", "club_member", "external"]] = None
    is_original: Optional[bool] = None
    personnel_ids: Optional[List[int]] = None


class BoardgameOut(BoardgameBase):
    id: int
    estimated_time: Optional[int] = None
    qr_code_identifier: str
    qr_svg: Optional[str] = None
    times_played: int
    total_play_minutes: float
    is_playing: bool = False
    position_display: Optional[str] = None
    shelf_position: Optional[ShelfPositionOut] = None
    personnel: List[BoardgamePersonnelOut] = []
    personnel_ids: List[int] = []
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class StaffProficiencyOut(BaseModel):
    staff_id: int
    full_name: str
    teachable_count: int
    total_games: int
    proficiency_percent: float


class BoardgameDetailOut(BoardgameOut):
    current_active_session_id: Optional[int] = None
    qr_svg: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class GoogleSheetsConfigUpdate(BaseModel):
    spreadsheet_url: Optional[str] = None
    sheet_name: Optional[str] = "Sheet1"
    sync_enabled: Optional[bool] = True
    sync_interval_seconds: Optional[int] = Field(default=60, ge=10, le=3600)
    credentials_json: Optional[str] = None


class GoogleSheetsSyncStatusOut(BaseModel):
    sync_enabled: bool
    spreadsheet_url: str
    spreadsheet_id: str
    sheet_name: str
    sync_interval_seconds: int
    has_credentials: bool
    service_account_email: Optional[str] = None
    pending_queue_count: int = 0
    failed_queue_count: int = 0
    last_push_at: Optional[str] = None
    last_pull_at: Optional[str] = None
    last_error: Optional[str] = None
    headers: List[str] = [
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
