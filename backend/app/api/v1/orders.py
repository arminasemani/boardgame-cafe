from app.services.session_service import validate_payment_method
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.api.deps import get_db, get_current_user, require_staff_or_above, require_salon_or_above
from app.models.user import User
from app.models.order import Order, OrderItem, Product
from app.models.table import CafeTable
from app.models.customer import Customer
from app.schemas.order import OrderOut, OrderCreate, OrderItemCreate, OrderItemUpdate, OrderItemOut
from app.services.audit_service import log_action
from app.services.receipt_renderer import sanitize_item_note
from app.services.billing_service import get_tax_settings, get_points_award_rate, recalculate_customer_stats
from app.services.customer_service import award_customer_points

router = APIRouter()

@router.get("", response_model=List[OrderOut])
def list_orders(
    table_id: Optional[int] = None,
    session_id: Optional[int] = None,
    customer_id: Optional[int] = None,
    payment_status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Order)
    if table_id:
        query = query.filter(Order.table_id == table_id)
    if session_id:
        query = query.filter(Order.session_id == session_id)
    if customer_id:
        query = query.filter(Order.customer_id == customer_id)
    if payment_status:
        query = query.filter(Order.payment_status == payment_status)
    return query.order_by(desc(Order.created_at)).offset(skip).limit(limit).all()

@router.get("/{order_id}", response_model=OrderOut)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="سفارش یافت نشد")
    return order

@router.post("", response_model=OrderOut)
def create_order(
    order_in: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    if not order_in.items:
        raise HTTPException(status_code=400, detail="حداقل یک قلم کالا در سفارش الزامی است")

    if not order_in.table_id:
        raise HTTPException(
            status_code=400,
            detail="انتخاب میز جهت ثبت سفارش الزامی است. امکان ثبت سفارش بیرون‌بر وجود ندارد."
        )

    tbl = db.query(CafeTable).filter(CafeTable.id == order_in.table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="میز انتخاب‌شده یافت نشد")

    order = Order(
        table_id=order_in.table_id,
        session_id=order_in.session_id,
        customer_id=order_in.customer_id,
        staff_user_id=current_user.id,
        status="delivered",
        payment_status="unpaid",
        notes=order_in.notes
    )
    db.add(order)
    db.flush()

    total_price = 0.0
    for it in order_in.items:
        prod = db.query(Product).filter(Product.id == it.product_id).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"کالای با شناسه {it.product_id} یافت نشد")
        if not bool(getattr(prod, "is_available", True)):
            raise HTTPException(
                status_code=400,
                detail=f"کالای «{prod.persian_name}» در حال حاضر در منو غیرفعال است و امکان ثبت سفارش برای آن وجود ندارد"
            )
        
        unit_p = it.unit_price if it.unit_price is not None else prod.price
        qty = int(it.quantity) if (it.quantity and it.quantity > 0) else 1
        for _ in range(qty):
            total_price += unit_p
            item_row = OrderItem(
                order_id=order.id,
                product_id=prod.id,
                participant_id=it.participant_id,
                is_shared=it.is_shared,
                quantity=1,
                unit_price=unit_p,
                total_price=unit_p,
                notes=sanitize_item_note(getattr(it, 'notes', None))
            )
            db.add(item_row)

    order.total_price = total_price
    db.commit()
    db.refresh(order)

    log_action(
        db,
        username=current_user.username,
        action="CREATE_ORDER",
        entity="Order",
        entity_id=str(order.id),
        details=f"ثبت سفارش کافه به مبلغ {int(total_price):,} تومان برای میز {order.table_id or 'عمومی'}",
        user_id=current_user.id
    )
    return order

