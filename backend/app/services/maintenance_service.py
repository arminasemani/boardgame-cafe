"""On-demand maintenance for stale table/session/order state.

This logic used to run inside the polled ``GET /tables/visual`` handler, which
turned a read endpoint into a writer (and committed on every poll). It now runs
only when explicitly requested (admin maintenance endpoint) or as part of a
maintenance job, so read polling stays side-effect free.
"""
from datetime import datetime
from typing import Dict

from sqlalchemy.orm import Session

from app.models.table import CafeTable
from app.models.session import GameSession, SessionParticipant
from app.models.order import Order
from app.models.invoice import Invoice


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


def reconcile_dashboard_state(db: Session) -> Dict[str, int]:
    """Repair data drift that the dashboard used to fix on every poll.

    This is the self-healing that previously ran inside ``GET /reports/dashboard``
    (with per-invoice commits). It now runs only from the admin maintenance
    endpoint, so read polling never mutates data. Safe to run repeatedly.
    """
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    paid_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.created_at >= today_start,
            Invoice.is_voided == False,
            Invoice.is_deleted == False,
            Invoice.status.notin_(["VOID", "CANCELLED"]),
            Invoice.payment_status.in_(["paid", "PAID"]),
        )
        .all()
    )

    healed_sessions = 0
    healed_participants = 0
    adjusted_invoices = 0

    participant_ids = set()
    for inv in paid_invoices:
        if inv.session and inv.session.status == "cancelled":
            inv.session.status = "completed"
            healed_sessions += 1
        if inv.participant_id:
            participant_ids.add(inv.participant_id)
        for item in inv.items:
            if item.item_type == "game_service" and item.participant_id:
                participant_ids.add(item.participant_id)

        item_game_fee = sum(float(it.total_price or 0.0) for it in inv.items if it.item_type == "game_service")
        if item_game_fee > float(inv.game_service_fee or 0.0):
            diff = item_game_fee - float(inv.game_service_fee or 0.0)
            inv.game_service_fee = item_game_fee
            inv.subtotal = float(inv.subtotal or 0.0) + diff
            inv.final_amount = max(0.0, float(inv.final_amount or 0.0) + diff)
            adjusted_invoices += 1

    if participant_ids:
        cancelled = (
            db.query(SessionParticipant)
            .filter(SessionParticipant.id.in_(participant_ids), SessionParticipant.status == "cancelled")
            .all()
        )
        for p in cancelled:
            p.status = "completed"
            healed_participants += 1

    db.commit()

    try:
        from app.services.dashboard_service import clear_dashboard_cache
        clear_dashboard_cache()
    except Exception:
        pass

    return {
        "healed_cancelled_sessions": healed_sessions,
        "healed_cancelled_participants": healed_participants,
        "adjusted_invoices": adjusted_invoices,
    }
