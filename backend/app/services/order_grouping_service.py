"""
Canonical Order-Item Grouping, Safe Open-Order Normalization,
Counter-Based Partial Settlement, and Grouped Invoice Display Service.

Single source of truth for both board-game and non-board-game open tables.
"""
from typing import Any, Dict, Iterable, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem, Product
from app.models.invoice import InvoiceItem
from app.services.receipt_renderer import sanitize_item_note


def normalize_item_note(note: Optional[str]) -> Optional[str]:
    """Normalize an item note/modifier so blank/whitespace notes map to None."""
    cleaned = sanitize_item_note(note)
    if not cleaned:
        return None
    collapsed = " ".join(cleaned.split())
    return collapsed if collapsed else None


def _round_price(val: Any) -> float:
    try:
        return round(float(val or 0.0), 2)
    except (TypeError, ValueError):
        return 0.0


def order_item_group_key(
    *,
    product_id: Optional[int],
    participant_id: Optional[int],
    is_shared: bool,
    unit_price: float,
    price_at_time_of_invoice: Optional[float] = None,
    notes: Optional[str] = None,
    title: Optional[str] = None,
) -> Tuple[Any, ...]:
    """
    Canonical billing compatibility key for grouping order items.
    Two unpaid order items are grouped ONLY when they share the exact same
    product, participant allocation, shared flag, unit price, invoice price snapshot,
    and normalized note/modifier.
    """
    norm_unit = _round_price(unit_price)
    norm_snap = _round_price(price_at_time_of_invoice if price_at_time_of_invoice is not None else norm_unit)
    norm_note = normalize_item_note(notes) or ""
    return (
        int(product_id) if product_id is not None else None,
        int(participant_id) if participant_id is not None else None,
        bool(is_shared),
        norm_unit,
        norm_snap,
        norm_note,
        (title or "").strip() if product_id is None else "",
    )


def get_order_item_group_key(item: OrderItem) -> Tuple[Any, ...]:
    return order_item_group_key(
        product_id=item.product_id,
        participant_id=item.participant_id,
        is_shared=bool(getattr(item, "is_shared", False)),
        unit_price=float(item.unit_price or 0.0),
        price_at_time_of_invoice=getattr(item, "price_at_time_of_invoice", None),
        notes=getattr(item, "notes", None),
    )


def upsert_order_item(
    db: Session,
    order: Order,
    *,
    product_id: int,
    quantity: int,
    unit_price: float,
    participant_id: Optional[int] = None,
    is_shared: bool = False,
    notes: Optional[str] = None,
    existing_items: Optional[List[OrderItem]] = None,
) -> OrderItem:
    """
    Adds `quantity` units of a product to `order` using quantity-based grouping:
    - If a compatible unpaid OrderItem already exists on `order`, increments its quantity
      and recalculates total_price + bumps version.
    - Otherwise creates ONE OrderItem row with `quantity=qty`.
    Never creates one row per unit.
    """
    qty = int(quantity) if (quantity and int(quantity) > 0) else 1
    unit_p = _round_price(unit_price)
    clean_note = normalize_item_note(notes)
    target_key = order_item_group_key(
        product_id=product_id,
        participant_id=participant_id,
        is_shared=bool(is_shared),
        unit_price=unit_p,
        price_at_time_of_invoice=unit_p,
        notes=clean_note,
    )

    candidates = (
        existing_items
        if existing_items is not None
        else db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    )
    for cand in candidates:
        if getattr(cand, "is_paid", False):
            continue
        if get_order_item_group_key(cand) == target_key:
            cand.quantity = int(cand.quantity or 0) + qty
            cand.total_price = _round_price(float(cand.unit_price or unit_p) * cand.quantity)
            cand.version = int(getattr(cand, "version", 1) or 1) + 1
            return cand

    new_item = OrderItem(
        order_id=order.id,
        product_id=product_id,
        participant_id=participant_id,
        is_shared=bool(is_shared),
        quantity=qty,
        unit_price=unit_p,
        price_at_time_of_invoice=unit_p,
        total_price=_round_price(unit_p * qty),
        is_paid=False,
        notes=clean_note,
        version=1,
    )
    db.add(new_item)
    if existing_items is not None:
        existing_items.append(new_item)
    return new_item


def merge_duplicate_item_if_needed(db: Session, order: Order, edited_item: OrderItem) -> OrderItem:
    """
    After editing an unpaid OrderItem (e.g. changing notes or participant_id),
    if it now shares the exact grouping key with another unpaid OrderItem on the same order,
    merge them into the earlier row and remove the duplicate.
    """
    if getattr(edited_item, "is_paid", False):
        return edited_item

    target_key = get_order_item_group_key(edited_item)
    siblings = (
        db.query(OrderItem)
        .filter(OrderItem.order_id == order.id, OrderItem.id != edited_item.id)
        .all()
    )
    for sib in siblings:
        if getattr(sib, "is_paid", False):
            continue
        if get_order_item_group_key(sib) == target_key:
            sib.quantity = int(sib.quantity or 0) + int(edited_item.quantity or 0)
            sib.total_price = _round_price(float(sib.unit_price or 0.0) * sib.quantity)
            sib.version = int(getattr(sib, "version", 1) or 1) + 1
            db.delete(edited_item)
            return sib
    return edited_item


