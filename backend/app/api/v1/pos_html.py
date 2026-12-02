"""
Lightweight Basic HTML POS (`/pos`) for Legacy Android POS Devices (Android Lollipop 5.0 & earlier).

- Served on port 3000 via Next.js rewrite `/pos` -> FastAPI `/pos`.
- Pure server-rendered HTML + CSS + strict ES5 JavaScript (no ES6+, no fetch, no Promise, no React).
- Uses existing authentication, RBAC (`سالن دار` strictly blocked from cancel/delete/transfer),
  rate limiting, HttpOnly cookie + CSRF protection, idempotency keys, and shared business services.
- Single configured payment method ONLY (no split/multi-method payment, no `حساب پرسنلی`).
"""
import datetime
import hashlib
import hmac
import html
import json
import secrets
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_salon_or_above, require_staff_or_above
from app.core.config import settings
from app.core.security import create_access_token, decode_access_token, verify_password
from app.models.boardgame import Boardgame
from app.models.customer import Customer
from app.models.order import Order, OrderItem, Product
from app.models.payment_method import PaymentMethod
from app.models.printer import KitchenPrinter
from app.models.session import GameSession
from app.models.setting import AppSetting
from app.models.table import CafeTable, TableGroup
from app.models.user import User
from app.schemas.order import OrderCreate, OrderItemCreate
from app.schemas.session import CheckoutCreate, SessionCreate
from app.schemas.table import NonBoardgameCustomerRequest, TableTransferRequest
from app.services.audit_service import log_action
from app.services.cafe_mode_service import is_normal_cafe_mode

router = APIRouter()

# ------------------------------------------------------------------
# In-memory Rate Limiter (login) & Idempotency Store (double-tap)
# ------------------------------------------------------------------
_RATE_LOCK = threading.Lock()
_FAILED_LOGINS: Dict[str, List[float]] = {}
_RATE_WINDOW_SEC = 300.0
_RATE_MAX_ATTEMPTS = 10

_IDEM_LOCK = threading.Lock()
_IDEM_CACHE: Dict[str, Tuple[float, Any]] = {}
_IDEM_TTL_SEC = 60.0


def _check_login_rate_limit(client_ip: str) -> None:
    now = time.time()
    with _RATE_LOCK:
        attempts = [t for t in _FAILED_LOGINS.get(client_ip, []) if now - t < _RATE_WINDOW_SEC]
        _FAILED_LOGINS[client_ip] = attempts
        if len(attempts) >= _RATE_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="تعداد تلاش‌های ناموفق بیش از حد مجاز است. لطفاً چند دقیقه دیگر دوباره تلاش کنید.",
            )


def _record_failed_login(client_ip: str) -> None:
    now = time.time()
    with _RATE_LOCK:
        attempts = [t for t in _FAILED_LOGINS.get(client_ip, []) if now - t < _RATE_WINDOW_SEC]
        attempts.append(now)
        _FAILED_LOGINS[client_ip] = attempts


def _clear_failed_login(client_ip: str) -> None:
    with _RATE_LOCK:
        _FAILED_LOGINS.pop(client_ip, None)


def _get_idempotent_result(key: Optional[str], user_id: int) -> Tuple[bool, Any]:
    if not key:
        return False, None
    full_key = f"{user_id}:{key.strip()[:100]}"
    now = time.time()
    with _IDEM_LOCK:
        expired = [k for k, (ts, _) in _IDEM_CACHE.items() if now - ts > _IDEM_TTL_SEC]
        for k in expired:
            _IDEM_CACHE.pop(k, None)
        if full_key in _IDEM_CACHE:
            return True, _IDEM_CACHE[full_key][1]
    return False, None


def _store_idempotent_result(key: Optional[str], user_id: int, data: Any) -> None:
    if not key:
        return
    full_key = f"{user_id}:{key.strip()[:100]}"
    with _IDEM_LOCK:
        _IDEM_CACHE[full_key] = (time.time(), data)


def _sign_csrf(token: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()


def _get_pos_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get("pos_token")
    if not token:
        auth_hdr = request.headers.get("Authorization") or ""
        if auth_hdr.lower().startswith("bearer "):
            token = auth_hdr[7:].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="لطفاً ابتدا وارد حساب کاربری شوید")
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="نشست کاربری منقضی شده است؛ مجدداً وارد شوید")
    user = db.query(User).filter(User.username == str(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="حساب کاربری نامعتبر یا غیرفعال است")
    return user


def _verify_pos_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    # Allow Bearer-authenticated API tests/clients without browser cookie,
    # while strictly enforcing CSRF whenever cookie-based browser auth is used.
    if request.cookies.get("pos_token"):
        cookie_csrf = request.cookies.get("pos_csrf") or ""
        header_csrf = request.headers.get("X-CSRF-Token") or ""
        if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="توکن امنیتی (CSRF) نامعتبر است؛ صفحه را بازخوانی کنید")


def _require_pos_salon_or_above(request: Request, user: User = Depends(_get_pos_user)) -> User:
    _verify_pos_csrf(request)
    if user.role not in ("admin", "manager", "staff", "salon"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="شما دسترسی لازم به این بخش را ندارید")
    return user


def _require_pos_staff_or_above(request: Request, user: User = Depends(_get_pos_user)) -> User:
    _verify_pos_csrf(request)
    if user.role not in ("admin", "manager", "staff"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="نقش سالن‌دار مجاز به لغو میز/سفارش، حذف آیتم یا انتقال میز نیست",
        )
    return user


# ------------------------------------------------------------------
# Request Schemas
# ------------------------------------------------------------------
class PosLoginIn(BaseModel):
    username: str
    password: str


class PosStartGameIn(BaseModel):
    boardgame_id: int
    number_of_players: int = 2
    customer_id: Optional[int] = None


class PosAddItemIn(BaseModel):
    product_id: int
    quantity: int = 1
    notes: Optional[str] = None
    participant_id: Optional[int] = None


class PosCustomerIn(BaseModel):
    customer_id: Optional[int] = None


class PosTransferIn(BaseModel):
    target_table_id: int
    notes: Optional[str] = None
    notify_kitchen: bool = False


class PosCancelIn(BaseModel):
    notify_kitchen: bool = False


class PosPreInvoiceIn(BaseModel):
    printer_id: Optional[int] = None


