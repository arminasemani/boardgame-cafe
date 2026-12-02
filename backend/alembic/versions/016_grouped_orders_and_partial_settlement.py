"""add order_items.version and normalize duplicate unpaid open order lines

Revision ID: 016_grouped_orders_and_partial_settlement
Revises: 015_normal_cafe_mode
Create Date: 2026-12-01 10:30:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "016_grouped_orders_and_partial_settlement"
down_revision = "015_normal_cafe_mode"
branch_labels = None
depends_on = None


def _normalize_note(val):
    if val is None:
        return None
    s = " ".join(str(val).strip().split())
    return s if s else None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "order_items" not in tables:
        return

    # 1. Add optimistic concurrency `version` column to order_items if missing
    cols = {c["name"] for c in inspector.get_columns("order_items")}
    if "version" not in cols:
        op.add_column(
            "order_items",
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        )

    # 2. Safely normalize existing OPEN orders (unpaid / partial, non-cancelled)
    #    Never touch paid/cancelled orders, paid order_items, or historical invoices.
    if "orders" not in tables:
        return

    referenced_item_ids = set()
    if "invoice_items" in tables:
        ref_rows = bind.execute(
            sa.text("SELECT DISTINCT order_item_id FROM invoice_items WHERE order_item_id IS NOT NULL")
        ).fetchall()
        referenced_item_ids = {int(r[0]) for r in ref_rows if r[0] is not None}

    open_orders = bind.execute(
        sa.text(
            "SELECT id FROM orders "
            "WHERE status != 'cancelled' AND payment_status IN ('unpaid', 'partial')"
        )
    ).fetchall()

    for (order_id,) in open_orders:
        rows = bind.execute(
            sa.text(
                "SELECT id, product_id, participant_id, is_shared, quantity, unit_price, "
                "price_at_time_of_invoice, total_price, is_paid, notes "
                "FROM order_items WHERE order_id = :oid ORDER BY id ASC"
            ),
            {"oid": order_id},
        ).fetchall()

        groups = {}
        order_modified = False

        for row in rows:
            item_id = int(row[0])
            product_id = row[1]
            participant_id = row[2]
            is_shared = bool(row[3])
            quantity = int(row[4] or 1)
            unit_price = round(float(row[5] or 0.0), 2)
            snap_price = round(float(row[6] if row[6] is not None else unit_price), 2)
            is_paid = bool(row[8])
            norm_note = _normalize_note(row[9])

            if is_paid:
                continue

            key = (
                int(product_id) if product_id is not None else None,
                int(participant_id) if participant_id is not None else None,
                is_shared,
                unit_price,
                snap_price,
                norm_note or "",
            )

            if key not in groups:
                groups[key] = {
                    "id": item_id,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "note": norm_note,
                    "dirty": (row[9] != norm_note),
                }
            else:
                if item_id in referenced_item_ids:
                    # Preserve rows already referenced by invoice_items
                    continue
                primary = groups[key]
                primary["quantity"] += quantity
                primary["dirty"] = True
                bind.execute(
                    sa.text("DELETE FROM order_items WHERE id = :iid"),
                    {"iid": item_id},
                )
                order_modified = True

        for grp in groups.values():
            if grp["dirty"]:
                new_total = round(grp["unit_price"] * grp["quantity"], 2)
                bind.execute(
                    sa.text(
                        "UPDATE order_items "
                        "SET quantity = :qty, total_price = :tot, notes = :notes, version = version + 1 "
                        "WHERE id = :iid"
                    ),
                    {
                        "qty": grp["quantity"],
                        "tot": new_total,
                        "notes": grp["note"],
                        "iid": grp["id"],
                    },
                )
                order_modified = True

        if order_modified:
            new_ord_total = bind.execute(
                sa.text("SELECT COALESCE(SUM(total_price), 0) FROM order_items WHERE order_id = :oid"),
                {"oid": order_id},
            ).scalar()
            bind.execute(
                sa.text("UPDATE orders SET total_price = :tot WHERE id = :oid"),
                {"tot": round(float(new_ord_total or 0.0), 2), "oid": order_id},
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "order_items" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("order_items")}
        if "version" in cols:
            op.drop_column("order_items", "version")