def normalize_open_orders(
    db: Session,
    *,
    table_id: Optional[int] = None,
    session_id: Optional[int] = None,
    commit: bool = False,
) -> Dict[str, int]:
    """
    Safely normalizes existing open/active orders (`status != 'cancelled'` and
    `payment_status in ('unpaid', 'partial')`) by merging compatible duplicate unpaid
    OrderItem rows into a single grouped row with summed quantity & total_price.

    Data integrity guarantees:
    - Never touches paid or cancelled orders.
    - Never touches paid (`is_paid=True`) OrderItem rows.
    - Never deletes an OrderItem already referenced by any InvoiceItem.order_item_id.
    - Never merges lines with different notes/modifiers, unit prices, price snapshots,
      participant allocations, or shared flags.
    """
    query = db.query(Order).filter(
        Order.status != "cancelled",
        Order.payment_status.in_(["unpaid", "partial"]),
    )
    if table_id is not None:
        query = query.filter(Order.table_id == table_id)
    if session_id is not None:
        query = query.filter(Order.session_id == session_id)

    open_orders = query.all()
    orders_checked = 0
    rows_merged = 0
    rows_deleted = 0

    # Collect referenced order_item_ids in InvoiceItem to guarantee zero FK breakage
    referenced_ids = set()
    try:
        ref_rows = db.query(InvoiceItem.order_item_id).filter(InvoiceItem.order_item_id.isnot(None)).all()
        for r in ref_rows:
            val = r[0] if isinstance(r, (tuple, list)) else getattr(r, "order_item_id", None)
            if val is not None:
                referenced_ids.add(int(val))
    except Exception:
        # Fallback if compat layer does not support column projection
        for inv_it in db.query(InvoiceItem).all():
            if getattr(inv_it, "order_item_id", None) is not None:
                referenced_ids.add(int(inv_it.order_item_id))

    for order in open_orders:
        orders_checked += 1
        items = sorted(list(order.items or []), key=lambda x: int(x.id or 0))
        groups: Dict[Tuple[Any, ...], OrderItem] = {}
        order_changed = False

        for it in items:
            if getattr(it, "is_paid", False):
                continue
            # Normalize blank notes to None for consistency
            clean_note = normalize_item_note(getattr(it, "notes", None))
            if getattr(it, "notes", None) != clean_note:
                it.notes = clean_note
                order_changed = True

            key = get_order_item_group_key(it)
            if key not in groups:
                groups[key] = it
            else:
                # Never delete an item already linked to an invoice
                if it.id in referenced_ids:
                    continue
                primary = groups[key]
                primary.quantity = int(primary.quantity or 0) + int(it.quantity or 0)
                primary.total_price = _round_price(float(primary.unit_price or 0.0) * primary.quantity)
                primary.version = int(getattr(primary, "version", 1) or 1) + 1
                db.delete(it)
                rows_merged += 1
                rows_deleted += 1
                order_changed = True

        if order_changed:
            db.flush()
            remaining = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
            order.total_price = _round_price(sum(float(x.total_price or 0.0) for x in remaining))

    if commit and (rows_merged > 0 or rows_deleted > 0):
        db.commit()

    return {
        "orders_checked": orders_checked,
        "rows_merged": rows_merged,
        "rows_deleted": rows_deleted,
    }


def parse_quantity_map(raw_map: Optional[Dict[Any, Any]]) -> Optional[Dict[int, int]]:
    """Parse and validate a `{order_item_id: quantity}` map from request payload."""
    if raw_map is None:
        return None
    parsed: Dict[int, int] = {}
    for k, v in raw_map.items():
        try:
            item_id = int(k)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="شناسه آیتم سفارش نامعتبر است",
            )
        if isinstance(v, bool):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="تعداد انتخابی برای تسویه باید عدد صحیح باشد",
            )
        try:
            fv = float(v)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="تعداد انتخابی برای تسویه نامعتبر است",
            )
        if not fv.is_integer() or int(fv) < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="تعداد انتخابی برای تسویه باید عدد صحیح و نامنفی باشد",
            )
        parsed[item_id] = int(fv)
    return parsed


