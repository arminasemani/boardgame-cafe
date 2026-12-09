from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user, require_admin
from app.models.user import User
from app.models.setting import AppSetting
from app.schemas.setting import SettingsOut, SettingsUpdate
from app.services.billing_service import (
    get_game_service_hourly_price,
    get_member_hourly_rate,
    get_non_member_hourly_rate,
    get_membership_discount_percent,
    get_billing_interval_minutes,
    get_billing_grace_period_minutes,
    get_tax_settings,
    get_points_award_rate,
    get_boardgame_team_cafe_share_rate,
    get_boardgame_team_game_share_rate,
    get_max_billable_hours,
    get_currency_mode,
)
from app.services.audit_service import log_action
from app.services.cafe_mode_service import (
    is_normal_cafe_mode,
    set_normal_cafe_mode,
    get_active_boardgame_sessions_blocking_switch,
    BOARDGAME_SETTING_FIELDS,
)

router = APIRouter()


def _get_default_invoice_printer_id(db: Session):
    row = db.query(AppSetting).filter(AppSetting.key == "default_invoice_printer_id").first()
    if row and row.value and str(row.value).strip():
        try:
            return int(str(row.value).strip())
        except ValueError:
            pass
    from app.models.printer import KitchenPrinter
    pr = db.query(KitchenPrinter).filter(KitchenPrinter.is_active == True, KitchenPrinter.is_invoice_selected == True).first()
    return pr.id if pr else None

def _set_setting_value(db: Session, key: str, val: str, desc: str = ""):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.value = val
    else:
        row = AppSetting(key=key, value=val, description=desc)
        db.add(row)

@router.get("", response_model=SettingsOut)
def get_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    rate = get_game_service_hourly_price(db)
    member_rate = get_member_hourly_rate(db)
    non_member_rate = get_non_member_hourly_rate(db)
    member_disc = get_membership_discount_percent(db)
    interval = get_billing_interval_minutes(db)
    grace = get_billing_grace_period_minutes(db)
    pts = get_points_award_rate(db)
    cafe_share = get_boardgame_team_cafe_share_rate(db)
    game_share = get_boardgame_team_game_share_rate(db)
    max_hours = get_max_billable_hours(db)
    tax_enabled, tax_rate, tax_label = get_tax_settings(db)

    cafe_name_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = cafe_name_row.value if cafe_name_row and cafe_name_row.value else "کافه بردگیم"

    return SettingsOut(
        cafe_name=cafe_name,
        game_service_hourly_price_per_person=rate,
        member_hourly_rate=member_rate,
        non_member_hourly_rate=non_member_rate,
        membership_discount_percent=member_disc,
        billing_interval_minutes=interval,
        billing_grace_period_minutes=grace,
        grace_period_minutes=grace,
        points_award_rate=pts,
        hourly_rate_per_person=rate,
        rounding_minutes=interval,
        boardgame_team_cafe_share_rate=cafe_share,
        boardgame_team_game_share_rate=game_share,
        max_billable_hours_per_person=max_hours,
        max_game_service_hours=max_hours,
        tax_enabled=tax_enabled,
        tax_percent=tax_rate,
        tax_rate=tax_rate,
        tax_label=tax_label,
        default_invoice_printer_id=_get_default_invoice_printer_id(db),
        normal_cafe_mode=is_normal_cafe_mode(db),
        currency_mode=get_currency_mode(db),
    )

