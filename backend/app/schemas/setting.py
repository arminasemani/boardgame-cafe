from typing import Optional
from pydantic import BaseModel

class SettingsOut(BaseModel):
    cafe_name: str = "کافه بردگیم"
    game_service_hourly_price_per_person: float = 80000.0
    billing_interval_minutes: int = 30
    points_award_rate: float = 1.0
    hourly_rate_per_person: float = 80000.0
    rounding_minutes: int = 30
    boardgame_team_cafe_share_rate: float = 0.15
    boardgame_team_game_share_rate: float = 0.80
    max_billable_hours_per_person: Optional[float] = None
    max_game_service_hours: Optional[float] = None

    class Config:
        from_attributes = True

class SettingsUpdate(BaseModel):
    cafe_name: Optional[str] = None
    game_service_hourly_price_per_person: Optional[float] = None
    billing_interval_minutes: Optional[int] = None
    points_award_rate: Optional[float] = None
    hourly_rate_per_person: Optional[float] = None
    rounding_minutes: Optional[int] = None
    boardgame_team_cafe_share_rate: Optional[float] = None
    boardgame_team_game_share_rate: Optional[float] = None
    max_billable_hours_per_person: Optional[float] = None
    max_game_service_hours: Optional[float] = None