@router.put("/{order_id}/items/{item_id}", response_model=OrderOut)
def update_order_item(
    order_id: int,
    item_id: int,
    item_in: OrderItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="سفارش یافت نشد")
    if order.payment_status == "paid" or order.status == "cancelled":
        raise HTTPException(status_code=400, detail="امکان ویرایش سفارش تسویه‌شده یا لغوشده وجود ندارد")

    item = db.query(OrderItem).filter(OrderItem.id == item_id, OrderItem.order_id == order_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="آیتم سفارش یافت نشد")
    if getattr(item, "is_paid", False):
        raise HTTPException(status_code=400, detail="امکان ویرایش آیتم تسویه‌شده وجود ندارد")

    old_qty = item.quantity
    if current_user.role == "salon" and (item_in.quantity <= 0 or item_in.quantity < old_qty):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="نقش سالن دار مجاز به حذف یا کاهش تعداد آیتم از میز/فاکتور نیست",
        )
    if item_in.quantity <= 0:
        db.delete(item)
    else:
        item.quantity = item_in.quantity
        item.total_price = item.unit_price * item_in.quantity
        if item_in.participant_id is not None:
            item.participant_id = item_in.participant_id
        if item_in.is_shared is not None:
            item.is_shared = item_in.is_shared
        if getattr(item_in, 'notes', None) is not None:
            item.notes = sanitize_item_note(item_in.notes)

    db.flush()

    remaining_items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    order.total_price = sum(it.total_price for it in remaining_items)
    db.commit()
    db.refresh(order)

    log_action(
        db,
        username=current_user.username,
        action="EDIT_ORDER_ITEM",
        entity="Order",
        entity_id=str(order.id),
        details=f"تغییر تعداد آیتم {item_id} در سفارش {order_id} از {old_qty} به {item_in.quantity}",
        user_id=current_user.id
    )
    return order

@router.post("/{order_id}/items", response_model=OrderOut)
def add_item_to_order(
    order_id: int,
    item_in: OrderItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="سفارش یافت نشد")
    if order.payment_status == "paid" or order.status == "cancelled":
        raise HTTPException(status_code=400, detail="امکان افزودن آیتم به سفارش تسویه‌شده یا لغوشده وجود ندارد")

    prod = db.query(Product).filter(Product.id == item_in.product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="کالا یافت نشد")
    if not bool(getattr(prod, "is_available", True)):
        raise HTTPException(
            status_code=400,
            detail=f"کالای «{prod.persian_name}» در حال حاضر در منو غیرفعال است و امکان افزودن آن به سفارش وجود ندارد"
        )

    unit_p = item_in.unit_price if item_in.unit_price is not None else prod.price
    qty = int(item_in.quantity) if (item_in.quantity and item_in.quantity > 0) else 1

    for _ in range(qty):
        new_item = OrderItem(
            order_id=order.id,
            product_id=prod.id,
            participant_id=item_in.participant_id,
            is_shared=item_in.is_shared,
            quantity=1,
            unit_price=unit_p,
            total_price=unit_p,
            notes=sanitize_item_note(getattr(item_in, 'notes', None))
        )
        db.add(new_item)
    db.flush()

    order.total_price = sum(it.total_price for it in order.items)
    db.commit()
    db.refresh(order)

    log_action(
        db,
        username=current_user.username,
        action="ADD_ORDER_ITEM",
        entity="Order",
        entity_id=str(order.id),
        details=f"افزودن کالای {prod.persian_name} ({item_in.quantity} عدد) به سفارش {order.id}",
        user_id=current_user.id
    )
    return order

@router.delete("/{order_id}/items/{item_id}", response_model=OrderOut)
def delete_order_item(
    order_id: int,
    item_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff_or_above)
):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="سفارش یافت نشد")
    if order.payment_status == "paid" or order.status == "cancelled":
        raise HTTPException(status_code=400, detail="امکان حذف آیتم از سفارش تسویه‌شده یا لغوشده وجود ندارد")

    item = db.query(OrderItem).filter(OrderItem.id == item_id, OrderItem.order_id == order_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="آیتم سفارش یافت نشد")
    if getattr(item, "is_paid", False):
        raise HTTPException(status_code=400, detail="امکان حذف آیتم تسویه‌شده وجود ندارد")

    db.delete(item)
    db.flush()

    order.total_price = sum(it.total_price for it in order.items)
    db.commit()
    db.refresh(order)

    log_action(
        db,
        username=current_user.username,
        action="DELETE_ORDER_ITEM",
        entity="Order",
        entity_id=str(order.id),
        details=f"حذف آیتم {item_id} از سفارش {order_id}",
        user_id=current_user.id
    )
    return order