class PosSettleIn(BaseModel):
    payment_method: str
    custom_discount_amount: float = 0.0
    discount_target: str = "invoice"
    discount_type: str = "fixed"
    discount_value: Optional[float] = None
    notes: Optional[str] = None
    selected_participant_ids: Optional[List[int]] = None
    selected_order_item_quantities: Optional[Dict[int, int]] = None
    expected_item_versions: Optional[Dict[int, int]] = None
    tax_enabled: Optional[bool] = None
    # Explicitly forbidden fields: if sent by modified client, rejected in handler!
    payment_allocations: Optional[Any] = None
    staff_employee_id: Optional[Any] = None


# ------------------------------------------------------------------
# Auth Endpoints (/pos/auth/*)
# ------------------------------------------------------------------
@router.post("/auth/login")
def pos_login(payload: PosLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    client_ip = (request.client.host if request.client else None) or "unknown"
    _check_login_rate_limit(client_ip)

    from app.api.v1.auth import _normalize_mobile_str
    from sqlalchemy import func

    raw_u = payload.username or ""
    norm_u = _normalize_mobile_str(raw_u).strip()
    user = db.query(User).filter(User.username == raw_u).first()
    if not user and norm_u:
        user = db.query(User).filter(User.username == norm_u).first()
    if not user and norm_u:
        user = db.query(User).filter(func.lower(User.username) == norm_u.lower()).first()

    raw_p = payload.password or ""
    norm_p = _normalize_mobile_str(raw_p)
    ok = False
    if user:
        if verify_password(raw_p, user.hashed_password):
            ok = True
        elif norm_p != raw_p and verify_password(norm_p, user.hashed_password):
            ok = True

    if not user or not ok:
        _record_failed_login(client_ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="نام کاربری یا رمز عبور اشتباه است")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="حساب کاربری شما غیرفعال است")

    _clear_failed_login(client_ip)
    token = create_access_token(
        subject=user.username,
        expires_delta=datetime.timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        role=user.role,
    )
    csrf_val = _sign_csrf(secrets.token_hex(16))

    log_action(db, username=user.username, action="LOGIN_POS", entity="User", entity_id=str(user.id), details="ورود از نسخه سبک POS اندروید", user_id=user.id)

    resp = JSONResponse({
        "ok": True,
        "csrf_token": csrf_val,
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
        },
    })
    resp.set_cookie("pos_token", token, httponly=True, samesite="lax", path="/", max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    resp.set_cookie("pos_csrf", csrf_val, httponly=False, samesite="lax", path="/", max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return resp


@router.post("/auth/logout")
def pos_logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("pos_token", path="/")
    resp.delete_cookie("pos_csrf", path="/")
    return resp


# ------------------------------------------------------------------
# Authenticated POS API (/pos/api/*) - Reuses Existing Services
# ------------------------------------------------------------------
@router.get("/api/state")
def pos_get_state(db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    from app.api.v1.tables import get_visual_tables

    normal_mode = is_normal_cafe_mode(db)
    cafe_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = (cafe_row.value.strip() if (cafe_row and cafe_row.value) else "") or ("کافه" if normal_mode else "کافه بردگیم")

    visual_tables = get_visual_tables(db=db, current_user=current_user)
    groups = db.query(TableGroup).order_by(TableGroup.display_order, TableGroup.id).all()
    products = db.query(Product).filter(Product.is_available == True).order_by(Product.category, Product.persian_name).all()
    boardgames = [] if normal_mode else db.query(Boardgame).filter(Boardgame.status == "Available").order_by(Boardgame.persian_name).all()
    customers = db.query(Customer).order_by(Customer.name).limit(200).all()

    # Single configured payment methods ONLY (explicitly exclude staff_account & multi)
    pm_rows = db.query(PaymentMethod).filter(PaymentMethod.is_active == True).order_by(PaymentMethod.display_order, PaymentMethod.id).all()
    payment_methods = [
        {"id": m.id, "name": m.name, "code": m.code}
        for m in pm_rows
        if (m.code or "").lower() not in ("staff_account", "multi")
    ]
    if not payment_methods:
        payment_methods = [
            {"id": 1, "name": "کارت‌خوان", "code": "card"},
            {"id": 2, "name": "وجه نقد", "code": "cash"},
        ]

    invoice_printers = [
        {
            "id": pr.id,
            "name": pr.name,
            "connection_type": pr.connection_type,
        }
        for pr in db.query(KitchenPrinter).filter(
            KitchenPrinter.is_active == True,
            KitchenPrinter.is_invoice_selected == True,
            KitchenPrinter.connection_type != "browser",
        ).order_by(KitchenPrinter.id).all()
    ]

    tables_out = []
    for t in visual_tables:
        is_occupied = t.status in ("Occupied", "Non-boardgame", "غیر بردگیم")
        cur_total = float(t.unpaid_orders_total or 0.0) + float(t.game_services_total or 0.0)
        if not normal_mode and t.participants:
            cur_total += sum(float(getattr(p, "game_fee", 0.0) or 0.0) for p in t.participants)
        tables_out.append({
            "id": t.id,
            "table_number": t.table_number,
            "name": t.name,
            "display_name": t.name or f"میز {t.table_number}",
            "group_id": t.group_id,
            "status": t.status,
            "is_active": is_occupied,
            "is_game_stopped": bool(getattr(t, "is_game_stopped", False)),
            "current_session_id": t.current_session_id,
            "current_boardgame_name": None if normal_mode else t.current_boardgame_name,
            "current_customer_name": t.current_customer_name,
            "current_players": 0 if normal_mode else int(t.current_players or 0),
            "unpaid_orders_count": int(t.unpaid_orders_count or 0),
            "current_total": round(cur_total),
        })

    return {
        "cafe_name": cafe_name,
        "normal_cafe_mode": normal_mode,
        "user": {
            "id": current_user.id,
            "username": current_user.username,
            "full_name": current_user.full_name,
            "role": current_user.role,
            "can_cancel_or_transfer": current_user.role in ("admin", "manager", "staff"),
        },
        "table_groups": [{"id": g.id, "name": g.name} for g in groups],
        "tables": tables_out,
        "products": [
            {"id": p.id, "name": p.persian_name or p.name, "category": p.category, "price": p.price}
            for p in products
        ],
        "boardgames": [
            {"id": g.id, "name": g.persian_name or g.name}
            for g in boardgames
        ],
        "customers": [
            {"id": c.id, "name": c.name, "phone": c.phone}
            for c in customers
        ],
        "payment_methods": payment_methods,
        "invoice_printers": invoice_printers,
    }


@router.get("/api/tables/{table_id}")
def pos_get_table_detail(table_id: int, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    from app.api.v1.tables import _build_provisional_preview_for_table
    tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    if tbl.status in ("Available", "Cleaning", "Out of service"):
        return {
            "table_id": tbl.id,
            "table_number": tbl.table_number,
            "display_name": tbl.display_name,
            "status": tbl.status,
            "is_active": False,
            "preview": None,
        }
    preview = _build_provisional_preview_for_table(db, table_id)
    return {
        "table_id": tbl.id,
        "table_number": tbl.table_number,
        "display_name": tbl.display_name,
        "status": tbl.status,
        "is_active": True,
        "current_session_id": tbl.current_session_id,
        "preview": preview,
    }


@router.post("/api/tables/{table_id}/occupy")
def pos_occupy_table(table_id: int, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.tables import occupy_table_non_boardgame
    res = occupy_table_non_boardgame(table_id=table_id, payload=None, db=db, current_user=current_user)
    out = {"ok": True, "message": res.get("message", "میز باز شد")}
    _store_idempotent_result(idem, current_user.id, out)
    return out


@router.post("/api/tables/{table_id}/start-game")
def pos_start_game(table_id: int, payload: PosStartGameIn, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    if is_normal_cafe_mode(db):
        raise HTTPException(status_code=403, detail="در حالت کافه نرمال امکان شروع بازی بردگیم وجود ندارد")
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.sessions import create_session
    sess = create_session(
        SessionCreate(
            table_id=table_id,
            boardgame_id=payload.boardgame_id,
            number_of_players=max(1, int(payload.number_of_players or 2)),
            customer_id=payload.customer_id,
        ),
        db=db,
        current_user=current_user,
    )
    out = {"ok": True, "session_id": sess.id, "message": "بازی روی میز شروع شد"}
    _store_idempotent_result(idem, current_user.id, out)
    return out


@router.post("/api/tables/{table_id}/stop-game")
def pos_stop_game(table_id: int, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    if is_normal_cafe_mode(db):
        raise HTTPException(status_code=403, detail="در حالت کافه نرمال عملیات بردگیم غیرفعال است")
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.tables import stop_table_game
    stop_table_game(table_id=table_id, db=db, current_user=current_user)
    out = {"ok": True, "message": "بازی متوقف شد و میز تا تسویه باز می‌ماند"}
    _store_idempotent_result(idem, current_user.id, out)
    return out


@router.post("/api/tables/{table_id}/add-item")
def pos_add_item(table_id: int, payload: PosAddItemIn, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.orders import add_item_to_order, create_order

    tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    if tbl.status in ("Available", "Cleaning", "Out of service"):
        raise HTTPException(status_code=400, detail="ابتدا میز را اشغال کنید")

    existing_order = db.query(Order).filter(
        Order.table_id == tbl.id,
        Order.status != "cancelled",
        Order.payment_status.in_(["unpaid", "partial"]),
    ).order_by(Order.id.desc()).first()

    item_req = OrderItemCreate(
        product_id=payload.product_id,
        quantity=max(1, int(payload.quantity or 1)),
        participant_id=payload.participant_id,
        is_shared=(payload.participant_id is None),
        notes=payload.notes,
    )
    if existing_order:
        ord_obj = add_item_to_order(existing_order.id, item_req, db=db, current_user=current_user)
    else:
        ord_obj = create_order(
            OrderCreate(table_id=tbl.id, session_id=tbl.current_session_id, items=[item_req]),
            db=db,
            current_user=current_user,
        )

    # Dispatch kitchen diff ticket safely if kitchen printers are configured
    kitchen_msg = None
    try:
        from app.api.v1.kitchen_tickets import KitchenDispatchRequest, dispatch_kitchen_ticket
        unpaid_items = [it for it in (ord_obj.items or []) if not getattr(it, "is_paid", False)]
        if unpaid_items:
            kd_res = dispatch_kitchen_ticket(
                KitchenDispatchRequest(
                    table_id=tbl.id,
                    order_id=ord_obj.id,
                    current_items=[
                        {
                            "product_id": it.product_id,
                            "title": it.product.persian_name if it.product else it.title,
                            "quantity": int(it.quantity or 1),
                            "notes": getattr(it, "notes", None),
                        }
                        for it in unpaid_items
                    ],
                    recipient_name=current_user.full_name or current_user.username,
                ),
                db=db,
                current_user=current_user,
            )
            if kd_res and getattr(kd_res, "printers_failed", 0):
                kitchen_msg = kd_res.message
    except Exception:
        pass

    out = {"ok": True, "order_id": ord_obj.id, "message": "قلم سفارش با موفقیت ثبت شد", "kitchen_warning": kitchen_msg}
    _store_idempotent_result(idem, current_user.id, out)
    return out


@router.delete("/api/orders/{order_id}/items/{item_id}")
def pos_delete_order_item(
    order_id: int,
    item_id: int,
    notify_kitchen: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_pos_staff_or_above),
):
    from app.api.v1.orders import delete_order_item
    delete_order_item(order_id=order_id, item_id=item_id, notify_kitchen=notify_kitchen, db=db, current_user=current_user)
    return {"ok": True, "message": "آیتم از سفارش حذف شد"}


@router.post("/api/tables/{table_id}/customer")
def pos_set_customer(table_id: int, payload: PosCustomerIn, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    if tbl.current_session_id:
        from app.api.v1.sessions import assign_session_customer
        assign_session_customer(session_id=tbl.current_session_id, payload={"customer_id": payload.customer_id}, db=db, current_user=current_user)
    else:
        from app.api.v1.tables import set_non_boardgame_table_customer
        set_non_boardgame_table_customer(table_id=table_id, payload=NonBoardgameCustomerRequest(customer_id=payload.customer_id), db=db, current_user=current_user)
    return {"ok": True, "message": "مشتری میز به‌روزرسانی شد"}


@router.post("/api/tables/{table_id}/transfer")
def pos_transfer_table(table_id: int, payload: PosTransferIn, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_staff_or_above)):
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.tables import transfer_table
    res = transfer_table(
        table_id=table_id,
        req=TableTransferRequest(target_table_id=payload.target_table_id, notes=payload.notes, notify_kitchen=payload.notify_kitchen),
        db=db,
        current_user=current_user,
    )
    _store_idempotent_result(idem, current_user.id, res)
    return res


@router.post("/api/tables/{table_id}/cancel")
def pos_cancel_table(table_id: int, payload: PosCancelIn, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_staff_or_above)):
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.tables import cancel_table_session
    res = cancel_table_session(table_id=table_id, notify_kitchen=payload.notify_kitchen, db=db, current_user=current_user)
    _store_idempotent_result(idem, current_user.id, res)
    return res


@router.post("/api/tables/{table_id}/print-preinvoice")
def pos_print_preinvoice(table_id: int, payload: PosPreInvoiceIn, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.tables import print_provisional_table_invoice_default_printer
    try:
        res = print_provisional_table_invoice_default_printer(table_id=table_id, printer_id=payload.printer_id, db=db, current_user=current_user)
    except HTTPException:
        raise
    except Exception as exc:
        res = {"ok": True, "printed": False, "message": f"خطای چاپ پیش‌فاکتور: {exc}"}
    _store_idempotent_result(idem, current_user.id, res)
    return res


@router.post("/api/tables/{table_id}/settle")
def pos_settle_table(table_id: int, payload: PosSettleIn, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    """
    Settles a table via the shared backend services using ONLY a single configured payment method.
    Explicitly rejects split/multi-method payments and `حساب پرسنلی`.
    """
    pm_clean = (payload.payment_method or "").strip().lower()
    if (
        payload.payment_allocations is not None
        or payload.staff_employee_id is not None
        or pm_clean in ("staff_account", "multi", "")
    ):
        raise HTTPException(
            status_code=400,
            detail="در نسخه سبک POS فقط تسویه با یک روش پرداخت عادی مجاز است (پرداخت ترکیبی و حساب پرسنلی غیرفعال است)",
        )

    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached

    tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="میز یافت نشد")

    checkout_payload = CheckoutCreate(
        payment_method=payload.payment_method,
        custom_discount_amount=max(0.0, float(payload.custom_discount_amount or 0.0)),
        discount_target=payload.discount_target or "invoice",
        discount_type=payload.discount_type or "fixed",
        discount_value=payload.discount_value,
        notes=payload.notes,
        selected_participant_ids=payload.selected_participant_ids,
        selected_order_item_quantities=payload.selected_order_item_quantities,
        expected_item_versions=payload.expected_item_versions,
        is_early_settlement=False,
        tax_enabled=payload.tax_enabled,
    )

    if tbl.current_session_id:
        from app.services.session_service import complete_session_checkout
        res = complete_session_checkout(
            db=db,
            session_id=tbl.current_session_id,
            staff_user_id=current_user.id,
            checkout_data=checkout_payload,
        )
        inv_id = res.get("id")
        inv_num = res.get("invoice_number")
        final_amt = res.get("final_amount", 0.0)
    else:
        from app.api.v1.tables import checkout_table_logic
        inv_obj = checkout_table_logic(
            db=db,
            table_id=table_id,
            payload=checkout_payload,
            current_user_id=current_user.id,
        )
        if isinstance(inv_obj, dict):
            inv_id = inv_obj.get("id", 0)
            inv_num = inv_obj.get("invoice_number", "")
            final_amt = inv_obj.get("final_amount", 0.0)
        else:
            inv_id = inv_obj.id
            inv_num = inv_obj.invoice_number
            final_amt = inv_obj.final_amount

    print_result = None
    if inv_id:
        try:
            from app.models.invoice import Invoice as _Inv
            from app.services.kitchen_printer_service import dispatch_pos_or_invoice_fallback
            inv_rec = db.query(_Inv).filter(_Inv.id == inv_id).first()
            if inv_rec:
                print_result = dispatch_pos_or_invoice_fallback(db, inv_rec, payload.payment_method)
        except Exception:
            print_result = {
                "success": False,
                "browser_print": True,
                "message": "تسویه انجام شد، اما ارسال خودکار به چاپگر فاکتور ناموفق بود.",
            }

    out = {
        "ok": True,
        "invoice_id": inv_id,
        "invoice_number": inv_num,
        "final_amount": final_amt,
        "print_result": print_result,
        "message": f"تسویه فاکتور {inv_num or ''} با موفقیت انجام شد",
    }
    _store_idempotent_result(idem, current_user.id, out)
    return out


# ------------------------------------------------------------------
# Server-Rendered Basic HTML + Strict ES5 Shell (/pos)
# ------------------------------------------------------------------
_POS_HTML = r"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
  <title>POS سبک کافه</title>
  <style>
    * { box-sizing: border-box; -webkit-tap-highlight-color: rgba(0,0,0,0.08); }
    body {
      margin: 0;
      padding: 0;
      font-family: Tahoma, Arial, sans-serif;
      font-size: 14px;
      background: #f1f5f9;
      color: #0f172a;
      direction: rtl;
    }
    .topbar {
      background: #78350f;
      color: #ffffff;
      padding: 10px 12px;
      overflow: hidden;
    }
    .topbar-title { font-size: 16px; font-weight: bold; float: right; }
    .topbar-actions { float: left; }
    .btn {
      display: inline-block;
      min-height: 44px;
      padding: 10px 14px;
      font-size: 14px;
      font-weight: bold;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      background: #ffffff;
      color: #0f172a;
      cursor: pointer;
      text-align: center;
      vertical-align: middle;
      text-decoration: none;
    }
    .btn:disabled { opacity: 0.45; }
    .btn-primary { background: #92400e; color: #ffffff; border-color: #78350f; }
    .btn-green { background: #047857; color: #ffffff; border-color: #065f46; }
    .btn-red { background: #be123c; color: #ffffff; border-color: #9f1239; }
    .btn-amber { background: #fef3c7; color: #78350f; border-color: #f59e0b; }
    .btn-sm { min-height: 38px; padding: 6px 10px; font-size: 13px; }
    .container { padding: 10px; max-width: 960px; margin: 0 auto; }
    .card {
      background: #ffffff;
      border: 1px solid #cbd5e1;
      border-radius: 10px;
      padding: 12px;
      margin-bottom: 10px;
    }
    .login-box { max-width: 380px; margin: 36px auto; }
    .field { margin-bottom: 12px; }
    .field label { display: block; font-weight: bold; margin-bottom: 5px; font-size: 13px; }
    .input, select {
      width: 100%;
      min-height: 44px;
      padding: 8px 10px;
      font-size: 15px;
      border: 1px solid #94a3b8;
      border-radius: 8px;
      background: #ffffff;
      color: #0f172a;
      font-family: inherit;
    }
    .tabs-scroll {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      white-space: nowrap;
      padding: 6px 2px 10px 2px;
      margin-bottom: 6px;
    }
    .tab-btn {
      display: inline-block;
      min-height: 42px;
      padding: 8px 14px;
      margin-left: 6px;
      border-radius: 20px;
      border: 1px solid #cbd5e1;
      background: #ffffff;
      color: #334155;
      font-weight: bold;
      font-size: 13px;
      cursor: pointer;
    }
    .tab-btn.active { background: #78350f; color: #ffffff; border-color: #78350f; }
    .tab-btn.unpaid-active { background: #be123c; color: #ffffff; border-color: #9f1239; }
    .table-grid { overflow: hidden; }
    .table-card {
      background: #ffffff;
      border: 2px solid #cbd5e1;
      border-radius: 10px;
      padding: 12px;
      margin-bottom: 10px;
    }
    .table-card.busy { border-color: #e11d48; background: #fff1f2; }
    .table-card.nbg { border-color: #7c3aed; background: #f5f3ff; }
    .badge {
      display: inline-block;
      padding: 3px 8px;
      border-radius: 12px;
      font-size: 12px;
      font-weight: bold;
    }
    .badge-free { background: #d1fae5; color: #065f46; }
    .badge-busy { background: #ffe4e6; color: #9f1239; }
    .badge-nbg { background: #ede9fe; color: #5b21b6; }
    .msg-bar {
      padding: 10px 12px;
      border-radius: 8px;
      margin-bottom: 10px;
      font-weight: bold;
      font-size: 13px;
      display: none;
    }
    .msg-ok { background: #d1fae5; color: #065f46; border: 1px solid #10b981; }
    .msg-err { background: #ffe4e6; color: #9f1239; border: 1px solid #f43f5e; }
    .row-line {
      border-bottom: 1px dashed #cbd5e1;
      padding: 8px 0;
      overflow: hidden;
    }
    .qty-box { display: inline-block; direction: ltr; }
    .qty-box button { min-width: 38px; min-height: 38px; font-size: 16px; font-weight: bold; border: 1px solid #94a3b8; background: #f8fafc; border-radius: 6px; }
    .qty-box span { display: inline-block; min-width: 28px; text-align: center; font-weight: bold; }
    .clearfix { clear: both; }
  </style>
</head>
<body>
  <div class="topbar">
    <div class="topbar-title" id="topTitle">POS سبک کافه</div>
    <div class="topbar-actions" id="topActions" style="display:none;">
      <button type="button" class="btn btn-sm" onclick="refreshState(true)">بروزرسانی</button>
      <button type="button" class="btn btn-sm btn-red" onclick="doLogout()">خروج</button>
    </div>
    <div class="clearfix"></div>
  </div>

  <div class="container">
    <div id="msgBar" class="msg-bar"></div>

    <!-- Login View -->
    <div id="loginView" class="card login-box" style="display:none;">
      <h2 style="margin-top:0;font-size:18px;">ورود به POS سبک</h2>
      <form onsubmit="return doLogin(event)">
        <div class="field">
          <label for="loginUser">نام کاربری</label>
          <input id="loginUser" type="text" class="input" required="required" autocomplete="username" />
        </div>
        <div class="field">
          <label for="loginPass">رمز عبور</label>
          <input id="loginPass" type="password" class="input" required="required" autocomplete="current-password" />
        </div>
        <button id="loginBtn" type="submit" class="btn btn-primary" style="width:100%;">ورود به سیستم</button>
      </form>
    </div>

    <!-- Dashboard View -->
    <div id="dashView" style="display:none;">
      <div id="userInfoBar" class="card" style="padding:8px 12px;font-size:12px;"></div>
      <div id="tabsBar" class="tabs-scroll"></div>
      <div id="tablesList" class="table-grid"></div>
    </div>

    <!-- Table Detail & Action View -->
    <div id="detailView" style="display:none;">
      <div style="margin-bottom:10px;">
        <button type="button" class="btn" onclick="backToDash()">→ بازگشت به میزها</button>
      </div>
      <div id="detailContent"></div>
    </div>
  </div>

  <script type="text/javascript">
  (function () {
    var state = null;
    var activeTab = 'UNPAID';
    var selectedTableId = null;
    var tableDetail = null;
    var settleQtyMap = {};
    var busyFlag = false;
    var pollTimer = null;

    function el(id) { return document.getElementById(id); }

    function toFaDigits(v) {
      var s = String(v === null || v === undefined ? '' : v);
      var fa = ['۰','۱','۲','۳','۴','۵','۶','۷','۸','۹'];
      return s.replace(/[0-9]/g, function (d) { return fa[parseInt(d, 10)]; });
    }

    function fmtPrice(num) {
      var n = Math.round(Number(num || 0));
      var parts = String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
      return toFaDigits(parts) + ' تومان';
    }

    function esc(s) {
      return String(s === null || s === undefined ? '' : s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    function getCookie(name) {
      var m = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
      return m ? decodeURIComponent(m[1]) : '';
    }

    function genIdemKey() {
      return String(new Date().getTime()) + '-' + String(Math.floor(Math.random() * 100000));
    }

    function showMsg(text, isErr) {
      var bar = el('msgBar');
      bar.className = 'msg-bar ' + (isErr ? 'msg-err' : 'msg-ok');
      bar.innerHTML = esc(text);
      bar.style.display = 'block';
      setTimeout(function () {
        if (bar.innerHTML === esc(text)) { bar.style.display = 'none'; }
      }, 5000);
    }

    function apiCall(method, url, body, cb, idemKey) {
      var xhr = new XMLHttpRequest();
      xhr.open(method, url, true);
      xhr.setRequestHeader('Content-Type', 'application/json');
      var csrf = getCookie('pos_csrf');
      if (csrf && method !== 'GET') {
        xhr.setRequestHeader('X-CSRF-Token', csrf);
      }
      if (idemKey && method !== 'GET') {
        xhr.setRequestHeader('X-Idempotency-Key', idemKey);
      }
      xhr.onreadystatechange = function () {
        if (xhr.readyState !== 4) return;
        var parsed = null;
        try { parsed = JSON.parse(xhr.responseText); } catch (e) {}
        if (xhr.status === 401) {
          stopPolling();
          showLogin();
          cb(new Error((parsed && parsed.detail) || 'نیاز به ورود مجدد'), null);
          return;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          cb(null, parsed || {});
        } else {
          var errMsg = (parsed && parsed.detail) ? String(parsed.detail) : ('خطا (' + xhr.status + ')');
          cb(new Error(errMsg), null);
        }
      };
      xhr.send(body ? JSON.stringify(body) : null);
    }

    function showLogin() {
      el('loginView').style.display = 'block';
      el('dashView').style.display = 'none';
      el('detailView').style.display = 'none';
      el('topActions').style.display = 'none';
    }

    function startPolling() {
      stopPolling();
      pollTimer = setInterval(function () {
        if (!busyFlag) {
          if (selectedTableId) {
            loadTableDetail(selectedTableId, true);
          } else {
            refreshState(false);
          }
        }
      }, 12000);
    }

    function stopPolling() {
      if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
    }

    window.doLogin = function (ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      var u = el('loginUser').value;
      var p = el('loginPass').value;
      var btn = el('loginBtn');
      btn.disabled = true;
      btn.innerHTML = 'در حال ورود...';
      apiCall('POST', '/pos/auth/login', { username: u, password: p }, function (err, res) {
        btn.disabled = false;
        btn.innerHTML = 'ورود به سیستم';
        if (err) {
          showMsg(err.message, true);
          return;
        }
        el('loginPass').value = '';
        showMsg('خوش آمدید', false);
        refreshState(true);
        startPolling();
      });
      return false;
    };

    window.doLogout = function () {
      stopPolling();
      apiCall('POST', '/pos/auth/logout', {}, function () {
        state = null;
        selectedTableId = null;
        showLogin();
      });
    };

    window.refreshState = function (showErr) {
      apiCall('GET', '/pos/api/state', null, function (err, data) {
        if (err) {
          if (showErr) showMsg(err.message, true);
          return;
        }
        state = data;
        el('topTitle').innerHTML = esc(data.cafe_name || 'POS سبک');
        el('loginView').style.display = 'none';
        el('topActions').style.display = 'block';
        if (!selectedTableId) {
          el('dashView').style.display = 'block';
          el('detailView').style.display = 'none';
          renderDashboard();
        }
      });
    };

    window.selectTab = function (tabId) {
      activeTab = tabId;
      renderDashboard();
    };

    function renderDashboard() {
      if (!state) return;
      el('userInfoBar').innerHTML =
        'کاربر: <strong>' + esc(state.user.full_name || state.user.username) + '</strong>' +
        (state.normal_cafe_mode ? ' • <span style="color:#78350f;">حالت کافه نرمال</span>' : '');

      var unpaidCount = 0;
      var i;
      for (i = 0; i < state.tables.length; i++) {
        if (state.tables[i].is_active) unpaidCount++;
      }

      var tabsHtml = '';
      tabsHtml += '<button type="button" class="tab-btn ' + (activeTab === 'UNPAID' ? 'unpaid-active' : '') + '" onclick="selectTab(\'UNPAID\')">میزهای تسویه نشده (' + toFaDigits(unpaidCount) + ')</button>';
      tabsHtml += '<button type="button" class="tab-btn ' + (activeTab === 'ALL' ? 'active' : '') + '" onclick="selectTab(\'ALL\')">همه میزها (' + toFaDigits(state.tables.length) + ')</button>';
      for (i = 0; i < state.table_groups.length; i++) {
        var g = state.table_groups[i];
        tabsHtml += '<button type="button" class="tab-btn ' + (activeTab === g.id ? 'active' : '') + '" onclick="selectTab(' + g.id + ')">' + esc(g.name) + '</button>';
      }
      el('tabsBar').innerHTML = tabsHtml;

      var listHtml = '';
      var matched = 0;
      for (i = 0; i < state.tables.length; i++) {
        var t = state.tables[i];
        if (activeTab === 'UNPAID' && !t.is_active) continue;
        if (typeof activeTab === 'number' && t.group_id !== activeTab) continue;
        matched++;
        var cardCls = 'table-card';
        var badgeHtml = '<span class="badge badge-free">خالی</span>';
        if (t.status === 'Occupied') {
          cardCls += ' busy';
          badgeHtml = '<span class="badge badge-busy">مشغول</span>';
        } else if (t.status === 'Non-boardgame' || t.status === 'غیر بردگیم') {
          cardCls += ' nbg';
          badgeHtml = '<span class="badge badge-nbg">' + (state.normal_cafe_mode ? 'میز باز' : 'کافه (غیربردگیم)') + '</span>';
        }
        listHtml += '<div class="' + cardCls + '" onclick="openTable(' + t.id + ')">';
        listHtml += '<div style="overflow:hidden;margin-bottom:6px;">';
        listHtml += '<strong style="font-size:16px;float:right;">' + esc(t.display_name) + '</strong>';
        listHtml += '<span style="float:left;">' + badgeHtml + '</span>';
        listHtml += '<div class="clearfix"></div></div>';
        if (t.is_active) {
          if (t.current_boardgame_name && !state.normal_cafe_mode) {
            listHtml += '<div style="font-size:13px;margin-bottom:4px;">بازی: <strong>' + esc(t.current_boardgame_name) + '</strong> (' + toFaDigits(t.current_players) + ' نفر)</div>';
          }
          if (t.current_customer_name) {
            listHtml += '<div style="font-size:12px;color:#475569;margin-bottom:4px;">مشتری: ' + esc(t.current_customer_name) + '</div>';
          }
          listHtml += '<div style="font-size:14px;font-weight:bold;color:#78350f;">جمع فعلی: ' + fmtPrice(t.current_total) + ' (' + toFaDigits(t.unpaid_orders_count) + ' قلم)</div>';
        } else {
          listHtml += '<div style="font-size:12px;color:#64748b;">آماده پذیرش — لمس کنید</div>';
        }
        listHtml += '</div>';
      }
      if (matched === 0) {
        listHtml = '<div class="card" style="text-align:center;color:#64748b;">میزی در این بخش یافت نشد.</div>';
      }
      el('tablesList').innerHTML = listHtml;
    }

    window.openTable = function (tableId) {
      selectedTableId = tableId;
      settleQtyMap = {};
      el('dashView').style.display = 'none';
      el('detailView').style.display = 'block';
      el('detailContent').innerHTML = '<div class="card">در حال بارگذاری اطلاعات میز...</div>';
      loadTableDetail(tableId, false);
    };

    window.backToDash = function () {
      selectedTableId = null;
      tableDetail = null;
      el('detailView').style.display = 'none';
      el('dashView').style.display = 'block';
      refreshState(false);
    };

    function loadTableDetail(tableId, silent) {
      apiCall('GET', '/pos/api/tables/' + tableId, null, function (err, data) {
        if (err) {
          if (!silent) showMsg(err.message, true);
          return;
        }
        tableDetail = data;
        renderTableDetail();
      });
    }

    function renderTableDetail() {
      if (!tableDetail || !state) return;
      var d = tableDetail;
      var h = '';
      h += '<div class="card"><strong style="font-size:17px;">' + esc(d.display_name) + '</strong>';
      if (!d.is_active) {
        h += '<p style="color:#64748b;margin:8px 0;">این میز در حال حاضر خالی است.</p>';
        h += '<div style="margin-top:10px;">';
        h += '<button type="button" class="btn btn-primary" style="width:100%;margin-bottom:8px;" onclick="posOccupy(' + d.table_id + ')">باز کردن میز (سفارش کافه)</button>';
        if (!state.normal_cafe_mode && state.boardgames.length > 0) {
          h += '<div class="field"><label>شروع بازی جدید:</label><select id="startBgId">';
          for (var g = 0; g < state.boardgames.length; g++) {
            h += '<option value="' + state.boardgames[g].id + '">' + esc(state.boardgames[g].name) + '</option>';
          }
          h += '</select></div>';
          h += '<div class="field"><label>تعداد نفرات:</label><input id="startPlayers" type="number" class="input" value="2" min="1" /></div>';
          h += '<button type="button" class="btn btn-green" style="width:100%;" onclick="posStartGame(' + d.table_id + ')">شروع بازی روی میز</button>';
        }
        h += '</div></div>';
        el('detailContent').innerHTML = h;
        return;
      }

      var pv = d.preview || {};
      var orders = pv.orders_items || pv.orders || [];
      var canCancel = !!(state.user && state.user.can_cancel_or_transfer);
      h += '<div style="margin-top:6px;font-size:13px;">مبلغ کل فعلی: <strong style="color:#92400e;">' + fmtPrice(pv.final_amount || 0) + '</strong></div>';
      h += '</div>';

      // Start/Stop Game on active table
      if (!state.normal_cafe_mode) {
        h += '<div class="card">';
        if (!d.current_session_id && state.boardgames.length > 0) {
          h += '<div style="font-weight:bold;margin-bottom:6px;">شروع بازی روی میز باز:</div>';
          h += '<select id="startBgId" style="margin-bottom:8px;">';
          for (var gi = 0; gi < state.boardgames.length; gi++) {
            h += '<option value="' + state.boardgames[gi].id + '">' + esc(state.boardgames[gi].name) + '</option>';
          }
          h += '</select>';
          h += '<input id="startPlayers" type="number" class="input" value="2" min="1" style="margin-bottom:8px;" />';
          h += '<button type="button" class="btn btn-green" style="width:100%;" onclick="posStartGame(' + d.table_id + ')">شروع بازی</button>';
        } else if (d.current_session_id) {
          h += '<button type="button" class="btn btn-amber" style="width:100%;" onclick="posStopGame(' + d.table_id + ')">توقف بازی (میز باز بماند)</button>';
        }
        h += '</div>';
      }

      // Add Cafe Item
      h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">افزودن سفارش کافه</div>';
      h += '<div class="field"><select id="addProdId"><option value="">انتخاب کالا...</option>';
      for (var p = 0; p < state.products.length; p++) {
        var pr = state.products[p];
        h += '<option value="' + pr.id + '">' + esc(pr.name) + ' (' + fmtPrice(pr.price) + ')</option>';
      }
      h += '</select></div>';
      h += '<div class="field"><label>تعداد:</label><input id="addQty" type="number" class="input" value="1" min="1" /></div>';
      h += '<div class="field"><label>توضیحات آشپزخانه (اختیاری):</label><input id="addNote" type="text" class="input" placeholder="مثلاً بدون شکر" /></div>';
      h += '<button type="button" class="btn btn-primary" style="width:100%;" onclick="posAddItem(' + d.table_id + ')">ثبت سفارش</button>';
      h += '</div>';

      // Existing Orders + Partial Counter & Authorized Delete
      h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">اقلام سفارش و انتخاب تعداد تسویه</div>';
      var unpaidOrders = [];
      for (var oi = 0; oi < orders.length; oi++) {
        if (!orders[oi].is_paid) unpaidOrders.push(orders[oi]);
      }
      if (unpaidOrders.length === 0) {
        h += '<div style="color:#64748b;">سفارش کافه‌ای ثبت نشده است.</div>';
      } else {
        for (var ui = 0; ui < unpaidOrders.length; ui++) {
          var it = unpaidOrders[ui];
          var maxQ = Math.max(1, Number(it.quantity || 1));
          if (settleQtyMap[it.id] === undefined) settleQtyMap[it.id] = maxQ;
          var chosen = settleQtyMap[it.id];
          h += '<div class="row-line">';
          h += '<div style="font-weight:bold;">' + esc(it.product_name || it.title) + ' — ' + toFaDigits(maxQ) + ' عدد (' + fmtPrice(it.total_price) + ')</div>';
          if (it.notes) h += '<div style="font-size:12px;color:#92400e;">توضیح: ' + esc(it.notes) + '</div>';
          h += '<div style="margin-top:6px;">';
          h += '<span class="qty-box">';
          h += '<button type="button" onclick="stepSettleQty(' + it.id + ',' + maxQ + ',-1)">-</button>';
          h += '<span>' + toFaDigits(chosen) + '</span>';
          h += '<button type="button" onclick="stepSettleQty(' + it.id + ',' + maxQ + ',1)">+</button>';
          h += '</span>';
          if (canCancel && it.order_id) {
            h += ' <button type="button" class="btn btn-sm btn-red" style="float:left;" onclick="posDeleteItem(' + it.order_id + ',' + it.id + ')">حذف</button>';
          }
          h += '<div class="clearfix"></div></div></div>';
        }
      }
      h += '</div>';

      // Customer Selection
      h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">مشتری فاکتور</div>';
      h += '<select id="custSelect" style="margin-bottom:8px;"><option value="">مشتری مهمان / آزاد</option>';
      for (var ci = 0; ci < state.customers.length; ci++) {
        var c = state.customers[ci];
        h += '<option value="' + c.id + '"' + (pv.customer_id === c.id ? ' selected="selected"' : '') + '>' + esc(c.name) + ' (' + toFaDigits(c.phone) + ')</option>';
      }
      h += '</select>';
      h += '<button type="button" class="btn" style="width:100%;" onclick="posSetCustomer(' + d.table_id + ')">ثبت مشتری</button>';
      h += '</div>';

      // Pre-Invoice Print & Single-Method Settlement (NO split payment, NO staff account)
      h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">پیش‌فاکتور و تسویه نهایی (تک‌روش)</div>';
      if (state.invoice_printers && state.invoice_printers.length > 1) {
        h += '<div class="field"><label>چاپگر پیش‌فاکتور:</label><select id="preInvPrinterId">';
        for (var ip = 0; ip < state.invoice_printers.length; ip++) {
          h += '<option value="' + state.invoice_printers[ip].id + '">' + esc(state.invoice_printers[ip].name) + '</option>';
        }
        h += '</select></div>';
      }
      h += '<button type="button" class="btn btn-amber" style="width:100%;margin-bottom:10px;" onclick="posPrintPreInvoice(' + d.table_id + ')">چاپ پیش‌فاکتور</button>';

      h += '<div class="field"><label>روش پرداخت:</label><select id="settlePm">';
      for (var mi = 0; mi < state.payment_methods.length; mi++) {
        var pm = state.payment_methods[mi];
        h += '<option value="' + esc(pm.code) + '">' + esc(pm.name) + '</option>';
      }
      h += '</select></div>';
      h += '<div class="field"><label>تخفیف دستی (تومان):</label><input id="settleDisc" type="number" class="input" value="0" min="0" /></div>';
      h += '<button type="button" class="btn btn-green" style="width:100%;" onclick="posSettle(' + d.table_id + ')">تسویه و ثبت فاکتور</button>';
      h += '</div>';

      // Transfer & Cancel (ONLY for authorized roles, NEVER for سالن دار)
      if (canCancel) {
        h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">انتقال یا لغو میز</div>';
        var availTables = [];
        for (var ti = 0; ti < state.tables.length; ti++) {
          if (!state.tables[ti].is_active && state.tables[ti].id !== d.table_id) availTables.push(state.tables[ti]);
        }
        if (availTables.length > 0) {
          h += '<div class="field"><select id="transferTargetId">';
          for (var ai = 0; ai < availTables.length; ai++) {
            h += '<option value="' + availTables[ai].id + '">' + esc(availTables[ai].display_name) + '</option>';
          }
          h += '</select></div>';
          h += '<button type="button" class="btn" style="width:100%;margin-bottom:8px;" onclick="posTransfer(' + d.table_id + ')">انتقال به میز انتخاب‌شده</button>';
        }
        h += '<button type="button" class="btn btn-red" style="width:100%;" onclick="posCancelTable(' + d.table_id + ')">لغو و آزادسازی میز</button>';
        h += '</div>';
      }

      el('detailContent').innerHTML = h;
    }

    window.stepSettleQty = function (itemId, maxQ, delta) {
      var cur = Number(settleQtyMap[itemId] || 0) + delta;
      if (cur < 0) cur = 0;
      if (cur > maxQ) cur = maxQ;
      settleQtyMap[itemId] = cur;
      renderTableDetail();
    };

    window.posOccupy = function (tableId) {
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/occupy', {}, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.message || 'میز باز شد', false);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posStartGame = function (tableId) {
      var bgEl = el('startBgId');
      var plEl = el('startPlayers');
      if (!bgEl) return;
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/start-game', {
        boardgame_id: Number(bgEl.value),
        number_of_players: Number((plEl && plEl.value) || 2)
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.message || 'بازی شروع شد', false);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posStopGame = function (tableId) {
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/stop-game', {}, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.message || 'بازی متوقف شد', false);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posAddItem = function (tableId) {
      var prodId = el('addProdId').value;
      var qty = Number(el('addQty').value || 1);
      var note = el('addNote').value;
      if (!prodId) { showMsg('لطفاً کالا را انتخاب کنید', true); return; }
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/add-item', {
        product_id: Number(prodId),
        quantity: qty,
        notes: note || null
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.kitchen_warning || res.message || 'سفارش ثبت شد', !!res.kitchen_warning);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posDeleteItem = function (orderId, itemId) {
      if (!confirm('آیا از حذف این آیتم اطمینان دارید؟')) return;
      var notify = confirm('آیا فیش لغو به آشپزخانه ارسال شود؟');
      busyFlag = true;
      apiCall('DELETE', '/pos/api/orders/' + orderId + '/items/' + itemId + '?notify_kitchen=' + (notify ? 'true' : 'false'), null, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.message || 'آیتم حذف شد', false);
        loadTableDetail(selectedTableId, false);
      });
    };

    window.posSetCustomer = function (tableId) {
      var cid = el('custSelect').value;
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/customer', {
        customer_id: cid ? Number(cid) : null
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.message || 'مشتری ثبت شد', false);
        loadTableDetail(tableId, false);
      });
    };

    window.posPrintPreInvoice = function (tableId) {
      var prEl = el('preInvPrinterId');
      var prId = prEl ? Number(prEl.value) : null;
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/print-preinvoice', { printer_id: prId }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        if (res && res.browser_print) {
          window.open('/api/v1/tables/' + tableId + '/provisional-invoice/print', '_blank');
        }
        showMsg((res && res.message) || 'پیش‌فاکتور ارسال شد', res && res.success === false);
      }, genIdemKey());
    };

    window.posSettle = function (tableId) {
      var pm = el('settlePm').value;
      var disc = Number(el('settleDisc').value || 0);
      var pv = (tableDetail && tableDetail.preview) || {};
      var orders = pv.orders_items || pv.orders || [];
      var qtyPayload = {};
      var verPayload = {};
      var hasAnyOrder = false;
      for (var i = 0; i < orders.length; i++) {
        var it = orders[i];
        if (!it.is_paid) {
          var q = Number(settleQtyMap[it.id] || 0);
          if (q > 0) {
            qtyPayload[it.id] = q;
            hasAnyOrder = true;
            if (it.version !== undefined && it.version !== null) verPayload[it.id] = it.version;
          }
        }
      }
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/settle', {
        payment_method: pm,
        custom_discount_amount: disc,
        selected_order_item_quantities: hasAnyOrder ? qtyPayload : null,
        expected_item_versions: hasAnyOrder ? verPayload : null
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        var pRes = res.print_result;
        if (pRes && pRes.success === false) {
          showMsg(res.message + ' — خطای چاپ: ' + (pRes.message || ''), true);
        } else {
          showMsg(res.message || 'تسویه انجام شد', false);
        }
        backToDash();
      }, genIdemKey());
    };

    window.posTransfer = function (tableId) {
      var targetEl = el('transferTargetId');
      if (!targetEl) return;
      var notify = confirm('آیا فیش انتقال میز به آشپزخانه ارسال شود؟');
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/transfer', {
        target_table_id: Number(targetEl.value),
        notify_kitchen: notify
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.message || 'میز منتقل شد', false);
        backToDash();
      }, genIdemKey());
    };

    window.posCancelTable = function (tableId) {
      if (!confirm('آیا از لغو کامل این میز اطمینان دارید؟')) return;
      var notify = confirm('آیا فیش لغو سفارش به آشپزخانه ارسال شود؟');
      busyFlag = true;
      apiCall('POST', '/pos/api/tables/' + tableId + '/cancel', { notify_kitchen: notify }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); return; }
        showMsg(res.message || 'میز لغو شد', false);
        backToDash();
      }, genIdemKey());
    };

    // Initial boot: try /pos/api/state; if 401, showLogin() runs automatically
    refreshState(false);
    startPolling();
  })();
  </script>
</body>
</html>
"""


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
def serve_pos_html():
    return HTMLResponse(content=_POS_HTML)
