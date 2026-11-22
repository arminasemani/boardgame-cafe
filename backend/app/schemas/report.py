from typing import List, Dict, Any, Optional
from pydantic import BaseModel

class DashboardStats(BaseModel):
    active_tables_count: int
    available_tables_count: int
    total_tables_count: int
    active_game_sessions_count: int
    today_visits_count: int
    today_club_members_count: int = 0
    today_guests_count: int = 0
    today_revenue: float
    today_cafe_sales: float = 0.0
    today_game_sales: float = 0.0
    boardgame_team_share: float = 0.0
    boardgame_team_cafe_share_rate: float = 0.15
    boardgame_team_game_share_rate: float = 0.80
    today_non_boardgame_cafe_sales: float = 0.0
    non_boardgame_tables_count: int = 0
    active_reservations_count: int
    on_duty_employees_count: int

class CustomerReports(BaseModel):
    total_customers: int
    total_club_members: int = 0
    total_guests: int = 0
    new_customers_30d: int
    returning_customers_count: int
    membership_distribution: List[Dict[str, Any]]

class BoardgameReports(BaseModel):
    top_played_games: List[Dict[str, Any]]
    total_sessions: int
    total_play_hours: float
    currently_in_use: int

class TableReports(BaseModel):
    overall_utilization_percentage: float
    sessions_per_table: List[Dict[str, Any]]
    average_session_duration_minutes: float

class EmployeeReports(BaseModel):
    employee_hours: List[Dict[str, Any]]
    active_on_duty: List[Dict[str, Any]]

class FinancialReports(BaseModel):
    daily_revenue_last_7_days: List[Dict[str, Any]]
    daily_revenue_last_30_days: List[Dict[str, Any]] = []
    daily_revenue: List[Dict[str, Any]] = []
    selected_days: int = 7
    monthly_revenue_last_6_months: List[Dict[str, Any]]
    monthly_revenue_jalali: List[Dict[str, Any]] = []
    selected_jalali_year: Optional[int] = None
    available_jalali_years: List[int] = []
    revenue_by_category: List[Dict[str, Any]]
    average_spend_per_customer: float


class PopularCafeReports(BaseModel):
    top_selling_items: List[Dict[str, Any]]
    total_items_sold: float = 0.0
    total_cafe_revenue: float = 0.0
    total_distinct_items: int = 0
    top_categories: List[Dict[str, Any]] = []