@router.post("/{order_id}/pay", response_model=OrderOut)
def pay_order(
    order_id: int,
    payment_method: str = Query("card"),
    tax_enabled: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_salon_or_above)
):
    order = db.query(Order).filter(Order.id == order_id).with_for_update().first()
    if not order:
        raise HTTPException(status_code=404, detail="سفارش یافت نشد")
    if order.status == "cancelled":
        raise HTTPException(status_code=400, detail="امکان تسویه سفارش لغوشده وجود ندارد")
    if order.payment_status == "paid":
        raise HTTPException(status_code=400, detail="این سفارش قبلاً تسویه شده است")

    unpaid_items = [it for it in order.items if not getattr(it, "is_paid", False)]
    if not unpaid_items:
        raise HTTPException(status_code=400, detail="هیچ آیتم تسویه‌نشده‌ای در این سفارش وجود ندارد")

    payment_method = validate_payment_method(db, payment_method)

    unpaid_total = float(sum(float(it.total_price or 0.0) for it in unpaid_items))
    order.payment_status = "paid"
    for it in unpaid_items:
        it.is_paid = True

    tax_available, cfg_tax_rate, cfg_tax_label = get_tax_settings(db)
    apply_tax = (bool(tax_enabled) and tax_available) if tax_enabled is not None else tax_available
    inv_tax_rate = cfg_tax_rate if apply_tax else 0.0
    inv_tax_label = cfg_tax_label if apply_tax else None
    inv_tax_amount = round(unpaid_total * (inv_tax_rate / 100.0)) if apply_tax else 0.0
    final_amount = max(0.0, unpaid_total + inv_tax_amount)

    pts = 0
    cust_obj = None
    if order.customer_id:
        cust_obj = db.query(Customer).filter(Customer.id == order.customer_id).first()
        if cust_obj:
            pts_rate = get_points_award_rate(db)
            pts = int(unpaid_total * pts_rate / 100.0)

    from app.models.invoice import Invoice, InvoiceItem, Payment
    now = datetime.utcnow()
    inv_num = f"INV-ORD-{order.id}-{int(now.timestamp())}"
    inv = Invoice(
        invoice_number=inv_num,
        session_id=order.session_id,
        table_id=order.table_id,
        customer_id=order.customer_id,
        created_by_id=current_user.id,
        status="PAID",
        payment_status="paid",
        payment_method=payment_method,
        subtotal=unpaid_total,
        orders_fee=unpaid_total,
        tax_rate=inv_tax_rate,
        tax_amount=inv_tax_amount,
        tax_label=inv_tax_label,
        final_amount=final_amount,
        points_earned=pts,
        created_at=now,
        notes=f"تسویه سفارش کافه شماره {order.id}"
    )
    db.add(inv)
    db.flush()

    for it in unpaid_items:
        db.add(InvoiceItem(
            invoice_id=inv.id,
            item_type="product",
            product_id=it.product_id,
            order_item_id=it.id,
            title=it.title,
            quantity=float(it.quantity),
            unit_price=float(it.unit_price),
            total_price=float(it.total_price)
        ))
    db.add(Payment(
        invoice_id=inv.id,
        amount=final_amount,
        payment_method=payment_method,
        status="success",
        staff_user_id=current_user.id,
        created_at=now
    ))
    db.flush()

    if cust_obj and pts > 0:
        award_customer_points(
            db,
            cust_obj,
            pts,
            reason=f"امتیاز فاکتور کافه {inv_num} (سفارش #{order.id})",
            session_id=order.session_id
        )

    from app.services.inventory_service import deduct_inventory_for_invoice
    deduct_inventory_for_invoice(db, inv, user_id=current_user.id)

    db.commit()
    if order.customer_id:
        try:
            recalculate_customer_stats(db, order.customer_id)
            db.commit()
        except Exception:
            db.rollback()
    db.refresh(order)

    log_action(
        db,
        username=current_user.username,
        action="PAY_ORDER",
        entity="Order",
        entity_id=str(order.id),
        details=f"تسویه سفارش کافه شماره {order.id} ({final_amount} تومان)",
        user_id=current_user.id
    )
    return order
