from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from app.models.reservation import Reservation
from app.models.boardgame import Boardgame
from app.models.session import GameSession
from app.core.time_utils import (
    now_utc_naive,
    now_tehran_naive,
    to_tehran_naive,
    to_utc_naive,
    tehran_local_to_utc_naive,
)

# Iran Standard Time (Asia/Tehran) is permanently GMT+03:30
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))


def find_reservation_conflicts(
    db: Session,
    table_id: int,
    start_time: datetime,
    end_time: datetime,
    boardgame_id: Optional[int] = None,
    exclude_id: Optional[int] = None
) -> Dict[str, Any]:
    """
    Checks for:
    1. Table double-booking conflicts within [start_time, end_time] (naive UTC, the storage convention).
    2. Boardgame physical inventory conflicts:
       If boardgame_id is provided, counts overlapping reservations and active table sessions.
       If active/reserved copies >= boardgame.total_copies, reports conflict.
    """
    start_time = to_utc_naive(start_time)
    end_time = to_utc_naive(end_time)
    # 1. Table conflict
    tbl_query = db.query(Reservation).filter(
        Reservation.table_id == table_id,
        Reservation.status.in_(["Pending", "Confirmed", "Active"]),
        Reservation.start_time < end_time,
        Reservation.end_time > start_time
    )
    if exclude_id:
        tbl_query = tbl_query.filter(Reservation.id != exclude_id)
    table_conflicts = tbl_query.all()

    # 2. Boardgame inventory conflict
    boardgame_conflict = None
    if boardgame_id:
        bg = db.query(Boardgame).filter(Boardgame.id == boardgame_id).first()
        if bg:
            bg_res_query = db.query(Reservation).filter(
                Reservation.boardgame_id == boardgame_id,
                Reservation.status.in_(["Pending", "Confirmed", "Active"]),
                Reservation.start_time < end_time,
                Reservation.end_time > start_time
            )
            if exclude_id:
                bg_res_query = bg_res_query.filter(Reservation.id != exclude_id)
            bg_reservations_count = bg_res_query.count()

            # Reservation times are stored as naive UTC, so compare with UTC now.
            now = now_utc_naive()
            active_playing_count = 0
            if start_time <= now <= end_time:
                active_playing_count = db.query(GameSession).filter(
                    GameSession.boardgame_id == boardgame_id,
                    GameSession.status == "active"
                ).count()

            total_booked = bg_reservations_count + active_playing_count
            total_copies = getattr(bg, 'total_copies', 1) or 1
            if total_booked >= total_copies:
                boardgame_conflict = {
                    "boardgame_name": bg.persian_name,
                    "total_copies": total_copies,
                    "booked_count": total_booked
                }

    return {
        "table_conflicts": table_conflicts,
        "boardgame_conflict": boardgame_conflict
    }