def parse_version_map(raw_map: Optional[Dict[Any, Any]]) -> Optional[Dict[int, int]]:
    if raw_map is None:
        return None
    parsed: Dict[int, int] = {}
    for k, v in raw_map.items():
        try:
            parsed[int(k)] = int(v)
        except (TypeError, ValueError):
            continue
    return parsed


def resolve_and_apply_partial_order_settlement(
    db: Session,
    *,
    orders: List[Order],
    all_unpaid_items: List[OrderItem],
    selected_order_item_ids: Optional[List[int]] = None,
    selected_order_item_quantities: Optional[Dict[Any, Any]] = None,
    expected_item_versions: Optional[Dict[Any, Any]] = None,
) -> Tuple[List[Dict[str, Any]], float, List[OrderItem]]:
    """
    Validates and applies counter-based (or legacy ID-based) partial/full settlement
    for cafe order items on both board-game and non-board-game open tables.

    Concurrency & integrity protection:
    - Rejects stale item versions with HTTP 409 Conflict.
    - Rejects any selected quantity exceeding currently unpaid quantity with HTTP 409 Conflict.
    - Rejects settling items already paid/removed by a concurrent transaction with HTTP 409 Conflict.
    - When settling 0 < q < item.quantity:
      * Reduces the open item's quantity by q (keeping remaining quantity on the open table).
      * Creates a paid OrderItem slice of quantity q on the same Order for accounting/FK linkage.
      * Emits ONE grouped invoice entry of quantity q.
    - When settling q == item.quantity:
      * Marks the existing OrderItem is_paid=True and emits ONE grouped invoice entry.

    Returns:
      (settled_entries, total_orders_fee, remaining_unpaid_items)
    """
    qty_map = parse_quantity_map(selected_order_item_quantities)
    ver_map = parse_version_map(expected_item_versions) or {}

    unpaid_by_id: Dict[int, OrderItem] = {int(it.id): it for it in all_unpaid_items}

    # Build requested {item_id: settle_qty}
    requested_quantities: Dict[int, int] = {}
    if qty_map is not None:
        for item_id, req_qty in qty_map.items():
            if req_qty <= 0:
                continue
            item = unpaid_by_id.get(item_id)
            if item is None:
                # Could have been concurrently settled or deleted
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="یکی از اقلام انتخاب‌شده قبلاً تسویه یا تغییر یافته است؛ لطفاً صفحه را تازه‌سازی کنید",
                )
            avail = int(item.quantity or 0)
            if getattr(item, "is_paid", False) or avail <= 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"قلم «{item.title}» قبلاً تسویه شده است",
                )
            if item_id in ver_map and int(getattr(item, "version", 1) or 1) != ver_map[item_id]:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"تعداد قلم «{item.title}» به‌صورت همزمان تغییر کرده است؛ لطفاً صفحه را تازه‌سازی کنید",
                )
            if req_qty > avail:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"تعداد انتخابی برای «{item.title}» ({req_qty}) بیشتر از تعداد تسویه‌نشده موجود ({avail}) است",
                )
            requested_quantities[item_id] = req_qty
    elif selected_order_item_ids is not None:
        seen = set()
        for raw_id in selected_order_item_ids:
            item_id = int(raw_id)
            if item_id in seen:
                continue
            seen.add(item_id)
            item = unpaid_by_id.get(item_id)
            if item is None:
                continue
            if item_id in ver_map and int(getattr(item, "version", 1) or 1) != ver_map[item_id]:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"تعداد قلم «{item.title}» به‌صورت همزمان تغییر کرده است؛ لطفاً صفحه را تازه‌سازی کنید",
                )
            avail = int(item.quantity or 0)
            if avail > 0 and not getattr(item, "is_paid", False):
                requested_quantities[item_id] = avail
    else:
        for item in all_unpaid_items:
            avail = int(item.quantity or 0)
            if avail > 0 and not getattr(item, "is_paid", False):
                if int(item.id) in ver_map and int(getattr(item, "version", 1) or 1) != ver_map[int(item.id)]:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"تعداد قلم «{item.title}» به‌صورت همزمان تغییر کرده است؛ لطفاً صفحه را تازه‌سازی کنید",
                    )
                requested_quantities[int(item.id)] = avail

    settled_entries: List[Dict[str, Any]] = []
    total_orders_fee = 0.0

    for item in all_unpaid_items:
        settle_qty = requested_quantities.get(int(item.id), 0)
        if settle_qty <= 0:
            continue

        avail_qty = int(item.quantity or 0)
        unit_p = float(item.unit_price or 0.0)
        snap_p = float(getattr(item, "price_at_time_of_invoice", None) if getattr(item, "price_at_time_of_invoice", None) is not None else unit_p)
        prod_title = (
            item.product.persian_name
            if (getattr(item, "product", None) and getattr(item.product, "persian_name", None))
            else getattr(item, "title", None)
        ) or f"آیتم #{item.product_id}"
        item_notes = normalize_item_note(getattr(item, "notes", None))

        if settle_qty == avail_qty:
            # Settle entire grouped line
            line_total = _round_price(float(item.total_price or (unit_p * settle_qty)))
            item.is_paid = True
            item.version = int(getattr(item, "version", 1) or 1) + 1
            settled_oi = item
        else:
            # Partial quantity settlement: decrement open item, record paid slice on same order
            remaining_qty = avail_qty - settle_qty
            line_total = _round_price(unit_p * settle_qty)
            item.quantity = remaining_qty
            item.total_price = _round_price(unit_p * remaining_qty)
            item.version = int(getattr(item, "version", 1) or 1) + 1

            settled_oi = OrderItem(
                order_id=item.order_id,
                product_id=item.product_id,
                participant_id=item.participant_id,
                is_shared=bool(getattr(item, "is_shared", False)),
                quantity=settle_qty,
                unit_price=unit_p,
                price_at_time_of_invoice=snap_p,
                total_price=line_total,
                is_paid=True,
                notes=item_notes,
                version=1,
            )
            db.add(settled_oi)
            db.flush()

        total_orders_fee += line_total
        settled_entries.append({
            "order_item_id": settled_oi.id,
            "source_order_item_id": item.id,
            "product_id": item.product_id,
            "participant_id": item.participant_id,
            "title": prod_title,
            "quantity": int(settle_qty),
            "unit_price": unit_p,
            "price_at_time_of_invoice": snap_p,
            "total_price": line_total,
            "notes": item_notes,
        })

    db.flush()

    # Update payment_status on all affected orders
    for order in orders:
        ord_items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
        if not ord_items:
            continue
        all_paid = all(getattr(x, "is_paid", False) for x in ord_items)
        any_paid = any(getattr(x, "is_paid", False) for x in ord_items)
        if all_paid:
            order.payment_status = "paid"
        elif any_paid:
            order.payment_status = "partial"
        else:
            order.payment_status = "unpaid"

    remaining_unpaid_items = [
        it for it in all_unpaid_items
        if not getattr(it, "is_paid", False) and int(it.quantity or 0) > 0
    ]

    return settled_entries, _round_price(total_orders_fee), remaining_unpaid_items