@router.put("", response_model=SettingsOut)
def update_settings(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    # Handle Normal Cafe Mode toggle (with active board-game session safety guard)
    fields_set_mode = getattr(payload, "model_fields_set", getattr(payload, "__fields_set__", set()))
    current_normal_mode = is_normal_cafe_mode(db)
    if "normal_cafe_mode" in fields_set_mode and payload.normal_cafe_mode is not None:
        current_normal_mode = set_normal_cafe_mode(
            db,
            bool(payload.normal_cafe_mode),
            actor_username=current_user.username,
            user_id=current_user.id,
        )

    # Handle Currency display unit (واحد پول نمایشی: تومان/ریال). DB values stay in Toman.
    if "currency_mode" in fields_set_mode and payload.currency_mode is not None:
        normalized_mode = str(payload.currency_mode).strip().lower()
        if normalized_mode not in ("toman", "rial"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="واحد پول انتخاب‌شده نامعتبر است. مقادیر مجاز: تومان یا ریال.",
            )
        _set_setting_value(
            db,
            "currency_mode",
            normalized_mode,
            "واحد پول نمایشی رابط کاربری (تومان/ریال) — داده‌ها همیشه به تومان ذخیره می‌شوند",
        )
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="currency_mode",
            details=f"تغییر واحد پول نمایشی به «{'ریال' if normalized_mode == 'rial' else 'تومان'}»",
            user_id=current_user.id,
        )

    # Block modifying board-game configuration fields while Normal Cafe Mode is active
    if current_normal_mode:
        attempted_bg_fields = [f for f in fields_set_mode if f in BOARDGAME_SETTING_FIELDS]
        if attempted_bg_fields:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="تنظیمات مربوط به بردگیم در حالت کافه نرمال غیرفعال است و قابل ویرایش نیست.",
            )

    # Handle cafe_name update
    if payload.cafe_name is not None and payload.cafe_name.strip():
        _set_setting_value(db, "cafe_name", payload.cafe_name.strip(), "نام کافه")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="cafe_name",
            details=f"تغییر نام کافه به «{payload.cafe_name.strip()}»",
            user_id=current_user.id
        )

    # Handle price update (accept either key name)
    new_price = payload.game_service_hourly_price_per_person
    if new_price is None:
        new_price = payload.hourly_rate_per_person
    if new_price is None and payload.non_member_hourly_rate is not None:
        new_price = payload.non_member_hourly_rate

    if new_price is not None:
        old_price = get_game_service_hourly_price(db)
        _set_setting_value(db, "game_service_hourly_price_per_person", str(new_price), "نرخ ساعتی بازی برای هر نفر")
        _set_setting_value(db, "hourly_rate_per_person", str(new_price), "نرخ ساعتی بازی برای هر نفر")
        
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_GAME_PRICE",
            entity="AppSetting",
            entity_id="game_service_hourly_price_per_person",
            details=f"تغییر نرخ ساعتی خدمات بردگیم برای هر نفر از {int(old_price):,} به {int(new_price):,} تومان",
            user_id=current_user.id
        )

    # Handle member & non-member hourly rates and membership discount percent
    if payload.member_hourly_rate is not None:
        _set_setting_value(db, "member_hourly_rate", str(float(payload.member_hourly_rate)), "نرخ ساعتی عضو باشگاه")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="member_hourly_rate",
            details=f"تنظیم نرخ ساعتی عضو باشگاه به {int(payload.member_hourly_rate):,} تومان",
            user_id=current_user.id
        )

    if payload.non_member_hourly_rate is not None:
        _set_setting_value(db, "non_member_hourly_rate", str(float(payload.non_member_hourly_rate)), "نرخ ساعتی غیرعضو")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="non_member_hourly_rate",
            details=f"تنظیم نرخ ساعتی غیرعضو به {int(payload.non_member_hourly_rate):,} تومان",
            user_id=current_user.id
        )

    if payload.membership_discount_percent is not None:
        disc_val = max(0.0, min(100.0, float(payload.membership_discount_percent)))
        _set_setting_value(db, "membership_discount_percent", str(disc_val), "درصد تخفیف عضویت باشگاه")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="membership_discount_percent",
            details=f"تنظیم درصد تخفیف عضویت به {disc_val}%",
            user_id=current_user.id
        )

    # Handle interval update (accept either key name)
    new_interval = payload.billing_interval_minutes
    if new_interval is None:
        new_interval = payload.rounding_minutes

    if new_interval is not None:
        _set_setting_value(db, "billing_interval_minutes", str(new_interval), "بازه رند کردن زمان بازی (دقیقه به سمت بالا)")
        _set_setting_value(db, "rounding_minutes", str(new_interval), "بازه رند کردن زمان بازی (دقیقه به سمت بالا)")

    # Handle grace period update (accept either key name)
    new_grace = payload.billing_grace_period_minutes
    if new_grace is None:
        new_grace = payload.grace_period_minutes

    if new_grace is not None:
        val_grace = max(0, int(new_grace))
        _set_setting_value(db, "billing_grace_period_minutes", str(val_grace), "زمان بخشش پایان بازه زمانی بازی (دقیقه)")
        _set_setting_value(db, "grace_period_minutes", str(val_grace), "زمان بخشش پایان بازه زمانی بازی (دقیقه)")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="billing_grace_period_minutes",
            details=f"تنظیم زمان بخشش رند بازی به {val_grace} دقیقه",
            user_id=current_user.id
        )

    # Handle tax settings
    if payload.tax_enabled is not None:
        _set_setting_value(db, "tax_enabled", "true" if payload.tax_enabled else "false", "فعال بودن سراسری مالیات")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="tax_enabled",
            details=f"تغییر وضعیت فعال بودن مالیات به {'فعال' if payload.tax_enabled else 'غیرفعال'}",
            user_id=current_user.id
        )

    new_tax_rate = payload.tax_percent
    if new_tax_rate is None:
        new_tax_rate = payload.tax_rate

    if new_tax_rate is not None:
        rate_val = max(0.0, min(100.0, float(new_tax_rate)))
        _set_setting_value(db, "tax_percent", str(rate_val), "درصد مالیات ارزش افزوده")
        _set_setting_value(db, "tax_rate", str(rate_val), "درصد مالیات ارزش افزوده")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="tax_percent",
            details=f"تنظیم درصد مالیات به {rate_val}%",
            user_id=current_user.id
        )

    if payload.tax_label is not None:
        label_val = payload.tax_label.strip() or "مالیات ارزش افزوده"
        _set_setting_value(db, "tax_label", label_val, "عنوان مالیات")

    # Handle points award rate
    if payload.points_award_rate is not None:
        _set_setting_value(db, "points_award_rate", str(payload.points_award_rate), "درصد تبدیل مبلغ فاکتور به امتیاز باشگاه")

    # Handle boardgame team share rates
    if payload.boardgame_team_cafe_share_rate is not None:
        _set_setting_value(db, "boardgame_team_cafe_share_rate", str(payload.boardgame_team_cafe_share_rate), "ضریب سهم تیم بردگیم از فروش کافه")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="boardgame_team_cafe_share_rate",
            details=f"تغییر ضریب سهم تیم بردگیم از فروش کافه به {payload.boardgame_team_cafe_share_rate}",
            user_id=current_user.id
        )

    if payload.boardgame_team_game_share_rate is not None:
        _set_setting_value(db, "boardgame_team_game_share_rate", str(payload.boardgame_team_game_share_rate), "ضریب سهم تیم بردگیم از فروش خدمات بازی")
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="boardgame_team_game_share_rate",
            details=f"تغییر ضریب سهم تیم بردگیم از فروش خدمات بازی به {payload.boardgame_team_game_share_rate}",
            user_id=current_user.id
        )

    # Handle max billable hours cap
    new_max_hours = payload.max_billable_hours_per_person
    if new_max_hours is None and payload.max_game_service_hours is not None:
        new_max_hours = payload.max_game_service_hours

    fields_set = getattr(payload, '__fields_set__', set())
    if 'max_billable_hours_per_person' in fields_set or 'max_game_service_hours' in fields_set or new_max_hours is not None:
        if new_max_hours is not None and float(new_max_hours) > 0:
            val_str = str(float(new_max_hours))
            desc = f"سقف ساعت محاسبه بازی برای هر نفر ({new_max_hours} ساعت)"
        else:
            val_str = ""
            desc = "بدون سقف ساعت بازی"
        _set_setting_value(db, "max_billable_hours_per_person", val_str, desc)
        _set_setting_value(db, "max_game_service_hours", val_str, desc)
        _set_setting_value(db, "max_game_hours_cap", val_str, desc)
        log_action(
            db,
            username=current_user.username,
            action="CHANGE_SETTING",
            entity="AppSetting",
            entity_id="max_billable_hours_per_person",
            details=f"تنظیم سقف ساعت محاسبه بازی برای هر نفر به {new_max_hours if (new_max_hours and new_max_hours > 0) else 'نامحدود (بدون سقف)'}",
            user_id=current_user.id
        )


    # Handle default invoice printer setting
    fields_set_all = getattr(payload, "model_fields_set", getattr(payload, "__fields_set__", set()))
    if "default_invoice_printer_id" in fields_set_all:
        from app.models.printer import KitchenPrinter
        if payload.default_invoice_printer_id is not None:
            pr_obj = db.query(KitchenPrinter).filter(KitchenPrinter.id == payload.default_invoice_printer_id).first()
            if not pr_obj:
                raise HTTPException(status_code=404, detail="چاپگر انتخاب‌شده برای فاکتور یافت نشد")
            _set_setting_value(db, "default_invoice_printer_id", str(pr_obj.id), "چاپگر پیش‌فرض فاکتور")
            db.query(KitchenPrinter).update({KitchenPrinter.is_invoice_selected: False}, synchronize_session=False)
            pr_obj.is_invoice_selected = True
            log_action(
                db,
                username=current_user.username,
                action="CHANGE_SETTING",
                entity="AppSetting",
                entity_id="default_invoice_printer_id",
                details=f"تنظیم چاپگر پیش‌فرض فاکتور به «{pr_obj.name}»",
                user_id=current_user.id,
            )
        else:
            _set_setting_value(db, "default_invoice_printer_id", "", "چاپگر پیش‌فرض فاکتور (مرورگر)")
            db.query(KitchenPrinter).update({KitchenPrinter.is_invoice_selected: False}, synchronize_session=False)
            log_action(
                db,
                username=current_user.username,
                action="CHANGE_SETTING",
                entity="AppSetting",
                entity_id="default_invoice_printer_id",
                details="تنظیم چاپگر پیش‌فرض فاکتور به حالت مرورگر (بدون چاپگر سخت‌افزاری)",
                user_id=current_user.id,
            )

    db.commit()

    rate = get_game_service_hourly_price(db)
    member_rate = get_member_hourly_rate(db)
    non_member_rate = get_non_member_hourly_rate(db)
    member_disc = get_membership_discount_percent(db)
    interval = get_billing_interval_minutes(db)
    grace = get_billing_grace_period_minutes(db)
    pts = get_points_award_rate(db)
    cafe_share = get_boardgame_team_cafe_share_rate(db)
    game_share = get_boardgame_team_game_share_rate(db)
    max_hours = get_max_billable_hours(db)
    tax_enabled, tax_rate, tax_label = get_tax_settings(db)

    cafe_name_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = cafe_name_row.value if cafe_name_row and cafe_name_row.value else "کافه بردگیم"

    return SettingsOut(
        cafe_name=cafe_name,
        game_service_hourly_price_per_person=rate,
        member_hourly_rate=member_rate,
        non_member_hourly_rate=non_member_rate,
        membership_discount_percent=member_disc,
        billing_interval_minutes=interval,
        billing_grace_period_minutes=grace,
        grace_period_minutes=grace,
        points_award_rate=pts,
        hourly_rate_per_person=rate,
        rounding_minutes=interval,
        boardgame_team_cafe_share_rate=cafe_share,
        boardgame_team_game_share_rate=game_share,
        max_billable_hours_per_person=max_hours,
        max_game_service_hours=max_hours,
        tax_enabled=tax_enabled,
        tax_percent=tax_rate,
        tax_rate=tax_rate,
        tax_label=tax_label,
        default_invoice_printer_id=_get_default_invoice_printer_id(db),
        normal_cafe_mode=is_normal_cafe_mode(db),
        currency_mode=get_currency_mode(db),
    )


