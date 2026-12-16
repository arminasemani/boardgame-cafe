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
from app.core.rate_limit import (
    _FAILED_ATTEMPTS,
    _LOCK as _RATE_LOCK,
    MAX_ATTEMPTS as _RATE_MAX_ATTEMPTS,
    WINDOW_SEC as _RATE_WINDOW_SEC,
    check_login_rate_limit as _check_login_rate_limit,
    clear_failed_login as _clear_failed_login,
    login_rate_limit_key,
    record_failed_login as _record_failed_login,
)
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
from app.services.billing_service import get_currency_mode

router = APIRouter()

# ------------------------------------------------------------------
# In-memory Rate Limiter (login) & Idempotency Store (double-tap)
# ------------------------------------------------------------------
_FAILED_LOGINS: Dict[str, List[float]] = _FAILED_ATTEMPTS

_IDEM_LOCK = threading.Lock()
_IDEM_CACHE: Dict[str, Tuple[float, Any]] = {}
_IDEM_TTL_SEC = 60.0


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


class PosQtyUpdateIn(BaseModel):
    order_id: int
    item_id: int
    quantity: int
    notes: Optional[str] = None


class PosBatchOrderIn(BaseModel):
    new_items: List[PosAddItemIn] = []
    qty_updates: List[PosQtyUpdateIn] = []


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
    tax_enabled: Optional[bool] = None
    # Explicitly forbidden fields in Basic HTML POS: rejected in handler!
    selected_participant_ids: Optional[Any] = None
    selected_order_item_quantities: Optional[Any] = None
    expected_item_versions: Optional[Any] = None
    is_early_settlement: Optional[bool] = None
    payment_allocations: Optional[Any] = None
    staff_employee_id: Optional[Any] = None


# ------------------------------------------------------------------
# Auth Endpoints (/pos/auth/*)
# ------------------------------------------------------------------
@router.post("/auth/login")
def pos_login(payload: PosLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_key = login_rate_limit_key(request, payload.username or "")
    _check_login_rate_limit(rate_key)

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
        _record_failed_login(rate_key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="نام کاربری یا رمز عبور اشتباه است")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="حساب کاربری شما غیرفعال است")

    _clear_failed_login(rate_key)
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
        "currency_mode": get_currency_mode(db),
        "user": {
            "id": current_user.id,
            "username": current_user.username,
            "full_name": current_user.full_name,
            "role": current_user.role,
            "can_cancel_or_transfer": current_user.role in ("admin", "manager", "staff"),
            "can_decrement_or_delete": current_user.role in ("admin", "manager", "staff"),
        },
        "table_groups": [{"id": g.id, "name": g.name} for g in groups],
        "tables": tables_out,
        "categories": list(dict.fromkeys([((p.category or "").strip() or "سایر") for p in products])),
        "products": [
            {"id": p.id, "name": p.persian_name or p.name, "category": (p.category or "").strip() or "سایر", "price": p.price}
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
    is_game_stopped = False
    cur_bg_name = None
    cur_players = 0
    if tbl.current_session_id:
        sess_obj = db.query(GameSession).filter(GameSession.id == tbl.current_session_id).first()
        if sess_obj and sess_obj.status == "active":
            is_game_stopped = bool(
                sess_obj.end_time is not None
                or (sess_obj.participants and all(p.leave_time is not None for p in sess_obj.participants))
            )
            cur_players = len(sess_obj.participants) or int(sess_obj.number_of_players or 0)
            active_segs = [s for s in (sess_obj.segments or []) if s.end_time is None]
            if active_segs:
                names = [s.boardgame.persian_name for s in active_segs if s.boardgame and s.boardgame.persian_name]
                cur_bg_name = " + ".join(names) if names else (sess_obj.boardgame.persian_name if sess_obj.boardgame else None)
            elif sess_obj.boardgame:
                cur_bg_name = sess_obj.boardgame.persian_name or sess_obj.boardgame.name
    return {
        "table_id": tbl.id,
        "table_number": tbl.table_number,
        "display_name": tbl.display_name,
        "status": tbl.status,
        "is_active": True,
        "current_session_id": tbl.current_session_id,
        "is_game_stopped": is_game_stopped,
        "current_boardgame_name": cur_bg_name,
        "current_players": cur_players,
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


@router.post("/api/tables/{table_id}/resume-game")
def pos_resume_game(table_id: int, request: Request, db: Session = Depends(get_db), current_user: User = Depends(_require_pos_salon_or_above)):
    if is_normal_cafe_mode(db):
        raise HTTPException(status_code=403, detail="در حالت کافه نرمال عملیات بردگیم غیرفعال است")
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached
    from app.api.v1.tables import resume_table_game
    res = resume_table_game(table_id=table_id, payload=None, db=db, current_user=current_user)
    out = {"ok": True, "message": res.get("message", "بازی ادامه یافت")}
    _store_idempotent_result(idem, current_user.id, out)
    return out


def _dispatch_consolidated_kitchen(db: Session, tbl: CafeTable, ord_obj: Order, current_user: User) -> Dict[str, Any]:
    try:
        from app.api.v1.kitchen_tickets import KitchenDispatchRequest, dispatch_kitchen_ticket
        unpaid_items = [it for it in (ord_obj.items or []) if not getattr(it, "is_paid", False)]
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
            return {"dispatched": False, "error": kd_res.message or "خطا در ارسال به برخی چاپگرهای آشپزخانه"}
        return {"dispatched": True, "error": None}
    except Exception as exc:
        return {"dispatched": False, "error": f"خطا در چاپ فیش آشپزخانه: {exc}"}


@router.post("/api/tables/{table_id}/submit-order")
def pos_submit_order_batch(
    table_id: int,
    payload: PosBatchOrderIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_pos_salon_or_above),
):
    """
    Atomically applies all pending order item additions and quantity edits for a table,
    then dispatches ONE consolidated kitchen/bar receipt after commit.
    """
    idem = request.headers.get("X-Idempotency-Key")
    hit, cached = _get_idempotent_result(idem, current_user.id)
    if hit:
        return cached

    if not payload.new_items and not payload.qty_updates:
        raise HTTPException(status_code=400, detail="هیچ قلم جدید یا تغییر تعدادی برای ارسال وجود ندارد")

    tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    if tbl.status in ("Available", "Cleaning", "Out of service"):
        raise HTTPException(status_code=400, detail="ابتدا میز را اشغال کنید")

    # Upfront validation & strict RBAC before any DB mutation
    for qu in payload.qty_updates:
        item = db.query(OrderItem).filter(OrderItem.id == qu.item_id, OrderItem.order_id == qu.order_id).first()
        if not item:
            raise HTTPException(status_code=404, detail=f"قلم سفارش با شناسه {qu.item_id} یافت نشد")
        ord_check = db.query(Order).filter(Order.id == qu.order_id).first()
        if not ord_check or ord_check.table_id != tbl.id or ord_check.payment_status == "paid" or ord_check.status == "cancelled":
            raise HTTPException(status_code=400, detail="امکان ویرایش سفارش تسویه‌شده یا لغوشده وجود ندارد")
        if getattr(item, "is_paid", False):
            raise HTTPException(status_code=400, detail="امکان ویرایش آیتم تسویه‌شده وجود ندارد")
        if current_user.role == "salon" and (int(qu.quantity) <= 0 or int(qu.quantity) < int(item.quantity or 1)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="نقش سالن دار مجاز به حذف یا کاهش تعداد آیتم از میز/فاکتور نیست",
            )

    for ni in payload.new_items:
        if int(ni.quantity or 0) <= 0:
            raise HTTPException(status_code=400, detail="تعداد کالا باید حداقل ۱ باشد")
        prod = db.query(Product).filter(Product.id == ni.product_id).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"کالای با شناسه {ni.product_id} یافت نشد")
        if not bool(getattr(prod, "is_available", True)):
            raise HTTPException(status_code=400, detail=f"کالای «{prod.persian_name or prod.name}» در حال حاضر غیرفعال است")

    from app.api.v1.orders import add_item_to_order, create_order, update_order_item
    from app.schemas.order import OrderItemUpdate

    touched_order_ids: List[int] = []

    for qu in payload.qty_updates:
        update_order_item(
            order_id=qu.order_id,
            item_id=qu.item_id,
            item_in=OrderItemUpdate(quantity=int(qu.quantity), notes=qu.notes),
            db=db,
            current_user=current_user,
        )
        if qu.order_id not in touched_order_ids:
            touched_order_ids.append(qu.order_id)

    ord_obj = db.query(Order).filter(
        Order.table_id == tbl.id,
        Order.status != "cancelled",
        Order.payment_status.in_(["unpaid", "partial"]),
    ).order_by(Order.id.desc()).first()

    if payload.new_items:
        item_reqs = [
            OrderItemCreate(
                product_id=ni.product_id,
                quantity=max(1, int(ni.quantity or 1)),
                participant_id=ni.participant_id,
                is_shared=(ni.participant_id is None),
                notes=ni.notes,
            )
            for ni in payload.new_items
        ]
        if ord_obj:
            for ireq in item_reqs:
                ord_obj = add_item_to_order(ord_obj.id, ireq, db=db, current_user=current_user)
        else:
            ord_obj = create_order(
                OrderCreate(table_id=tbl.id, session_id=tbl.current_session_id, items=item_reqs),
                db=db,
                current_user=current_user,
            )
        if ord_obj.id not in touched_order_ids:
            touched_order_ids.append(ord_obj.id)

    target_order = ord_obj or (
        db.query(Order).filter(Order.id == touched_order_ids[-1]).first() if touched_order_ids else None
    )

    kitchen_dispatched = True
    kitchen_error = None
    if target_order:
        kd = _dispatch_consolidated_kitchen(db, tbl, target_order, current_user)
        kitchen_dispatched = kd["dispatched"]
        kitchen_error = kd["error"]

    out = {
        "ok": True,
        "order_id": target_order.id if target_order else None,
        "kitchen_dispatched": kitchen_dispatched,
        "kitchen_error": kitchen_error,
        "retry_available": bool(target_order and not kitchen_dispatched),
        "message": (
            "سفارش با موفقیت ثبت و به آشپزخانه ارسال شد"
            if kitchen_dispatched
            else f"سفارش ثبت شد، اما چاپ آشپزخانه ناموفق بود: {kitchen_error}"
        ),
    }
    _store_idempotent_result(idem, current_user.id, out)
    return out


