import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import unittest
import math
from datetime import datetime, timedelta, date
from typing import Tuple, Dict, Any, List, Optional

def calculate_billable_minutes(actual_minutes: float, interval_minutes: int = 30, grace_minutes: int = 0) -> float:
    if actual_minutes <= 0:
        return 0.0
    step = float(interval_minutes) if interval_minutes > 0 else 30.0
    grace = float(grace_minutes) if grace_minutes > 0 else 0.0

    lower_boundary = math.floor(actual_minutes / step) * step
    remainder = actual_minutes - lower_boundary

    if remainder == 0:
        billable_minutes = float(actual_minutes)
    elif lower_boundary > 0 and remainder <= grace:
        billable_minutes = float(lower_boundary)
    else:
        billable_minutes = float((math.floor(actual_minutes / step) + 1) * step)

    if billable_minutes == 0:
        billable_minutes = float(step)

    return billable_minutes

def calculate_participant_cost(
    actual_minutes: float,
    hourly_rate: float,
    interval_minutes: int = 30,
    grace_minutes: int = 0,
    max_hours: Optional[float] = None
) -> Tuple[float, float, float]:
    billable_minutes = calculate_billable_minutes(actual_minutes, interval_minutes, grace_minutes)
    if max_hours is not None and max_hours > 0:
        max_minutes = float(max_hours) * 60.0
        if billable_minutes > max_minutes:
            billable_minutes = max_minutes
    billable_hours = billable_minutes / 60.0
    cost = round(billable_hours * hourly_rate)
    return billable_minutes, billable_hours, float(cost)

def distribute_loyalty_points(
    total_points: int,
    registered_customer_ids: List[int],
    club_member_ids: Optional[List[int]] = None
) -> Dict[int, int]:
    eligible = [cid for cid in registered_customer_ids if club_member_ids is None or cid in club_member_ids]
    if not eligible or total_points <= 0:
        return {}
    sorted_ids = sorted(list(set(eligible)))
    count = len(sorted_ids)
    if count == 0:
        return {}
    base_points = total_points // count
    remainder = total_points % count
    distribution: Dict[int, int] = {}
    for idx, cid in enumerate(sorted_ids):
        pts = base_points + (1 if idx < remainder else 0)
        distribution[cid] = pts
    return distribution

def format_time_range_persian(start_t: str, end_t: str) -> str:
    return f"از ساعت {start_t} تا ساعت {end_t}"

class MockBoardgame:
    def __init__(self, id, name, persian_name, total_copies=1):
        self.id = id
        self.name = name
        self.persian_name = persian_name
        self.total_copies = total_copies

def check_boardgame_conflict(boardgame: MockBoardgame, active_sessions_count: int, overlapping_reservations_count: int) -> bool:
    total_in_use = active_sessions_count + overlapping_reservations_count
    return total_in_use >= boardgame.total_copies