class PrintTemplateUpdateRequest(BaseModel):
    invoice_font_family: Optional[str] = None
    invoice_font_size: Optional[int] = None
    receipt_font_family: Optional[str] = None
    receipt_font_size: Optional[int] = None


@router.get("/print-templates")
def get_print_templates_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.services.print_template_service import get_print_template_settings
    return get_print_template_settings(db)


@router.put("/print-templates")
def update_print_templates_endpoint(
    payload: PrintTemplateUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    from app.services.print_template_service import save_print_template_settings
    try:
        updated = save_print_template_settings(
            db,
            invoice_font_family=payload.invoice_font_family,
            invoice_font_size=payload.invoice_font_size,
            receipt_font_family=payload.receipt_font_family,
            receipt_font_size=payload.receipt_font_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_action(
        db,
        username=current_user.username,
        action="UPDATE_PRINT_TEMPLATES",
        entity="AppSetting",
        entity_id="print_templates",
        details=(
            f"تغییر تنظیمات قالب چاپ: فاکتور ({updated['invoice_font_family']} / {updated['invoice_font_size']}pt) "
            f"و فیش آشپزخانه ({updated['receipt_font_family']} / {updated['receipt_font_size']}px)"
        ),
        user_id=current_user.id,
    )
    return updated


@router.get("/print-templates/preview", response_class=HTMLResponse)
def preview_print_template_endpoint(
    doc_type: str = Query(default="invoice", pattern="^(invoice|receipt|kitchen|kitchen_edit)$"),
    paper_width: str = Query(default="80mm", pattern="^(80mm|58mm)$"),
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    from app.services.print_template_service import (
        get_print_template_settings,
        render_print_preview_html,
    )
    cfg = get_print_template_settings(db)
    cafe_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = (cafe_row.value.strip() if (cafe_row and cafe_row.value) else "") or "کافه بردگیم"

    is_rec = doc_type in ("receipt", "kitchen", "kitchen_edit")
    use_family = font_family or (cfg["receipt_font_family"] if is_rec else cfg["invoice_font_family"])
    use_size = font_size if font_size is not None else (cfg["receipt_font_size"] if is_rec else cfg["invoice_font_size"])
    try:
        html_doc = render_print_preview_html(
            doc_type=doc_type,
            cafe_name=cafe_name,
            font_family=use_family,
            font_size=int(use_size),
            paper_width=paper_width,
            normal_cafe_mode=is_normal_cafe_mode(db),
            currency_mode=get_currency_mode(db),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return HTMLResponse(content=html_doc)


@router.get("/normal-cafe-mode/check")
def check_normal_cafe_mode_switch(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """بررسی امکان تغییر به حالت کافه نرمال و لیست نشست‌های فعال بردگیم (در صورت وجود)."""
    enabled = is_normal_cafe_mode(db)
    blockers = get_active_boardgame_sessions_blocking_switch(db)
    return {
        "normal_cafe_mode": enabled,
        "can_enable": len(blockers) == 0,
        "active_boardgame_sessions": blockers,
    }
