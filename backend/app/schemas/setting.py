from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

class SettingsOut(BaseModel):
    cafe_name: str = "کافه بردگیم"
    game_service_hourly_price_per_person: float = 80000.0
    member_hourly_rate: float = 80000.0
    non_member_hourly_rate: float = 80000.0
    membership_discount_percent: float = 0.0
    billing_interval_minutes: int = 30
    billing_grace_period_minutes: int = 0
    grace_period_minutes: int = 0
    points_award_rate: float = 1.0
    hourly_rate_per_person: float = 80000.0
    rounding_minutes: int = 30
    boardgame_team_cafe_share_rate: float = 0.15
    boardgame_team_game_share_rate: float = 0.80
    max_billable_hours_per_person: Optional[float] = None
    max_game_service_hours: Optional[float] = None

    # Tax Configuration
    tax_enabled: bool = False
    tax_percent: float = 0.0
    tax_rate: float = 0.0
    tax_label: str = "مالیات ارزش افزوده"

    # Default Invoice Printer Configuration
    default_invoice_printer_id: Optional[int] = None

    # Normal Cafe Mode (حالت کافه نرمال)
    normal_cafe_mode: bool = False

    # Currency display unit (واحد پول نمایشی: تومان/ریال) — DB always stores Toman
    currency_mode: str = "toman"

    # Google Sheets Real-Time Sync Configuration
    google_sheets_url: Optional[str] = ""
    google_sheets_sheet_name: Optional[str] = "Sheet1"
    google_sheets_sync_enabled: bool = False
    google_sheets_sync_interval_seconds: int = 60

    model_config = ConfigDict(from_attributes=True)

class SettingsUpdate(BaseModel):
    cafe_name: Optional[str] = None
    game_service_hourly_price_per_person: Optional[float] = Field(None, ge=0.0, le=100000000.0)
    member_hourly_rate: Optional[float] = Field(None, ge=0.0, le=100000000.0)
    non_member_hourly_rate: Optional[float] = Field(None, ge=0.0, le=100000000.0)
    membership_discount_percent: Optional[float] = Field(None, ge=0.0, le=100.0)
    billing_interval_minutes: Optional[int] = Field(None, ge=1, le=1440)
    billing_grace_period_minutes: Optional[int] = Field(None, ge=0, le=1440)
    grace_period_minutes: Optional[int] = Field(None, ge=0, le=1440)
    points_award_rate: Optional[float] = Field(None, ge=0.0, le=1000.0)
    hourly_rate_per_person: Optional[float] = Field(None, ge=0.0, le=100000000.0)
    rounding_minutes: Optional[int] = Field(None, ge=1, le=1440)
    boardgame_team_cafe_share_rate: Optional[float] = Field(None, ge=0.0, le=1.0)
    boardgame_team_game_share_rate: Optional[float] = Field(None, ge=0.0, le=1.0)
    max_billable_hours_per_person: Optional[float] = Field(None, ge=0.0, le=168.0)
    max_game_service_hours: Optional[float] = Field(None, ge=0.0, le=168.0)

    # Tax Configuration
    tax_enabled: Optional[bool] = None
    tax_percent: Optional[float] = Field(None, ge=0.0, le=100.0)
    tax_rate: Optional[float] = Field(None, ge=0.0, le=100.0)
    tax_label: Optional[str] = None

    # Default Invoice Printer Configuration
    default_invoice_printer_id: Optional[int] = None

    # Normal Cafe Mode (حالت کافه نرمال)
    normal_cafe_mode: Optional[bool] = None

    # Currency display unit (واحد پول نمایشی: تومان/ریال)
    currency_mode: Optional[str] = None

    # Google Sheets Real-Time Sync Configuration
    google_sheets_url: Optional[str] = None
    google_sheets_sheet_name: Optional[str] = None
    google_sheets_sync_enabled: Optional[bool] = None
    google_sheets_sync_interval_seconds: Optional[int] = Field(None, ge=10, le=3600)
    google_sheets_credentials_json: Optional[str] = None

    @field_validator("cafe_name")
    @classmethod
    def validate_cafe_name(cls, v):
        if v is not None and not v.strip():
            raise ValueError("نام کافه نمی‌تواند خالی باشد")
        return v.strip() if v is not None else v
