"""On-demand maintenance for stale table/session/order state.

This logic used to run inside the polled ``GET /tables/visual`` handler, which
turned a read endpoint into a writer (and committed on every poll). It now runs
only when explicitly requested (admin maintenance endpoint) or as part of a
maintenance job, so read polling stays side-effect free.
"""
from typing import Dict

from sqlalchemy.orm import Session

from app.models.table import CafeTable
from app.models.session import GameSession
from app.models.order import Order


def cleanup_stale_table_state(db: Session) -> Dict[str, int]:
    """Delete orphaned/cancelled orders and repair stale table/session pointers.

    Safe to run repeatedly. Returns a small summary of what was changed.
    """
    deleted_cancelled_orders = 0
    deleted_leftover_orders = 0
    repaired_tables = 0
    repaired_sessions = 0

    # 1) Delete fully cancelled orders (order cancelled, payment cancelled, or
    #    belonging to a cancelled session).
    cancelled_session_ids = db.query(GameSession.id).filter(GameSession.status == "cancelled")
    cancelled_orders = db.query(Order).filter(
        (Order.status == "cancelled") |
        (Order.payment_status == "cancelled") |
        (Order.session_id.in_(cancelled_session_ids))
    ).all()
    for order in cancelled_orders:
        db.delete(order)
        deleted_cancelled_orders += 1

    # 2) Delete leftover unpaid orders on Available tables that are not tied to
    #    any session.
    avail_table_ids = [row[0] for row in db.query(CafeTable.id).filter(CafeTable.status == "Available").all()]
    if avail_table_ids:
        leftover_orders = db.query(Order).filter(
            Order.table_id.in_(avail_table_ids),
            Order.session_id.is_(None),
            Order.payment_status.in_(["unpaid", "pending", "cancelled"]),
        ).all()
        for order in leftover_orders:
            db.delete(order)
            deleted_leftover_orders += 1

    db.flush()

    # 3) Repair tables pointing at a missing or non-active session.
    tables_with_session = db.query(CafeTable).filter(CafeTable.current_session_id.isnot(None)).all()
    if tables_with_session:
        session_ids = {t.current_session_id for t in tables_with_session}
        active_session_ids = {
            row[0] for row in db.query(GameSession.id).filter(
                GameSession.id.in_(session_ids),
                GameSession.status == "active",
            ).all()
        }
        for table in tables_with_session:
            if table.current_session_id not in active_session_ids:
                table.current_session_id = None
                if table.status == "Occupied":
                    table.status = "Available"
                repaired_tables += 1

    # 4) Repair active sessions whose table_id drifted (e.g. after a transfer).
    table_by_session = {
        t.current_session_id: t.id
        for t in db.query(CafeTable).filter(CafeTable.current_session_id.isnot(None)).all()
    }
    if table_by_session:
        active_sessions = db.query(GameSession).filter(
            GameSession.id.in_(list(table_by_session.keys())),
            GameSession.status == "active",
        ).all()
        for session in active_sessions:
            expected_table_id = table_by_session.get(session.id)
            if expected_table_id is not None and session.table_id != expected_table_id:
                session.table_id = expected_table_id
                repaired_sessions += 1

    db.commit()

    return {
        "deleted_cancelled_orders": deleted_cancelled_orders,
        "deleted_leftover_orders": deleted_leftover_orders,
        "repaired_tables": repaired_tables,
        "repaired_sessions": repaired_sessions,
    }