@router.post("/api/tables/{table_id}/retry-kitchen-print")
def pos_retry_kitchen_print(
    table_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_pos_salon_or_above),
):
    tbl = db.query(CafeTable).filter(CafeTable.id == table_id).first()
    if not tbl:
        raise HTTPException(status_code=404, detail="میز یافت نشد")
    ord_obj = db.query(Order).filter(
        Order.table_id == tbl.id,
        Order.status != "cancelled",
        Order.payment_status.in_(["unpaid", "partial"]),
    ).order_by(Order.id.desc()).first()
    if not ord_obj:
        raise HTTPException(status_code=404, detail="سفارش فعالی برای چاپ مجدد یافت نشد")
    kd = _dispatch_consolidated_kitchen(db, tbl, ord_obj, current_user)
    return {
        "ok": True,
        "kitchen_dispatched": kd["dispatched"],
        "kitchen_error": kd["error"],
        "message": "فیش آشپزخانه با موفقیت چاپ شد" if kd["dispatched"] else (kd["error"] or "خطا در چاپ آشپزخانه"),
    }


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
        payload.selected_order_item_quantities is not None
        or payload.selected_participant_ids is not None
        or payload.expected_item_versions is not None
        or payload.is_early_settlement
    ):
        raise HTTPException(
            status_code=400,
            detail="در نسخه سبک POS فقط تسویه کامل فاکتور مجاز است و تسویه جزئی غیرفعال است",
        )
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
        selected_participant_ids=None,
        selected_order_item_quantities=None,
        expected_item_versions=None,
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
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>POS سبک کافه</title>
  <style>
    * { box-sizing: border-box; -webkit-tap-highlight-color: rgba(0,0,0,0.06); }
    html, body { margin: 0; padding: 0; }
    body {
      font-family: system-ui, -apple-system, "SF Pro Text", "SF Pro Display", "Segoe UI", Tahoma, Arial, sans-serif;
      font-size: 15px;
      line-height: 1.47;
      letter-spacing: -0.01em;
      background: #f5f5f7;
      color: #1d1d1f;
      direction: rtl;
      -webkit-font-smoothing: antialiased;
    }
    .topbar {
      background: #000000;
      color: #ffffff;
      padding: 8px 16px;
      overflow: hidden;
    }
    .topbar-title { font-size: 16px; font-weight: 600; letter-spacing: -0.01em; line-height: 44px; float: right; }
    .topbar-actions { float: left; }
    .topbar-actions .btn { margin-right: 8px; vertical-align: middle; }
    .btn {
      display: inline-block;
      min-height: 44px;
      padding: 10px 22px;
      font-size: 15px;
      font-weight: 600;
      letter-spacing: -0.01em;
      border: 1px solid #d2d2d7;
      border-radius: 9999px;
      background: #ffffff;
      color: #1d1d1f;
      cursor: pointer;
      text-align: center;
      vertical-align: middle;
      text-decoration: none;
      transition: transform 0.12s ease, background-color 0.12s ease, border-color 0.12s ease;
      -webkit-appearance: none;
      appearance: none;
    }
    .btn:active { transform: scale(0.96); }
    .btn:disabled { opacity: 0.4; }
    .btn-primary { background: #0066cc; color: #ffffff; border-color: #0066cc; }
    .btn-green { background: #a9583e; color: #ffffff; border-color: #a9583e; }
    .btn-red { background: #c4271f; color: #ffffff; border-color: #c4271f; }
    .btn-amber { background: #ffffff; color: #0066cc; border-color: #0066cc; }
    .btn-sm { min-height: 36px; padding: 6px 15px; font-size: 13px; }
    .pos-grid {
      font-size: 0;
      margin: 0 -6px;
      direction: rtl;
      text-align: right;
    }
    .cat-card, .item-card {
      display: inline-block;
      vertical-align: top;
      width: 48%;
      margin: 0 1% 10px 1%;
      min-height: 84px;
      padding: 14px;
      border-radius: 16px;
      font-size: 15px;
      font-family: inherit;
      text-align: right;
      white-space: normal;
      word-wrap: break-word;
      overflow-wrap: break-word;
      cursor: pointer;
      transition: transform 0.12s ease, border-color 0.12s ease;
      -webkit-appearance: none;
      appearance: none;
    }
    .cat-card:active, .item-card:active { transform: scale(0.98); }
    .cat-card {
      background: #f5f5f7;
      border: 1px solid #e0e0e0;
      color: #1d1d1f;
      font-weight: 600;
    }
    .item-card {
      background: #ffffff;
      border: 1px solid #e0e0e0;
      color: #1d1d1f;
    }
    .card-title-wrap {
      display: block;
      font-weight: 600;
      font-size: 15px;
      line-height: 1.35;
      margin-bottom: 8px;
      white-space: normal;
      word-wrap: break-word;
      overflow-wrap: break-word;
    }
    .card-meta-wrap {
      display: block;
      font-size: 13px;
      color: #6e6e73;
      font-weight: 400;
      line-height: 1.3;
    }
    .menu-card { padding: 14px; }
    .menu-title { font-weight: 700; font-size: 15px; margin-bottom: 8px; }
    .menu-options { margin-bottom: 2px; }
    .menu-options .field { margin-bottom: 8px; }
    .menu-scroll {
      height: 48vh;
      min-height: 190px;
      overflow-y: auto;
      -webkit-overflow-scrolling: touch;
      overscroll-behavior: contain;
      border-top: 1px solid #f0f0f0;
      margin-top: 6px;
      padding-top: 8px;
      padding-bottom: 12px;
    }
    .cat-chips {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      white-space: nowrap;
      padding: 2px 2px 10px 2px;
      margin-bottom: 2px;
    }
    .cat-chip {
      display: inline-block;
      min-height: 38px;
      padding: 8px 16px;
      margin-left: 8px;
      border-radius: 9999px;
      border: 1px solid #d2d2d7;
      background: #ffffff;
      color: #1d1d1f;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
      -webkit-appearance: none;
      appearance: none;
      transition: transform 0.12s ease, background-color 0.12s ease, color 0.12s ease;
    }
    .cat-chip:active { transform: scale(0.96); }
    .cat-chip.active { background: #0066cc; color: #ffffff; border-color: #0066cc; }
    @-webkit-keyframes menuAddPulse {
      0% { background: #e8f2ff; border-color: #0066cc; }
      100% { background: #ffffff; border-color: #e0e0e0; }
    }
    @keyframes menuAddPulse {
      0% { background: #e8f2ff; border-color: #0066cc; }
      100% { background: #ffffff; border-color: #e0e0e0; }
    }
    .item-card.just-added {
      -webkit-animation: menuAddPulse 1.2s ease-out;
      animation: menuAddPulse 1.2s ease-out;
    }
    .cart-bar {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      z-index: 50;
      background: #ffffff;
      border-top: 1px solid #e0e0e0;
      box-shadow: 0 -8px 24px rgba(0,0,0,0.08);
      padding: 10px 16px;
      padding-bottom: calc(10px + env(safe-area-inset-bottom));
    }
    .cart-inner {
      max-width: 980px;
      margin: 0 auto;
      display: -webkit-box;
      display: -webkit-flex;
      display: flex;
      -webkit-align-items: center;
      align-items: center;
      -webkit-justify-content: space-between;
      justify-content: space-between;
    }
    .cart-info { font-size: 13px; font-weight: 600; color: #1d1d1f; line-height: 1.35; }
    .cart-last { display: block; font-size: 12px; color: #1d7a4d; margin-top: 2px; }
    .cart-actions { white-space: nowrap; }
    .cart-actions .btn { margin-right: 8px; }
    body.has-cart-bar .container { padding-bottom: 96px; }
    @media (min-width: 600px) {
      .cat-card, .item-card {
        width: 31.33%;
        margin: 0 1% 10px 1%;
      }
      .menu-scroll { height: 52vh; }
    }
    @media (min-width: 860px) {
      .cat-card, .item-card {
        width: 23%;
        margin: 0 1% 10px 1%;
      }
      .menu-scroll { height: 54vh; }
    }
    .container { padding: 16px; max-width: 980px; margin: 0 auto; }
    .card {
      background: #ffffff;
      border: 1px solid #e0e0e0;
      border-radius: 18px;
      padding: 20px;
      margin-bottom: 14px;
    }
    .draft-card {
      background: #f5f9ff;
      border: 1px solid #0066cc;
    }
    .login-box { max-width: 400px; margin: 48px auto; }
    .field { margin-bottom: 14px; }
    .field label { display: block; font-weight: 600; margin-bottom: 6px; font-size: 13px; color: #1d1d1f; letter-spacing: -0.01em; }
    .input, select {
      width: 100%;
      min-height: 46px;
      padding: 11px 16px;
      font-size: 15px;
      border: 1px solid #d2d2d7;
      border-radius: 12px;
      background: #ffffff;
      color: #1d1d1f;
      font-family: inherit;
      outline: none;
    }
    .input:focus, select:focus { border-color: #0066cc; box-shadow: 0 0 0 3px rgba(0,113,227,0.15); }
    .tabs-scroll {
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      white-space: nowrap;
      padding: 4px 2px 14px 2px;
      margin-bottom: 8px;
    }
    .tab-btn {
      display: inline-block;
      min-height: 40px;
      padding: 9px 18px;
      margin-left: 8px;
      border-radius: 9999px;
      border: 1px solid #d2d2d7;
      background: #ffffff;
      color: #1d1d1f;
      font-weight: 600;
      font-size: 14px;
      letter-spacing: -0.01em;
      cursor: pointer;
      -webkit-appearance: none;
      appearance: none;
      transition: transform 0.12s ease, background-color 0.12s ease, color 0.12s ease;
    }
    .tab-btn:active { transform: scale(0.96); }
    .tab-btn.active { background: #1d1d1f; color: #ffffff; border-color: #1d1d1f; }
    .tab-btn.unpaid-active { background: #c4271f; color: #ffffff; border-color: #c4271f; }
    .table-grid { overflow: hidden; }
    .table-card {
      background: #ffffff;
      border: 1px solid #e0e0e0;
      border-radius: 18px;
      padding: 18px;
      margin-bottom: 12px;
      cursor: pointer;
      transition: transform 0.12s ease, border-color 0.12s ease;
    }
    .table-card:active { transform: scale(0.99); }
    .table-card.busy { border-color: #f0c0bc; background: #fff7f6; }
    .table-card.nbg { border-color: #ddd0f5; background: #f8f5ff; }
    .badge {
      display: inline-block;
      padding: 4px 10px;
      border-radius: 9999px;
      font-size: 12px;
      font-weight: 600;
      letter-spacing: -0.01em;
    }
    .badge-free { background: #e9f6ee; color: #1d7a4d; }
    .badge-busy { background: #fdeceb; color: #c4271f; }
    .badge-nbg { background: #f2edfb; color: #5b2ea6; }
    .msg-bar {
      padding: 12px 16px;
      border-radius: 14px;
      margin-bottom: 14px;
      font-weight: 600;
      font-size: 14px;
      display: none;
    }
    .msg-ok { background: #e9f6ee; color: #1d7a4d; border: 1px solid #bfe3cd; }
    .msg-err { background: #fdeceb; color: #c4271f; border: 1px solid #f0c0bc; }
    .row-line {
      border-bottom: 1px solid #f0f0f0;
      padding: 12px 0;
      overflow: hidden;
    }
    .qty-box { display: inline-block; direction: ltr; }
    .qty-box button { min-width: 42px; min-height: 42px; font-size: 18px; font-weight: 600; border: 1px solid #d2d2d7; background: #f5f5f7; color: #1d1d1f; border-radius: 12px; cursor: pointer; -webkit-appearance: none; appearance: none; }
    .qty-box button:active { background: #e8e8ed; }
    .qty-box button:disabled { opacity: 0.35; }
    .qty-box span { display: inline-block; min-width: 34px; text-align: center; font-weight: 600; font-size: 16px; }
    .clearfix { clear: both; }
    .pos-confirm-overlay {
      position: fixed;
      top: 0; right: 0; bottom: 0; left: 0;
      z-index: 200;
      background: rgba(15, 23, 42, 0.55);
      display: -webkit-box;
      display: -webkit-flex;
      display: flex;
      -webkit-align-items: center;
      align-items: center;
      -webkit-justify-content: center;
      justify-content: center;
      padding: 16px;
    }
    .pos-confirm-dialog {
      width: 100%;
      max-width: 420px;
      background: #ffffff;
      border-radius: 16px;
      padding: 20px;
      box-shadow: 0 20px 50px rgba(0,0,0,0.25);
    }
    .pos-confirm-title { margin: 0 0 8px 0; font-size: 16px; font-weight: 700; color: #1d1d1f; }
    .pos-confirm-message { margin: 0 0 18px 0; font-size: 14px; line-height: 1.7; color: #3a3a3c; white-space: pre-line; }
    .pos-confirm-actions { display: -webkit-box; display: -webkit-flex; display: flex; gap: 10px; }
    .pos-confirm-actions .btn { min-height: 44px; -webkit-box-flex: 1; -webkit-flex: 1; flex: 1; }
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

    <div id="posConfirmOverlay" class="pos-confirm-overlay" style="display:none;" role="presentation">
      <div id="posConfirmDialog" class="pos-confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="posConfirmTitle" aria-describedby="posConfirmMessage">
        <h3 id="posConfirmTitle" class="pos-confirm-title">تایید عملیات</h3>
        <p id="posConfirmMessage" class="pos-confirm-message"></p>
        <div class="pos-confirm-actions">
          <button type="button" id="posConfirmCancel" class="btn">انصراف</button>
          <button type="button" id="posConfirmOk" class="btn btn-primary">تایید</button>
        </div>
      </div>
    </div>

    <!-- Login View -->
    <div id="loginView" class="card login-box" style="display:none;">
      <h2 style="margin:0 0 4px 0;font-size:24px;font-weight:600;letter-spacing:-0.02em;">ورود به POS سبک</h2>
      <p style="margin:0 0 20px 0;color:#6e6e73;font-size:14px;">برای ادامه وارد حساب کاربری خود شوید.</p>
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
      <div id="userInfoBar" class="card" style="padding:12px 18px;font-size:13px;color:#6e6e73;border-radius:14px;"></div>
      <div id="tabsBar" class="tabs-scroll"></div>
      <div id="tablesList" class="table-grid"></div>
    </div>

    <!-- Table Detail & Action View -->
    <div id="detailView" style="display:none;">
      <div style="margin-bottom:14px;">
        <button type="button" class="btn btn-sm" onclick="backToDash()">→ بازگشت به میزها</button>
      </div>
      <div id="detailContent"></div>
      <div id="cartBar" class="cart-bar" style="display:none;" role="status" aria-live="polite"></div>
    </div>
  </div>

  <script type="text/javascript">
  (function () {
    var state = null;
    var currencyMode = 'toman';
    var activeTab = 'UNPAID';
    var selectedTableId = null;
    var tableDetail = null;
    var busyFlag = false;
    var pollTimer = null;

    // Persistent client-side draft & form state (preserved across renders & slow network retries)
    var selectedCategory = null;
    var itemSearchText = '';
    var pendingNote = '';
    var pendingAddQty = 1;
    var pendingNewItems = []; // [{ product_id, name, unit_price, quantity, notes }]
    var pendingQtyEdits = {}; // { itemId: { order_id, item_id, committed_qty, new_qty, notes } }
    var activeSubmitIdemKey = null;
    var lastKitchenError = null;
    var formDirty = false;
    var pendingCustId = null;
    var pendingTransferId = null;
    var pendingStartBgId = null;
    var pendingStartPlayers = '2';
    var pendingSettlePm = null;
    var pendingSettleDisc = '0';
    var pendingPrePrinterId = null;
    var lastAddedProductId = null;
    var lastAddedName = '';
    var lastAddedTimer = null;
    var lastUserActivityAt = 0;

    function el(id) { return document.getElementById(id); }

    function toFaDigits(v) {
      var s = String(v === null || v === undefined ? '' : v);
      var fa = ['۰','۱','۲','۳','۴','۵','۶','۷','۸','۹'];
      return s.replace(/[0-9]/g, function (d) { return fa[parseInt(d, 10)]; });
    }

    function currencyLabel() { return currencyMode === 'rial' ? 'ریال' : 'تومان'; }
    function toDisplayMoney(num) { var n = Number(num || 0); return currencyMode === 'rial' ? n * 10 : n; }
    function toBaseMoney(num) { var n = Number(num || 0); return currencyMode === 'rial' ? n / 10 : n; }

    function fmtPrice(num) {
      var n = Math.round(toDisplayMoney(num));
      var parts = String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
      return toFaDigits(parts) + ' ' + currencyLabel();
    }

    function esc(s) {
      return String(s === null || s === undefined ? '' : s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    function normNote(s) {
      return String(s === null || s === undefined ? '' : s).replace(/^\s+|\s+$/g, '');
    }

    function getCookie(name) {
      var m = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
      return m ? decodeURIComponent(m[1]) : '';
    }

    function genIdemKey() {
      return String(new Date().getTime()) + '-' + String(Math.floor(Math.random() * 100000));
    }

    function hasPendingDraft() {
      if (pendingNewItems.length > 0) return true;
      for (var k in pendingQtyEdits) {
        if (pendingQtyEdits.hasOwnProperty(k)) return true;
      }
      return false;
    }

    function isUserInteracting() {
      if (hasPendingDraft() || formDirty) return true;
      if (lastUserActivityAt && (new Date().getTime() - lastUserActivityAt) < 8000) return true;
      var ae = document.activeElement;
      if (ae && ae.tagName) {
        var tag = ae.tagName.toUpperCase();
        if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') {
          if (el('detailView').style.display === 'block') return true;
        }
      }
      return false;
    }

    function markUserActivity() {
      lastUserActivityAt = new Date().getTime();
    }

    function resetTableLocalState() {
      selectedCategory = null;
      itemSearchText = '';
      pendingNote = '';
      pendingAddQty = 1;
      pendingNewItems = [];
      pendingQtyEdits = {};
      activeSubmitIdemKey = null;
      lastKitchenError = null;
      formDirty = false;
      pendingCustId = null;
      pendingTransferId = null;
      pendingStartBgId = null;
      pendingStartPlayers = '2';
      pendingSettlePm = null;
      pendingSettleDisc = '0';
      pendingPrePrinterId = null;
      lastAddedProductId = null;
      lastAddedName = '';
    }

    function showMsg(text, isErr) {
      var bar = el('msgBar');
      bar.className = 'msg-bar ' + (isErr ? 'msg-err' : 'msg-ok');
      bar.innerHTML = esc(text);
      bar.style.display = 'block';
      setTimeout(function () {
        if (bar.innerHTML === esc(text)) { bar.style.display = 'none'; }
      }, 6500);
    }

    function posConfirm(message) {
      return new Promise(function (resolve) {
        var overlay = el('posConfirmOverlay');
        var msgEl = el('posConfirmMessage');
        var okBtn = el('posConfirmOk');
        var cancelBtn = el('posConfirmCancel');
        var prevFocus = document.activeElement;
        msgEl.textContent = message || 'آیا مطمئن هستید؟';
        overlay.style.display = 'flex';
        function cleanup(result) {
          overlay.style.display = 'none';
          okBtn.removeEventListener('click', onOk);
          cancelBtn.removeEventListener('click', onCancel);
          overlay.removeEventListener('mousedown', onBackdrop);
          document.removeEventListener('keydown', onKey);
          if (prevFocus && prevFocus.focus) { try { prevFocus.focus(); } catch (e) {} }
          resolve(result);
        }
        function onOk() { cleanup(true); }
        function onCancel() { cleanup(false); }
        function onBackdrop(e) { if (e.target === overlay) cleanup(false); }
        function onKey(e) { if (e.key === 'Escape') { e.preventDefault(); cleanup(false); } }
        okBtn.addEventListener('click', onOk);
        cancelBtn.addEventListener('click', onCancel);
        overlay.addEventListener('mousedown', onBackdrop);
        document.addEventListener('keydown', onKey);
        okBtn.focus();
      });
    }

    function apiCall(method, url, body, cb, idemKey) {
      var xhr = new XMLHttpRequest();
      var done = false;
      xhr.open(method, url, true);
      xhr.timeout = 20000;
      xhr.setRequestHeader('Content-Type', 'application/json');
      var csrf = getCookie('pos_csrf');
      if (csrf && method !== 'GET') {
        xhr.setRequestHeader('X-CSRF-Token', csrf);
      }
      if (idemKey && method !== 'GET') {
        xhr.setRequestHeader('X-Idempotency-Key', idemKey);
      }
      function finish(err, data) {
        if (done) return;
        done = true;
        cb(err, data);
      }
      xhr.onreadystatechange = function () {
        if (xhr.readyState !== 4) return;
        var parsed = null;
        try { parsed = JSON.parse(xhr.responseText); } catch (e) {}
        if (xhr.status === 401) {
          stopPolling();
          showLogin();
          finish(new Error((parsed && parsed.detail) || 'نیاز به ورود مجدد'), null);
          return;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          finish(null, parsed || {});
        } else if (xhr.status === 0) {
          finish(new Error('خطا در ارتباط با سرور؛ اطلاعات شما حفظ شد، دوباره تلاش کنید'), null);
        } else {
          var errMsg = (parsed && parsed.detail) ? String(parsed.detail) : ('خطا (' + xhr.status + ')');
          finish(new Error(errMsg), null);
        }
      };
      xhr.ontimeout = function () {
        finish(new Error('زمان پاسخ سرور به پایان رسید؛ اطلاعات شما حفظ شد، دوباره تلاش کنید'), null);
      };
      xhr.onerror = function () {
        finish(new Error('اختلال شبکه؛ اطلاعات شما حفظ شد، دوباره تلاش کنید'), null);
      };
      xhr.send(body ? JSON.stringify(body) : null);
    }

    function showLogin() {
      el('loginView').style.display = 'block';
      el('dashView').style.display = 'none';
      el('detailView').style.display = 'none';
      el('topActions').style.display = 'none';
      renderCartBar();
    }

    function startPolling() {
      stopPolling();
      pollTimer = setInterval(function () {
        if (busyFlag) return;
        if (selectedTableId) {
          // Never wipe pending user drafts or active form selections during polling
          if (!isUserInteracting()) {
            loadTableDetail(selectedTableId, true);
          }
        } else {
          refreshState(false);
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

    window.doLogout = async function () {
      if (hasPendingDraft() && !(await posConfirm('سفارش ارسال‌نشده دارید. آیا از خروج مطمئن هستید؟'))) return;
      stopPolling();
      apiCall('POST', '/pos/auth/logout', {}, function () {
        state = null;
        selectedTableId = null;
        tableDetail = null;
        resetTableLocalState();
        renderCartBar();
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
        currencyMode = (data && data.currency_mode === 'rial') ? 'rial' : 'toman';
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
        (state.normal_cafe_mode ? ' • <span style="color:#0066cc;">حالت کافه نرمال</span>' : '');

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
          badgeHtml = '<span class="badge badge-busy">' + (t.is_game_stopped ? 'متوقف (در انتظار تسویه)' : 'مشغول') + '</span>';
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
            listHtml += '<div style="font-size:12px;color:#6e6e73;margin-bottom:4px;">مشتری: ' + esc(t.current_customer_name) + '</div>';
          }
          listHtml += '<div style="font-size:14px;font-weight:600;color:#0066cc;">جمع فعلی: ' + fmtPrice(t.current_total) + ' (' + toFaDigits(t.unpaid_orders_count) + ' قلم)</div>';
        } else {
          listHtml += '<div style="font-size:12px;color:#7a7a7a;">آماده پذیرش — لمس کنید</div>';
        }
        listHtml += '</div>';
      }
      if (matched === 0) {
        listHtml = '<div class="card" style="text-align:center;color:#7a7a7a;">میزی در این بخش یافت نشد.</div>';
      }
      el('tablesList').innerHTML = listHtml;
    }

    window.openTable = function (tableId) {
      selectedTableId = tableId;
      resetTableLocalState();
      tableDetail = null;
      renderCartBar();
      el('dashView').style.display = 'none';
      el('detailView').style.display = 'block';
      el('detailContent').innerHTML = '<div class="card">در حال بارگذاری اطلاعات میز...</div>';
      loadTableDetail(tableId, false);
    };

    window.backToDash = async function () {
      if (hasPendingDraft() && !(await posConfirm('سفارش‌های انتخاب‌شده هنوز به سرور ارسال نشده‌اند. آیا بازگشت و لغو پیش‌نویس را تایید می‌کنید؟'))) {
        return;
      }
      selectedTableId = null;
      tableDetail = null;
      resetTableLocalState();
      renderCartBar();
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
        if (!silent || !isUserInteracting()) {
          renderTableDetail();
        }
      });
    }

    function getCategories() {
      if (state && state.categories && state.categories.length > 0) return state.categories;
      var seen = {};
      var cats = [];
      var prods = (state && state.products) || [];
      for (var i = 0; i < prods.length; i++) {
        var c = prods[i].category || 'سایر';
        if (!seen[c]) { seen[c] = true; cats.push(c); }
      }
      return cats;
    }

    function findProductById(pid) {
      var prods = (state && state.products) || [];
      for (var i = 0; i < prods.length; i++) {
        if (prods[i].id === pid) return prods[i];
      }
      return null;
    }

    function captureFormInputs() {
      var e;
      e = el('addNote'); if (e) pendingNote = e.value;
      e = el('addQty'); if (e) pendingAddQty = Math.max(1, Number(e.value || 1));
      e = el('custSelect'); if (e) pendingCustId = e.value;
      e = el('transferTargetId'); if (e) pendingTransferId = e.value;
      e = el('startBgId'); if (e) pendingStartBgId = e.value;
      e = el('startPlayers'); if (e) pendingStartPlayers = e.value;
      e = el('settlePm'); if (e) pendingSettlePm = e.value;
      e = el('settleDisc'); if (e) pendingSettleDisc = e.value;
      e = el('preInvPrinterId'); if (e) pendingPrePrinterId = e.value;
    }

    function buildMenuBodyHtml() {
      var h = '';
      var cats = getCategories();
      var qSearch = normNote(itemSearchText).toLowerCase();
      var i, j, cname, cnt, pr, pCat, cls, found;

      if (selectedCategory !== null) {
        found = false;
        for (i = 0; i < cats.length; i++) {
          if (cats[i] === selectedCategory) found = true;
        }
        if (!found) selectedCategory = null;
      }

      h += '<div class="cat-chips" role="group" aria-label="دسته‌بندی‌ها">';
      h += '<button type="button" class="cat-chip ' + (selectedCategory === null ? 'active' : '') + '" aria-pressed="' + (selectedCategory === null ? 'true' : 'false') + '" aria-label="همه دسته‌ها" title="بازگشت به دسته‌بندی‌ها" onclick="selectCategory(null)">همه</button>';
      for (i = 0; i < cats.length; i++) {
        cname = cats[i];
        cnt = 0;
        for (j = 0; j < state.products.length; j++) {
          if ((state.products[j].category || 'سایر') === cname) cnt++;
        }
        if (cnt === 0) continue;
        h += '<button type="button" class="cat-chip ' + (selectedCategory === cname ? 'active' : '') + '" aria-pressed="' + (selectedCategory === cname ? 'true' : 'false') + '" onclick="selectCategory(\'' + esc(cname).replace(/'/g, "\\'") + '\')">' + esc(cname) + ' <span style="opacity:0.65;">(' + toFaDigits(cnt) + ')</span></button>';
      }
      h += '</div>';

      h += '<div class="menu-scroll" id="menuScroll" role="region" aria-label="لیست کالاها">';
      var shown = 0;
      h += '<div class="pos-grid">';
      for (i = 0; i < state.products.length; i++) {
        pr = state.products[i];
        pCat = pr.category || 'سایر';
        if (selectedCategory !== null && pCat !== selectedCategory) continue;
        if (qSearch !== '' && String(pr.name || '').toLowerCase().indexOf(qSearch) === -1) continue;
        shown++;
        cls = 'item-card' + (lastAddedProductId === pr.id ? ' just-added' : '');
        h += '<button type="button" class="' + cls + '" onclick="addDraftItem(' + pr.id + ')">';
        h += '<span class="card-title-wrap">' + esc(pr.name) + '</span>';
        h += '<span class="card-meta-wrap">' + fmtPrice(pr.price) + '</span>';
        h += '</button>';
      }
      h += '</div>';
      if (shown === 0) {
        h += '<div style="color:#7a7a7a;padding:8px 0;">کالایی یافت نشد.</div>';
      }
      h += '</div>';
      return h;
    }

    function buildMenuInnerHtml() {
      var h = '';
      h += '<div class="menu-title">افزودن سفارش کافه</div>';
      h += '<div class="field"><input id="itemSearchInput" type="text" class="input" placeholder="جستجوی سریع نام کالا..." aria-label="جستجوی کالا" value="' + esc(itemSearchText) + '" oninput="onSearchInput(this.value)" /></div>';
      h += '<div class="menu-options">';
      h += '<div class="field"><label for="addQty">تعداد پیش‌فرض برای هر لمس:</label><input id="addQty" type="number" class="input" value="' + esc(pendingAddQty || 1) + '" min="1" oninput="onFormInput()" /></div>';
      h += '<div class="field"><label for="addNote">توضیح آشپزخانه (اختیاری):</label><input id="addNote" type="text" class="input" value="' + esc(pendingNote) + '" placeholder="مثلاً بدون شکر" oninput="onFormInput()" /></div>';
      h += '</div>';
      h += '<div id="menuBody">' + buildMenuBodyHtml() + '</div>';
      return h;
    }

    function buildDraftInnerHtml() {
      if (!hasPendingDraft()) return '';
      var tid = tableDetail ? tableDetail.table_id : 0;
      var h = '<div class="card draft-card"><div style="font-weight:600;margin-bottom:8px;color:#0066cc;">پیش‌نویس سفارش (ارسال‌نشده به سرور)</div>';
      var di, dn, ek, qe;
      for (di = 0; di < pendingNewItems.length; di++) {
        dn = pendingNewItems[di];
        h += '<div class="row-line">';
        h += '<div><strong>' + esc(dn.name) + '</strong> — ' + fmtPrice(dn.unit_price * dn.quantity) + '</div>';
        if (dn.notes) h += '<div style="font-size:12px;color:#6e6e73;">توضیح: ' + esc(dn.notes) + '</div>';
        h += '<div style="margin-top:6px;"><span class="qty-box">';
        h += '<button type="button" onclick="stepDraftNew(' + di + ',-1)">−</button>';
        h += '<span>' + toFaDigits(dn.quantity) + '</span>';
        h += '<button type="button" onclick="stepDraftNew(' + di + ',1)">+</button>';
        h += '</span></div></div>';
      }
      for (ek in pendingQtyEdits) {
        if (!pendingQtyEdits.hasOwnProperty(ek)) continue;
        qe = pendingQtyEdits[ek];
        h += '<div class="row-line" style="font-size:13px;">تغییر تعداد «' + esc(qe.title) + '»: از ' + toFaDigits(qe.committed_qty) + ' به <strong>' + toFaDigits(qe.new_qty) + '</strong></div>';
      }
      h += '<div style="margin-top:10px;">';
      h += '<button type="button" class="btn btn-green" style="width:100%;margin-bottom:6px;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posSubmitBatchOrder(' + tid + ')">ارسال به سرور (ثبت نهایی و چاپ آشپزخانه)</button>';
      h += '<button type="button" class="btn btn-sm" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="discardDraft()">انصراف از پیش‌نویس</button>';
      h += '</div></div>';
      return h;
    }

    function buildCommittedInnerHtml() {
      var h = '<div style="font-weight:bold;margin-bottom:8px;">اقلام سفارش ثبت‌شده روی میز</div>';
      var pv = (tableDetail && tableDetail.preview) || {};
      var orders = pv.orders_items || pv.orders || [];
      var canCancel = !!(state && state.user && state.user.can_cancel_or_transfer);
      var canDecrement = !!(state && state.user && state.user.can_decrement_or_delete);
      var unpaidOrders = [];
      var oi, ui, it, committedQ, editRec, displayQ, disableMinus, title;
      for (oi = 0; oi < orders.length; oi++) {
        if (!orders[oi].is_paid) unpaidOrders.push(orders[oi]);
      }
      if (unpaidOrders.length === 0) {
        h += '<div style="color:#7a7a7a;">سفارش ثبت‌شده‌ای وجود ندارد.</div>';
        return h;
      }
      for (ui = 0; ui < unpaidOrders.length; ui++) {
        it = unpaidOrders[ui];
        committedQ = Math.max(1, Number(it.quantity || 1));
        editRec = pendingQtyEdits[it.id];
        displayQ = editRec ? editRec.new_qty : committedQ;
        disableMinus = (!canDecrement && displayQ <= committedQ) || (canDecrement && displayQ <= 0);
        title = esc(it.product_name || it.title).replace(/'/g, "\\'");
        h += '<div class="row-line">';
        h += '<div style="font-weight:bold;">' + esc(it.product_name || it.title) + ' — ' + toFaDigits(displayQ) + ' عدد (' + fmtPrice(it.total_price) + ')</div>';
        if (it.notes) h += '<div style="font-size:12px;color:#6e6e73;">توضیح: ' + esc(it.notes) + '</div>';
        h += '<div style="margin-top:6px;">';
        h += '<span class="qty-box">';
        h += '<button type="button" ' + (disableMinus ? 'disabled="disabled"' : '') + ' onclick="stepCommittedQty(' + it.order_id + ',' + it.id + ',' + committedQ + ',-1,\'' + title + '\')">−</button>';
        h += '<span>' + toFaDigits(displayQ) + '</span>';
        h += '<button type="button" onclick="stepCommittedQty(' + it.order_id + ',' + it.id + ',' + committedQ + ',1,\'' + title + '\')">+</button>';
        h += '</span>';
        if (canCancel && it.order_id) {
          h += ' <button type="button" class="btn btn-sm btn-red" style="float:left;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posDeleteItem(' + it.order_id + ',' + it.id + ')">حذف</button>';
        }
        h += '<div class="clearfix"></div></div></div>';
      }
      return h;
    }

    function renderMenuBody(preserveScroll) {
      var host = el('menuBody');
      if (!host) return;
      var oldScroll = el('menuScroll');
      var top = oldScroll ? oldScroll.scrollTop : 0;
      host.innerHTML = buildMenuBodyHtml();
      var newScroll = el('menuScroll');
      if (newScroll) newScroll.scrollTop = preserveScroll ? top : 0;
    }

    function setBodyCartClass(on) {
      var cls = document.body.className || '';
      cls = cls.replace(/(^|\s)has-cart-bar(\s|$)/g, ' ');
      if (on) cls += ' has-cart-bar';
      document.body.className = cls.replace(/^\s+|\s+$/g, '');
    }

    function renderCartBar() {
      var bar = el('cartBar');
      if (!bar) return;
      var detail = el('detailView');
      if (!tableDetail || !tableDetail.is_active || !hasPendingDraft() || !detail || detail.style.display !== 'block') {
        bar.style.display = 'none';
        bar.innerHTML = '';
        setBodyCartClass(false);
        return;
      }
      var count = 0;
      var total = 0;
      var i;
      for (i = 0; i < pendingNewItems.length; i++) {
        count += pendingNewItems[i].quantity;
        total += pendingNewItems[i].unit_price * pendingNewItems[i].quantity;
      }
      var editCount = 0;
      for (var k in pendingQtyEdits) {
        if (pendingQtyEdits.hasOwnProperty(k)) editCount++;
      }
      var info = toFaDigits(count) + ' قلم • ' + fmtPrice(total);
      if (editCount > 0) info += ' • ' + toFaDigits(editCount) + ' تغییر تعداد';
      var last = lastAddedName ? '<span class="cart-last">«' + esc(lastAddedName) + '» اضافه شد</span>' : '';
      bar.innerHTML = '<div class="cart-inner"><div class="cart-info">' + info + last + '</div>' +
        '<div class="cart-actions">' +
        '<button type="button" class="btn btn-sm" onclick="scrollToDraft()">پیش‌نویس</button>' +
        '<button type="button" class="btn btn-sm btn-green" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posSubmitBatchOrder(' + tableDetail.table_id + ')">ارسال به سرور</button>' +
        '</div></div>';
      bar.style.display = 'block';
      setBodyCartClass(true);
    }

    function renderDraftSlot() {
      var host = el('draftSlot');
      if (host) host.innerHTML = buildDraftInnerHtml();
      renderCartBar();
    }

    function renderCommittedSlot() {
      var host = el('committedCard');
      if (host) host.innerHTML = buildCommittedInnerHtml();
    }

    function renderTableDetail() {
      if (!tableDetail || !state) return;
      var d = tableDetail;
      var oldMenu = el('menuScroll');
      var oldMenuTop = oldMenu ? oldMenu.scrollTop : 0;
      var oldPageY = window.pageYOffset || document.documentElement.scrollTop || 0;
      var h = '';
      h += '<div class="card"><strong style="font-size:17px;">' + esc(d.display_name) + '</strong>';
      if (!d.is_active) {
        h += '<p style="color:#7a7a7a;margin:8px 0;">این میز در حال حاضر خالی است.</p>';
        h += '<div style="margin-top:10px;">';
        h += '<button type="button" class="btn btn-primary" style="width:100%;margin-bottom:8px;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posOccupy(' + d.table_id + ')">باز کردن میز (سفارش کافه)</button>';
        if (!state.normal_cafe_mode && state.boardgames.length > 0) {
          h += '<div class="field"><label>شروع بازی جدید:</label><select id="startBgId" onchange="onFormInput()">';
          for (var g = 0; g < state.boardgames.length; g++) {
            var bgSel = (pendingStartBgId && Number(pendingStartBgId) === state.boardgames[g].id) ? ' selected="selected"' : '';
            h += '<option value="' + state.boardgames[g].id + '"' + bgSel + '>' + esc(state.boardgames[g].name) + '</option>';
          }
          h += '</select></div>';
          h += '<div class="field"><label>تعداد نفرات:</label><input id="startPlayers" type="number" class="input" value="' + esc(pendingStartPlayers || '2') + '" min="1" oninput="onFormInput()" /></div>';
          h += '<button type="button" class="btn btn-green" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posStartGame(' + d.table_id + ')">شروع بازی روی میز</button>';
        }
        h += '</div></div>';
        el('detailContent').innerHTML = h;
        renderCartBar();
        return;
      }

      var pv = d.preview || {};
      var canCancel = !!(state.user && state.user.can_cancel_or_transfer);

      h += '<div style="margin-top:6px;font-size:13px;">مبلغ کل فعلی: <strong style="color:#0066cc;">' + fmtPrice(pv.final_amount || 0) + '</strong></div>';
      if (d.current_boardgame_name && !state.normal_cafe_mode) {
        h += '<div style="margin-top:4px;font-size:13px;">بازی: <strong>' + esc(d.current_boardgame_name) + '</strong>' + (d.is_game_stopped ? ' <span class="badge badge-busy">متوقف‌شده</span>' : '') + '</div>';
      }
      h += '</div>';

      // Start / Stop / Resume Game on active table (hidden in Normal Cafe Mode)
      if (!state.normal_cafe_mode) {
        h += '<div class="card">';
        if (d.current_session_id && d.is_game_stopped) {
          h += '<div style="font-size:13px;margin-bottom:8px;color:#c4271f;font-weight:600;">بازی این میز متوقف شده است (ساعت فعلی حفظ شده).</div>';
          h += '<button type="button" class="btn btn-green" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posResumeGame(' + d.table_id + ')">ادامه بازی</button>';
        } else if (d.current_session_id) {
          h += '<button type="button" class="btn btn-amber" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posStopGame(' + d.table_id + ')">توقف بازی (میز باز بماند)</button>';
        } else if (state.boardgames.length > 0) {
          h += '<div style="font-weight:bold;margin-bottom:6px;">شروع بازی روی میز باز:</div>';
          h += '<select id="startBgId" style="margin-bottom:8px;" onchange="onFormInput()">';
          for (var gi = 0; gi < state.boardgames.length; gi++) {
            var bgSel2 = (pendingStartBgId && Number(pendingStartBgId) === state.boardgames[gi].id) ? ' selected="selected"' : '';
            h += '<option value="' + state.boardgames[gi].id + '"' + bgSel2 + '>' + esc(state.boardgames[gi].name) + '</option>';
          }
          h += '</select>';
          h += '<input id="startPlayers" type="number" class="input" value="' + esc(pendingStartPlayers || '2') + '" min="1" style="margin-bottom:8px;" oninput="onFormInput()" />';
          h += '<button type="button" class="btn btn-green" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posStartGame(' + d.table_id + ')">شروع بازی</button>';
        }
        h += '</div>';
      }

      // 1. Menu pane: category chips + independently scrollable item grid
      h += '<div class="card menu-card" id="menuCard">' + buildMenuInnerHtml() + '</div>';

      if (lastKitchenError) {
        h += '<div class="card" style="border-color:#f0c0bc;background:#fdeceb;">';
        h += '<div style="color:#c4271f;font-weight:600;margin-bottom:8px;">' + esc(lastKitchenError) + '</div>';
        h += '<button type="button" class="btn btn-amber" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posRetryKitchenPrint(' + d.table_id + ')">تلاش مجدد چاپ آشپزخانه</button>';
        h += '</div>';
      }

      // 2. Committed Order Items with + / - Quantity Controls (NO partial settlement!)
      h += '<div class="card" id="committedCard">' + buildCommittedInnerHtml() + '</div>';

      // 3. Pending Local Draft + Explicit "ارسال به سرور" Button
      h += '<div id="draftSlot">' + buildDraftInnerHtml() + '</div>';

      // 4. Customer Selection
      h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">مشتری فاکتور</div>';
      var activeCustVal = (pendingCustId !== null) ? String(pendingCustId) : (pv.customer_id ? String(pv.customer_id) : '');
      h += '<select id="custSelect" style="margin-bottom:8px;" onchange="onFormInput()"><option value="">مشتری مهمان / آزاد</option>';
      for (var ci = 0; ci < state.customers.length; ci++) {
        var c = state.customers[ci];
        h += '<option value="' + c.id + '"' + (activeCustVal === String(c.id) ? ' selected="selected"' : '') + '>' + esc(c.name) + ' (' + toFaDigits(c.phone) + ')</option>';
      }
      h += '</select>';
      h += '<button type="button" class="btn" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posSetCustomer(' + d.table_id + ')">ثبت مشتری</button>';
      h += '</div>';

      // 5. Pre-Invoice Print & Full Single-Method Settlement ONLY
      h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">پیش‌فاکتور و تسویه کامل (تک‌روش)</div>';
      if (state.invoice_printers && state.invoice_printers.length > 1) {
        h += '<div class="field"><label>چاپگر پیش‌فاکتور:</label><select id="preInvPrinterId" onchange="onFormInput()">';
        for (var ip = 0; ip < state.invoice_printers.length; ip++) {
          var prSel = (pendingPrePrinterId && Number(pendingPrePrinterId) === state.invoice_printers[ip].id) ? ' selected="selected"' : '';
          h += '<option value="' + state.invoice_printers[ip].id + '"' + prSel + '>' + esc(state.invoice_printers[ip].name) + '</option>';
        }
        h += '</select></div>';
      }
      h += '<button type="button" class="btn btn-amber" style="width:100%;margin-bottom:10px;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posPrintPreInvoice(' + d.table_id + ')">چاپ پیش‌فاکتور</button>';

      h += '<div class="field"><label>روش پرداخت:</label><select id="settlePm" onchange="onFormInput()">';
      for (var mi = 0; mi < state.payment_methods.length; mi++) {
        var pm = state.payment_methods[mi];
        var pmSel = (pendingSettlePm && pendingSettlePm === pm.code) ? ' selected="selected"' : '';
        h += '<option value="' + esc(pm.code) + '"' + pmSel + '>' + esc(pm.name) + '</option>';
      }
      h += '</select></div>';
      h += '<div class="field"><label>تخفیف دستی (' + currencyLabel() + '):</label><input id="settleDisc" type="number" class="input" value="' + esc(pendingSettleDisc || '0') + '" min="0" oninput="onFormInput()" /></div>';
      h += '<button type="button" class="btn btn-green" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posSettle(' + d.table_id + ')">تسویه کامل و ثبت فاکتور</button>';
      h += '</div>';

      // 6. Transfer & Cancel (ONLY for authorized roles, NEVER for سالن دار)
      if (canCancel) {
        h += '<div class="card"><div style="font-weight:bold;margin-bottom:8px;">انتقال یا لغو میز</div>';
        var availTables = [];
        for (var ti = 0; ti < state.tables.length; ti++) {
          if (!state.tables[ti].is_active && state.tables[ti].id !== d.table_id) availTables.push(state.tables[ti]);
        }
        if (availTables.length > 0) {
          h += '<div class="field"><select id="transferTargetId" onchange="onFormInput()">';
          for (var ai = 0; ai < availTables.length; ai++) {
            var tSel = (pendingTransferId && Number(pendingTransferId) === availTables[ai].id) ? ' selected="selected"' : '';
            h += '<option value="' + availTables[ai].id + '"' + tSel + '>' + esc(availTables[ai].display_name) + '</option>';
          }
          h += '</select></div>';
          h += '<button type="button" class="btn" style="width:100%;margin-bottom:8px;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posTransfer(' + d.table_id + ')">انتقال به میز انتخاب‌شده</button>';
        }
        h += '<button type="button" class="btn btn-red" style="width:100%;" ' + (busyFlag ? 'disabled="disabled"' : '') + ' onclick="posCancelTable(' + d.table_id + ')">لغو و آزادسازی میز</button>';
        h += '</div>';
      }

      el('detailContent').innerHTML = h;
      var newMenu = el('menuScroll');
      if (newMenu) newMenu.scrollTop = oldMenuTop;
      if (oldPageY) {
        try { window.scrollTo(0, oldPageY); } catch (e) {}
      }
      renderCartBar();
    }

    window.onFormInput = function () {
      formDirty = true;
      captureFormInputs();
    };

    window.onSearchInput = function (val) {
      captureFormInputs();
      itemSearchText = val;
      renderMenuBody(false);
    };

    window.selectCategory = function (cat) {
      captureFormInputs();
      selectedCategory = cat;
      renderMenuBody(false);
    };

    window.addDraftItem = function (productId) {
      captureFormInputs();
      var prod = findProductById(productId);
      if (!prod) return;
      var q = Math.max(1, Number(pendingAddQty || 1));
      var n = normNote(pendingNote);
      activeSubmitIdemKey = null;

      // Merge with existing draft line if same product_id & same normalized note
      var merged = false;
      for (var i = 0; i < pendingNewItems.length; i++) {
        if (pendingNewItems[i].product_id === productId && normNote(pendingNewItems[i].notes) === n) {
          pendingNewItems[i].quantity += q;
          merged = true;
          break;
        }
      }
      if (!merged) {
        pendingNewItems.push({
          product_id: prod.id,
          name: prod.name,
          unit_price: Number(prod.price || 0),
          quantity: q,
          notes: n ? n : null
        });
      }
      pendingAddQty = 1;
      pendingNote = '';
      var qtyInput = el('addQty');
      if (qtyInput) qtyInput.value = '1';
      var noteInput = el('addNote');
      if (noteInput) noteInput.value = '';
      lastAddedProductId = productId;
      lastAddedName = prod.name;
      if (lastAddedTimer) clearTimeout(lastAddedTimer);
      lastAddedTimer = setTimeout(function () {
        lastAddedProductId = null;
        lastAddedName = '';
        renderMenuBody(true);
        renderCartBar();
      }, 1800);
      showMsg('«' + prod.name + '» به پیش‌نویس اضافه شد. برای ثبت نهایی «ارسال به سرور» را بزنید.', false);
      renderMenuBody(true);
      renderDraftSlot();
    };

    window.stepDraftNew = function (idx, delta) {
      captureFormInputs();
      if (!pendingNewItems[idx]) return;
      activeSubmitIdemKey = null;
      var nq = pendingNewItems[idx].quantity + delta;
      if (nq <= 0) {
        pendingNewItems.splice(idx, 1);
      } else {
        pendingNewItems[idx].quantity = nq;
      }
      renderDraftSlot();
    };

    window.stepCommittedQty = function (orderId, itemId, committedQty, delta, title) {
      captureFormInputs();
      var canDecrement = !!(state && state.user && state.user.can_decrement_or_delete);
      var cur = pendingQtyEdits[itemId] ? pendingQtyEdits[itemId].new_qty : committedQty;
      var nextQ = cur + delta;
      if (!canDecrement && nextQ < committedQty) {
        showMsg('نقش سالن‌دار مجاز به کاهش یا حذف آیتم ثبت‌شده نیست', true);
        return;
      }
      if (nextQ < 0) nextQ = 0;
      activeSubmitIdemKey = null;
      if (nextQ === committedQty) {
        delete pendingQtyEdits[itemId];
      } else {
        pendingQtyEdits[itemId] = {
          order_id: orderId,
          item_id: itemId,
          committed_qty: committedQty,
          new_qty: nextQ,
          title: title
        };
      }
      renderCommittedSlot();
      renderDraftSlot();
    };

    window.discardDraft = function () {
      pendingNewItems = [];
      pendingQtyEdits = {};
      activeSubmitIdemKey = null;
      renderCommittedSlot();
      renderDraftSlot();
    };

    window.scrollToDraft = function () {
      var ds = el('draftSlot');
      if (ds && ds.scrollIntoView) ds.scrollIntoView();
    };

    window.posSubmitBatchOrder = function (tableId) {
      if (busyFlag) return;
      if (!hasPendingDraft()) {
        showMsg('تغییری برای ارسال وجود ندارد', true);
        return;
      }
      captureFormInputs();
      var qtyUpdates = [];
      for (var k in pendingQtyEdits) {
        if (pendingQtyEdits.hasOwnProperty(k)) {
          qtyUpdates.push({
            order_id: pendingQtyEdits[k].order_id,
            item_id: pendingQtyEdits[k].item_id,
            quantity: pendingQtyEdits[k].new_qty
          });
        }
      }
      var newItemsPayload = [];
      for (var i = 0; i < pendingNewItems.length; i++) {
        newItemsPayload.push({
          product_id: pendingNewItems[i].product_id,
          quantity: pendingNewItems[i].quantity,
          notes: pendingNewItems[i].notes
        });
      }
      if (!activeSubmitIdemKey) activeSubmitIdemKey = genIdemKey();
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/submit-order', {
        new_items: newItemsPayload,
        qty_updates: qtyUpdates
      }, function (err, res) {
        busyFlag = false;
        if (err) {
          showMsg(err.message, true);
          renderTableDetail();
          return;
        }
        pendingNewItems = [];
        pendingQtyEdits = {};
        activeSubmitIdemKey = null;
        formDirty = false;
        lastAddedName = '';
        renderDraftSlot();
        if (res && res.kitchen_dispatched === false) {
          lastKitchenError = res.kitchen_error || res.message;
          showMsg(res.message, true);
        } else {
          lastKitchenError = null;
          showMsg((res && res.message) || 'سفارش ثبت و چاپ شد', false);
        }
        loadTableDetail(tableId, false);
      }, activeSubmitIdemKey);
    };

    window.posRetryKitchenPrint = function (tableId) {
      if (busyFlag) return;
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/retry-kitchen-print', {}, function (err, res) {
        busyFlag = false;
        if (err) {
          showMsg(err.message, true);
          renderTableDetail();
          return;
        }
        if (res && res.kitchen_dispatched) {
          lastKitchenError = null;
          showMsg(res.message || 'چاپ مجدد انجام شد', false);
        } else {
          lastKitchenError = (res && res.kitchen_error) || 'خطا در چاپ مجدد';
          showMsg(lastKitchenError, true);
        }
        renderTableDetail();
      });
    };

    window.posOccupy = function (tableId) {
      if (busyFlag) return;
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/occupy', {}, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        showMsg(res.message || 'میز باز شد', false);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posStartGame = function (tableId) {
      if (busyFlag) return;
      captureFormInputs();
      var bgEl = el('startBgId');
      var plEl = el('startPlayers');
      if (!bgEl) return;
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/start-game', {
        boardgame_id: Number(bgEl.value),
        number_of_players: Number((plEl && plEl.value) || 2)
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        formDirty = false;
        showMsg(res.message || 'بازی شروع شد', false);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posStopGame = function (tableId) {
      if (busyFlag) return;
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/stop-game', {}, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        showMsg(res.message || 'بازی متوقف شد', false);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posResumeGame = function (tableId) {
      if (busyFlag) return;
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/resume-game', {}, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        showMsg(res.message || 'بازی ادامه یافت', false);
        loadTableDetail(tableId, false);
      }, genIdemKey());
    };

    window.posDeleteItem = async function (orderId, itemId) {
      if (busyFlag) return;
      if (!(await posConfirm('آیا از حذف این آیتم اطمینان دارید؟'))) return;
      var notify = await posConfirm('آیا فیش لغو به آشپزخانه ارسال شود؟');
      busyFlag = true;
      renderTableDetail();
      apiCall('DELETE', '/pos/api/orders/' + orderId + '/items/' + itemId + '?notify_kitchen=' + (notify ? 'true' : 'false'), null, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        showMsg(res.message || 'آیتم حذف شد', false);
        loadTableDetail(selectedTableId, false);
      });
    };

    window.posSetCustomer = function (tableId) {
      if (busyFlag) return;
      captureFormInputs();
      var cid = el('custSelect').value;
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/customer', {
        customer_id: cid ? Number(cid) : null
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        formDirty = false;
        showMsg(res.message || 'مشتری ثبت شد', false);
        loadTableDetail(tableId, false);
      });
    };

    window.posPrintPreInvoice = function (tableId) {
      if (busyFlag) return;
      captureFormInputs();
      var prEl = el('preInvPrinterId');
      var prId = prEl ? Number(prEl.value) : null;
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/print-preinvoice', { printer_id: prId }, function (err, res) {
        busyFlag = false;
        renderTableDetail();
        if (err) { showMsg(err.message, true); return; }
        if (res && res.browser_print) {
          window.open('/api/v1/tables/' + tableId + '/provisional-invoice/print', '_blank');
        }
        showMsg((res && res.message) || 'پیش‌فاکتور ارسال شد', res && res.success === false);
      }, genIdemKey());
    };

    window.posSettle = async function (tableId) {
      if (busyFlag) return;
      if (hasPendingDraft() && !(await posConfirm('پیش‌نویس سفارش ارسال‌نشده دارید که در صورت تسویه نادیده گرفته می‌شود. آیا ادامه می‌دهید؟'))) {
        return;
      }
      captureFormInputs();
      var pm = el('settlePm').value;
      var disc = toBaseMoney(Number(el('settleDisc').value || 0));
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/settle', {
        payment_method: pm,
        custom_discount_amount: disc
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        pendingNewItems = [];
        pendingQtyEdits = {};
        formDirty = false;
        var pRes = res.print_result;
        if (pRes && pRes.success === false) {
          showMsg(res.message + ' — خطای چاپ: ' + (pRes.message || ''), true);
        } else {
          showMsg(res.message || 'تسویه کامل انجام شد', false);
        }
        selectedTableId = null;
        tableDetail = null;
        resetTableLocalState();
        renderCartBar();
        el('detailView').style.display = 'none';
        el('dashView').style.display = 'block';
        refreshState(false);
      }, genIdemKey());
    };

    window.posTransfer = async function (tableId) {
      if (busyFlag) return;
      captureFormInputs();
      var targetEl = el('transferTargetId');
      if (!targetEl) return;
      var notify = await posConfirm('آیا فیش انتقال میز به آشپزخانه ارسال شود؟');
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/transfer', {
        target_table_id: Number(targetEl.value),
        notify_kitchen: notify
      }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        formDirty = false;
        showMsg(res.message || 'میز منتقل شد', false);
        selectedTableId = null;
        tableDetail = null;
        resetTableLocalState();
        renderCartBar();
        el('detailView').style.display = 'none';
        el('dashView').style.display = 'block';
        refreshState(false);
      }, genIdemKey());
    };

    window.posCancelTable = async function (tableId) {
      if (busyFlag) return;
      if (!(await posConfirm('آیا از لغو کامل این میز اطمینان دارید؟'))) return;
      var notify = await posConfirm('آیا فیش لغو سفارش به آشپزخانه ارسال شود؟');
      busyFlag = true;
      renderTableDetail();
      apiCall('POST', '/pos/api/tables/' + tableId + '/cancel', { notify_kitchen: notify }, function (err, res) {
        busyFlag = false;
        if (err) { showMsg(err.message, true); renderTableDetail(); return; }
        formDirty = false;
        showMsg(res.message || 'میز لغو شد', false);
        selectedTableId = null;
        tableDetail = null;
        resetTableLocalState();
        renderCartBar();
        el('detailView').style.display = 'none';
        el('dashView').style.display = 'block';
        refreshState(false);
      }, genIdemKey());
    };

    if (document.addEventListener) {
      document.addEventListener('touchstart', markUserActivity, true);
      document.addEventListener('mousedown', markUserActivity, true);
      document.addEventListener('keydown', markUserActivity, true);
      document.addEventListener('scroll', markUserActivity, true);
    }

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
def pos_html_page():
    return HTMLResponse(
        content=_POS_HTML,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
        },
    )