def group_invoice_items_for_display(items: Iterable[Any]) -> List[Dict[str, Any]]:
    """
    Safely groups compatible product line items for invoice/pre-invoice/receipt/export
    rendering WITHOUT mutating any database records.

    Preserves separate lines whenever title/product_id, unit_price, or normalized notes differ.
    """
    grouped: List[Dict[str, Any]] = []
    index_by_key: Dict[Tuple[Any, ...], int] = {}

    for raw in (items or []):
        if isinstance(raw, dict):
            item_type = raw.get("item_type", "product")
            product_id = raw.get("product_id")
            title = str(raw.get("title") or raw.get("product_name") or raw.get("persian_name") or "آیتم").strip()
            qty = float(raw.get("quantity") if raw.get("quantity") is not None else 1.0)
            tot = float(raw.get("total_price") or 0.0)
            unit_p = float(raw.get("unit_price") if raw.get("unit_price") is not None else (tot / max(1.0, qty)))
            notes = normalize_item_note(raw.get("notes"))
        else:
            item_type = getattr(raw, "item_type", "product")
            product_id = getattr(raw, "product_id", None)
            title = str(getattr(raw, "title", None) or "آیتم").strip()
            qty = float(getattr(raw, "quantity", 1.0) or 1.0)
            tot = float(getattr(raw, "total_price", 0.0) or 0.0)
            unit_p = float(getattr(raw, "unit_price", 0.0) if getattr(raw, "unit_price", None) is not None else (tot / max(1.0, qty)))
            notes = normalize_item_note(getattr(raw, "notes", None))

        if qty <= 0:
            continue

        # Never merge game_service rows with product rows
        if item_type == "game_service":
            grouped.append({
                "item_type": "game_service",
                "product_id": product_id,
                "title": title,
                "quantity": qty,
                "unit_price": unit_p,
                "total_price": tot,
                "notes": notes,
            })
            continue

        key = (
            int(product_id) if product_id is not None else None,
            title,
            _round_price(unit_p),
            notes or "",
        )
        if key in index_by_key:
            existing = grouped[index_by_key[key]]
            existing["quantity"] = round(float(existing["quantity"]) + qty, 4)
            existing["total_price"] = _round_price(float(existing["total_price"]) + tot)
        else:
            index_by_key[key] = len(grouped)
            grouped.append({
                "item_type": item_type or "product",
                "product_id": product_id,
                "title": title,
                "quantity": qty,
                "unit_price": _round_price(unit_p),
                "total_price": _round_price(tot),
                "notes": notes,
            })

    return grouped