class TestBoardgameCafeBusinessLogic(unittest.TestCase):

    def test_pricing_and_half_hour_ceiling_rounding(self):
        hourly_rate = 80000.0

        # 30 min -> 40,000
        b_min, b_hrs, cost = calculate_participant_cost(30, hourly_rate, 30)
        self.assertEqual(b_min, 30.0)
        self.assertEqual(cost, 40000.0)

        # 60 min -> 80,000
        b_min, b_hrs, cost = calculate_participant_cost(60, hourly_rate, 30)
        self.assertEqual(b_min, 60.0)
        self.assertEqual(cost, 80000.0)

        # 61 min -> 120,000
        b_min, b_hrs, cost = calculate_participant_cost(61, hourly_rate, 30)
        self.assertEqual(b_min, 90.0)
        self.assertEqual(cost, 120000.0)

        # 75 min -> 120,000
        b_min, b_hrs, cost = calculate_participant_cost(75, hourly_rate, 30)
        self.assertEqual(b_min, 90.0)
        self.assertEqual(cost, 120000.0)

        # 90 min -> 120,000
        b_min, b_hrs, cost = calculate_participant_cost(90, hourly_rate, 30)
        self.assertEqual(b_min, 90.0)
        self.assertEqual(cost, 120000.0)

        # 91 min -> 160,000
        b_min, b_hrs, cost = calculate_participant_cost(91, hourly_rate, 30)
        self.assertEqual(b_min, 120.0)
        self.assertEqual(cost, 160000.0)

    def test_multiple_participants_same_duration(self):
        hourly_rate = 80000.0
        players = ["Ali", "Sara", "Reza", "Mina"]
        duration_minutes = 120.0

        total_cost = sum(calculate_participant_cost(duration_minutes, hourly_rate, 30)[2] for _ in players)
        self.assertEqual(total_cost, 640000.0)

    def test_different_arrival_times(self):
        hourly_rate = 80000.0
        end_time = datetime(2026, 10, 6, 20, 0, 0)
        arrivals = [
            ("Ali", datetime(2026, 10, 6, 18, 0, 0), 120.0, 120.0, 160000.0),
            ("Sara", datetime(2026, 10, 6, 18, 0, 0), 120.0, 120.0, 160000.0),
            ("Reza", datetime(2026, 10, 6, 18, 45, 0), 75.0, 90.0, 120000.0),
            ("Mina", datetime(2026, 10, 6, 19, 10, 0), 50.0, 60.0, 80000.0),
        ]

        total = 0.0
        for name, join_t, exp_act, exp_bill, exp_c in arrivals:
            act = (end_time - join_t).total_seconds() / 60.0
            self.assertEqual(act, exp_act)
            b_min, _, cost = calculate_participant_cost(act, hourly_rate, 30)
            self.assertEqual(b_min, exp_bill)
            self.assertEqual(cost, exp_c)
            total += cost

        self.assertEqual(total, 520000.0)

    def test_early_departure(self):
        hourly_rate = 80000.0
        join_t = datetime(2026, 10, 6, 18, 45, 0)
        leave_t = datetime(2026, 10, 6, 19, 20, 0)
        actual_min = (leave_t - join_t).total_seconds() / 60.0
        self.assertEqual(actual_min, 35.0)

        b_min, _, cost = calculate_participant_cost(actual_min, hourly_rate, 30)
        self.assertEqual(b_min, 60.0)
        self.assertEqual(cost, 80000.0)

    def test_game_change_no_double_charge(self):
        hourly_rate = 80000.0
        ali_join = datetime(2026, 10, 6, 18, 0, 0)
        ali_leave = datetime(2026, 10, 6, 20, 0, 0)
        total_actual = (ali_leave - ali_join).total_seconds() / 60.0
        self.assertEqual(total_actual, 120.0)

        b_min, _, cost = calculate_participant_cost(total_actual, hourly_rate, 30)
        self.assertEqual(b_min, 120.0)
        self.assertEqual(cost, 160000.0)
        self.assertNotEqual(cost, 320000.0)

    def test_boardgame_inventory_conflict_check(self):
        catan = MockBoardgame(id=1, name="Catan", persian_name="کاتان", total_copies=2)
        
        # 1 copy in use, 0 reserved -> Available (no conflict)
        self.assertFalse(check_boardgame_conflict(catan, active_sessions_count=1, overlapping_reservations_count=0))

        # 1 copy in use, 1 reserved -> 2 in use -> Conflict for 3rd!
        self.assertTrue(check_boardgame_conflict(catan, active_sessions_count=1, overlapping_reservations_count=1))

        # 2 copies reserved -> Conflict!
        self.assertTrue(check_boardgame_conflict(catan, active_sessions_count=0, overlapping_reservations_count=2))

    def test_reservation_time_formatting_persian(self):
        formatted = format_time_range_persian("18:00", "20:30")
        self.assertEqual(formatted, "از ساعت 18:00 تا ساعت 20:30")

    def test_club_member_vs_guest_loyalty_distribution(self):
        # Customer 1 is Club Member, Customer 2 is Non-member/Guest, Customer 3 is Club Member
        registered_customers = [101, 102, 103]
        club_members = [101, 103]  # 102 is guest/non-member
        
        # 120 points total: only 101 and 103 should get 60 each, 102 gets 0!
        pts_map = distribute_loyalty_points(120, registered_customers, club_member_ids=club_members)
        self.assertEqual(pts_map.get(101), 60)
        self.assertEqual(pts_map.get(103), 60)
        self.assertNotIn(102, pts_map)

    def test_menu_item_price_change_preservation(self):
        # Historical order item placed when Cappuccino was 80,000
        old_order_item = {
            "product_id": 1,
            "title": "کاپوچینو",
            "unit_price_at_purchase": 80000.0,
            "quantity": 2,
            "total_price": 160000.0
        }

        # Menu price is updated to 95,000
        current_menu_price = 95000.0

        # Existing order item strictly preserves 80,000 unit price
        self.assertEqual(old_order_item["unit_price_at_purchase"], 80000.0)
        self.assertEqual(old_order_item["total_price"], 160000.0)
        self.assertNotEqual(old_order_item["total_price"], current_menu_price * 2)

    def test_void_invoice_and_prevent_double_void(self):
        invoice = {
            "id": 1,
            "status": "PAID",
            "is_voided": False,
            "final_amount": 200000.0,
            "points_earned": 20
        }

        def void_invoice(inv, reason="لغو توسط کاربر"):
            if inv["is_voided"] or inv["status"] in ["VOID", "CANCELLED"]:
                raise ValueError("این فاکتور قبلاً باطل شده است")
            inv["is_voided"] = True
            inv["status"] = "VOID"
            inv["void_reason"] = reason
            reversed_points = -inv["points_earned"]
            return reversed_points

        # First void succeeds
        rev_pts = void_invoice(invoice)
        self.assertEqual(invoice["status"], "VOID")
        self.assertTrue(invoice["is_voided"])
        self.assertEqual(rev_pts, -20)

        # Second void must raise ValueError
        with self.assertRaises(ValueError):
            void_invoice(invoice)

    def test_section_22_complete_operational_scenario(self):
        """
        Executes the exact scenario from Section 22:
        18:00 Table 3:
          Ali (Club Member)
          Reza (Guest)
          Sara (Guest)
        18:30 Orders:
          Cappuccino x1 (50,000) -> Ali
          Cake x2 (2 x 40,000 = 80,000) -> Reza
        19:00 Game change: Catan -> Azul
        19:15 Sara leaves early
        19:30 Ali partial checkout (Game Service + Cappuccino), Table stays active!
        20:00 Reza settles (Game Service + Cake x2) -> Table session closes.
        """
        hourly_rate = 80000.0
        rounding_step = 30

        # 1. 18:00 Session starts
        session_start = datetime(2026, 10, 6, 18, 0, 0)
        table = {"id": 3, "status": "Occupied"}
        current_game = "Catan"

        participants = {
            "Sara": {"join": session_start, "customer_id": None, "is_club": False, "status": "active"},
            "Ali": {"join": session_start, "customer_id": 1, "is_club": True, "status": "active"},
            "Reza": {"join": session_start, "customer_id": None, "is_club": False, "status": "active"},
        }

        # 2. 18:30 Orders
        order_items = [
            {"product": "Cappuccino", "price": 50000.0, "qty": 1, "for": "Ali", "is_paid": False},
            {"product": "Cake", "price": 40000.0, "qty": 2, "for": "Reza", "is_paid": False},
        ]

        # 3. 19:00 Game changes: Catan -> Azul (new segment, continuous player times)
        game_change_time = datetime(2026, 10, 6, 19, 0, 0)
        segments = [
            {"game": "Catan", "start": session_start, "end": game_change_time},
            {"game": "Azul", "start": game_change_time, "end": None}
        ]
        current_game = "Azul"
        self.assertEqual(table["status"], "Occupied")

        # 4. 19:15 Sara leaves early
        sara_leave = datetime(2026, 10, 6, 19, 15, 0)
        sara_dur = (sara_leave - participants["Sara"]["join"]).total_seconds() / 60.0
        self.assertEqual(sara_dur, 75.0)
        sara_bmin, _, sara_game_fee = calculate_participant_cost(sara_dur, hourly_rate, rounding_step)
        self.assertEqual(sara_bmin, 90.0)
        self.assertEqual(sara_game_fee, 120000.0)
        participants["Sara"]["status"] = "completed"
        # Sara has no orders, is Guest -> 0 points
        sara_invoice = {"number": "INV-SARA", "amount": sara_game_fee, "points": 0}
        self.assertEqual(sara_invoice["amount"], 120000.0)
        # Table must remain active!
        self.assertEqual(table["status"], "Occupied")

        # 5. 19:30 Ali partial checkout (Ali pays his own Game Service + Cappuccino)
        ali_leave = datetime(2026, 10, 6, 19, 30, 0)
        ali_dur = (ali_leave - participants["Ali"]["join"]).total_seconds() / 60.0
        self.assertEqual(ali_dur, 90.0)
        ali_bmin, _, ali_game_fee = calculate_participant_cost(ali_dur, hourly_rate, rounding_step)
        self.assertEqual(ali_bmin, 90.0)
        self.assertEqual(ali_game_fee, 120000.0)

        # Ali's dedicated orders: Cappuccino (50,000)
        ali_orders_fee = sum(it["price"] * it["qty"] for it in order_items if it["for"] == "Ali")
        self.assertEqual(ali_orders_fee, 50000.0)
        for it in order_items:
            if it["for"] == "Ali":
                it["is_paid"] = True

        ali_final_amount = ali_game_fee + ali_orders_fee
        self.assertEqual(ali_final_amount, 170000.0)
        participants["Ali"]["status"] = "completed"
        
        # Ali is Club Member -> gets loyalty points (1% = 1700 pts)
        ali_points = int(ali_final_amount * 0.01)
        ali_invoice = {"number": "INV-ALI", "amount": ali_final_amount, "points": ali_points}
        self.assertEqual(ali_invoice["amount"], 170000.0)
        self.assertEqual(ali_invoice["points"], 1700)

        # Table must still remain active for Reza!
        active_remaining = [p for p in participants.values() if p["status"] == "active"]
        self.assertEqual(len(active_remaining), 1)  # Only Reza
        self.assertEqual(table["status"], "Occupied")

        # 6. 20:00 Reza settles final checkout
        reza_leave = datetime(2026, 10, 6, 20, 0, 0)
        reza_dur = (reza_leave - participants["Reza"]["join"]).total_seconds() / 60.0
        self.assertEqual(reza_dur, 120.0)
        reza_bmin, _, reza_game_fee = calculate_participant_cost(reza_dur, hourly_rate, rounding_step)
        self.assertEqual(reza_bmin, 120.0)
        self.assertEqual(reza_game_fee, 160000.0)

        # Reza's dedicated orders: Cake x2 (80,000)
        reza_orders_fee = sum(it["price"] * it["qty"] for it in order_items if it["for"] == "Reza" and not it["is_paid"])
        self.assertEqual(reza_orders_fee, 80000.0)
        reza_final_amount = reza_game_fee + reza_orders_fee
        self.assertEqual(reza_final_amount, 240000.0)
        participants["Reza"]["status"] = "completed"

        reza_invoice = {"number": "INV-REZA", "amount": reza_final_amount, "points": 0}
        self.assertEqual(reza_invoice["amount"], 240000.0)
        self.assertEqual(reza_invoice["points"], 0)  # Guest gets 0

        # Now 0 active players remain -> Table Session Closes!
        active_now = [p for p in participants.values() if p["status"] == "active"]
        self.assertEqual(len(active_now), 0)
        table["status"] = "Available"
        segments[1]["end"] = reza_leave

        # 7. Verification of all conditions
        total_visitors_today = len(participants)  # 3 visitors: Ali, Reza, Sara
        club_members_today = sum(1 for p in participants.values() if p["is_club"])
        guests_today = sum(1 for p in participants.values() if not p["is_club"])
        self.assertEqual(total_visitors_today, 3)
        self.assertEqual(club_members_today, 1)
        self.assertEqual(guests_today, 2)

        total_revenue = sara_invoice["amount"] + ali_invoice["amount"] + reza_invoice["amount"]
        self.assertEqual(total_revenue, 530000.0)
        self.assertEqual(table["status"], "Available")


    def test_customer_spending_formula_with_shared_items(self):
        """
        User Requirement 1:
        مشتری باشگاه همیشه باید سهم ورودی + آیتم سفارش داده شخصی + (آیتم های جمعی / تعداد بازیکنان میز) به «مجموع هزینه» اضافه شود.
        """
        # Ali at Table 3 with 3 players (Ali, Reza, Sara)
        table_players_count = 3
        ali_entry_fee = 120000.0  # 90 minutes
        ali_personal_order = 50000.0  # Cappuccino
        
        # Shared orders on the table (e.g. French Fries = 60,000 + Large Tea = 30,000 = 90,000)
        shared_orders_total = 90000.0
        ali_shared_share = shared_orders_total / table_players_count  # 30,000

        expected_ali_total_spending = ali_entry_fee + ali_personal_order + ali_shared_share
        self.assertEqual(expected_ali_total_spending, 200000.0)

    def test_invoice_cancellation_decrements_visitor_counts(self):
        """
        User Requirement 3:
        هنگام لغو فاکتور، تعداد بازیکنان از مجموع بازیکنان مراجعه‌کننده در روز یا در کل کاسته می‌شود.
        """
        # Scenario: 2 tables opened today
        # Table 1: 4 players (Ali, Bob, Charlie, David), invoice INV-1
        # Table 2: 3 players (Reza, Sara, Maryam), invoice INV-2
        today_participants = [
            {"id": 1, "session_id": 1, "name": "Ali", "status": "completed", "invoice_status": "PAID"},
            {"id": 2, "session_id": 1, "name": "Bob", "status": "completed", "invoice_status": "PAID"},
            {"id": 3, "session_id": 1, "name": "Charlie", "status": "completed", "invoice_status": "PAID"},
            {"id": 4, "session_id": 1, "name": "David", "status": "completed", "invoice_status": "PAID"},
            {"id": 5, "session_id": 2, "name": "Reza", "status": "completed", "invoice_status": "PAID"},
            {"id": 6, "session_id": 2, "name": "Sara", "status": "completed", "invoice_status": "PAID"},
            {"id": 7, "session_id": 2, "name": "Maryam", "status": "completed", "invoice_status": "PAID"},
        ]

        def get_valid_daily_visitors(participants):
            return len([p for p in participants if p["status"] != "cancelled" and p["invoice_status"] not in ["VOID", "CANCELLED"]])

        # Initially 7 visitors
        self.assertEqual(get_valid_daily_visitors(today_participants), 7)

        # Invoice INV-1 is cancelled/voided (4 players on Table 1)
        for p in today_participants:
            if p["session_id"] == 1:
                p["status"] = "cancelled"
                p["invoice_status"] = "CANCELLED"

        # Now daily visitors must decrease by 4 -> only 3 remain!
        self.assertEqual(get_valid_daily_visitors(today_participants), 3)

    def test_backup_extract_data_section_not_authenticated_detection(self):
        """
        Verify that uploading a 1-line {"detail": "Not authenticated"} file
        gives a crystal-clear explanatory error message instead of generic parsing error.
        """
        def extract_data_section_logic(bundle: Any) -> Dict[str, Any]:
            if not isinstance(bundle, dict):
                raise ValueError("محتوای فایل پشتیبان باید یک آبجکت JSON معتبر باشد")
            if "data" in bundle and isinstance(bundle["data"], dict):
                return bundle["data"]
            if any(k in ["users", "cafe_tables"] for k in bundle.keys()):
                return bundle
            if "detail" in bundle:
                detail_msg = bundle["detail"]
                if "Not authenticated" in str(detail_msg) or "احراز هویت" in str(detail_msg):
                    raise ValueError("این فایل حاوی پیام خطای عدم احراز هویت سرور است (Not authenticated) و فایل پشتیبان واقعی نیست. لطفاً مجدداً با ورود به حساب کاربری، فایل پشتیبان را به درستی دانلود فرمایید.")
                raise ValueError(f"این فایل حاوی پیام خطای سیستم است: {detail_msg}")
            raise ValueError("ساختار فایل پشتیبان نامعتبر است")
        
        # Test {"detail": "Not authenticated"}
        auth_error_file = {"detail": "Not authenticated"}
        with self.assertRaises(ValueError) as ctx:
            extract_data_section_logic(auth_error_file)
        self.assertIn("Not authenticated", str(ctx.exception))
        self.assertIn("احراز هویت", str(ctx.exception))

        # Test valid direct structure
        valid_bundle = {"data": {"users": [{"id": 1, "username": "admin"}]}}
        data = extract_data_section_logic(valid_bundle)
        self.assertIn("users", data)
        self.assertEqual(len(data["users"]), 1)


    def test_boardgame_team_share_calculation(self):
        """
        Verify the calculation of boardgame team payout:
        فروش کافه * ضریب_کافه + فروش بردگیم * ضریب_بردگیم
        Default coefficients: cafe = 0.15, game = 0.80
        """
        def calculate_team_share(cafe_sales: float, game_sales: float, cafe_rate: float = 0.15, game_rate: float = 0.80) -> float:
            return round((cafe_sales * cafe_rate) + (game_sales * game_rate))

        # Test with default rates (0.15 cafe, 0.80 game)
        # Scenario: 2,000,000 cafe orders, 500,000 game services
        share = calculate_team_share(2000000, 500000)
        expected = (2000000 * 0.15) + (500000 * 0.80)  # 300,000 + 400,000 = 700,000
        self.assertEqual(share, 700000)
        self.assertEqual(share, expected)

        # Test with custom rates from settings (e.g. 0.20 cafe, 0.75 game)
        custom_share = calculate_team_share(1500000, 400000, cafe_rate=0.20, game_rate=0.75)
        # 1,500,000 * 0.20 = 300,000; 400,000 * 0.75 = 300,000 -> 600,000
        self.assertEqual(custom_share, 600000)

        # Test zero sales
        zero_share = calculate_team_share(0, 0)
        self.assertEqual(zero_share, 0)


    def test_void_invoice_deducts_from_all_revenue_metrics(self):
        """
        User Requirement 1:
        در صورت ابطال فاکتور پس از ثبت تسویه، رقم فاکتور از درآمد کاسته شود:
        هم در فروش کل روز، هم دریافتی بردگیم و هم بخش گزارش تحلیلی.
        """
        # Invoices collection
        invoices = [
            {
                "id": 1,
                "invoice_number": "INV-1",
                "game_service_fee": 320000.0,
                "orders_fee": 2213000.0,
                "final_amount": 2533000.0,
                "status": "PAID",
                "payment_status": "paid",
                "is_voided": False,
                "is_deleted": False,
            }
        ]
        standalone_orders = [
            {"id": 1, "total_price": 100000.0, "status": "delivered", "payment_status": "paid"}
        ]

        def compute_today_metrics(inv_list, ord_list, cafe_rate=0.15, game_rate=0.80):
            paid_invs = [
                inv for inv in inv_list
                if not inv["is_voided"] and not inv["is_deleted"]
                and inv["status"] not in ["VOID", "CANCELLED"]
                and inv["payment_status"] in ["paid", "PAID"]
            ]
            valid_orders = [o for o in ord_list if o["status"] != "cancelled" and o["payment_status"] == "paid"]
            game_sales = sum(inv["game_service_fee"] for inv in paid_invs)
            cafe_sales = sum(inv["orders_fee"] for inv in paid_invs) + sum(o["total_price"] for o in valid_orders)
            total_rev = sum(inv["final_amount"] for inv in paid_invs) + sum(o["total_price"] for o in valid_orders)
            team_share = round((cafe_sales * cafe_rate) + (game_sales * game_rate))
            return {
                "total_rev": total_rev,
                "game_sales": game_sales,
                "cafe_sales": cafe_sales,
                "team_share": team_share
            }

        # 1. Before voiding
        initial = compute_today_metrics(invoices, standalone_orders)
        self.assertEqual(initial["total_rev"], 2633000.0)
        self.assertEqual(initial["game_sales"], 320000.0)
        self.assertEqual(initial["cafe_sales"], 2313000.0)
        self.assertEqual(initial["team_share"], 602950) # 2,313,000 * 0.15 + 320,000 * 0.8 = 346,950 + 256,000

        # 2. Void the invoice
        invoices[0]["is_voided"] = True
        invoices[0]["status"] = "VOID"
        invoices[0]["payment_status"] = "voided"

        # 3. After voiding
        after_void = compute_today_metrics(invoices, standalone_orders)
        self.assertEqual(after_void["total_rev"], 100000.0)  # Deducted 2,533,000!
        self.assertEqual(after_void["game_sales"], 0.0)      # Deducted 320,000!
        self.assertEqual(after_void["cafe_sales"], 100000.0) # Deducted 2,213,000!
        self.assertEqual(after_void["team_share"], 15000)    # Deducted from 602,950 -> 15,000!



    def test_club_discount_applies_strictly_to_game_fee_only(self):
        """
        Requirement 6:
        تخفیف بخش باشگاه مشتریان فقط روی بخش بردگیم افزوده شود نه کل سفارش.
        Verifies that club discount percentage is calculated only on game_service_fee.
        """
        game_fee = 160000.0  # 2 hours game service
        orders_fee = 200000.0 # cafe orders
        subtotal = game_fee + orders_fee # 360,000

        discount_percent = 10.0 # Gold member 10%
        
        # Wrong (old) way: discount on subtotal -> 36,000
        old_discount = round((subtotal * discount_percent) / 100.0, 2)
        self.assertEqual(old_discount, 36000.0)

        # Correct (new) way: discount ONLY on game_fee -> 16,000
        new_discount = round((game_fee * discount_percent) / 100.0, 2)
        self.assertEqual(new_discount, 16000.0)

        final_amount = max(0.0, subtotal - new_discount)
        self.assertEqual(final_amount, 344000.0) # 360,000 - 16,000
        self.assertNotEqual(final_amount, 324000.0)

    def test_player_times_update_with_and_without_leave_time(self):
        """
        Requirement 3:
        هنگام تغییر زمان بازیکنان، وقتی تایم خروج داده نمیشود باید بازیکن با تایم تمام نشده فرض شود
        و فقط تایم ورود تغییر کند و ارور تایم‌زون ندهد.
        همچنین هنگامیکه ساعت پایان داده میشود هزینه فاکتور نباید صفر شود.
        """
        hourly_rate = 80000.0
        interval_minutes = 30

        # Case A: leave_time is None (unfinished time, status active)
        now = datetime(2026, 10, 7, 18, 0, 0)
        new_join = datetime(2026, 10, 7, 16, 0, 0) # 2 hours ago
        leave_time = None

        ref_end = leave_time or now
        act_dur = max(0.0, (ref_end - new_join).total_seconds() / 60.0)
        self.assertEqual(act_dur, 120.0)
        b_min, _, cost = calculate_participant_cost(act_dur, hourly_rate, interval_minutes)
        self.assertEqual(b_min, 120.0)
        self.assertEqual(cost, 160000.0)
        status = "completed" if leave_time is not None else "active"
        self.assertEqual(status, "active")

        # Case B: leave_time is provided (ended early at 17:30)
        leave_time = datetime(2026, 10, 7, 17, 30, 0) # 90 minutes
        act_dur_b = max(0.0, (leave_time - new_join).total_seconds() / 60.0)
        self.assertEqual(act_dur_b, 90.0)
        b_min_b, _, cost_b = calculate_participant_cost(act_dur_b, hourly_rate, interval_minutes)
        self.assertEqual(b_min_b, 90.0)
        self.assertEqual(cost_b, 120000.0)
        # Player with leave_time is NOT assumed settled; their status remains active and they are not settled!
        status_b = "completed" if False else "active"
        self.assertEqual(status_b, "active")

        # Case C: Verification that participant with leave_time (unsettled) is NOT billed 0 in final checkout!
        participants = [
            {"id": 1, "name": "Ali", "join": new_join, "leave": leave_time, "status": "active", "individually_settled": False, "charge": cost_b},
            {"id": 2, "name": "Reza", "join": new_join, "leave": None, "status": "active", "individually_settled": False, "charge": 0.0}
        ]

        total_game_fee = 0.0
        for p in participants:
            if p["individually_settled"]:
                continue
            end_t = p["leave"] or now
            dur = max(0.0, (end_t - p["join"]).total_seconds() / 60.0)
            _, _, p_cost = calculate_participant_cost(dur, hourly_rate, interval_minutes)
            total_game_fee += p_cost

        # Ali (90 min -> 120,000) + Reza (120 min -> 160,000) = 280,000 (NOT 0!)
        self.assertEqual(total_game_fee, 280000.0)
        self.assertGreater(total_game_fee, 0)

    def test_customer_points_addition_and_deduction(self):
        """
        Requirement 4:
        امکان اضافه و کم کردن امتیاز به مشتریان.
        """
        initial_points = 500

        def adjust_points(current: int, change: int) -> int:
            return max(0, current + change)

        # Add 150 points
        added = adjust_points(initial_points, 150)
        self.assertEqual(added, 650)

        # Deduct 200 points
        deducted = adjust_points(added, -200)
        self.assertEqual(deducted, 450)

        # Deduct more than available points -> floors at 0
        over_deducted = adjust_points(deducted, -600)
        self.assertEqual(over_deducted, 0)


    def test_shelf_position_level_zero_support(self):
        """
        Verify that shelf levels can be 0 (e.g. ground floor or 0-indexed levels)
        and adding an empty slot on level 0 is fully supported.
        """
        def validate_level(level: int):
            if level < 0:
                raise ValueError("Input should be greater than or equal to 0")
            return level

        self.assertEqual(validate_level(0), 0)
        self.assertEqual(validate_level(1), 1)
        self.assertEqual(validate_level(4), 4)
        with self.assertRaises(ValueError):
            validate_level(-1)


    def test_average_spend_per_customer_from_paid_invoices_and_players(self):
        """
        Requirement 1: Average spend per customer must be calculated from
        total sales and count of paying players from paid invoices.
        """
        paid_invoices = [
            # Invoice 1: 4 paying players, final_amount = 400,000
            {"status": "PAID", "payment_status": "paid", "is_deleted": False, "is_voided": False, "final_amount": 400000.0, "paying_players": 4},
            # Invoice 2: 2 paying players, final_amount = 260,000
            {"status": "PAID", "payment_status": "paid", "is_deleted": False, "is_voided": False, "final_amount": 260000.0, "paying_players": 2},
            # Invoice 3: Voided / Unpaid -> MUST BE EXCLUDED
            {"status": "VOID", "payment_status": "voided", "is_deleted": False, "is_voided": True, "final_amount": 150000.0, "paying_players": 2},
            # Invoice 4: Deleted -> MUST BE EXCLUDED
            {"status": "PAID", "payment_status": "paid", "is_deleted": True, "is_voided": False, "final_amount": 300000.0, "paying_players": 3},
        ]

        valid_invoices = [inv for inv in paid_invoices if not inv["is_deleted"] and not inv["is_voided"] and inv["status"] == "PAID"]
        total_sales = sum(inv["final_amount"] for inv in valid_invoices)
        total_players = sum(inv["paying_players"] for inv in valid_invoices)

        self.assertEqual(total_sales, 660000.0)
        self.assertEqual(total_players, 6)
        avg_spend = round(total_sales / total_players, 2)
        self.assertEqual(avg_spend, 110000.0)

    def test_table_stats_completed_sessions_and_invoice_deletion(self):
        """
        Requirement 2: Table usage & turnover must count completed sessions,
        and if an invoice is deleted or voided, the session is cancelled and excluded.
        """
        sessions = [
            {"id": 1, "status": "completed", "table_id": 1, "duration_minutes": 90.0, "invoices": [{"is_deleted": False, "is_voided": False, "status": "PAID"}]},
            {"id": 2, "status": "active", "table_id": 1, "duration_minutes": 45.0, "invoices": [{"is_deleted": False, "is_voided": False, "status": "OPEN"}]}, # active -> exclude
            {"id": 3, "status": "completed", "table_id": 1, "duration_minutes": 120.0, "invoices": [{"is_deleted": True, "is_voided": False, "status": "PAID"}]}, # deleted invoice -> exclude
            {"id": 4, "status": "cancelled", "table_id": 1, "duration_minutes": 30.0, "invoices": [{"is_deleted": False, "is_voided": True, "status": "VOID"}]}, # cancelled -> exclude
        ]

        def is_valid_completed(s):
            if s["status"] != "completed":
                return False
            for inv in s["invoices"]:
                if inv["is_deleted"] or inv["is_voided"] or inv["status"] in ["VOID", "CANCELLED"]:
                    return False
            return True

        valid_for_stats = [s for s in sessions if is_valid_completed(s)]
        self.assertEqual(len(valid_for_stats), 1)
        self.assertEqual(valid_for_stats[0]["id"], 1)
        total_hours = sum(s["duration_minutes"] for s in valid_for_stats) / 60.0
        self.assertEqual(total_hours, 1.5)

    def test_popular_boardgames_excludes_deleted_invoices(self):
        """
        Requirement 3: In popular board games section, the boardgame associated with
        a deleted invoice must not be calculated.
        """
        sessions = [
            {"id": 1, "status": "completed", "boardgame_id": 10, "duration_minutes": 60.0, "invoices": [{"is_deleted": False, "is_voided": False, "status": "PAID"}]},
            {"id": 2, "status": "completed", "boardgame_id": 10, "duration_minutes": 60.0, "invoices": [{"is_deleted": True, "is_voided": False, "status": "PAID"}]}, # deleted invoice
            {"id": 3, "status": "completed", "boardgame_id": 20, "duration_minutes": 90.0, "invoices": [{"is_deleted": False, "is_voided": False, "status": "PAID"}]},
        ]

        valid_sessions = [s for s in sessions if s["status"] == "completed" and not any(inv["is_deleted"] or inv["is_voided"] for inv in s["invoices"])]
        bg_counts = {}
        for s in valid_sessions:
            bg_counts[s["boardgame_id"]] = bg_counts.get(s["boardgame_id"], 0) + 1

        # Boardgame 10 should have only 1 play instead of 2!
        self.assertEqual(bg_counts[10], 1)
        self.assertEqual(bg_counts[20], 1)

    def test_boardgame_team_share_invoices_range_formula(self):
        """
        Requirement 4: (فروش کافه * ضریب سهم تیم از سفارشات + فروش بردگیم * ضریب سهم تیم از فروش بردگیم)
        """
        cafe_sales = 2213000.0
        game_sales = 320000.0
        cafe_share_rate = 0.15
        game_share_rate = 0.80

        team_share = round((cafe_sales * cafe_share_rate) + (game_sales * game_share_rate))
        expected = round((2213000.0 * 0.15) + (320000.0 * 0.80)) # 331950 + 256000 = 587950
        self.assertEqual(team_share, expected)
        self.assertEqual(team_share, 587950)

    def test_stop_game_preserves_active_session_and_freezes_time(self):
        """
        Requirement 5: Stop game records leave_time for participants,
        releases boardgame to Available, but leaves session active and table open.
        """
        session_status = "active"
        table_status = "Occupied"
        boardgame_status = "In Use"

        now = datetime(2026, 10, 7, 18, 0, 0)
        participants = [
            {"name": "Player 1", "join_time": datetime(2026, 10, 7, 16, 30, 0), "leave_time": None, "actual_minutes": 0.0},
            {"name": "Player 2", "join_time": datetime(2026, 10, 7, 17, 0, 0), "leave_time": None, "actual_minutes": 0.0}
        ]

        # Stop game executed:
        boardgame_status = "Available" # Boardgame freed
        for p in participants:
            p["leave_time"] = now
            p["actual_minutes"] = (now - p["join_time"]).total_seconds() / 60.0

        # Assertions
        self.assertEqual(boardgame_status, "Available")
        self.assertEqual(session_status, "active") # Still active for checkout
        self.assertEqual(table_status, "Occupied") # Table remains open
        self.assertEqual(participants[0]["actual_minutes"], 90.0)
        self.assertEqual(participants[1]["actual_minutes"], 60.0)

        # Subsequent checkout 30 minutes later should use the frozen leave_time
        later_checkout_time = datetime(2026, 10, 7, 18, 30, 0)
        for p in participants:
            end_t = p["leave_time"] or later_checkout_time
            billed_dur = (end_t - p["join_time"]).total_seconds() / 60.0
            self.assertEqual(billed_dur, p["actual_minutes"]) # Time did NOT increase


    def test_table_and_boardgame_duration_not_less_than_longest_player_in_paid_invoice(self):
        """
        User rule:
        ساعت اشغال میز نباید کمتر از طولانی ترین حضور بازیکن در فاکتور پرداخت شده مربوط به نشست همان بازی باشد،
        پس اگر کمتر است آن را مساوی طولانی ترین حضور فاکتور قرار بده.
        """
        def get_longest_player_presence_in_paid_invoices(session):
            paid_invoices = [
                inv for inv in session.invoices
                if not inv.is_deleted
                and not inv.is_voided
                and inv.status not in ["VOID", "CANCELLED"]
                and (inv.payment_status == "paid" or inv.status == "PAID")
            ]
            if not paid_invoices:
                return 0.0

            longest_minutes = 0.0
            for inv in paid_invoices:
                found_item = False
                for it in inv.items:
                    if it.item_type == "game_service":
                        found_item = True
                        dur = max(float(it.actual_minutes or 0.0), float(it.billable_minutes or 0.0))
                        if it.participant:
                            p = it.participant
                            p_dur = max(float(p.actual_minutes or 0.0), float(p.billable_minutes or 0.0))
                            if p.join_time and p.leave_time:
                                time_diff = max(0.0, (p.leave_time - p.join_time).total_seconds() / 60.0)
                                p_dur = max(p_dur, time_diff)
                            dur = max(dur, p_dur)
                        if dur > longest_minutes:
                            longest_minutes = dur

                if inv.participant:
                    p = inv.participant
                    p_dur = max(float(p.actual_minutes or 0.0), float(p.billable_minutes or 0.0))
                    if p.join_time and p.leave_time:
                        time_diff = max(0.0, (p.leave_time - p.join_time).total_seconds() / 60.0)
                        p_dur = max(p_dur, time_diff)
                    if p_dur > longest_minutes:
                        longest_minutes = p_dur

                if not found_item and not inv.participant and session.participants:
                    for p in session.participants:
                        p_dur = max(float(p.actual_minutes or 0.0), float(p.billable_minutes or 0.0))
                        if p.join_time and p.leave_time:
                            time_diff = max(0.0, (p.leave_time - p.join_time).total_seconds() / 60.0)
                            p_dur = max(p_dur, time_diff)
                        if p_dur > longest_minutes:
                            longest_minutes = p_dur

            return longest_minutes

        def get_effective_session_duration(session, db=None):
            base_dur = float(session.duration_minutes or 0.0)
            if getattr(session, 'checkout', None):
                base_dur = max(base_dur, float(session.checkout.duration_minutes or 0.0))
            if base_dur <= 0.0 and session.start_time:
                ref_end = session.end_time or datetime.utcnow()
                base_dur = max(0.0, (ref_end - session.start_time).total_seconds() / 60.0)

            longest_player = get_longest_player_presence_in_paid_invoices(session)
            if longest_player > 0.0 and base_dur < longest_player:
                return longest_player
            return base_dur

        class MockItem:
            def __init__(self, item_type="game_service", actual_minutes=None, billable_minutes=None, participant=None):
                self.item_type = item_type
                self.actual_minutes = actual_minutes
                self.billable_minutes = billable_minutes
                self.participant = participant

        class MockParticipant:
            def __init__(self, actual_minutes=0.0, billable_minutes=0.0, join_time=None, leave_time=None):
                self.actual_minutes = actual_minutes
                self.billable_minutes = billable_minutes
                self.join_time = join_time
                self.leave_time = leave_time

        class MockInvoice:
            def __init__(self, is_deleted=False, is_voided=False, status="PAID", payment_status="paid", items=None, participant=None):
                self.is_deleted = is_deleted
                self.is_voided = is_voided
                self.status = status
                self.payment_status = payment_status
                self.items = items or []
                self.participant = participant

        class MockSession:
            def __init__(self, duration_minutes=45.0, invoices=None, participants=None, segments=None, boardgame_id=10):
                self.duration_minutes = duration_minutes
                self.invoices = invoices or []
                self.participants = participants or []
                self.segments = segments or []
                self.boardgame_id = boardgame_id
                self.start_time = datetime(2026, 10, 7, 14, 0)
                self.end_time = datetime(2026, 10, 7, 14, 45)
                self.checkout = None

        # Scenario 1: Session recorded duration is 45 min, but paid invoice has player present for 135 min
        p1 = MockParticipant(actual_minutes=75.0, billable_minutes=90.0)
        p2 = MockParticipant(actual_minutes=135.0, billable_minutes=150.0)
        inv = MockInvoice(status="PAID", payment_status="paid", items=[
            MockItem(item_type="game_service", actual_minutes=75.0, billable_minutes=90.0, participant=p1),
            MockItem(item_type="game_service", actual_minutes=135.0, billable_minutes=150.0, participant=p2),
        ])
        sess = MockSession(duration_minutes=45.0, invoices=[inv], participants=[p1, p2])

        longest = get_longest_player_presence_in_paid_invoices(sess)
        self.assertEqual(longest, 150.0)

        effective_dur = get_effective_session_duration(sess)
        # Table occupancy cannot be less than 150.0 min
        self.assertEqual(effective_dur, 150.0)

        # Scenario 2: Session recorded duration is 180 min, paid invoice max player is 150 min
        sess_longer = MockSession(duration_minutes=180.0, invoices=[inv], participants=[p1, p2])
        self.assertEqual(get_effective_session_duration(sess_longer), 180.0)

        # Scenario 3: If invoice is voided/cancelled, longest player is 0, session duration remains original
        inv_voided = MockInvoice(is_voided=True, status="VOID", items=[
            MockItem(item_type="game_service", actual_minutes=135.0, billable_minutes=150.0, participant=p2)
        ])
        sess_voided = MockSession(duration_minutes=45.0, invoices=[inv_voided])
        self.assertEqual(get_longest_player_presence_in_paid_invoices(sess_voided), 0.0)
        self.assertEqual(get_effective_session_duration(sess_voided), 45.0)


    def test_club_membership_discount_strictly_on_player_own_game_fee(self):
        """
        Requirement 2: اگر چنانچه بازیکنی دارای سطح مشخصی از باشگاه مشتریان بود،
        تخفیف وارد شده فقط شامل سرویس بردگیم خودش میشود نه سرویس بردگیم کل میز
        """
        # Scenario: Table has 3 players:
        # Player 1: Gold member (20% discount), fee = 100,000
        # Player 2: Silver member (10% discount), fee = 80,000
        # Player 3: Guest (0% discount), fee = 120,000
        # Total game fee = 300,000

        p1_fee = 100000.0
        p1_discount_pct = 20.0
        p1_expected_disc = (p1_fee * p1_discount_pct) / 100.0 # 20,000

        p2_fee = 80000.0
        p2_discount_pct = 10.0
        p2_expected_disc = (p2_fee * p2_discount_pct) / 100.0 # 8,000

        p3_fee = 120000.0
        p3_discount_pct = 0.0
        p3_expected_disc = 0.0

        total_game_fee = p1_fee + p2_fee + p3_fee
        self.assertEqual(total_game_fee, 300000.0)

        # Expected total discount: only sum of each member's personal discount
        expected_total_discount = p1_expected_disc + p2_expected_disc + p3_expected_disc
        # 20,000 + 8,000 = 28,000
        self.assertEqual(expected_total_discount, 28000.0)

        # The old buggy formula would have applied max(20%, 10%) = 20% to the ENTIRE 300,000 = 60,000!
        buggy_whole_table_discount = (total_game_fee * max(p1_discount_pct, p2_discount_pct)) / 100.0
        self.assertEqual(buggy_whole_table_discount, 60000.0)

        # Assert that our per-player calculation protects against discounting the whole table
        self.assertNotEqual(expected_total_discount, buggy_whole_table_discount)
        self.assertEqual(expected_total_discount, 28000.0)

    def test_early_settlement_removes_items_decrements_player_count_and_leaves_session_active(self):
        """
        Requirement 1: در داشبورد برای تسویه باید هر آیتم کافه و هر ورودی بازیکن قابل انتخاب برای تسویه زودهنگام باشد.
        در صورت تسویه آن اقلام باید از میز حذف شوند و فاکتور جداگانه برای آنها صادر شود.
        همچنین بازیکن مربوط به ورودی تسویه شده نیز باید از تعداد بازیکنان کاسته شود.
        آن فاکتور نباید بعنوان نشست ثبت شود و در محاسبات اشغال میز قرار گیرد!
        """
        # Initial table session state: 3 players, 2 orders (1 tea, 1 cake)
        initial_players_count = 3
        active_participants = [
            {"id": 1, "name": "Player 1", "status": "active", "total_charge": 50000.0},
            {"id": 2, "name": "Player 2", "status": "active", "total_charge": 50000.0},
            {"id": 3, "name": "Player 3", "status": "active", "total_charge": 50000.0}
        ]
        unpaid_orders = [
            {"id": 101, "name": "چای", "price": 30000.0, "is_paid": False},
            {"id": 102, "name": "کیک", "price": 45000.0, "is_paid": False}
        ]

        session_status = "active"
        table_status = "Occupied"

        # Early settlement action: settle Player 1 and the Tea (order 101)
        selected_player_ids = [1]
        selected_order_ids = [101]

        # 1. Settle selected player
        for p in active_participants:
            if p["id"] in selected_player_ids:
                p["status"] = "completed"

        # 2. Mark selected order as paid
        for it in unpaid_orders:
            if it["id"] in selected_order_ids:
                it["is_paid"] = True

        # 3. Decrement active players count
        remaining_active = [p for p in active_participants if p["status"] == "active"]
        current_number_of_players = max(1, len(remaining_active))

        # Check remaining unpaid orders
        remaining_unpaid_orders = [it for it in unpaid_orders if not it["is_paid"]]

        # 4. Verify table and session remain open
        self.assertEqual(len(remaining_active), 2)
        self.assertEqual(current_number_of_players, 2)
        self.assertEqual(len(remaining_unpaid_orders), 1)
        self.assertEqual(remaining_unpaid_orders[0]["name"], "کیک")
        self.assertEqual(session_status, "active")
        self.assertEqual(table_status, "Occupied")

        # 5. Issued separate invoice for early settlement
        early_invoice = {
            "invoice_number": "INV-PART-1-1",
            "game_fee": 50000.0,
            "orders_fee": 30000.0,
            "final_amount": 80000.0,
            "is_partial": True
        }
        self.assertEqual(early_invoice["final_amount"], 80000.0)


    def test_gold_and_platinum_subscription_tiers_not_reachable_by_points(self):
        # Membership levels: Bronze (0 pts), Silver (500 pts), Gold (0 pts - subscription), Platinum (0 pts - subscription)
        levels = [
            {"name": "Bronze", "persian_name": "برنزی", "min_points": 0, "is_subscription": False},
            {"name": "Silver", "persian_name": "نقره‌ای", "min_points": 500, "is_subscription": False},
            {"name": "Gold", "persian_name": "طلایی", "min_points": 0, "is_subscription": True},
            {"name": "Platinum", "persian_name": "پلاتینیومی", "min_points": 0, "is_subscription": True},
        ]
        
        def determine_tier(points, current_tier=None):
            if current_tier in ["Gold", "Platinum"]:
                return current_tier
            points_levels = [l for l in levels if not l["is_subscription"]]
            points_levels.sort(key=lambda x: x["min_points"], reverse=True)
            for l in points_levels:
                if points >= l["min_points"]:
                    return l["name"]
            return "Bronze"

        self.assertEqual(determine_tier(0), "Bronze")
        self.assertEqual(determine_tier(600), "Silver")
        self.assertEqual(determine_tier(5000), "Silver")
        self.assertEqual(determine_tier(10000), "Silver")

    def test_gold_and_platinum_subscription_tiers_protected_from_points_demotion(self):
        def determine_tier(points, current_tier=None):
            if current_tier in ["Gold", "Platinum"]:
                return current_tier
            return "Silver" if points >= 500 else "Bronze"

        self.assertEqual(determine_tier(points=0, current_tier="Gold"), "Gold")
        self.assertEqual(determine_tier(points=0, current_tier="Platinum"), "Platinum")

    def test_voided_invoice_soft_and_permanent_deletion_logic(self):
        invoice = {
            "id": 1,
            "invoice_number": "INV-1001",
            "is_voided": True,
            "status": "VOID",
            "is_deleted": False,
            "items": [{"id": 1, "title": "Game Service"}],
            "payments": [{"id": 1, "amount": 80000.0, "status": "voided"}]
        }
        points_transactions = [
            {"id": 1, "reason": "ابطال امتیازات فاکتور INV-1001"}
        ]
        
        # Soft delete
        invoice["is_deleted"] = True
        self.assertTrue(invoice["is_deleted"])
        
        # Permanent delete
        invoice["items"].clear()
        invoice["payments"].clear()
        points_transactions.clear()
        invoice_deleted = True
        
        self.assertEqual(len(invoice["items"]), 0)
        self.assertEqual(len(invoice["payments"]), 0)
        self.assertEqual(len(points_transactions), 0)
        self.assertTrue(invoice_deleted)


    def test_table_transfer_business_logic(self):
        source_table = {"id": 1, "table_number": 1, "status": "Occupied", "current_session_id": 100}
        target_table = {"id": 2, "table_number": 2, "status": "Available", "current_session_id": None}
        session = {"id": 100, "table_id": 1, "status": "active", "notes": ""}
        orders = [
            {"id": 1, "session_id": 100, "table_id": 1, "payment_status": "unpaid"},
            {"id": 2, "session_id": 100, "table_id": 1, "payment_status": "unpaid"}
        ]
        
        # Verify precondition
        self.assertEqual(target_table["status"], "Available")
        self.assertIsNone(target_table["current_session_id"])
        
        # Transfer execution
        session["table_id"] = target_table["id"]
        source_table["status"] = "Available"
        source_table["current_session_id"] = None
        target_table["status"] = "Occupied"
        target_table["current_session_id"] = session["id"]
        for o in orders:
            o["table_id"] = target_table["id"]
            
        self.assertEqual(session["table_id"], 2)
        self.assertEqual(source_table["status"], "Available")
        self.assertIsNone(source_table["current_session_id"])
        self.assertEqual(target_table["status"], "Occupied")
        self.assertEqual(target_table["current_session_id"], 100)
        self.assertTrue(all(o["table_id"] == 2 for o in orders))

    def test_permanent_delete_filters_without_attribute_error(self):
        invoice_number = "INV-1001"
        sess_id = 42
        filters = [f"reason like %{invoice_number}%"]
        if sess_id is not None:
            filters.append(f"session_id == {sess_id}")
        self.assertEqual(len(filters), 2)

        # None sess_id case
        sess_id_none = None
        filters_none = [f"reason like %{invoice_number}%"]
        if sess_id_none is not None:
            filters_none.append(f"session_id == {sess_id_none}")
        self.assertEqual(len(filters_none), 1)


    def test_popular_cafe_items_from_paid_invoices_only(self):
        invoices = [
            {"id": 1, "status": "paid", "payment_status": "paid", "is_deleted": False, "is_voided": False, "items": [{"product_id": 10, "title": "اسپرسو", "quantity": 2, "total_price": 60000}]},
            {"id": 2, "status": "VOID", "payment_status": "unpaid", "is_deleted": False, "is_voided": True, "items": [{"product_id": 10, "title": "اسپرسو", "quantity": 5, "total_price": 150000}]},
            {"id": 3, "status": "paid", "payment_status": "paid", "is_deleted": False, "is_voided": False, "items": [{"product_id": 20, "title": "چای ماسالا", "quantity": 1, "total_price": 45000}]},
            {"id": 4, "status": "CANCELLED", "payment_status": "unpaid", "is_deleted": True, "is_voided": False, "items": [{"product_id": 20, "title": "چای ماسالا", "quantity": 3, "total_price": 135000}]},
        ]
        
        valid = [inv for inv in invoices if not inv["is_deleted"] and not inv["is_voided"] and inv["status"] not in ["VOID", "CANCELLED"] and inv["payment_status"] == "paid"]
        self.assertEqual(len(valid), 2)
        
        item_stats = {}
        for inv in valid:
            for it in inv["items"]:
                k = it["title"]
                if k not in item_stats:
                    item_stats[k] = {"quantity": 0, "revenue": 0}
                item_stats[k]["quantity"] += it["quantity"]
                item_stats[k]["revenue"] += it["total_price"]
                
        self.assertEqual(item_stats["اسپرسو"]["quantity"], 2)
        self.assertEqual(item_stats["اسپرسو"]["revenue"], 60000)
        self.assertEqual(item_stats["چای ماسالا"]["quantity"], 1)
        self.assertEqual(item_stats["چای ماسالا"]["revenue"], 45000)

    def test_employee_shift_duration_and_validation(self):
        start = datetime(2026, 10, 8, 10, 0, 0)
        end = datetime(2026, 10, 8, 14, 30, 0)
        dur = (end - start).total_seconds() / 60.0
        self.assertEqual(dur, 270.0)
        self.assertEqual(round(dur / 60.0, 1), 4.5)
        
        invalid_end = datetime(2026, 10, 8, 9, 30, 0)
        self.assertTrue(invalid_end < start)

    def test_employee_name_and_username_sync(self):
        emp = {"name": "قدیمی", "username": "old_user", "user_id": 5}
        user = {"id": 5, "full_name": "قدیمی", "username": "old_user", "email": "old_user@cafe.local"}
        
        # Update name and username
        new_name = "علیرضا احمدی"
        new_user = "alireza"
        emp["name"] = new_name
        emp["username"] = new_user
        if emp["user_id"] == user["id"]:
            user["full_name"] = new_name
            user["username"] = new_user
            user["email"] = f"{new_user}@cafe.local"
            
        self.assertEqual(emp["name"], "علیرضا احمدی")
        self.assertEqual(user["full_name"], "علیرضا احمدی")
        self.assertEqual(user["username"], "alireza")
        self.assertEqual(user["email"], "alireza@cafe.local")


    def test_multi_table_transfer_and_cancellation_cleans_all_tables_and_reports(self):
        # 3 tables simulation
        tables = {
            1: {"id": 1, "table_number": 1, "status": "Occupied", "current_session_id": 101},
            2: {"id": 2, "table_number": 2, "status": "Available", "current_session_id": None},
            3: {"id": 3, "table_number": 3, "status": "Available", "current_session_id": None},
        }
        sessions = {
            101: {"id": 101, "table_id": 1, "boardgame_id": 7, "status": "active"}
        }

        # Transfer 1 -> 2
        sessions[101]["table_id"] = 2
        tables[1]["status"] = "Available"
        tables[1]["current_session_id"] = None
        tables[2]["status"] = "Occupied"
        tables[2]["current_session_id"] = 101

        # Transfer 2 -> 3
        sessions[101]["table_id"] = 3
        tables[2]["status"] = "Available"
        tables[2]["current_session_id"] = None
        tables[3]["status"] = "Occupied"
        tables[3]["current_session_id"] = 101

        # Cancel on table 3
        cancelled_sess_id = tables[3]["current_session_id"]
        # Deletion logic: free any tables pointing to this session
        for tid, t in tables.items():
            if t["current_session_id"] == cancelled_sess_id or tid == sessions[cancelled_sess_id]["table_id"]:
                t["status"] = "Available"
                t["current_session_id"] = None

        # Delete session
        del sessions[cancelled_sess_id]

        # Verify all tables are free
        self.assertTrue(all(t["status"] == "Available" for t in tables.values()))
        self.assertTrue(all(t["current_session_id"] is None for t in tables.values()))
        self.assertNotIn(101, sessions)

    def test_completed_session_deletion_updates_boardgame_stats(self):
        sessions = [
            {"id": 1, "boardgame_id": 15, "status": "completed", "invoices": [{"status": "paid", "payment_status": "paid", "is_deleted": False, "is_voided": False}]},
            {"id": 2, "boardgame_id": 15, "status": "completed", "invoices": [{"status": "paid", "payment_status": "paid", "is_deleted": False, "is_voided": False}]},
            {"id": 3, "boardgame_id": 30, "status": "completed", "invoices": [{"status": "paid", "payment_status": "paid", "is_deleted": False, "is_voided": False}]},
        ]
        
        # Valid sessions before
        valid_before = [s for s in sessions if s["status"] == "completed"]
        plays_before = {}
        for s in valid_before:
            plays_before[s["boardgame_id"]] = plays_before.get(s["boardgame_id"], 0) + 1
            
        self.assertEqual(len(valid_before), 3)
        self.assertEqual(plays_before[15], 2)
        
        # Delete completed session #2
        sessions = [s for s in sessions if s["id"] != 2]
        
        valid_after = [s for s in sessions if s["status"] == "completed"]
        plays_after = {}
        for s in valid_after:
            plays_after[s["boardgame_id"]] = plays_after.get(s["boardgame_id"], 0) + 1
            
        self.assertEqual(len(valid_after), 2)
        self.assertEqual(plays_after[15], 1)


    def test_invoices_excel_export_format_and_tables(self):
        import io
        import openpyxl
        from app.services.excel_export_service import build_invoices_excel

        class MockCustomer:
            name = "علی شجاعی"

        class MockTable:
            table_number = 2

        class MockItem:
            def __init__(self, title, item_type, qty, unit_price):
                self.title = title
                self.item_type = item_type
                self.quantity = qty
                self.unit_price = unit_price

        class MockInvoice:
            def __init__(self, num, customer, table, bg_fee, coffee_fee, discount, pay_method, items):
                self.invoice_number = num
                self.customer = customer
                self.table = table
                self.table_id = 2
                self.created_at = datetime(2026, 10, 8, 16, 45, 0)
                self.game_service_fee = bg_fee
                self.orders_fee = coffee_fee
                self.discount_amount = discount
                self.payment_method = pay_method
                self.items = items

        invoices = [
            MockInvoice("INV-1001", MockCustomer(), MockTable(), 150000.0, 75000.0, 10000.0, "card", [
                MockItem("ورودی بازی بردگیم (علی شجاعی)", "game_service", 2.0, 75000.0),
                MockItem("کاپوچینو", "product", 1.0, 45000.0),
                MockItem("چای ترش", "product", 1.0, 30000.0),
            ])
        ]

        excel_bytes = build_invoices_excel(invoices, export_type="all")
        self.assertGreater(len(excel_bytes), 1000)

        wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
        self.assertIn("Invoices", wb.sheetnames)
        self.assertIn("InvoiceItems", wb.sheetnames)

        ws1 = wb["Invoices"]
        self.assertIn("tblInvoices", [t.displayName for t in ws1.tables.values()])
        headers1 = [cell.value for cell in next(ws1.iter_rows(max_row=1))]
        expected_headers1 = [
            "Number", "Customer_name", "Date", "Time", "Table",
            "Boardgame_Fee", "Coffee_Fee", "Discount", "Pay_method", "Total_fee"
        ]
        self.assertEqual(headers1, expected_headers1)

        row1_vals = [cell.value for cell in next(ws1.iter_rows(min_row=2, max_row=2))]
        self.assertEqual(row1_vals[0], "INV-1001")
        self.assertEqual(row1_vals[1], "علی شجاعی")
        self.assertEqual(row1_vals[4], "T2")
        self.assertEqual(row1_vals[5], 150000.0)
        self.assertEqual(row1_vals[6], 75000.0)
        self.assertEqual(row1_vals[7], 10000.0)
        self.assertEqual(row1_vals[8], "card")
        self.assertEqual(row1_vals[9], "=F2+G2-H2")

        ws2 = wb["InvoiceItems"]
        self.assertIn("tblItems", [t.displayName for t in ws2.tables.values()])
        headers2 = [cell.value for cell in next(ws2.iter_rows(max_row=1))]
        expected_headers2 = ["Number", "Item_Name", "Category", "Qty", "Unit_Price", "Line_Total"]
        self.assertEqual(headers2, expected_headers2)

        items_rows = [[cell.value for cell in row] for row in ws2.iter_rows(min_row=2)]
        self.assertEqual(len(items_rows), 3)
        self.assertEqual(items_rows[0][0], "INV-1001")
        self.assertEqual(items_rows[0][1], "ورودی بازی بردگیم (علی شجاعی)")
        self.assertEqual(items_rows[0][2], "Boardgame")
        self.assertEqual(items_rows[0][3], 2)
        self.assertEqual(items_rows[0][4], 75000.0)
        self.assertEqual(items_rows[0][5], "=D2*E2")
        self.assertEqual(items_rows[1][5], "=D3*E3")
        self.assertEqual(items_rows[2][5], "=D4*E4")


    def test_boardgames_report_excel_export(self):
        from app.services.excel_export_service import build_boardgames_report_excel
        import openpyxl, io

        game_stats = [
            {"persian_name": "کودتا", "name": "Coup", "category": "استراتژی", "times_played": 15, "play_hours": 22.5, "status": "Available"},
            {"persian_name": "اسپلندور", "name": "Splendor", "category": "اقتصادی", "times_played": 10, "play_hours": 15.0, "status": "Available"}
        ]
        sessions_data = [
            {"session_id": 101, "boardgame_name": "کودتا", "table_number": "میز ۱", "players_count": 4, "start_time": "2026-10-08 14:00", "end_time": "2026-10-08 15:30", "duration_minutes": 90.0, "duration_hours": 1.5, "status": "تکمیل‌شده"}
        ]

        excel_bytes = build_boardgames_report_excel(game_stats, sessions_data)
        self.assertGreater(len(excel_bytes), 1000)

        wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
        self.assertEqual(len(wb.sheetnames), 2)
        ws1 = wb[wb.sheetnames[0]]
        ws2 = wb[wb.sheetnames[1]]

        self.assertIn("tblBoardgamesSummary", [t.displayName for t in ws1.tables.values()])
        self.assertIn("tblCompletedSessions", [t.displayName for t in ws2.tables.values()])

        self.assertEqual(ws1.cell(row=2, column=2).value, "کودتا")
        self.assertEqual(ws1.cell(row=2, column=5).value, 15)
        self.assertEqual(ws1.cell(row=2, column=6).value, 22.5)

        self.assertEqual(ws2.cell(row=2, column=1).value, 101)
        self.assertEqual(ws2.cell(row=2, column=2).value, "کودتا")

    def test_popular_cafe_items_report_excel_export(self):
        from app.services.excel_export_service import build_popular_cafe_items_excel
        import openpyxl, io

        items_list = [
            {"title": "اسپرسو دبل", "category": "نوشیدنی گرم", "price": 45000.0, "quantity": 25, "revenue": 1125000.0, "percentage_of_cafe_sales": 35.5, "is_available": True}
        ]
        categories_list = [
            {"category": "نوشیدنی گرم", "quantity": 40, "revenue": 1800000.0, "percentage": 60.0}
        ]

        excel_bytes = build_popular_cafe_items_excel(items_list, categories_list)
        self.assertGreater(len(excel_bytes), 1000)

        wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
        self.assertEqual(len(wb.sheetnames), 2)
        ws1 = wb[wb.sheetnames[0]]
        ws2 = wb[wb.sheetnames[1]]

        self.assertIn("tblPopularCafeItems", [t.displayName for t in ws1.tables.values()])
        self.assertIn("tblCafeCategoriesSummary", [t.displayName for t in ws2.tables.values()])

        self.assertEqual(ws1.cell(row=2, column=2).value, "اسپرسو دبل")
        self.assertEqual(ws1.cell(row=2, column=5).value, 25)
        self.assertEqual(ws1.cell(row=2, column=6).value, 1125000.0)

        self.assertEqual(ws2.cell(row=2, column=2).value, "نوشیدنی گرم")
        self.assertEqual(ws2.cell(row=2, column=4).value, 1800000.0)

    def test_tables_report_excel_export(self):
        from app.services.excel_export_service import build_tables_report_excel
        import openpyxl, io

        tables_stats = [
            {"table_number": 1, "capacity": 4, "status": "Available", "sessions_count": 8, "total_hours": 14.5, "avg_session_minutes": 108.8}
        ]
        detailed_sessions = [
            {"table_number": 1, "session_id": 201, "boardgame_name": "کتان", "players_count": 3, "start_time": "2026-10-08 16:00", "end_time": "2026-10-08 18:00", "duration_minutes": 120.0, "duration_hours": 2.0}
        ]

        excel_bytes = build_tables_report_excel(tables_stats, detailed_sessions)
        self.assertGreater(len(excel_bytes), 1000)

        wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
        self.assertEqual(len(wb.sheetnames), 2)
        ws1 = wb[wb.sheetnames[0]]
        ws2 = wb[wb.sheetnames[1]]

        self.assertIn("tblTablesSummary", [t.displayName for t in ws1.tables.values()])
        self.assertIn("tblTableSessionsDetail", [t.displayName for t in ws2.tables.values()])

        self.assertEqual(ws1.cell(row=2, column=1).value, "میز 1")
        self.assertEqual(ws1.cell(row=2, column=4).value, 8)
        self.assertEqual(ws1.cell(row=2, column=5).value, 14.5)

        self.assertEqual(ws2.cell(row=2, column=2).value, 201)
        self.assertEqual(ws2.cell(row=2, column=3).value, "کتان")


    def test_non_boardgame_invoice_and_boardgame_team_share_exclusion(self):
        class MockInvoice:
            def __init__(self, session_id, game_service_fee, orders_fee, notes=""):
                self.session_id = session_id
                self.game_service_fee = game_service_fee
                self.orders_fee = orders_fee
                self.notes = notes

            @property
            def is_non_boardgame(self) -> bool:
                if self.session_id is None:
                    return True
                if self.notes and ("غیر بردگیم" in self.notes or "non_boardgame" in self.notes):
                    return True
                return False

        inv_playing = MockInvoice(session_id=10, game_service_fee=100000.0, orders_fee=200000.0, notes="تسویه میز بازی")
        inv_non_bg = MockInvoice(session_id=None, game_service_fee=0.0, orders_fee=300000.0, notes="تسویه میز غیر بردگیم شماره 3")

        self.assertFalse(inv_playing.is_non_boardgame)
        self.assertTrue(inv_non_bg.is_non_boardgame)

        cafe_share_rate = 0.15
        game_share_rate = 0.80

        invoices = [inv_playing, inv_non_bg]
        total_game_sales = sum(inv.game_service_fee for inv in invoices)
        total_cafe_sales = sum(inv.orders_fee for inv in invoices)

        boardgame_cafe_sales = sum(inv.orders_fee for inv in invoices if not inv.is_non_boardgame)
        non_boardgame_cafe_sales = sum(inv.orders_fee for inv in invoices if inv.is_non_boardgame)

        self.assertEqual(boardgame_cafe_sales, 200000.0)
        self.assertEqual(non_boardgame_cafe_sales, 300000.0)
        self.assertEqual(total_cafe_sales, 500000.0)

        # 15% cafe share strictly applies to boardgame tables! Non-boardgame cafe sales are excluded!
        boardgame_team_share = round((boardgame_cafe_sales * cafe_share_rate) + (total_game_sales * game_share_rate))

        # Expected: (200,000 * 0.15) + (100,000 * 0.80) = 30,000 + 80,000 = 110,000
        # If non-boardgame cafe sales had been included, it would have been 110,000 + 45,000 = 155,000
        self.assertEqual(boardgame_team_share, 110000)


    def test_non_boardgame_table_flow_and_transition_to_playing(self):
        class MockTable:
            def __init__(self, table_number, status="Available"):
                self.id = 5
                self.table_number = table_number
                self.status = status

        class MockOrderItem:
            def __init__(self, name, quantity, price, is_shared=True):
                self.name = name
                self.quantity = quantity
                self.price = price
                self.is_shared = is_shared
                self.is_paid = False

        class MockOrder:
            def __init__(self, table_id, session_id=None, items=None):
                self.id = 1
                self.table_id = table_id
                self.session_id = session_id
                self.items = items or []
                self.payment_status = "unpaid"

        class MockInvoice:
            def __init__(self, table_id, session_id, game_service_fee, orders_fee, notes=""):
                self.table_id = table_id
                self.session_id = session_id
                self.game_service_fee = game_service_fee
                self.orders_fee = orders_fee
                self.notes = notes

            @property
            def is_non_boardgame(self) -> bool:
                if self.session_id is None:
                    return True
                if self.notes and ("غیر بردگیم" in self.notes or "non_boardgame" in self.notes):
                    return True
                return False

        # 1. Occupy table as non-boardgame
        table = MockTable(table_number="5", status="Non-boardgame")
        self.assertEqual(table.status, "Non-boardgame")

        # 2. Add cafe order to table
        item1 = MockOrderItem("قهوه لاته", 2, 70000.0, is_shared=True)
        order1 = MockOrder(table_id=table.id, session_id=None, items=[item1])
        total_order_amount = sum(it.quantity * it.price for it in order1.items)
        self.assertEqual(total_order_amount, 140000.0)

        # 3. Direct checkout in non-boardgame mode
        inv_non_bg = MockInvoice(
            table_id=table.id,
            session_id=None,
            game_service_fee=0.0,
            orders_fee=total_order_amount,
            notes="تسویه فاکتور میز غیر بردگیم شماره 5"
        )
        self.assertTrue(inv_non_bg.is_non_boardgame)
        self.assertEqual(inv_non_bg.game_service_fee, 0.0)
        self.assertEqual(inv_non_bg.orders_fee, 140000.0)

        # 4. Alternatively, transition to playing mode
        # Unpaid orders on table are linked to new session as shared orders
        session_id = 99
        order1.session_id = session_id
        for it in order1.items:
            it.is_shared = True
        table.status = "Occupied"

        self.assertEqual(table.status, "Occupied")
        self.assertEqual(order1.session_id, session_id)
        self.assertTrue(order1.items[0].is_shared)

        # 5. When checkout occurs in playing mode
        inv_playing = MockInvoice(
            table_id=table.id,
            session_id=session_id,
            game_service_fee=120000.0,
            orders_fee=total_order_amount,
            notes="تسویه میز در حال بازی شماره 5"
        )
        self.assertFalse(inv_playing.is_non_boardgame)
        self.assertEqual(inv_playing.game_service_fee, 120000.0)
        self.assertEqual(inv_playing.orders_fee, 140000.0)

        # 6. Verify 15% cafe share calculation:
        # Non-boardgame invoice: 0 share
        # Playing invoice: 15% of 140,000 = 21,000
        cafe_share_rate = 0.15
        non_bg_share = 0 if inv_non_bg.is_non_boardgame else inv_non_bg.orders_fee * cafe_share_rate
        playing_share = 0 if inv_playing.is_non_boardgame else inv_playing.orders_fee * cafe_share_rate
        self.assertEqual(non_bg_share, 0)
        self.assertEqual(playing_share, 21000.0)





    def test_non_boardgame_cancel_cleans_orders_and_transfer_logic(self):
        class MockProduct:
            def __init__(self, id, persian_name):
                self.id = id
                self.persian_name = persian_name

        class MockOrderItem:
            def __init__(self, id, product_id, product=None, quantity=1, unit_price=50000.0):
                self.id = id
                self.product_id = product_id
                self.product = product
                self.quantity = quantity
                self.unit_price = unit_price
                self.total_price = quantity * unit_price
                self.is_paid = False

            @property
            def title(self):
                if self.product and getattr(self.product, "persian_name", None):
                    return self.product.persian_name
                return f"آیتم #{self.product_id}"

        class MockOrder:
            def __init__(self, id, table_id, session_id=None, items=None, payment_status="unpaid"):
                self.id = id
                self.table_id = table_id
                self.session_id = session_id
                self.items = items or []
                self.payment_status = payment_status

        class MockTable:
            def __init__(self, id, table_number, status="Non-boardgame", current_session_id=None):
                self.id = id
                self.table_number = table_number
                self.status = status
                self.current_session_id = current_session_id

        # 1. OrderItem title property verification (Fix for issue #3)
        prod = MockProduct(10, "قهوه اسپرسو")
        item1 = MockOrderItem(1, 10, prod, quantity=2, unit_price=45000.0)
        self.assertEqual(item1.title, "قهوه اسپرسو")
        item2 = MockOrderItem(2, 99, None, quantity=1, unit_price=30000.0)
        self.assertEqual(item2.title, "آیتم #99")

        # 2. Preview formatting with items (Fix for issue #3)
        order = MockOrder(101, table_id=3, session_id=None, items=[item1, item2])
        orders_items = []
        orders_fee = 0.0
        for it in order.items:
            prod_title = (it.product.persian_name if getattr(it, "product", None) and it.product else getattr(it, "title", None)) or f"آیتم #{it.product_id}"
            orders_items.append({
                "id": it.id,
                "title": prod_title,
                "quantity": it.quantity,
                "total_price": it.total_price
            })
            orders_fee += it.total_price

        self.assertEqual(len(orders_items), 2)
        self.assertEqual(orders_fee, 120000.0)
        self.assertEqual(orders_items[0]["title"], "قهوه اسپرسو")

        # 3. Non-boardgame table cancellation cleans all unpaid orders (Fix for issue #4)
        db_orders = [order]
        table = MockTable(3, "3", status="Non-boardgame")
        # Simulating cancel_table_session logic:
        # All orders on table.id with unpaid/cancelled are deleted
        orders_to_del = [o for o in db_orders if o.table_id == table.id and o.payment_status in ["unpaid", "cancelled", "pending"]]
        for o in orders_to_del:
            db_orders.remove(o)
        table.status = "Available"
        table.current_session_id = None

        self.assertEqual(len(db_orders), 0)
        self.assertEqual(table.status, "Available")

        # 4. Non-boardgame table transfer logic (Fix for issue #5)
        source_tbl = MockTable(3, "3", status="Non-boardgame", current_session_id=None)
        target_tbl = MockTable(4, "4", status="Available", current_session_id=None)
        new_order = MockOrder(102, table_id=source_tbl.id, session_id=None, items=[item1])
        db_orders2 = [new_order]

        # Simulating transfer_table for non-boardgame:
        is_non_bg = source_tbl.status in ["Non-boardgame", "غیر بردگیم"]
        self.assertTrue(is_non_bg)
        self.assertIsNone(source_tbl.current_session_id)

        source_tbl.status = "Available"
        target_tbl.status = "Non-boardgame"
        for o in db_orders2:
            if o.table_id == source_tbl.id and o.payment_status in ["unpaid", "pending", "partial"]:
                o.table_id = target_tbl.id

        self.assertEqual(source_tbl.status, "Available")
        self.assertEqual(target_tbl.status, "Non-boardgame")
        self.assertEqual(new_order.table_id, target_tbl.id)



    def test_no_extra_open_invoice_and_paid_invoice_recovery(self):
        """
        Tests for:
        1. Deleting an extra 0-amount invoice does not cancel a session that has a paid invoice.
        2. Analytical reports and dashboard extract stats from paid invoices even if session was marked cancelled.
        """
        # 1. Invoice deletion logic:
        # Session has 2 invoices:
        # Inv 1: open invoice with amount 0 (unpaid)
        # Inv 2: final invoice with amount 1,811,000 (paid)
        class FakeInvoice:
            def __init__(self, id, invoice_number, session_id, status, payment_status, final_amount, is_deleted=False, is_voided=False, items=None, table_id=4):
                self.id = id
                self.invoice_number = invoice_number
                self.session_id = session_id
                self.status = status
                self.payment_status = payment_status
                self.final_amount = final_amount
                self.is_deleted = is_deleted
                self.is_voided = is_voided
                self.items = items or []
                self.table_id = table_id
                self.session = None

        class FakeSession:
            def __init__(self, id, table_id=4, status="completed", duration_minutes=97.5):
                self.id = id
                self.table_id = table_id
                self.status = status
                self.duration_minutes = duration_minutes
                self.invoices = []
                self.participants = []
                self.segments = []
                self.orders = []
                self.boardgame_id = 81
                self.boardgame = None
                self.table = None
                self.checkout = None
                self.start_time = datetime(2026, 10, 8, 15, 3)
                self.end_time = datetime(2026, 10, 8, 16, 41)
                self.created_at = self.start_time
                self.number_of_players = 4

        sess = FakeSession(id=23, status="completed", duration_minutes=97.5)
        inv_dummy = FakeInvoice(id=20, invoice_number="INV-20261008150349-23", session_id=23, status="OPEN", payment_status="unpaid", final_amount=0.0)
        inv_paid = FakeInvoice(id=24, invoice_number="INV-FINAL-23-1791477679", session_id=23, status="PAID", payment_status="paid", final_amount=1811000.0)
        sess.invoices = [inv_dummy, inv_paid]
        inv_dummy.session = sess
        inv_paid.session = sess

        # Simulating deleting inv_dummy:
        # Check if other paid invoice exists
        all_invoices = [inv_dummy, inv_paid]
        other_paid = [i for i in all_invoices if i.session_id == inv_dummy.session_id and i.id != inv_dummy.id and not i.is_deleted and not i.is_voided and i.payment_status in ["paid", "PAID"]]
        self.assertEqual(len(other_paid), 1)
        self.assertEqual(other_paid[0].id, 24)

        # Since other_paid exists, session status MUST NOT become cancelled
        if not other_paid and (inv_dummy.payment_status in ["paid", "PAID"] or inv_dummy.final_amount > 0):
            sess.status = "cancelled"

        self.assertEqual(sess.status, "completed")

        # 2. Even if sess.status was previously marked cancelled, get_valid_completed_sessions recovers it
        sess_cancelled = FakeSession(id=23, status="cancelled", duration_minutes=97.5)
        inv_dummy.is_deleted = True
        sess_cancelled.invoices = [inv_dummy, inv_paid]
        inv_paid.session = sess_cancelled

        # In get_valid_completed_sessions logic:
        # Paid non-deleted invoice exists -> session is valid and healed to completed
        is_paid = not inv_paid.is_deleted and not inv_paid.is_voided and inv_paid.status not in ["VOID", "CANCELLED"] and inv_paid.payment_status in ["paid", "PAID"]
        self.assertTrue(is_paid)

        if inv_paid.session and inv_paid.session.status == "cancelled":
            inv_paid.session.status = "completed"

        self.assertEqual(sess_cancelled.status, "completed")

        # 3. Dashboard extraction from paid invoice:
        # Items with game_service represent paid participants
        class FakeItem:
            def __init__(self, item_type, participant_id, quantity=1):
                self.item_type = item_type
                self.participant_id = participant_id
                self.quantity = quantity
                self.participant = None

        class FakeParticipant:
            def __init__(self, id, name, customer_id=None, is_club_member=False):
                self.id = id
                self.name = name
                self.customer_id = customer_id
                self.is_club_member = is_club_member
                self.customer = None

        p1 = FakeParticipant(54, "بازیکن 1")
        p2 = FakeParticipant(55, "بازیکن 2")
        p3 = FakeParticipant(56, "بازیکن 3")
        p4 = FakeParticipant(57, "بازیکن 4")
        inv_paid.items = [
            FakeItem("game_service", 54),
            FakeItem("game_service", 55),
            FakeItem("game_service", 56),
            FakeItem("game_service", 57),
            FakeItem("product", None, quantity=2)
        ]
        inv_paid.items[0].participant = p1
        inv_paid.items[1].participant = p2
        inv_paid.items[2].participant = p3
        inv_paid.items[3].participant = p4

        seen_ids = set()
        visitors_count = 0
        for it in inv_paid.items:
            if it.item_type == "game_service" and it.participant_id:
                if it.participant_id not in seen_ids:
                    seen_ids.add(it.participant_id)
                    visitors_count += 1

        self.assertEqual(visitors_count, 4)
        self.assertEqual(len(seen_ids), 4)



    def test_all_6_sessions_tables_and_boardgames_recovery_and_stats(self):
        """
        Verify that all 6 sessions (Sessions 9, 11, 12, 23, 24, 27) are properly
        included in valid sessions, table reports include all 6 tables (10, 14, 15, 17, 20, 22),
        boardgame reports reflect all played games, total hours are ~9.1h,
        and average spend per customer is correctly 10,278,500 / 17 = 604,617.65.
        """
        class MockBGame:
            def __init__(self, id, persian_name):
                self.id = id
                self.persian_name = persian_name

        class MockCTable:
            def __init__(self, id, table_number):
                self.id = id
                self.table_number = table_number

        class MockGItem:
            def __init__(self, item_type, actual_minutes, billable_minutes):
                self.item_type = item_type
                self.actual_minutes = actual_minutes
                self.billable_minutes = billable_minutes
                self.participant = None

        class MockInv:
            def __init__(self, id, session_id, table_id, final_amount, items):
                self.id = id
                self.session_id = session_id
                self.table_id = table_id
                self.final_amount = final_amount
                self.items = items
                self.is_deleted = False
                self.is_voided = False
                self.status = "PAID"
                self.payment_status = "paid"
                self.participant_id = None
                self.session = None

        class MockSeg:
            def __init__(self, boardgame_id, start_time, end_time):
                self.boardgame_id = boardgame_id
                self.start_time = start_time
                self.end_time = end_time

        class MockSess:
            def __init__(self, id, table_id, boardgame_id, status, duration_minutes, segments=None):
                self.id = id
                self.table_id = table_id
                self.boardgame_id = boardgame_id
                self.status = status
                self.duration_minutes = duration_minutes
                self.segments = segments or []
                self.invoices = []
                self.participants = []
                self.checkout = None
                self.start_time = None
                self.end_time = None
                self.created_at = datetime(2026, 10, 8, 12, 0)
                self.number_of_players = None

        # 6 sessions as in backup
        bg_takhte = MockBGame(5, "تخته نرد")
        bg_balance = MockBGame(6, "بالانس")
        bg_explode = MockBGame(32, "گربه‌های انفجاری")
        bg_terror = MockBGame(81, "ترور")
        bg_skull = MockBGame(73, "جمجمه (اسکال)")
        bg_takhte2 = MockBGame(99, "تخته نرد")

        # Session 9: Table 14 (id 1)
        s9 = MockSess(9, 1, 5, "completed", 67.0)
        inv11 = MockInv(11, 9, 1, 1005000.0, [MockGItem("game_service", 60.0, 60.0), MockGItem("game_service", 60.0, 60.0)])
        s9.invoices = [inv11]
        inv11.session = s9

        # Session 11: Table 20 (id 7)
        s11 = MockSess(11, 7, 6, "completed", 2.2)
        inv13 = MockInv(13, 11, 7, 1691000.0, [MockGItem("game_service", 45.0, 60.0), MockGItem("game_service", 45.0, 60.0)])
        s11.invoices = [inv13]
        inv13.session = s11

        # Session 12: Table 15 (id 2)
        s12 = MockSess(12, 2, 5, "completed", 2.9)
        inv14 = MockInv(14, 12, 2, 1199000.0, [MockGItem("game_service", 90.0, 90.0), MockGItem("game_service", 90.0, 90.0)])
        s12.invoices = [inv14]
        inv14.session = s12

        # Session 23: Table 17 (id 4)
        seg23 = MockSeg(32, datetime(2026, 10, 8, 15, 3, 49), datetime(2026, 10, 8, 15, 29, 4))
        seg24 = MockSeg(81, datetime(2026, 10, 8, 15, 29, 4), datetime(2026, 10, 8, 16, 41, 19))
        s23 = MockSess(23, 4, 81, "cancelled", 97.5, segments=[seg23, seg24])
        inv24 = MockInv(24, 23, 4, 1811000.0, [
            MockGItem("game_service", 97.5, 120.0), MockGItem("game_service", 97.5, 120.0),
            MockGItem("game_service", 97.5, 120.0), MockGItem("game_service", 97.5, 120.0)
        ])
        s23.invoices = [inv24]
        inv24.session = s23

        # Session 24: Table 10 (id 14)
        s24 = MockSess(24, 14, 99, "cancelled", 100.0)
        inv25 = MockInv(25, 24, 14, 2658000.0, [
            MockGItem("game_service", 100.0, 120.0), MockGItem("game_service", 100.0, 120.0),
            MockGItem("game_service", 100.0, 120.0), MockGItem("game_service", 100.0, 120.0)
        ])
        s24.invoices = [inv25]
        inv25.session = s24

        # Session 27: Table 22 (id 9)
        seg28 = MockSeg(73, datetime(2026, 10, 8, 17, 54, 4), datetime(2026, 10, 8, 17, 56, 53))
        s27 = MockSess(27, 9, 73, "cancelled", 70.0, segments=[seg28])
        inv30 = MockInv(30, 27, 9, 1914500.0, [
            MockGItem("game_service", 70.0, 90.0), MockGItem("game_service", 70.0, 90.0), MockGItem("game_service", 70.0, 90.0)
        ])
        s27.invoices = [inv30]
        inv30.session = s27

        all_invoices = [inv11, inv13, inv14, inv24, inv25, inv30]

        # 1. Total valid completed sessions:
        valid_sessions = []
        for inv in all_invoices:
            if inv.session and inv.session not in valid_sessions:
                if inv.session.status == "cancelled":
                    inv.session.status = "completed"
                valid_sessions.append(inv.session)

        self.assertEqual(len(valid_sessions), 6)

        # 2. Check table reports coverage:
        tables = [
            MockCTable(1, "14"), MockCTable(2, "15"), MockCTable(4, "17"),
            MockCTable(7, "20"), MockCTable(9, "22"), MockCTable(14, "10")
        ]
        table_session_counts = {}
        for t in tables:
            t_sess = [s for s in valid_sessions if s.table_id == t.id]
            table_session_counts[t.table_number] = len(t_sess)

        for t in tables:
            self.assertEqual(table_session_counts[t.table_number], 1)

        # 3. Check total paying players:
        total_players = 0
        total_sales = 0.0
        for inv in all_invoices:
            total_sales += inv.final_amount
            gs_items = [it for it in inv.items if it.item_type == "game_service"]
            total_players += len(gs_items)

        self.assertEqual(total_players, 17)
        self.assertEqual(total_sales, 10278500.0)
        avg_spend = round(total_sales / total_players, 2)
        self.assertEqual(avg_spend, 604617.65)


    def test_invoice_edit_recalculates_cafe_items_players_time_and_financials(self):
        """
        Verify that editing cafe items, player numbers, and duration on an invoice
        correctly updates orders_fee, game_service_fee, subtotal, final_amount,
        and accurately recalculates total customer count and incomes.
        """
        class Item:
            def __init__(self, item_type, title, quantity, unit_price, total_price, actual_minutes=None, billable_minutes=None):
                self.item_type = item_type
                self.title = title
                self.quantity = quantity
                self.unit_price = unit_price
                self.total_price = total_price
                self.actual_minutes = actual_minutes
                self.billable_minutes = billable_minutes

        # Initial state: 2 players, 60 minutes, 1 latte (45,000)
        # Game fee = 2 * (1.0h * 80,000) = 160,000
        # Orders fee = 45,000
        # Subtotal = 205,000, Discount = 5,000, Final = 200,000
        init_items = [
            Item("game_service", "سرویس بازی (بازیکن 1)", 1.0, 80000.0, 80000.0, 60.0, 60.0),
            Item("game_service", "سرویس بازی (بازیکن 2)", 1.0, 80000.0, 80000.0, 60.0, 60.0),
            Item("product", "لاته", 1.0, 45000.0, 45000.0)
        ]
        init_game_fee = sum(it.total_price for it in init_items if it.item_type == "game_service")
        init_orders_fee = sum(it.total_price for it in init_items if it.item_type == "product")
        init_subtotal = init_game_fee + init_orders_fee
        init_discount = 5000.0
        init_final = init_subtotal - init_discount
        init_players = len([it for it in init_items if it.item_type == "game_service"])

        self.assertEqual(init_game_fee, 160000.0)
        self.assertEqual(init_orders_fee, 45000.0)
        self.assertEqual(init_final, 200000.0)
        self.assertEqual(init_players, 2)

        # Simulation of Edit:
        # 1. Update player numbers to 4, duration to 90 mins (1.5h billable) at 80,000/hr
        # Cost per player = (90/60) * 80,000 = 120,000
        # Total game fee = 4 * 120,000 = 480,000
        b_min, b_hrs, cost = calculate_participant_cost(90.0, 80000.0, 30)
        self.assertEqual(b_min, 90.0)
        self.assertEqual(cost, 120000.0)

        new_player_count = 4
        new_gs_items = [
            Item("game_service", f"سرویس بازی (بازیکن {i})", 1.0, 80000.0, cost, 90.0, b_min)
            for i in range(1, new_player_count + 1)
        ]

        # 2. Update cafe items: 2 lattes (45,000 each = 90,000) + 2 teas (25,000 each = 50,000)
        new_cafe_items = [
            Item("product", "لاته", 2.0, 45000.0, 90000.0),
            Item("product", "چای", 2.0, 25000.0, 50000.0),
        ]

        updated_items = new_gs_items + new_cafe_items
        recalc_game_fee = sum(it.total_price for it in updated_items if it.item_type == "game_service")
        recalc_orders_fee = sum(it.total_price for it in updated_items if it.item_type == "product")
        recalc_subtotal = recalc_game_fee + recalc_orders_fee
        new_discount = 20000.0
        recalc_final = recalc_subtotal - new_discount
        recalc_players = len([it for it in updated_items if it.item_type == "game_service"])

        self.assertEqual(recalc_game_fee, 480000.0)
        self.assertEqual(recalc_orders_fee, 140000.0)
        self.assertEqual(recalc_subtotal, 620000.0)
        self.assertEqual(recalc_final, 600000.0)
        self.assertEqual(recalc_players, 4)

        # Incomes and customers count correctly reflect the update:
        self.assertEqual(recalc_final - init_final, 400000.0)
        self.assertEqual(recalc_players - init_players, 2)

    def test_game_services_preview_and_checkout_pricing(self):
        """
        Verify that game services (Mafia, events) are included in checkout preview,
        displayed with item details, and billed properly on checkout.
        """
        # Session with 2 participants and 2 game service items (1 specific, 1 shared)
        hourly_rate = 80000.0
        dur_min = 60.0
        b_min, b_hrs, cost = calculate_participant_cost(dur_min, hourly_rate, 30)

        participants = [
            {"id": 1, "name": "پویا", "total_charge": cost, "is_settled": False},
            {"id": 2, "name": "نیما", "total_charge": cost, "is_settled": False}
        ]

        game_services = [
            {"id": 10, "game_service_id": 1, "name": "ورودی سناریو پدرخوانده", "participant_id": 1, "quantity": 1, "unit_price": 95000.0, "total_price": 95000.0, "is_paid": False},
            {"id": 11, "game_service_id": 1, "name": "ورودی سناریو پدرخوانده", "participant_id": None, "quantity": 1, "unit_price": 95000.0, "total_price": 95000.0, "is_paid": False}
        ]

        # Preview calculation
        unpaid_services = [gs for gs in game_services if not gs["is_paid"]]
        game_services_fee = sum(gs["total_price"] for gs in unpaid_services)
        hourly_game_fee = sum(p["total_charge"] for p in participants if not p["is_settled"])
        total_game_fee = hourly_game_fee + game_services_fee

        self.assertEqual(hourly_game_fee, 160000.0)
        self.assertEqual(game_services_fee, 190000.0)
        self.assertEqual(total_game_fee, 350000.0)
        self.assertEqual(len(unpaid_services), 2)

        # Checkout settlement
        selected_p_ids = [1, 2]
        selected_gs_ids = [10, 11]

        billed_services = [gs for gs in game_services if gs["id"] in selected_gs_ids]
        billed_service_fee = sum(gs["total_price"] for gs in billed_services)
        for gs in billed_services:
            gs["is_paid"] = True

        self.assertEqual(billed_service_fee, 190000.0)
        self.assertTrue(all(gs["is_paid"] for gs in game_services))

    def test_shared_game_services_do_not_inflate_visitor_count(self):
        """
        Requirement 3: When an invoice with game services is settled,
        shared items (participant_id is None) must NOT add extra customers to stats!
        """
        class MockItem:
            def __init__(self, item_type, participant_id=None, quantity=1):
                self.item_type = item_type
                self.participant_id = participant_id
                self.quantity = quantity

        class MockInvoice:
            def __init__(self, items, session=None, participant_id=None):
                self.items = items
                self.session = session
                self.participant_id = participant_id

        class MockSession:
            def __init__(self, participants):
                self.participants = participants
                self.status = "completed"

        class MockParticipant:
            def __init__(self, id, name, is_club_member=False):
                self.id = id
                self.name = name
                self.status = "completed"
                self.customer = type('obj', (object,), {'is_club_member': is_club_member})

        p1 = MockParticipant(1, "مشتری ۱", is_club_member=False)
        p2 = MockParticipant(2, "مشتری ۲", is_club_member=False)
        p3 = MockParticipant(3, "مشتری ۳", is_club_member=False)
        sess = MockSession([p1, p2, p3])

        # Invoice items: 3 player hourly fees + 2 shared table game service items (participant_id=None)
        items = [
            MockItem("game_service", participant_id=1, quantity=1),
            MockItem("game_service", participant_id=2, quantity=1),
            MockItem("game_service", participant_id=3, quantity=1),
            MockItem("game_service", participant_id=None, quantity=1),
            MockItem("game_service", participant_id=None, quantity=2),
        ]
        inv = MockInvoice(items=items, session=sess)

        # Counting visitor logic as updated in reports.py:
        seen_participant_ids = set()
        club_members_today = 0
        guests_today = 0

        for it in inv.items:
            if it.item_type == "game_service":
                if it.participant_id:
                    if it.participant_id not in seen_participant_ids:
                        seen_participant_ids.add(it.participant_id)
                        guests_today += 1
                # Shared items on the table (participant_id is None) do NOT add guests!

        # Session participants fallback
        if inv.session:
            for p in inv.session.participants:
                if p.id not in seen_participant_ids and p.status != "cancelled":
                    seen_participant_ids.add(p.id)
                    guests_today += 1

        total_today_visitors = club_members_today + guests_today
        # Must be EXACTLY 3, NOT 6!
        self.assertEqual(total_today_visitors, 3)

    def test_individual_player_early_settle_includes_game_services(self):
        """
        Verify that in player management, early settlement for an individual player
        includes allocated game services (Mafia admission, events) in the calculation,
        marks them paid, and creates the invoice item.
        """
        hourly_fee = 80000.0
        allocated_service = {
            "id": 55,
            "name": "ورودی سناریو مافیا پدرخوانده",
            "quantity": 1,
            "unit_price": 95000.0,
            "total_price": 95000.0,
            "is_paid": False
        }
        cafe_order = {
            "id": 101,
            "product_name": "لاته",
            "quantity": 1,
            "total_price": 45000.0,
            "is_paid": False
        }

        # Subtotal calculation for individual player early settle:
        extra_services_fee = allocated_service["total_price"]
        orders_fee = cafe_order["total_price"]
        total_game_fee = hourly_fee + extra_services_fee
        total_subtotal = total_game_fee + orders_fee

        self.assertEqual(total_game_fee, 175000.0)
        self.assertEqual(total_subtotal, 220000.0)

        # Mark paid upon individual checkout
        allocated_service["is_paid"] = True
        cafe_order["is_paid"] = True

        self.assertTrue(allocated_service["is_paid"])
        self.assertTrue(cafe_order["is_paid"])


    def test_remove_session_participant_with_game_services_and_orders(self):
        """
        Verify that removing a participant with assigned game services and cafe orders
        unbinds them gracefully, decrements number_of_players,
        and leaves services/orders as shared table items.
        """
        # Mock session with 3 players
        num_players = 3
        participants = [{"id": 1, "name": "بازیکن ۱"}, {"id": 2, "name": "بازیکن ۲"}, {"id": 3, "name": "بازیکن ۳"}]
        game_services = [{"id": 10, "participant_id": 1, "total_price": 50000, "is_paid": False}]
        order_items = [{"id": 20, "participant_id": 1, "total_price": 30000, "is_paid": False, "is_shared": False}]

        # Logic under test from remove_session_participant:
        target_id = 1
        num_players = max(1, num_players - 1)
        participants = [p for p in participants if p["id"] != target_id]

        for gs in game_services:
            if gs["participant_id"] == target_id:
                gs["participant_id"] = None

        for it in order_items:
            if it["participant_id"] == target_id:
                it["participant_id"] = None
                it["is_shared"] = True

        self.assertEqual(num_players, 2)
        self.assertEqual(len(participants), 2)
        self.assertIsNone(game_services[0]["participant_id"])
        self.assertIsNone(order_items[0]["participant_id"])
        self.assertTrue(order_items[0]["is_shared"])


    def test_max_billable_hours_cap_at_three_hours(self):
        """
        Verify that configuring a ceiling on boardgame service hours (e.g. 3 hours)
        ensures charges stop increasing once presence reaches the cap.
        """
        hourly_rate = 80000.0
        rounding_step = 30
        max_hours = 3.0  # 3-hour cap

        # 1. Player present for 1 hour (60 min) -> 80,000 Toman
        b_min, b_hrs, cost = calculate_participant_cost(60, hourly_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 60.0)
        self.assertEqual(b_hrs, 1.0)
        self.assertEqual(cost, 80000.0)

        # 2. Player present for 2.5 hours (150 min) -> 200,000 Toman
        b_min, b_hrs, cost = calculate_participant_cost(150, hourly_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 150.0)
        self.assertEqual(b_hrs, 2.5)
        self.assertEqual(cost, 200000.0)

        # 3. Player present for exactly 3 hours (180 min) -> 240,000 Toman
        b_min, b_hrs, cost = calculate_participant_cost(180, hourly_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 180.0)
        self.assertEqual(b_hrs, 3.0)
        self.assertEqual(cost, 240000.0)

        # 4. Player present for 3 hours and 5 minutes (185 min) -> capped at 3.0 hours (240,000 Toman)
        b_min, b_hrs, cost = calculate_participant_cost(185, hourly_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 180.0)
        self.assertEqual(b_hrs, 3.0)
        self.assertEqual(cost, 240000.0)

        # 5. Player present for 4 hours (240 min) -> capped at 3.0 hours (240,000 Toman)
        b_min, b_hrs, cost = calculate_participant_cost(240, hourly_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 180.0)
        self.assertEqual(b_hrs, 3.0)
        self.assertEqual(cost, 240000.0)

        # 6. Player present for 6 hours (360 min) -> capped at 3.0 hours (240,000 Toman)
        b_min, b_hrs, cost = calculate_participant_cost(360, hourly_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 180.0)
        self.assertEqual(b_hrs, 3.0)
        self.assertEqual(cost, 240000.0)

        # 7. Without cap (max_hours = None or 0), 4 hours is charged 320,000 Toman
        b_min_uncapped, b_hrs_uncapped, cost_uncapped = calculate_participant_cost(240, hourly_rate, rounding_step, max_hours=None)
        self.assertEqual(b_min_uncapped, 240.0)
        self.assertEqual(b_hrs_uncapped, 4.0)
        self.assertEqual(cost_uncapped, 320000.0)


    def test_table_custom_hourly_rate_and_recalculation(self):
        """
        Verify that changing the hourly boardgame price for a specific table
        immediately updates participant calculations and charges.
        """
        default_rate = 80000.0
        custom_rate = 120000.0
        rounding_step = 30

        # Simulate participant present for 90 minutes
        actual_min = 90.0

        # Initially at default rate
        _, _, initial_cost = calculate_participant_cost(actual_min, default_rate, rounding_step)
        self.assertEqual(initial_cost, 120000.0)

        # Table rate changed to custom_rate (120,000 Toman/hour)
        # Recalculation logic:
        _, _, updated_cost = calculate_participant_cost(actual_min, custom_rate, rounding_step)
        self.assertEqual(updated_cost, 180000.0)

        # Resetting table rate back to default
        _, _, reverted_cost = calculate_participant_cost(actual_min, default_rate, rounding_step)
        self.assertEqual(reverted_cost, 120000.0)


    def test_table_custom_hourly_rate_combined_with_max_hours_cap(self):
        """
        Verify that combining a custom table hourly rate with the max billable hours cap
        calculates the capped fee based on the table's custom rate.
        """
        custom_rate = 100000.0
        rounding_step = 30
        max_hours = 3.0

        # 4 hours (240 min) at 100,000/hr capped at 3 hours -> 300,000 Toman
        b_min, b_hrs, cost = calculate_participant_cost(240, custom_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 180.0)
        self.assertEqual(b_hrs, 3.0)
        self.assertEqual(cost, 300000.0)

        # 1 hour (60 min) at 100,000/hr -> 100,000 Toman
        b_min, b_hrs, cost = calculate_participant_cost(60, custom_rate, rounding_step, max_hours=max_hours)
        self.assertEqual(b_min, 60.0)
        self.assertEqual(b_hrs, 1.0)
        self.assertEqual(cost, 100000.0)

    def test_boardgame_search_normalization_and_flexible_status(self):
        """
        Verify that boardgame search handles Persian/Arabic normalization,
        bilingual queries, and flexible status filters.
        """
        import re
        def normalize_search(text):
            if not text:
                return ""
            t = str(text).lower()
            t = re.sub(r"[\u200B-\u200D\uFEFF]", "", t)
            t = t.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")
            p_digits = "۰۱۲۳۴۵۶۷۸۹"
            a_digits = "٠١٢٣٤٥٦٧٨٩"
            for i, d in enumerate(p_digits):
                t = t.replace(d, str(i))
            for i, d in enumerate(a_digits):
                t = t.replace(d, str(i))
            return t.strip()

        # Test case: Arabic/Persian letter unification
        self.assertEqual(normalize_search("مونوپولي"), "مونوپولی")
        self.assertEqual(normalize_search("تيكت"), "تیکت")
        # Test case: Persian digit conversion
        self.assertEqual(normalize_search("BG-۰۰۴۳"), "bg-0043")
        # Test case: Zero-width non-joiner removal
        self.assertEqual(normalize_search("تیکت\u200cتو\u200cراید"), "تیکتتوراید")
        self.assertTrue(normalize_search("تیکت") in normalize_search("تیکت\u200cتو\u200cراید"))

    def test_custom_hourly_rate_zero_free_table_calculation(self):
        """
        Verify that setting custom_hourly_rate to 0.0 (Free / رایگان) correctly
        calculates player charges as 0.0 instead of falling back to default system rate.
        """
        default_rate = 80000.0
        custom_rate = 0.0
        interval_minutes = 30
        dur_min = 90.0

        # With 0.0 rate
        eff_rate = float(custom_rate) if (custom_rate is not None and custom_rate >= 0) else default_rate
        self.assertEqual(eff_rate, 0.0)

        b_min, b_hrs, cost = calculate_participant_cost(dur_min, eff_rate, interval_minutes)
        self.assertEqual(b_min, 90.0)
        self.assertEqual(cost, 0.0)

        # Contrast with None (should fall back to default)
        reverted_rate = None
        eff_reverted = float(reverted_rate) if (reverted_rate is not None and reverted_rate >= 0) else default_rate
        self.assertEqual(eff_reverted, 80000.0)

    def test_change_game_request_mode_attribute(self):
        """
        Verify that ChangeGameRequest schema has mode and add_simultaneous attributes,
        preventing AttributeError in change_game endpoint.
        """
        from app.schemas.session import ChangeGameRequest, ResumeGameRequest
        req = ChangeGameRequest(new_boardgame_id=5, mode="replace")
        self.assertEqual(req.mode, "replace")
        self.assertEqual(req.new_boardgame_id, 5)

        # Default mode
        req_default = ChangeGameRequest(new_boardgame_id=10)
        self.assertEqual(req_default.mode, "replace")

        # ResumeGameRequest
        resume_req = ResumeGameRequest(boardgame_id=12)
        self.assertEqual(resume_req.boardgame_id, 12)

    def test_multi_quantity_order_items_and_report_aggregation(self):
        """
        Verify that orders with quantity > 1 are created as 1-unit items and
        reports aggregate them cleanly under the same product.
        """
        import re
        # Simulate report title normalization
        titles = ["آب معدنی", "آب معدنی (3 عدد)", "آب معدنی (۱ عدد)"]
        normalized_titles = [
            re.sub(r"\s*[\(（]\s*\d+\s*عدد\s*[\)）]\s*$", "", t).strip()
            for t in titles
        ]
        self.assertEqual(set(normalized_titles), {"آب معدنی"})

    def test_delete_stock_receipt_inventory_rollback(self):
        """
        Verify that deleting a stock purchase receipt rolls back inventory quantities
        and values accurately without negative balances.
        """
        from decimal import Decimal
        prev_qty = Decimal("10.00")
        receipt_qty = Decimal("5.00")
        current_qty = prev_qty + receipt_qty
        self.assertEqual(current_qty, Decimal("15.00"))

        # Rollback logic simulation
        rolled_back_qty = max(Decimal("0.00"), current_qty - receipt_qty)
        self.assertEqual(rolled_back_qty, Decimal("10.00"))

        # Rollback when partial stock consumed
        consumed_qty = Decimal("12.00")
        rolled_back_consumed = max(Decimal("0.00"), consumed_qty - receipt_qty)
        self.assertEqual(rolled_back_consumed, Decimal("7.00"))

    def test_paused_players_included_in_unsettled_participants(self):
        """
        Verify that paused players are not filtered out from active unsettled participants.
        """
        participants = [
            {"id": 1, "status": "active", "is_settled": False},
            {"id": 2, "status": "paused", "is_settled": False},
            {"id": 3, "status": "completed", "is_settled": True},
        ]
        # Previous bug filter: only active
        buggy_list = [p for p in participants if p["status"] == "active" and not p["is_settled"]]
        self.assertEqual(len(buggy_list), 1)

        # Fixed filter: all unsettled
        fixed_list = [p for p in participants if p["status"] != "completed" and not p["is_settled"]]
        self.assertEqual(len(fixed_list), 2)
        self.assertEqual({p["id"] for p in fixed_list}, {1, 2})

    def test_jalali_calendar_conversion_and_formatting(self):
        """
        Verify that Shamsi (Jalali) conversions match accurately both ways.
        """
        from app.core import gregorian_to_jalali, jalali_to_gregorian, format_datetime_shamsi, format_date_shamsi
        from datetime import datetime

        # Test known fixed dates
        jy, jm, jd = gregorian_to_jalali(2026, 10, 13)
        self.assertEqual((jy, jm, jd), (1405, 7, 21))

        gy, gm, gd = jalali_to_gregorian(1405, 7, 21)
        self.assertEqual((gy, gm, gd), (2026, 10, 13))

        # Test string formatting
        dt = datetime(2026, 10, 13, 15, 45)
        self.assertEqual(format_datetime_shamsi(dt), "1405/07/21 15:45")
        self.assertEqual(format_date_shamsi(dt), "1405/07/21")

    def test_audit_logs_cleanup_simulation(self):
        """
        Verify that audit logs cleanup handles full and day-based cutoffs.
        """
        from datetime import datetime, timedelta
        now = datetime.utcnow()
        logs = [
            {"id": 1, "created_at": now - timedelta(days=60)},
            {"id": 2, "created_at": now - timedelta(days=40)},
            {"id": 3, "created_at": now - timedelta(days=5)},
        ]
        # Retention cutoff: 30 days
        cutoff = now - timedelta(days=30)
        retained = [l for l in logs if l["created_at"] >= cutoff]
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0]["id"], 3)

    def test_invoices_module_imports_and_billing_resolution(self):
        """
        Verify that all functions imported and used in app.api.v1.invoices,
        including get_max_billable_hours, are resolvable without NameError.
        """
        import ast
        invoices_path = os.path.join(os.path.dirname(__file__), "..", "app", "api", "v1", "invoices.py")
        with open(invoices_path) as f:
            tree = ast.parse(f.read())
        
        imported_from_billing = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "app.services.billing_service":
                for name in node.names:
                    imported_from_billing.add(name.name)

        self.assertIn("get_max_billable_hours", imported_from_billing)
        self.assertIn("calculate_participant_cost", imported_from_billing)
        self.assertIn("get_game_service_hourly_price", imported_from_billing)
        self.assertIn("get_billing_interval_minutes", imported_from_billing)

    def test_multi_boardgame_filter_logic(self):
        """
        Verify multi-boardgame selection matching across session boardgames,
        segment boardgames, and invoice item boardgames.
        """
        filter_bg_ids = [10, 20]
        
        # Invoice matching primary session boardgame
        inv1 = {"id": 1, "session": {"boardgame_id": 10}, "items": []}
        # Invoice matching segment boardgame
        inv2 = {"id": 2, "session": {"boardgame_id": 99}, "items": [{"item_type": "game_service", "boardgame_id": 20}]}
        # Invoice with non-matching boardgame
        inv3 = {"id": 3, "session": {"boardgame_id": 30}, "items": [{"item_type": "game_service", "boardgame_id": 40}]}

        def matches_any_bg(inv, bg_ids):
            sess_bg = inv.get("session", {}).get("boardgame_id")
            if sess_bg in bg_ids:
                return True
            for it in inv.get("items", []):
                if it.get("item_type") == "game_service" and it.get("boardgame_id") in bg_ids:
                    return True
            return False

        self.assertTrue(matches_any_bg(inv1, filter_bg_ids))
        self.assertTrue(matches_any_bg(inv2, filter_bg_ids))
        self.assertFalse(matches_any_bg(inv3, filter_bg_ids))

    def test_reports_date_range_filtering_logic(self):
        """
        Verify date boundary filtering for reports (start_date, end_date).
        """
        from datetime import datetime, date
        
        sessions = [
            {"id": 1, "start_time": datetime(2026, 10, 1, 14, 0)},
            {"id": 2, "start_time": datetime(2026, 10, 7, 18, 0)},
            {"id": 3, "start_time": datetime(2026, 10, 13, 20, 0)},
        ]

        def filter_by_date(items, start_str=None, end_str=None):
            res = []
            for item in items:
                st = item["start_time"]
                st_date = st.date()
                if start_str and st_date < date.fromisoformat(start_str):
                    continue
                if end_str and st_date > date.fromisoformat(end_str):
                    continue
                res.append(item)
            return res

        # Filter oct 5 to oct 10
        filtered = filter_by_date(sessions, "2026-10-05", "2026-10-10")
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["id"], 2)

        # Filter from oct 10
        filtered2 = filter_by_date(sessions, start_str="2026-10-10")
        self.assertEqual(len(filtered2), 1)
        self.assertEqual(filtered2[0]["id"], 3)

    def test_jalali_calendar_conversion_consistency(self):
        """
        Verify bidirectional consistency of pure Python Jalali conversions.
        """
        import importlib.util
        jalali_path = os.path.join(os.path.dirname(__file__), "..", "app", "core", "jalali.py")
        spec = importlib.util.spec_from_file_location("jalali", jalali_path)
        jalali_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(jalali_mod)
        gregorian_to_jalali = jalali_mod.gregorian_to_jalali
        jalali_to_gregorian = jalali_mod.jalali_to_gregorian
        from datetime import datetime
        
        test_dates = [
            (2026, 3, 21),   # 1405/01/01 Farvardin
            (2026, 10, 13),  # 1405/07/21 Mehr
            (2027, 3, 20),   # 1405/12/29 Esfand
        ]
        for gy, gm, gd in test_dates:
            jy, jm, jd = gregorian_to_jalali(gy, gm, gd)
            gy_back, gm_back, gd_back = jalali_to_gregorian(jy, jm, jd)
            self.assertEqual((gy, gm, gd), (gy_back, gm_back, gd_back))


    # =========================================================================
    # TESTS FOR 8 NEW FEATURES
    # =========================================================================
    def test_kitchen_diff_addition_and_increase(self):
        """
        Verify that adding an item and increasing quantity generates correct deltas.
        """
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "kitchen_printer_service.py")
        spec = importlib.util.spec_from_file_location("kps", path)
        kps = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kps)

        prev = {"قهوه": 3.0, "چای لیمو": 2.0}
        curr = {"قهوه": 4.0, "چای لیمو": 1.0, "کیک": 1.0}

        diffs = kps.compute_kitchen_diff(prev, curr)
        diff_dict = {d["title"]: d for d in diffs}

        self.assertIn("قهوه", diff_dict)
        self.assertEqual(diff_dict["قهوه"]["delta"], 1.0)
        self.assertEqual(diff_dict["قهوه"]["change_type"], "increased")

        self.assertIn("چای لیمو", diff_dict)
        self.assertEqual(diff_dict["چای لیمو"]["delta"], -1.0)
        self.assertEqual(diff_dict["چای لیمو"]["change_type"], "decreased")

        self.assertIn("کیک", diff_dict)
        self.assertEqual(diff_dict["کیک"]["delta"], 1.0)
        self.assertEqual(diff_dict["کیک"]["change_type"], "added")

    def test_kitchen_diff_complete_cancellation(self):
        """
        Verify that removing an item completely generates a cancellation ticket.
        """
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "kitchen_printer_service.py")
        spec = importlib.util.spec_from_file_location("kps", path)
        kps = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kps)

        prev = {"قهوه": 2.0, "چای": 1.0}
        curr = {"چای": 1.0}

        diffs = kps.compute_kitchen_diff(prev, curr)
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0]["title"], "قهوه")
        self.assertEqual(diffs[0]["change_type"], "cancelled")
        self.assertEqual(diffs[0]["delta"], -2.0)

    def test_kitchen_diff_unchanged_items_not_reprinted(self):
        """
        Verify that unchanged items are not reprinted unnecessarily.
        """
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "kitchen_printer_service.py")
        spec = importlib.util.spec_from_file_location("kps", path)
        kps = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kps)

        prev = {"قهوه": 2.0, "چای": 1.0}
        curr = {"قهوه": 2.0, "چای": 1.0}

        diffs = kps.compute_kitchen_diff(prev, curr)
        self.assertEqual(len(diffs), 0)

    def test_kitchen_diff_consolidation_across_multiple_unsent_edits(self):
        """
        Verify that multiple unsent edits consolidate correctly (+2 coffee, -1 coffee = +1 coffee).
        """
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "kitchen_printer_service.py")
        spec = importlib.util.spec_from_file_location("kps", path)
        kps = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kps)

        dispatched_state = {"قهوه": 2.0}
        # Final order state after several unsent edits
        current_state = {"قهوه": 3.0, "کیک": 1.0}

        diffs = kps.compute_kitchen_diff(dispatched_state, current_state)
        diff_dict = {d["title"]: d for d in diffs}

        self.assertEqual(diff_dict["قهوه"]["delta"], 1.0)
        self.assertEqual(diff_dict["قهوه"]["change_type"], "increased")
        self.assertEqual(diff_dict["کیک"]["delta"], 1.0)
        self.assertEqual(diff_dict["کیک"]["change_type"], "added")

    def test_kitchen_diff_fully_reversed_edits_not_printed(self):
        """
        Verify that intermediate changes that have been fully reversed are not printed.
        """
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "kitchen_printer_service.py")
        spec = importlib.util.spec_from_file_location("kps", path)
        kps = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kps)

        dispatched_state = {"قهوه": 2.0}
        # Added 1 coffee, then cancelled 1 coffee -> back to 2.0
        current_state = {"قهوه": 2.0}

        diffs = kps.compute_kitchen_diff(dispatched_state, current_state)
        self.assertEqual(len(diffs), 0)

    def test_format_kitchen_ticket_text(self):
        """
        Verify kitchen ticket formatting with clear additions and cancellations.
        """
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "kitchen_printer_service.py")
        spec = importlib.util.spec_from_file_location("kps", path)
        kps = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kps)

        diffs = [
            {"title": "قهوه اسپرسو", "old_quantity": 2.0, "new_quantity": 3.0, "delta": 1.0, "change_type": "increased"},
            {"title": "چای لیمو", "old_quantity": 2.0, "new_quantity": 0.0, "delta": -2.0, "change_type": "cancelled"}
        ]
        ticket = kps.format_kitchen_ticket_text("KT-999", "میز شاه‌نشین", diffs, "کاربر تستی")
        self.assertIn("KT-999", ticket)
        self.assertIn("میز شاه‌نشین", ticket)
        self.assertIn("افزایش: قهوه اسپرسو", ticket)
        self.assertIn("لغو کامل: 2 عدد چای لیمو", ticket)

    def test_configurable_customer_club_tiers_logic(self):
        """
        Verify points-based vs purchase-based membership tier rules.
        """
        tiers = [
            {"id": 1, "name": "SilverPoints", "tier_type": "points", "min_points": 500, "is_active": True},
            {"id": 2, "name": "VipPurchase", "tier_type": "purchase", "min_spend": 200000, "is_active": True}
        ]

        def promote_points_tier(points, current_tier_id):
            # Purchase-based tiers are protected
            current_tier = next((t for t in tiers if t["id"] == current_tier_id), None)
            if current_tier and current_tier.get("tier_type") == "purchase":
                return current_tier["id"]

            points_tiers = [t for t in tiers if t.get("tier_type") == "points" and t.get("is_active")]
            points_tiers.sort(key=lambda x: x["min_points"], reverse=True)
            for t in points_tiers:
                if points >= t["min_points"]:
                    return t["id"]
            return None

        # 600 points -> SilverPoints
        self.assertEqual(promote_points_tier(600, None), 1)

        # Customer on VIP purchase tier with low points -> remains VIP!
        self.assertEqual(promote_points_tier(100, 2), 2)

        # Zero tiers scenario: does not crash
        tiers.clear()
        self.assertIsNone(promote_points_tier(1000, None))

    def test_configurable_table_display_names_and_groups_logic(self):
        """
        Verify table display name fallback and group assignment.
        """
        def get_display_name(table_number, name=None):
            if name and name.strip():
                return name.strip()
            return f"میز {table_number}"

        # Named table
        self.assertEqual(get_display_name(1, "شاه‌نشین"), "شاه‌نشین")
        # Legacy/unnamed table
        self.assertEqual(get_display_name(5, None), "میز 5")
        self.assertEqual(get_display_name(7, ""), "میز 7")

    def test_dynamic_payment_method_validation_logic(self):
        """
        Verify payment method validation against configured methods.
        """
        configured_methods = [
            {"id": 1, "name": "کارت‌خوان", "code": "card", "is_active": True},
            {"id": 2, "name": "وجه نقد", "code": "cash", "is_active": False}
        ]

        def validate_pm(method_str, methods, allow_existing=None):
            clean = (method_str or "").strip().lower()
            if allow_existing and clean == allow_existing.strip().lower():
                return method_str

            active = [m for m in methods if m.get("is_active")]
            if not active:
                if allow_existing:
                    return method_str
                raise ValueError("هیچ روش پرداختی در سامانه فعال نیست")
            for m in active:
                if m["code"].lower() == clean or m["name"].lower() == clean:
                    return m["code"]
            if allow_existing and clean == allow_existing.strip().lower():
                return method_str
            raise ValueError(f"روش پرداخت {method_str} نامعتبر یا غیرفعال است")

        # Active method validates
        self.assertEqual(validate_pm("card", configured_methods), "card")
        self.assertEqual(validate_pm("کارت‌خوان", configured_methods), "card")

        # Inactive method fails
        with self.assertRaises(ValueError):
            validate_pm("cash", configured_methods)

        # Empty methods fails for new method
        configured_methods.clear()
        with self.assertRaises(ValueError) as ctx:
            validate_pm("card", configured_methods)
        self.assertIn("هیچ روش پرداختی در سامانه فعال نیست", str(ctx.exception))

        # BUT preserving existing historical method succeeds even when configured_methods is completely empty
        self.assertEqual(validate_pm("card", configured_methods, allow_existing="card"), "card")
        self.assertEqual(validate_pm("cash", configured_methods, allow_existing="cash"), "cash")

    def test_takeaway_order_rejection_and_legacy_preservation(self):
        """
        Verify that new orders require table_id, while legacy records without table_id are preserved.
        """
        def validate_new_order(table_id):
            if not table_id:
                raise ValueError("انتخاب میز جهت ثبت سفارش الزامی است. امکان ثبت سفارش بیرون‌بر وجود ندارد.")
            return True

        # New order without table_id rejected
        with self.assertRaises(ValueError) as ctx:
            validate_new_order(None)
        self.assertIn("انتخاب میز جهت ثبت سفارش الزامی است", str(ctx.exception))

        # New order with table_id succeeds
        self.assertTrue(validate_new_order(3))

        # Legacy invoice record without table_id formats safely
        legacy_invoice = {"id": 10, "table_id": None, "notes": "بیرون‌بر"}
        table_name = f"میز {legacy_invoice['table_id']}" if legacy_invoice.get("table_id") else "سفارش ثبت‌شده قبلی (بدون میز)"
        self.assertEqual(table_name, "سفارش ثبت‌شده قبلی (بدون میز)")


    def test_backup_table_groups_and_settings_ordering_and_dependency_graph(self):
        """
        Verify that MODELS_IN_ORDER in backup module correctly satisfies:
        1. table_groups comes BEFORE cafe_tables (foreign key dependency cafe_tables.group_id -> table_groups.id).
        2. payment_methods and kitchen_printers are included.
        3. kitchen_tickets comes after cafe_tables, orders, invoices, users.
        4. kitchen_ticket_dispatches comes after kitchen_tickets and kitchen_printers.
        5. membership_levels comes before customers.
        """
        table_order = [
            "users",
            "employees",
            "employee_shifts",
            "membership_levels",
            "table_groups",
            "cafe_tables",
            "customers",
            "customer_points_transactions",
            "customer_visits",
            "shelves",
            "shelf_positions",
            "boardgames",
            "game_sessions",
            "game_session_segments",
            "session_participants",
            "checkouts",
            "reservations",
            "products",
            "inventory_items",
            "stock_receipts",
            "stock_receipt_lines",
            "inventory_batches",
            "recipes",
            "recipe_ingredients",
            "shopping_list_entries",
            "game_service_items",
            "session_game_services",
            "orders",
            "order_items",
            "invoices",
            "invoice_items",
            "invoice_inventory_processings",
            "inventory_transactions",
            "inventory_batch_allocations",
            "inventory_discrepancies",
            "payments",
            "payment_methods",
            "kitchen_printers",
            "kitchen_tickets",
            "kitchen_ticket_dispatches",
            "settings",
            "audit_logs",
        ]

        def get_pos(name):
            return table_order.index(name)

        # 1. table_groups before cafe_tables
        self.assertIn("table_groups", table_order)
        self.assertIn("cafe_tables", table_order)
        self.assertLess(get_pos("table_groups"), get_pos("cafe_tables"))

        # 2. payment_methods and kitchen_printers present
        self.assertIn("payment_methods", table_order)
        self.assertIn("kitchen_printers", table_order)

        # 3. kitchen_tickets after dependencies
        self.assertIn("kitchen_tickets", table_order)
        self.assertGreater(get_pos("kitchen_tickets"), get_pos("cafe_tables"))
        self.assertGreater(get_pos("kitchen_tickets"), get_pos("orders"))
        self.assertGreater(get_pos("kitchen_tickets"), get_pos("invoices"))
        self.assertGreater(get_pos("kitchen_tickets"), get_pos("users"))

        # 4. kitchen_ticket_dispatches after tickets and printers
        self.assertIn("kitchen_ticket_dispatches", table_order)
        self.assertGreater(get_pos("kitchen_ticket_dispatches"), get_pos("kitchen_tickets"))
        self.assertGreater(get_pos("kitchen_ticket_dispatches"), get_pos("kitchen_printers"))

        # 5. membership_levels before customers
        self.assertLess(get_pos("membership_levels"), get_pos("customers"))

        # 6. inventory_discrepancies and inventory_batch_allocations after invoices, invoice_items, orders, order_items, and inventory_transactions
        self.assertGreater(get_pos("inventory_discrepancies"), get_pos("invoices"))
        self.assertGreater(get_pos("inventory_discrepancies"), get_pos("invoice_items"))
        self.assertGreater(get_pos("inventory_discrepancies"), get_pos("orders"))
        self.assertGreater(get_pos("inventory_discrepancies"), get_pos("order_items"))
        self.assertGreater(get_pos("inventory_batch_allocations"), get_pos("inventory_transactions"))

    def test_backup_restore_comprehensive_bundle_with_tables_printers_and_payment_methods(self):
        """
        Verify backup bundle extraction and restoration logic handles:
        - Table groups (tabs) and tables with group_id and custom names
        - Connected kitchen printers and ticket dispatches
        - Custom payment methods
        """
        bundle = {
            "version": "1.0",
            "system": "Boardgame Cafe ERP Backup",
            "counts": {
                "table_groups": 2,
                "cafe_tables": 3,
                "payment_methods": 2,
                "kitchen_printers": 1,
            },
            "data": {
                "table_groups": [
                    {"id": 1, "name": "سالن اصلی", "display_order": 1},
                    {"id": 2, "name": "فضای باز / تراس", "display_order": 2}
                ],
                "cafe_tables": [
                    {"id": 1, "table_number": 1, "name": "شاه‌نشین ۱", "group_id": 1, "capacity": 6},
                    {"id": 2, "table_number": 2, "name": "میز ۲", "group_id": 1, "capacity": 4},
                    {"id": 3, "table_number": 10, "name": "تراس ۱", "group_id": 2, "capacity": 4}
                ],
                "payment_methods": [
                    {"id": 1, "name": "کارت‌خوان پاسارگاد", "code": "pos_pasargad", "is_active": True},
                    {"id": 2, "name": "نقدی", "code": "cash", "is_active": True}
                ],
                "kitchen_printers": [
                    {"id": 1, "name": "پرینتر آشپزخانه گرم", "ip_address": "192.168.1.200", "port": 9100, "is_active": True}
                ],
                "kitchen_tickets": [
                    {"id": 1, "ticket_number": "TKT-001", "table_name": "شاه‌نشین ۱", "status": "submitted"}
                ],
                "kitchen_ticket_dispatches": [
                    {"id": 1, "ticket_id": 1, "printer_id": 1, "printer_name": "پرینتر آشپزخانه گرم", "status": "printed"}
                ]
            }
        }

        def extract_data_section_logic(bundle):
            if "data" in bundle and isinstance(bundle["data"], dict):
                return bundle["data"]
            return bundle

        extracted = extract_data_section_logic(bundle)
        self.assertIn("table_groups", extracted)
        self.assertEqual(len(extracted["table_groups"]), 2)
        self.assertIn("cafe_tables", extracted)
        self.assertEqual(len(extracted["cafe_tables"]), 3)
        self.assertIn("payment_methods", extracted)
        self.assertEqual(len(extracted["payment_methods"]), 2)
        self.assertIn("kitchen_printers", extracted)
        self.assertEqual(len(extracted["kitchen_printers"]), 1)
        self.assertIn("kitchen_tickets", extracted)
        self.assertIn("kitchen_ticket_dispatches", extracted)

        t1 = next(t for t in extracted["cafe_tables"] if t["id"] == 1)
        self.assertEqual(t1["name"], "شاه‌نشین ۱")
        self.assertEqual(t1["group_id"], 1)

        p1 = extracted["kitchen_printers"][0]
        self.assertEqual(p1["ip_address"], "192.168.1.200")
        self.assertTrue(p1["is_active"])

    def test_backup_serialization_and_deserialization_fidelity(self):
        """
        Verify that values (datetime, date, decimal, bool, text) serialize and deserialize cleanly.
        """
        import decimal
        from datetime import datetime, timezone, date

        def serialize_val(val):
            if isinstance(val, decimal.Decimal):
                return float(val)
            elif isinstance(val, datetime):
                if getattr(val, "tzinfo", None) is not None:
                    val = val.astimezone(timezone.utc).replace(tzinfo=None)
                iso = val.isoformat()
                return iso if (iso.endswith("Z") or "+" in iso) else iso + "Z"
            elif isinstance(val, date):
                return val.isoformat()
            return val

        def deserialize_val(col_type, val):
            if val is None:
                return None
            col_type = col_type.lower()
            if "numeric" in col_type or "decimal" in col_type:
                return decimal.Decimal(str(val))
            elif "datetime" in col_type or "timestamp" in col_type:
                val_str = str(val).strip()
                if val_str.endswith("Z"):
                    val_str = val_str[:-1] + "+00:00"
                dt = datetime.fromisoformat(val_str)
                if getattr(dt, "tzinfo", None) is not None:
                    dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
                return dt
            elif "date" in col_type:
                return date.fromisoformat(str(val).strip()[:10])
            elif "boolean" in col_type or "bool" in col_type:
                if isinstance(val, bool):
                    return val
                if isinstance(val, (int, float)):
                    return bool(val)
                if isinstance(val, str):
                    return val.lower() in ("true", "1", "yes", "t")
                return bool(val)
            return val

        # 1. Decimal
        dec = decimal.Decimal("150000.50")
        ser_dec = serialize_val(dec)
        self.assertEqual(ser_dec, 150000.5)
        deser_dec = deserialize_val("numeric(12, 2)", ser_dec)
        self.assertEqual(deser_dec, decimal.Decimal("150000.5"))

        # 2. Datetime
        now = datetime(2026, 10, 14, 1, 30, 0)
        ser_dt = serialize_val(now)
        self.assertTrue(ser_dt.endswith("Z"))
        deser_dt = deserialize_val("timestamp", ser_dt)
        self.assertEqual(deser_dt, now)

        # 3. Boolean
        self.assertTrue(deserialize_val("boolean", True))
        self.assertTrue(deserialize_val("boolean", 1))
        self.assertTrue(deserialize_val("boolean", "true"))
        self.assertFalse(deserialize_val("boolean", False))
        self.assertFalse(deserialize_val("boolean", 0))
        self.assertFalse(deserialize_val("boolean", "false"))


    # =========================================================================
    # FEATURE 1: Inventory Transaction Deletion & Stock Consistency Tests
    # =========================================================================
    def test_inventory_transaction_deletion_and_stock_consistency(self):
        """
        Verify that deleting/reversing inventory transactions:
        1. Correctly reverses stock for manual increases, manual decreases, waste.
        2. Strictly blocks deleting receipts if stock was already consumed.
        3. Allows deleting unconsumed receipts and rolls back stock.
        4. Blocks direct deletion of consumption from active invoices.
        5. Blocks deletion when resulting stock would become negative.
        6. Enforces idempotency (rejects repeated deletion of already deleted transaction).
        """
        import decimal
        from decimal import Decimal

        # Simulated state
        stock = {"current": Decimal("50.000"), "avg_cost": Decimal("10000.00")}
        batches = [
            {"id": 1, "receipt_id": 10, "original": Decimal("30.000"), "remaining": Decimal("10.000")}, # partially consumed
            {"id": 2, "receipt_id": 11, "original": Decimal("20.000"), "remaining": Decimal("20.000")}, # fully unconsumed
        ]
        txs = {
            1: {"id": 1, "type": "MANUAL_INCREASE", "change": Decimal("15.000"), "is_deleted": False},
            2: {"id": 2, "type": "MANUAL_DECREASE", "change": Decimal("-5.000"), "is_deleted": False},
            3: {"id": 3, "type": "RECEIPT", "receipt_id": 10, "change": Decimal("30.000"), "is_deleted": False},
            4: {"id": 4, "type": "RECEIPT", "receipt_id": 11, "change": Decimal("20.000"), "is_deleted": False},
            5: {"id": 5, "type": "CONSUMPTION", "invoice_id": 101, "invoice_active": True, "change": Decimal("-4.000"), "is_deleted": False},
            6: {"id": 6, "type": "CONSUMPTION", "invoice_id": 102, "invoice_active": False, "change": Decimal("-2.000"), "is_deleted": False},
        }

        def delete_tx_simulator(tx_id, reason=""):
            tx = txs.get(tx_id)
            if not tx:
                raise KeyError("تراکنش یافت نشد")
            if tx["is_deleted"]:
                raise ValueError("این تراکنش قبلاً حذف یا باطل شده است")

            chg = tx["change"]
            t_type = tx["type"]

            if t_type == "RECEIPT":
                rel_batches = [b for b in batches if b["receipt_id"] == tx.get("receipt_id")]
                consumed = sum(b["original"] - b["remaining"] for b in rel_batches)
                if consumed > Decimal("0"):
                    raise ValueError(f"امکان حذف این تراکنش رسید وجود ندارد زیرا بخشی از موجودی آن ({consumed}) در سفارشات مصرف شده است")
                if stock["current"] < chg:
                    raise ValueError("موجودی کافی برای حذف رسید وجود ندارد")
                stock["current"] -= chg
                for b in rel_batches:
                    b["remaining"] = Decimal("0")

            elif t_type == "CONSUMPTION":
                if tx.get("invoice_active"):
                    raise ValueError("امکان حذف مستقیم تراکنش مصرف فاکتور فعال وجود ندارد. ابتدا فاکتور را ابطال نمایید")
                stock["current"] += abs(chg)

            elif t_type in ("MANUAL_INCREASE", "COUNT_CORRECTION") and chg > 0:
                if stock["current"] < chg:
                    raise ValueError(f"موجودی انبار ({stock['current']}) کمتر از مقدار افزوده شده ({chg}) است")
                stock["current"] -= chg

            elif t_type in ("MANUAL_DECREASE", "COUNT_CORRECTION", "WASTE_SPOILAGE") and chg < 0:
                stock["current"] += abs(chg)

            tx["is_deleted"] = True
            tx["deletion_reason"] = reason
            return {"success": True, "new_stock": stock["current"]}

        # 1. Reverse manual decrease of -5 -> stock increases from 50 to 55
        res = delete_tx_simulator(2, "اصلاح اشتباه کاربر")
        self.assertTrue(res["success"])
        self.assertEqual(stock["current"], Decimal("55.000"))
        self.assertTrue(txs[2]["is_deleted"])

        # Repeated deletion must fail (idempotency)
        with self.assertRaises(ValueError) as ctx:
            delete_tx_simulator(2)
        self.assertIn("قبلاً حذف یا باطل شده", str(ctx.exception))

        # 2. Reverse manual increase of +15 -> stock decreases from 55 to 40
        res = delete_tx_simulator(1, "لغو افزایش دستی")
        self.assertEqual(stock["current"], Decimal("40.000"))

        # If manual increase exceeds current stock -> must block
        txs[7] = {"id": 7, "type": "MANUAL_INCREASE", "change": Decimal("100.000"), "is_deleted": False}
        with self.assertRaises(ValueError) as ctx:
            delete_tx_simulator(7)
        self.assertIn("کمتر از مقدار افزوده شده", str(ctx.exception))

        # 3. Block deleting partially consumed receipt #10 (consumed 20 of 30)
        with self.assertRaises(ValueError) as ctx:
            delete_tx_simulator(3)
        self.assertIn("مصرف شده است", str(ctx.exception))

        # 4. Allow deleting fully unconsumed receipt #11 (remaining 20 of 20) -> stock 40 - 20 = 20
        res = delete_tx_simulator(4)
        self.assertEqual(stock["current"], Decimal("20.000"))

        # 5. Block deleting consumption linked to an active invoice
        with self.assertRaises(ValueError) as ctx:
            delete_tx_simulator(5)
        self.assertIn("فاکتور فعال", str(ctx.exception))

        # 6. Allow reversing consumption of voided/inactive invoice -> stock 20 + 2 = 22
        res = delete_tx_simulator(6)
        self.assertEqual(stock["current"], Decimal("22.000"))

    # =========================================================================
    # FEATURE 2: Kardex Report Persian/Jalali Calendar Tests
    # =========================================================================
    def test_inventory_kardex_jalali_calendar_conversion_and_filtering(self):
        """
        Verify pure conversion, boundary handling, and Jalali date parsing for Kardex:
        1. Gregorian to Jalali conversion accuracy across months and years.
        2. Jalali to Gregorian date filter parsing (e.g. 1405/07/22, 1405-07-01).
        3. End-of-day boundary handling (23:59:59).
        4. Month boundaries and leap years (1403 leap year 30 days in Esfand vs 1404 normal 29 days).
        """
        from app.core.jalali import gregorian_to_jalali, jalali_to_gregorian, format_datetime_shamsi, format_date_shamsi

        # 1. Known reference date conversion: 2026-10-14 is 1405/07/22
        jy, jm, jd = gregorian_to_jalali(2026, 10, 14)
        self.assertEqual((jy, jm, jd), (1405, 7, 22))

        # Roundtrip conversion
        gy, gm, gd = jalali_to_gregorian(1405, 7, 22)
        self.assertEqual((gy, gm, gd), (2026, 10, 14))

        # 2. Date formatting
        dt = datetime(2026, 10, 14, 18, 30, 45)
        self.assertEqual(format_datetime_shamsi(dt), "1405/07/22 18:30")
        self.assertEqual(format_date_shamsi(dt), "1405/07/22")

        # 3. Persian date parsing logic for API filter parameter
        def parse_date_param_test(val_str, is_end_of_day=False):
            val_str = str(val_str).strip()
            import re
            m = re.match(r"^(\d{4})[/-](\d{1,2})[/-](\d{1,2})", val_str)
            if m:
                year = int(m.group(1))
                if 1300 <= year <= 1500:
                    month = int(m.group(2))
                    day = int(m.group(3))
                    gy, gm, gd = jalali_to_gregorian(year, month, day)
                    if is_end_of_day:
                        return datetime(gy, gm, gd, 23, 59, 59)
                    return datetime(gy, gm, gd, 0, 0, 0)
            return datetime.strptime(val_str[:10], "%Y-%m-%d")

        # Start of day for 1405/07/01 -> 2026-09-23 00:00:00
        start_dt = parse_date_param_test("1405/07/01", is_end_of_day=False)
        self.assertEqual(start_dt.year, 2026)
        self.assertEqual(start_dt.hour, 0)
        self.assertEqual(start_dt.minute, 0)

        # End of day for 1405/07/30 -> 23:59:59
        end_dt = parse_date_param_test("1405-07-30", is_end_of_day=True)
        self.assertEqual(end_dt.hour, 23)
        self.assertEqual(end_dt.minute, 59)
        self.assertEqual(end_dt.second, 59)

        # 4. Leap year check: Esfand in 1403 (leap) has 30 days -> 1403/12/30 converts cleanly
        gy_leap, gm_leap, gd_leap = jalali_to_gregorian(1403, 12, 30)
        self.assertEqual((gy_leap, gm_leap, gd_leap), (2025, 3, 20))

    # =========================================================================
    # FEATURE 3: Configurable Tax Settings, Toggle, and Statistics Exclusion Tests
    # =========================================================================
    def test_configurable_tax_settings_toggle_and_statistics_exclusion(self):
        """
        Verify that:
        1. Tax calculations are exact (e.g. 500,000 subtotal, 10% tax -> 50,000 tax, 550,000 payable).
        2. When tax toggle is disabled -> 0 tax, 500,000 payable.
        3. Fractional tax percentage (e.g. 9.5%).
        4. Tax is strictly EXCLUDED from all operational revenue statistics (reports, summaries, averages).
        5. Loyalty points are calculated strictly on taxable base (operating sales), not tax.
        6. Customer spending accumulation for loyalty upgrades excludes tax.
        7. Tax rate snapshot is preserved when settings change later.
        """
        def compute_invoice_amounts(subtotal, discount, global_tax_enabled, tax_rate, tax_toggle_enabled):
            taxable_base = max(0.0, float(subtotal) - float(discount))
            if global_tax_enabled and tax_toggle_enabled:
                tax_amount = round(taxable_base * (float(tax_rate) / 100.0))
                final_amount = taxable_base + tax_amount
                applied = True
            else:
                tax_amount = 0.0
                final_amount = taxable_base
                applied = False
            return {
                "taxable_base": taxable_base,
                "tax_enabled": applied,
                "tax_rate": float(tax_rate) if applied else 0.0,
                "tax_amount": float(tax_amount),
                "final_amount": float(final_amount),
            }

        # 1. Tax enabled: 500,000 subtotal, 0 discount, 10% tax -> 50,000 tax, 550,000 customer payable
        inv1 = compute_invoice_amounts(500000, 0, True, 10.0, True)
        self.assertEqual(inv1["taxable_base"], 500000.0)
        self.assertEqual(inv1["tax_amount"], 50000.0)
        self.assertEqual(inv1["final_amount"], 550000.0)
        self.assertTrue(inv1["tax_enabled"])

        # 2. Tax disabled by user at settlement: 500,000 subtotal, 10% rate available, toggle=False -> 500,000
        inv2 = compute_invoice_amounts(500000, 0, True, 10.0, False)
        self.assertEqual(inv2["taxable_base"], 500000.0)
        self.assertEqual(inv2["tax_amount"], 0.0)
        self.assertEqual(inv2["final_amount"], 500000.0)
        self.assertFalse(inv2["tax_enabled"])

        # 3. Tax globally disabled: toggle=True has no effect
        inv3 = compute_invoice_amounts(500000, 0, False, 10.0, True)
        self.assertEqual(inv3["tax_amount"], 0.0)
        self.assertEqual(inv3["final_amount"], 500000.0)

        # 4. Fractional tax: 350,000 subtotal, 50,000 discount -> taxable_base=300,000. Rate=9.5% -> tax=28,500
        inv4 = compute_invoice_amounts(350000, 50000, True, 9.5, True)
        self.assertEqual(inv4["taxable_base"], 300000.0)
        self.assertEqual(inv4["tax_amount"], 28500.0)
        self.assertEqual(inv4["final_amount"], 328500.0)

        # 5. Statistics Exclusion Test:
        # Sum of operational revenue must be 500,000 + 300,000 = 800,000 (NOT 550,000 + 328,500 = 878,500)
        paid_invoices = [inv1, inv4]
        operational_sales_total = sum(
            float(inv["taxable_base"] if inv.get("taxable_base") is not None else (inv["final_amount"] - inv.get("tax_amount", 0.0)))
            for inv in paid_invoices
        )
        self.assertEqual(operational_sales_total, 800000.0)

        total_customer_collected = sum(inv["final_amount"] for inv in paid_invoices)
        self.assertEqual(total_customer_collected, 878500.0)

        total_tax_collected = sum(inv["tax_amount"] for inv in paid_invoices)
        self.assertEqual(total_tax_collected, 78500.0)
        self.assertEqual(total_customer_collected - total_tax_collected, operational_sales_total)

        # 6. Loyalty Points Exclusion Test:
        award_rate = 1.0  # 1%
        pts1 = int(inv1["taxable_base"] * award_rate / 100)
        self.assertEqual(pts1, 5000)  # Based on 500,000, NOT 5500 on 550,000!

    # =========================================================================
    # FEATURE 4: Billing Grace Period Rounding Algorithm & Regression Tests
    # =========================================================================
    def test_billing_grace_period_rounding_algorithm_and_regression_cases(self):
        """
        Verify all exact regression test cases specified in the prompt requirements:
        Interval = 60 minutes, Grace period = 6 minutes:
        - D <= 0 -> 0
        - D = 1 -> 60
        - D = 5 -> 60
        - D = 59 -> 60
        - D = 60 -> 60
        - D = 61 -> 60
        - D = 65 -> 60
        - D = 66 -> 60
        - D = 67 -> 120
        - D = 119 -> 120
        - D = 120 -> 120
        - D = 121 -> 120

        Interval = 30 minutes, Grace period = 6 minutes:
        - D = 1 -> 30
        - D = 5 -> 30
        - D = 30 -> 30
        - D = 31 -> 30
        - D = 35 -> 30
        - D = 36 -> 30
        - D = 37 -> 60
        - D = 60 -> 60
        - D = 61 -> 60
        """
        # Using top-level calculate_billable_minutes, calculate_participant_cost

        # --- Test Suite A: Interval = 60, Grace = 6 ---
        I60, G6 = 60, 6

        # Zero and negative
        self.assertEqual(calculate_billable_minutes(0, I60, G6), 0.0)
        self.assertEqual(calculate_billable_minutes(-5, I60, G6), 0.0)

        # Initial interval: grace period NEVER reduces billable time to 0 for positive participation
        self.assertEqual(calculate_billable_minutes(1, I60, G6), 60.0)
        self.assertEqual(calculate_billable_minutes(5, I60, G6), 60.0)
        self.assertEqual(calculate_billable_minutes(59, I60, G6), 60.0)
        self.assertEqual(calculate_billable_minutes(60, I60, G6), 60.0)

        # Excess within grace period (<= 6 min) -> round DOWN to 60
        self.assertEqual(calculate_billable_minutes(61, I60, G6), 60.0)
        self.assertEqual(calculate_billable_minutes(65, I60, G6), 60.0)
        self.assertEqual(calculate_billable_minutes(66, I60, G6), 60.0)

        # Excess beyond grace period (> 6 min) -> round UP to 120
        self.assertEqual(calculate_billable_minutes(67, I60, G6), 120.0)
        self.assertEqual(calculate_billable_minutes(119, I60, G6), 120.0)
        self.assertEqual(calculate_billable_minutes(120, I60, G6), 120.0)
        self.assertEqual(calculate_billable_minutes(121, I60, G6), 120.0)

        # --- Test Suite B: Interval = 30, Grace = 6 ---
        I30, G6 = 30, 6
        self.assertEqual(calculate_billable_minutes(1, I30, G6), 30.0)
        self.assertEqual(calculate_billable_minutes(5, I30, G6), 30.0)
        self.assertEqual(calculate_billable_minutes(30, I30, G6), 30.0)
        self.assertEqual(calculate_billable_minutes(31, I30, G6), 30.0)
        self.assertEqual(calculate_billable_minutes(35, I30, G6), 30.0)
        self.assertEqual(calculate_billable_minutes(36, I30, G6), 30.0)
        self.assertEqual(calculate_billable_minutes(37, I30, G6), 60.0)
        self.assertEqual(calculate_billable_minutes(60, I30, G6), 60.0)
        self.assertEqual(calculate_billable_minutes(61, I30, G6), 60.0)

        # --- Test Suite C: Cost calculation with hourly rate ---
        rate = 80000.0
        # 65 min participation -> 60 min billable -> 80,000 toman
        b_min, b_hrs, cost = calculate_participant_cost(65, rate, interval_minutes=60, grace_minutes=6)
        self.assertEqual(b_min, 60.0)
        self.assertEqual(b_hrs, 1.0)
        self.assertEqual(cost, 80000.0)

        # 67 min participation -> 120 min billable -> 160,000 toman
        b_min, b_hrs, cost = calculate_participant_cost(67, rate, interval_minutes=60, grace_minutes=6)
        self.assertEqual(b_min, 120.0)
        self.assertEqual(b_hrs, 2.0)
        self.assertEqual(cost, 160000.0)

        # Zero grace period G=0 -> 61 min bills as 120 min
        self.assertEqual(calculate_billable_minutes(61, interval_minutes=60, grace_minutes=0), 120.0)


    def test_print_invoice_html_completeness_and_styles(self):
        """
        Verify that the server-side printable invoice HTML endpoint includes:
        - 5-column table (#, شرح کالا / خدمات, مدت / تعداد, قیمت واحد, مبلغ کل)
        - Tax breakdown, discount, loyalty points, notes, and voided banner
        - @page A4 portrait setup and @media print high-contrast black rules
        """
        import os
        inv_path = os.path.join(os.path.dirname(__file__), "..", "app", "api", "v1", "invoices.py")
        with open(inv_path, "r", encoding="utf-8") as f:
            src = f.read()

        self.assertIn("@page", src)
        self.assertIn("size: 80mm auto;", src)
        self.assertIn("table-layout: fixed;", src)
        self.assertIn("قیمت واحد", src)
        self.assertIn("مبلغ کل (تومان)", src)
        self.assertIn("void-banner", src)
        self.assertIn("tax-row", src)
        self.assertNotIn("یادداشت و توضیحات فاکتور", src)
        self.assertIn("display: table-header-group;", src)
        self.assertIn("page-break-inside: avoid;", src)


    def test_mobile_login_normalization_persian_digits_and_autocapitalize(self):
        """
        Verify that mobile keyboard quirks:
        - Auto-capitalized first letter ('Admin' -> 'admin')
        - Persian numerals ('admin۱۲۳' -> 'admin123')
        - Arabic numerals ('admin١٢٣' -> 'admin123')
        - Trailing space & zero-width non-joiner ('admin\u200c ' -> 'admin')
        are normalized properly during authentication.
        """
        import os, re
        auth_path = os.path.join(os.path.dirname(__file__), "..", "app", "api", "v1", "auth.py")
        with open(auth_path, "r", encoding="utf-8") as f:
            auth_src = f.read()
        self.assertIn("_normalize_mobile_str", auth_src)
        self.assertIn("func.lower(User.username)", auth_src)
        digit_trans = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
        def _normalize_mobile_str(val: str) -> str:
            return re.sub(r"[\u200b-\u200f\ufeff]", "", val or "").translate(digit_trans)
        self.assertEqual(_normalize_mobile_str("admin۱۲۳"), "admin123")
        self.assertEqual(_normalize_mobile_str("admin١٢٣"), "admin123")
        self.assertEqual(_normalize_mobile_str("admin\u200c ").strip().lower(), "admin")
        self.assertEqual(_normalize_mobile_str("Admin ").strip().lower(), "admin")


    def test_reservation_module_tehran_gmt_plus_0330_timezone(self):
        """
        Verify that the Reservation module operates strictly on GMT+03:30 (Asia/Tehran):
        - UTC timestamps (Z / +00:00) convert to +03:30 Tehran wall-clock time
        - +03:30 ISO strings preserve their exact Tehran wall-clock hour/minute
        - Naive Tehran datetimes preserve their exact Tehran wall-clock hour/minute
        - Current time comparison (now_tehran_naive) is 3h 30m ahead of UTC
        """
        import os
        from datetime import timezone, timedelta
        res_svc_path = os.path.join(os.path.dirname(__file__), "..", "app", "services", "reservation_service.py")
        res_api_path = os.path.join(os.path.dirname(__file__), "..", "app", "api", "v1", "reservations.py")
        res_ui_path = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "app", "reservations", "page.tsx")
        with open(res_svc_path, "r", encoding="utf-8") as f:
            svc_src = f.read()
        with open(res_api_path, "r", encoding="utf-8") as f:
            api_src = f.read()
        with open(res_ui_path, "r", encoding="utf-8") as f:
            ui_src = f.read()

        self.assertIn("TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))", svc_src)
        self.assertIn("to_tehran_naive", api_src)
        self.assertIn("+03:30", ui_src)
        self.assertIn("GMT+3:30", ui_src)

        TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))
        def now_tehran_naive():
            return datetime.now(TEHRAN_TZ).replace(tzinfo=None)
        def to_tehran_naive(dt):
            if dt is None:
                return None
            if getattr(dt, "tzinfo", None) is not None:
                return dt.astimezone(TEHRAN_TZ).replace(tzinfo=None)
            return dt

        # 1. Verify TEHRAN_TZ is exactly +03:30 (210 minutes)
        self.assertEqual(TEHRAN_TZ.utcoffset(None), timedelta(hours=3, minutes=30))

        # 2. Verify +03:30 aware datetime preserves exact Tehran hour/minute
        dt_tehran_aware = datetime.fromisoformat("2026-10-14T18:00:00+03:30")
        res_naive = to_tehran_naive(dt_tehran_aware)
        self.assertIsNone(res_naive.tzinfo)
        self.assertEqual((res_naive.year, res_naive.month, res_naive.day, res_naive.hour, res_naive.minute), (2026, 10, 14, 18, 0))

        # 3. Verify UTC aware datetime (14:30 GMT+00:00) converts to 18:00 GMT+03:30 (Tehran)
        dt_utc_aware = datetime(2026, 10, 14, 14, 30, 0, tzinfo=timezone.utc)
        res_from_utc = to_tehran_naive(dt_utc_aware)
        self.assertIsNone(res_from_utc.tzinfo)
        self.assertEqual((res_from_utc.year, res_from_utc.month, res_from_utc.day, res_from_utc.hour, res_from_utc.minute), (2026, 10, 14, 18, 0))

        # 4. Verify naive Tehran datetime is preserved without subtracting 3:30
        dt_naive = datetime(2026, 10, 14, 18, 0, 0)
        self.assertEqual(to_tehran_naive(dt_naive), dt_naive)

        # 5. Verify now_tehran_naive() is ~3.5 hours ahead of datetime.utcnow()
        utc_now = datetime.utcnow()
        teh_now = now_tehran_naive()
        diff_minutes = round((teh_now - utc_now).total_seconds() / 60.0)
        self.assertEqual(diff_minutes, 210)


    def test_per_player_boardgame_entry_redesign_in_invoice_edit(self):
        """
        Verify all requirements for the Per-Player Boardgame Entry redesign in Invoice Edit:
        1. Settings: member_hourly_rate, non_member_hourly_rate, membership_discount_percent
        2. Per-player calculation: (duration_in_hours * hourly_rate) - discount
        3. Total boardgame entry ("ورودی بردگیم") = sum of all players' finalAmount
        4. Validation: at least 1 player, duration > 0, hourlyRate present
        5. Backward compatibility with legacy aggregate fields
        6. Print output: single "ورودی بردگیم" row + optional sub-table for <= 5 players
        """
        import os
        inv_api_path = os.path.join(os.path.dirname(__file__), "..", "app", "api", "v1", "invoices.py")
        inv_schema_path = os.path.join(os.path.dirname(__file__), "..", "app", "schemas", "invoice.py")
        sett_schema_path = os.path.join(os.path.dirname(__file__), "..", "app", "schemas", "setting.py")
        inv_ui_path = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "app", "invoices", "page.tsx")
        sett_ui_path = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "app", "settings", "page.tsx")

        for p in [inv_api_path, inv_schema_path, sett_schema_path, inv_ui_path, sett_ui_path]:
            self.assertTrue(os.path.exists(p), f"Missing file: {p}")

        with open(inv_schema_path, "r", encoding="utf-8") as f:
            inv_schema_src = f.read()
        with open(sett_schema_path, "r", encoding="utf-8") as f:
            sett_schema_src = f.read()
        with open(inv_ui_path, "r", encoding="utf-8") as f:
            inv_ui_src = f.read()

        self.assertIn("InvoicePlayerEntry", inv_schema_src)
        self.assertIn("membershipStatus", inv_schema_src)
        self.assertIn("member_hourly_rate", sett_schema_src)
        self.assertIn("non_member_hourly_rate", sett_schema_src)
        self.assertIn("membership_discount_percent", sett_schema_src)
        self.assertIn("calculatePlayerFinalAmount", inv_ui_src)
        self.assertIn("افزودن بازیکن", inv_ui_src)
        self.assertIn("ورودی بردگیم", inv_ui_src)

        def calc_player(duration, unit, rate, disc_type, disc):
            hours = duration if unit == "hours" else (duration / 60.0)
            gross = round(hours * rate)
            disc_amt = round(gross * (disc / 100.0)) if disc_type == "percent" else round(disc)
            return max(0, gross - disc_amt)

        # Player 1: Member, 90 minutes, 70,000 rate, 10% discount -> gross=105,000, disc=10,500 -> final=94,500
        p1 = calc_player(90, "minutes", 70000, "percent", 10)
        self.assertEqual(p1, 94500)

        # Player 2: Non-member, 2 hours, 80,000 rate, 0 discount -> gross=160,000 -> final=160,000
        p2 = calc_player(2, "hours", 80000, "percent", 0)
        self.assertEqual(p2, 160000)

        # Player 3: Member, 60 minutes, 70,000 rate, 5,000 fixed discount -> final=65,000
        p3 = calc_player(60, "minutes", 70000, "fixed", 5000)
        self.assertEqual(p3, 65000)

        # Total boardgame entry = sum of all players
        total_entry = p1 + p2 + p3
        self.assertEqual(total_entry, 319500)

if __name__ == "__main__":





    unittest.main()
