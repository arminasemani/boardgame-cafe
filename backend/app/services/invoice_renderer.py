"""
Unified Customer Invoice & Pre-Settlement Provisional Invoice HTML Renderer.

Used identically by:
1. Final settled invoices (`GET /api/v1/invoices/{invoice_id}/print`)
2. Pre-settlement provisional invoices (`GET /api/v1/tables/{table_id}/provisional-invoice/print`)
3. Settings live print preview (`GET /api/v1/settings/print-templates/preview?doc_type=invoice`)

Guarantees 100% layout, calculation, RTL, font, and anti-overflow parity across
final invoices, pre-invoices, and Settings previews.
"""
import html
import datetime
import base64
import os
from typing import Any, Dict, List, Optional

from app.core.currency import currency_label, normalize_currency_mode, to_display
from app.core.jalali import JALALI_MONTH_NAMES, gregorian_to_jalali
from app.services.discount_service import DISCOUNT_TARGET_LABELS_FA
from app.services.print_template_service import get_css_font_stack

_ASCII_TO_PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_TEHRAN_OFFSET = datetime.timedelta(hours=3, minutes=30)
_FONT_DATA_URI_CACHE: Optional[str] = None


def _fa(val: Any) -> str:
    return str(val).translate(_ASCII_TO_PERSIAN)


def _fmt_price(amount: Any) -> str:
    try:
        fv = float(amount or 0.0)
    except (ValueError, TypeError):
        fv = 0.0
    if fv.is_integer():
        s = f"{int(fv):,}".replace(",", "٬")
    else:
        s = f"{fv:,.2f}".rstrip("0").rstrip(".").replace(",", "٬")
    return _fa(s)


def format_jalali_display(dt: Optional[datetime.datetime]) -> str:
    """Formats a datetime exactly like the frontend `toJalaliDisplay` helper."""
    if not dt:
        return ""
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    month_name = JALALI_MONTH_NAMES[jm - 1] if 1 <= jm <= 12 else ""
    return f"{jd} {month_name} {jy} - {dt.hour:02d}:{dt.minute:02d}"


def _tehran_now() -> datetime.datetime:
    """Current Tehran wall-clock time (DB timestamps are stored as naive UTC)."""
    return datetime.datetime.utcnow() + _TEHRAN_OFFSET


def _as_tehran(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return dt + _TEHRAN_OFFSET


def _vazirmatn_data_uri() -> str:
    """Cached base64 data URI so standalone print pages load the same font as the app."""
    global _FONT_DATA_URI_CACHE
    if _FONT_DATA_URI_CACHE is not None:
        return _FONT_DATA_URI_CACHE
    font_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts", "Vazirmatn-Variable.ttf")
    try:
        with open(font_path, "rb") as fp:
            _FONT_DATA_URI_CACHE = "data:font/ttf;base64," + base64.b64encode(fp.read()).decode("ascii")
    except Exception:
        _FONT_DATA_URI_CACHE = ""
    return _FONT_DATA_URI_CACHE


def build_sample_invoice_data(cafe_name: str = "کافه بردگیم", normal_cafe_mode: bool = False) -> Dict[str, Any]:
    """Sample invoice data for Settings print preview using the exact real invoice template."""
    return {
        "cafe_name": cafe_name,
        "invoice_number": "INV-14050913-147",
        "table_display": "میز ۱۴ (سالن اصلی)",
        "customer_name": "مهیار رضایی",
        "customer_phone": "۰۹۱۲۳۴۵۶۷۸۹",
        "date_fa": "۱۴۰۵/۰۹/۱۳ ۱۸:۳۰",
        "payment_method_display": "کارت‌خوان",
        "is_voided": False,
        "void_reason": None,
        "is_provisional": False,
        "normal_cafe_mode": normal_cafe_mode,
        "players": [] if normal_cafe_mode else [
            {"name": "مهیار", "membershipStatus": "member", "duration": 120, "durationUnit": "minutes", "finalAmount": 160000},
            {"name": "سارا", "membershipStatus": "guest", "duration": 120, "durationUnit": "minutes", "finalAmount": 160000},
        ],
        "game_service_fee": 0 if normal_cafe_mode else 320000,
        "items": [
            {"title": "لاته فندقی", "quantity": 2, "unit_price": 125000, "total_price": 250000},
            {"title": "سیب زمینی خلالی", "quantity": 1, "unit_price": 385500, "total_price": 385500},
        ],
        "subtotal": 635500 if normal_cafe_mode else 955500,
        "discount_amount": 63550 if normal_cafe_mode else 32000,
        "membership_discount_amount": 0,
        "custom_discount_amount": 63550 if normal_cafe_mode else 32000,
        "discount_target": "invoice" if normal_cafe_mode else "boardgame",
        "discount_type": "percent",
        "discount_value": 10,
        "tax_enabled": False,
        "tax_rate": 0,
        "tax_amount": 0,
        "tax_label": "مالیات ارزش افزوده",
        "final_amount": 571950 if normal_cafe_mode else 923500,
        "show_print_button": False,
    }


def build_invoice_data_from_preview(
    preview: Dict[str, Any],
    *,
    cafe_name: str,
    normal_cafe_mode: bool = False,
    date_fa: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Normalizes a table checkout/pre-settlement preview into the same data shape
    used by final invoices, so both browser and thermal output share one template.
    """
    from app.services.order_grouping_service import group_invoice_items_for_display

    customers_list = preview.get("customers") or []
    cust_name = (
        "، ".join(c.get("name", "") for c in customers_list if c.get("name"))
        or preview.get("customer_name")
        or "مشتری مهمان"
    )
    cust_phone = (
        (customers_list[0].get("phone", "") if customers_list else "")
        or preview.get("customer_phone", "")
    )

    players_payload: List[Dict[str, Any]] = []
    for p in (preview.get("participants") or []):
        if p.get("is_settled"):
            continue
        players_payload.append({
            "name": p.get("name") or "بازیکن",
            "membershipStatus": "member" if p.get("is_club_member") else "guest",
            "duration": p.get("billable_minutes") or p.get("actual_minutes") or 0,
            "durationUnit": "minutes",
            "finalAmount": float(p.get("total_charge") or p.get("fee") or 0.0),
        })

    # In checkout previews `game_fee` already includes unpaid game services.
    game_services_total = float(preview.get("game_fee") or 0.0)

    raw_order_payload = []
    for it in (preview.get("orders_items") or preview.get("orders") or []):
        if it.get("is_paid"):
            continue
        raw_order_payload.append({
            "item_type": "product",
            "product_id": it.get("product_id"),
            "title": it.get("product_name") or it.get("persian_name") or it.get("title") or "آیتم کافه",
            "quantity": it.get("quantity") or 1,
            "unit_price": it.get("unit_price") or it.get("total_price") or 0,
            "total_price": it.get("total_price") or 0,
            "notes": it.get("notes"),
        })
    items_payload = group_invoice_items_for_display(raw_order_payload)

    subtotal = float(preview.get("subtotal") or 0.0)
    orders_total = float(preview.get("orders_fee") or 0.0)
    if orders_total <= 0 and subtotal > game_services_total:
        orders_total = max(0.0, subtotal - game_services_total)

    return {
        "cafe_name": cafe_name,
        "invoice_number": "",
        "table_display": preview.get("table_name") or f"میز {preview.get('table_number', '')}",
        "customer_name": cust_name,
        "customer_phone": cust_phone,
        "date_fa": date_fa or format_jalali_display(_tehran_now()),
        "payment_method_display": "",
        "payment_allocations": [],
        "is_voided": False,
        "void_reason": None,
        "normal_cafe_mode": normal_cafe_mode,
        "is_provisional": True,
        "players": players_payload,
        "game_service_fee": game_services_total,
        "items": items_payload,
        "subtotal": subtotal,
        "orders_total": orders_total,
        "discount_amount": float(preview.get("discount_amount") or 0.0),
        "discount_is_generic": True,
        "membership_discount_amount": float(preview.get("discount_amount") or 0.0),
        "custom_discount_amount": 0.0,
        "tax_enabled": bool(preview.get("tax_enabled")),
        "tax_rate": float(preview.get("tax_rate") or 0.0),
        "tax_amount": float(preview.get("tax_amount") or 0.0),
        "tax_label": preview.get("tax_label") or "مالیات ارزش افزوده",
        "final_amount": float(preview.get("final_amount") or 0.0),
        "show_print_button": True,
    }


def build_invoice_data_from_invoice(db: Any, invoice: Any) -> Dict[str, Any]:
    """Normalizes a settled Invoice ORM object into the shared print data shape."""
    from app.models.payment_method import PaymentMethod
    from app.models.setting import AppSetting
    from app.services.order_grouping_service import group_invoice_items_for_display
    from app.services.payment_allocation_service import (
        format_payment_breakdown_fa,
        resolve_payment_method_label,
    )

    try:
        from app.services.cafe_mode_service import is_normal_cafe_mode
        normal_mode = bool(is_normal_cafe_mode(db))
    except Exception:
        normal_mode = False

    cafe_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = (
        (cafe_row.value.strip() if (cafe_row and cafe_row.value) else "")
        or ("کافه" if normal_mode else "کافه بردگیم")
    )

    pm_obj = db.query(PaymentMethod).filter(
        (PaymentMethod.code == invoice.payment_method)
        | (PaymentMethod.code.ilike(invoice.payment_method or ""))
    ).first()
    pm_allocs = format_payment_breakdown_fa(db, invoice)
    pm_display = pm_obj.name if pm_obj else resolve_payment_method_label(db, invoice.payment_method)

    table_str = (
        f"{invoice.table.name} (میز {invoice.table.table_number})"
        if (invoice.table and getattr(invoice.table, "name", None))
        else (f"میز {invoice.table.table_number}" if invoice.table else "سفارش خارج از میز")
    )
    prod_items = group_invoice_items_for_display([
        {
            "item_type": "product",
            "product_id": getattr(it, "product_id", None),
            "title": str(it.title or "آیتم"),
            "quantity": float(it.quantity or 1),
            "unit_price": float(it.unit_price or 0.0),
            "total_price": float(it.total_price or 0.0),
            "notes": getattr(it, "notes", None),
        }
        for it in (invoice.items or [])
        if it.item_type != "game_service"
    ])
    gs_items = [it for it in (invoice.items or []) if it.item_type == "game_service"]
    total_gs_fee = float(invoice.game_service_fee or 0.0)
    if total_gs_fee <= 0 and gs_items:
        total_gs_fee = sum(float(it.total_price or 0.0) for it in gs_items)
    subtotal = float(invoice.subtotal or 0.0)
    orders_fee = float(getattr(invoice, "orders_fee", 0.0) or 0.0)
    if orders_fee <= 0 and subtotal > total_gs_fee:
        orders_fee = max(0.0, subtotal - total_gs_fee)

    return {
        "cafe_name": cafe_name,
        "invoice_number": str(invoice.invoice_number or ""),
        "table_display": table_str,
        "customer_name": invoice.customer.name if invoice.customer else "مشتری مهمان",
        "customer_phone": invoice.customer.phone if (invoice.customer and invoice.customer.phone) else "",
        "date_fa": format_jalali_display(_as_tehran(invoice.checkout_time or invoice.created_at)),
        "payment_method_display": pm_display,
        "payment_allocations": pm_allocs,
        "is_voided": str(invoice.status or "").upper() in ("VOIDED", "CANCELLED"),
        "void_reason": getattr(invoice, "void_reason", None),
        "normal_cafe_mode": normal_mode,
        "is_provisional": False,
        "players": invoice.players or [],
        "game_service_fee": total_gs_fee,
        "items": prod_items,
        "subtotal": subtotal,
        "orders_total": orders_fee,
        "discount_amount": float(invoice.discount_amount or 0.0),
        "membership_discount_amount": float(getattr(invoice, "membership_discount_amount", 0.0) or 0.0),
        "custom_discount_amount": float(getattr(invoice, "custom_discount_amount", 0.0) or 0.0),
        "discount_target": getattr(invoice, "discount_target", "invoice") or "invoice",
        "discount_type": getattr(invoice, "discount_type", "fixed") or "fixed",
        "discount_value": float(getattr(invoice, "discount_value", 0.0) or 0.0),
        "tax_enabled": bool(getattr(invoice, "tax_enabled", False)),
        "tax_rate": float(getattr(invoice, "tax_rate", 0.0) or 0.0),
        "tax_amount": float(getattr(invoice, "tax_amount", 0.0) or 0.0),
        "tax_label": getattr(invoice, "tax_label", None) or "مالیات ارزش افزوده",
        "final_amount": float(invoice.final_amount or 0.0),
        "show_print_button": True,
    }


def render_unified_invoice_html(
    data: Dict[str, Any],
    *,
    font_family: str = "Vazirmatn",
    font_size: int = 10,
    paper_width: str = "80mm",
    currency_mode: str = "toman",
) -> str:
    """
    Single source-of-truth POS receipt HTML for final invoices, provisional
    pre-invoices, and Settings previews. Mirrors the frontend receipt modal:
    4-column bordered table, compact meta block, and the same totals summary.
    """
    currency_mode = normalize_currency_mode(currency_mode)
    currency_lbl = currency_label(currency_mode)

    def fp(amount: Any) -> str:
        return _fmt_price(to_display(amount, currency_mode))

    css_font = get_css_font_stack(font_family)
    font_uri = _vazirmatn_data_uri()
    font_face_css = (
        f"@font-face {{ font-family: 'VazirmatnPrint'; src: url({font_uri}) format('truetype'); "
        f"font-weight: 100 900; font-style: normal; }}"
        if font_uri
        else ""
    )
    effective_font = f"'VazirmatnPrint', {css_font}" if font_uri else css_font
    pt = max(8, min(16, int(font_size or 10)))
    is_58 = "58" in str(paper_width)
    sheet_mm = "54mm" if is_58 else "74mm"

    cafe_name = html.escape(str(data.get("cafe_name") or "کافه بردگیم"))
    inv_num = html.escape(str(data.get("invoice_number") or "—"))
    table_disp = html.escape(_fa(data.get("table_display") or "سفارش خارج از میز"))
    cust_name = html.escape(str(data.get("customer_name") or "مشتری مهمان"))
    cust_phone = html.escape(_fa(data.get("customer_phone") or ""))
    date_fa = html.escape(_fa(data.get("date_fa") or ""))
    pm_disp = html.escape(str(data.get("payment_method_display") or ""))
    is_provisional = bool(data.get("is_provisional"))
    is_voided = bool(data.get("is_voided"))
    void_reason = html.escape(str(data.get("void_reason") or ""))
    normal_mode = bool(data.get("normal_cafe_mode"))

    subtitle = "پیش‌فاکتور موقت — تسویه‌نشده" if is_provisional else "فیش تسویه حساب مشتری"
    badge_html = ""
    if is_voided:
        badge_html = f'<div class="void-badge">باطل / لغو شده{f" ({void_reason})" if void_reason else ""}</div>'

    rows_html = ""
    game_fee = 0.0 if normal_mode else float(data.get("game_service_fee") or 0.0)
    players = [] if normal_mode else (data.get("players") or [])
    if game_fee > 0:
        p_count = len(players) if players else 1
        unit_avg = round(game_fee / max(1, p_count))
        rows_html += f"""
        <tr>
          <td class="col-title"><strong>ورودی بردگیم</strong></td>
          <td class="col-qty">{_fa(p_count)} نفر</td>
          <td class="col-num">{fp(unit_avg)}</td>
          <td class="col-num col-total">{fp(game_fee)}</td>
        </tr>"""
        if 1 <= len(players) <= 5:
            sub_rows = ""
            for pi, pl in enumerate(players, start=1):
                pname = html.escape(str(pl.get("name") or f"بازیکن {_fa(pi)}"))
                pmem = "عضو" if pl.get("membershipStatus") == "member" else "غیرعضو"
                dur = pl.get("duration", 0)
                dunit = "س" if pl.get("durationUnit") == "hours" else "د"
                sub_rows += (
                    f"<tr><td>{pname} ({pmem})</td>"
                    f"<td class='sub-c'>{_fa(dur)} {dunit}</td>"
                    f"<td class='sub-num'>{fp(pl.get('finalAmount', 0))}</td></tr>"
                )
            rows_html += f"""
        <tr class="players-subrow">
          <td colspan="4">
            <table class="sub-table">
              <thead><tr><th>بازیکن</th><th class="sub-c">مدت</th><th class="sub-num">مبلغ ({currency_lbl})</th></tr></thead>
              <tbody>{sub_rows}</tbody>
            </table>
          </td>
        </tr>"""

    from app.services.order_grouping_service import group_invoice_items_for_display
    grouped_display_items = group_invoice_items_for_display(data.get("items") or [])
    for it in grouped_display_items:
        title = html.escape(str(it.get("title") or "آیتم"))
        note_str = html.escape(str(it.get("notes") or "").strip())
        note_html = f'<div class="item-note">{note_str}</div>' if note_str else ""
        qty = float(it.get("quantity") or 1)
        qty_disp = int(qty) if qty.is_integer() else qty
        tot = float(it.get("total_price") or 0.0)
        unit_p = float(it.get("unit_price") or (tot / max(1.0, qty)))
        rows_html += f"""
        <tr>
          <td class="col-title">{title}{note_html}</td>
          <td class="col-qty">{_fa(qty_disp)} عدد</td>
          <td class="col-num">{fp(unit_p)}</td>
          <td class="col-num col-total">{fp(tot)}</td>
        </tr>"""

    if not rows_html:
        rows_html = '<tr><td colspan="4" class="empty-cell">موردی ثبت نشده است</td></tr>'

    mem_disc = float(data.get("membership_discount_amount") or 0.0)
    cust_disc = float(data.get("custom_discount_amount") or 0.0)
    tot_disc = float(data.get("discount_amount") or 0.0)
    disc_html = ""
    if data.get("discount_is_generic"):
        if tot_disc > 0:
            disc_html = f'<div class="summary-row disc-row"><span>تخفیف اعمال‌شده:</span><span class="num">- {fp(tot_disc)} {currency_lbl}</span></div>'
    elif mem_disc > 0 or cust_disc > 0:
        if mem_disc > 0:
            disc_html += f'<div class="summary-row disc-row"><span>تخفیف سطح عضویت باشگاه:</span><span class="num">- {fp(mem_disc)} {currency_lbl}</span></div>'
        if cust_disc > 0:
            t_lbl = DISCOUNT_TARGET_LABELS_FA.get(str(data.get("discount_target") or "invoice"), "کل فاکتور")
            d_type = str(data.get("discount_type") or "fixed")
            d_val = float(data.get("discount_value") or 0.0)
            if d_type == "percent" and d_val > 0:
                v_str = _fa(int(d_val) if d_val.is_integer() else d_val)
                clbl = f"تخفیف {v_str}٪ روی {t_lbl}:"
            else:
                clbl = f"تخفیف مبلغ ثابت روی {t_lbl}:"
            disc_html += f'<div class="summary-row disc-row"><span>{clbl}</span><span class="num">- {fp(cust_disc)} {currency_lbl}</span></div>'
    elif tot_disc > 0:
        disc_html = f'<div class="summary-row disc-row"><span>تخفیف اعمال‌شده:</span><span class="num">- {fp(tot_disc)} {currency_lbl}</span></div>'

    tax_html = ""
    if data.get("tax_enabled") and float(data.get("tax_amount") or 0.0) > 0:
        tlbl = html.escape(str(data.get("tax_label") or "مالیات ارزش افزوده"))
        trate = _fa(data.get("tax_rate") or 0)
        tax_html = f'<div class="summary-row"><span>{tlbl} ({trate}٪):</span><span class="num">+{fp(data.get("tax_amount"))} {currency_lbl}</span></div>'
    else:
        tax_html = '<div class="summary-row tax-off"><span>وضعیت مالیات:</span><span>بدون مالیات</span></div>'

    subtotal = float(data.get("subtotal") or 0.0)
    final_amt = float(data.get("final_amount") or 0.0)
    orders_total = data.get("orders_total")
    if orders_total is None:
        orders_total = max(0.0, subtotal - game_fee)
    orders_total = float(orders_total)

    if is_provisional:
        meta_html = f"""
      <div class="meta-row"><span>میز: <strong>{table_disp}</strong></span><span>تاریخ: <strong>{date_fa}</strong></span></div>
      <div class="meta-row"><span>مشتری: <strong>{cust_name}</strong></span><span>{cust_phone}</span></div>"""
    else:
        meta_html = f"""
      <div class="meta-row"><span>فاکتور: <strong dir="ltr">{inv_num}</strong></span><span>میز: <strong>{table_disp}</strong></span></div>
      <div class="meta-row"><span>تاریخ: <strong>{date_fa}</strong></span><span>پرداخت: <strong>{pm_disp}</strong></span></div>
      <div class="meta-row"><span>مشتری: <strong>{cust_name}</strong></span><span>{cust_phone}</span></div>"""

    print_btn = (
        '<div class="actions"><button class="btn" onclick="window.print()">🖨️ چاپ فاکتور</button></div>'
        if data.get("show_print_button", True)
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8" />
  <title>{"پیش‌فاکتور" if is_provisional else "فاکتور"} | {cafe_name}</title>
  <style>
    {font_face_css}
    @page {{ size: {paper_width} auto; margin: 1.5mm 2mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: {effective_font};
      font-size: {pt}pt;
      background: #ffffff;
      color: #0f172a;
      margin: 0;
      padding: 10px;
      line-height: 1.5;
      direction: rtl;
    }}
    .sheet {{
      width: {sheet_mm};
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #cbd5e1;
      border-radius: 6px;
      padding: 10px;
    }}
    .hdr {{ text-align: center; border-bottom: 2px solid #0f172a; padding-bottom: 6px; margin-bottom: 6px; }}
    .hdr h1 {{ margin: 0; font-size: 1.25em; font-weight: 900; }}
    .hdr .sub {{ margin-top: 2px; font-size: 0.86em; font-weight: 800; color: #334155; }}
    .void-badge {{
      display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 999px;
      background: #fee2e2; border: 1px solid #dc2626; color: #991b1b; font-weight: 800; font-size: 0.82em;
    }}
    .meta {{ font-size: 0.82em; color: #0f172a; border-top: 1px dashed #94a3b8; padding-top: 4px; margin-top: 4px; }}
    .meta-row {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; line-height: 1.7; }}
    .meta-row > span:first-child {{ font-weight: 800; white-space: nowrap; }}
    table.inv-table {{ width: 100%; border-collapse: collapse; table-layout: fixed; margin: 6px 0; border: 1px solid #0f172a; }}
    table.inv-table th, table.inv-table td {{ border: 1px solid #0f172a; padding: 3px 3px; vertical-align: top; }}
    table.inv-table th {{ background: #f1f5f9; font-weight: 800; font-size: 0.8em; text-align: center; }}
    .col-title {{ width: 36%; text-align: right; word-break: break-word; overflow-wrap: anywhere; }}
    .col-qty {{ width: 14%; text-align: center; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .col-num {{ width: 24%; text-align: left; white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .col-total {{ width: 26%; font-weight: 800; }}
    .item-note {{ font-size: 0.8em; color: #475569; margin-top: 1px; line-height: 1.3; }}
    .players-subrow td {{ padding: 2px 3px !important; }}
    .sub-table {{ width: 100%; border-collapse: collapse; font-size: 0.78em; }}
    .sub-table th, .sub-table td {{ border: none !important; padding: 1px 2px !important; }}
    .sub-table th {{ background: transparent; font-size: 0.95em; }}
    .sub-c {{ text-align: center; white-space: nowrap; }}
    .sub-num {{ text-align: left; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }}
    .empty-cell {{ text-align: center; padding: 8px !important; color: #64748b; }}
    .summary {{ margin-top: 6px; padding-top: 6px; border-top: 2px solid #0f172a; }}
    .summary-row {{ display: flex; justify-content: space-between; align-items: center; padding: 2px 0; font-size: 0.9em; gap: 6px; }}
    .summary-row > span:first-child {{ font-weight: 700; }}
    .disc-row {{ color: #047857; font-weight: 700; }}
    .tax-off {{ color: #475569; font-size: 0.84em; }}
    .num {{ white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }}
    .grand {{ border-top: 2px solid #0f172a; margin-top: 4px; padding-top: 5px; font-weight: 900; font-size: 1.05em; }}
    .footer-note {{ margin-top: 8px; text-align: center; font-size: 0.8em; color: #475569; border-top: 1px dashed #94a3b8; padding-top: 5px; }}
    .actions {{ text-align: center; margin-top: 12px; }}
    .btn {{ background: #92400e; color: #fff; border: none; padding: 8px 18px; border-radius: 8px; font-family: inherit; font-weight: 800; cursor: pointer; }}
    @media print {{
      body {{ padding: 0 !important; }}
      .sheet {{ width: 100%; border: none; border-radius: 0; padding: 0; }}
      .actions {{ display: none !important; }}
    }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="hdr">
      <h1>{cafe_name}</h1>
      <div class="sub">{subtitle}</div>
      {badge_html}
    </div>
    <div class="meta">{meta_html}</div>
    <table class="inv-table">
      <thead>
        <tr>
          <th class="col-title">شرح کالا/خدمات</th>
          <th class="col-qty">تعداد</th>
          <th class="col-num">فی</th>
          <th class="col-num col-total">جمع ({currency_lbl})</th>
        </tr>
      </thead>
      <tbody>{rows_html}</tbody>
    </table>
    <div class="summary">
      <div class="summary-row"><span>جمع خدمات بازی:</span><span class="num">{fp(game_fee)} {currency_lbl}</span></div>
      <div class="summary-row"><span>جمع سفارشات بوفه:</span><span class="num">{fp(orders_total)} {currency_lbl}</span></div>
      {disc_html}
      {tax_html}
      <div class="summary-row grand"><span>مبلغ قابل پرداخت نهایی:</span><span class="num">{fp(final_amt)} {currency_lbl}</span></div>
    </div>
    <div class="footer-note">از همراهی و انتخاب شما سپاسگزاریم • {cafe_name}</div>
  </div>
  {print_btn}
</body>
</html>"""


def render_invoice_receipt_to_image(
    data: Dict[str, Any],
    *,
    paper_width: str = "80mm",
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
    currency_mode: str = "toman",
    use_raqm: Optional[bool] = None,
) -> Any:
    """
    Renders the exact same POS receipt layout into a 1-bit thermal bitmap
    (576 dots for 80mm, 384 dots for 58mm) so network/OS/USB printers receive
    the same designed invoice as the browser print dialog.
    """
    from PIL import Image, ImageDraw
    from app.services.kitchen_printer_service import (
        _get_font,
        _measure_text_width,
        _wrap_logical_line,
        has_raqm_support,
        prepare_persian_for_pillow,
    )

    currency_mode = normalize_currency_mode(currency_mode)
    currency_lbl = currency_label(currency_mode)

    def fp(amount: Any) -> str:
        return _fmt_price(to_display(amount, currency_mode))

    width = 384 if "58" in str(paper_width) else 576
    margin = 14 if width == 576 else 10
    table_w = width - (margin * 2)
    raqm_ok = has_raqm_support() if use_raqm is None else bool(use_raqm)
    base_px = max(14, min(28, int(font_size or (20 if width == 576 else 16))))
    if width == 384 and font_size is not None:
        base_px = max(13, int(round(base_px * 0.82)))

    f_title = _get_font(min(32, base_px + 6), font_family=font_family)
    f_sub = _get_font(max(13, base_px - 2), font_family=font_family)
    f_meta = _get_font(max(13, base_px - 3), font_family=font_family)
    f_th = _get_font(max(13, base_px - 3), font_family=font_family)
    f_item = _get_font(max(14, base_px - 1), font_family=font_family)
    f_cell = _get_font(max(13, base_px - 2), font_family=font_family)
    f_note = _get_font(max(12, base_px - 5), font_family=font_family)
    f_total = _get_font(min(28, base_px + 2), font_family=font_family)

    scratch = ImageDraw.Draw(Image.new("1", (width, 64), color=1))

    def wrap(text: str, font: Any, max_w: int) -> List[str]:
        return _wrap_logical_line(scratch, text, font, max_w, raqm_ok)

    def txt(draw: Any, text: str, font: Any, x0: int, x1: int, y: int, align: str = "right", fill: int = 0) -> None:
        if not text:
            return
        prepared, use_rtl = prepare_persian_for_pillow(text, use_raqm=raqm_ok)
        tw = _measure_text_width(draw, prepared, font, use_rtl)
        pad = 3
        if align == "right":
            tx = max(x0 + pad, x1 - pad - tw)
        elif align == "left":
            tx = x0 + pad
        else:
            tx = x0 + max(2, (x1 - x0 - tw) // 2)
        try:
            if use_rtl:
                draw.text((tx, y), prepared, font=font, fill=fill, direction="rtl")
            else:
                draw.text((tx, y), prepared, font=font, fill=fill)
        except Exception:
            draw.text((tx, y), prepared, font=font, fill=fill)

    cafe_name = str(data.get("cafe_name") or "کافه بردگیم")
    is_provisional = bool(data.get("is_provisional"))
    is_voided = bool(data.get("is_voided"))
    normal_mode = bool(data.get("normal_cafe_mode"))
    subtitle = "پیش‌فاکتور موقت — تسویه‌نشده" if is_provisional else "فیش تسویه حساب مشتری"
    table_disp = _fa(data.get("table_display") or "سفارش خارج از میز")
    cust_name = str(data.get("customer_name") or "مشتری مهمان")
    cust_phone = _fa(data.get("customer_phone") or "")
    date_fa = _fa(data.get("date_fa") or "")
    pm_disp = str(data.get("payment_method_display") or "")
    inv_num = str(data.get("invoice_number") or "")

    meta_rows: List[tuple] = []
    if is_provisional:
        meta_rows.append((f"میز: {table_disp}", f"تاریخ: {date_fa}"))
    else:
        meta_rows.append((f"میز: {table_disp}", f"فاکتور: {inv_num}"))
        meta_rows.append((f"پرداخت: {pm_disp}", f"تاریخ: {date_fa}"))
    meta_rows.append((f"مشتری: {cust_name}", cust_phone))

    game_fee = 0.0 if normal_mode else float(data.get("game_service_fee") or 0.0)
    players = [] if normal_mode else (data.get("players") or [])
    subtotal = float(data.get("subtotal") or 0.0)
    orders_total = data.get("orders_total")
    if orders_total is None:
        orders_total = max(0.0, subtotal - game_fee)
    orders_total = float(orders_total)
    final_amt = float(data.get("final_amount") or 0.0)

    line_h = base_px + 8
    note_h = max(12, base_px - 5) + 4
    th_h = base_px + 14

    from app.services.order_grouping_service import group_invoice_items_for_display
    grouped_items = group_invoice_items_for_display(data.get("items") or [])

    table_rows: List[Dict[str, Any]] = []
    if game_fee > 0:
        p_count = len(players) if players else 1
        unit_avg = round(game_fee / max(1, p_count))
        title_lines = wrap("ورودی بردگیم", f_item, int(table_w * 0.36) - 12)
        player_rows = []
        if 1 <= len(players) <= 5:
            for pi, pl in enumerate(players, start=1):
                pname = str(pl.get("name") or f"بازیکن {_fa(pi)}")
                pmem = "عضو" if pl.get("membershipStatus") == "member" else "غیرعضو"
                dur = pl.get("duration", 0)
                dunit = "س" if pl.get("durationUnit") == "hours" else "د"
                player_rows.append({
                    "name": f"{pname} ({pmem})",
                    "duration": f"{_fa(dur)} {dunit}",
                    "amount": fp(pl.get("finalAmount", 0)),
                })
        table_rows.append({
            "title_lines": title_lines,
            "note_lines": [],
            "qty": f"{_fa(p_count)} نفر",
            "unit": fp(unit_avg),
            "total": fp(game_fee),
            "players": player_rows,
            "height": max(base_px + 16, len(title_lines) * line_h + 10),
        })

    for it in grouped_items:
        title = str(it.get("title") or "آیتم")
        note = str(it.get("notes") or "").strip()
        title_lines = wrap(title, f_item, int(table_w * 0.36) - 12)
        note_lines = wrap(note, f_note, int(table_w * 0.36) - 12) if note else []
        qty = float(it.get("quantity") or 1)
        qty_disp = int(qty) if qty.is_integer() else qty
        tot = float(it.get("total_price") or 0.0)
        unit_p = float(it.get("unit_price") or (tot / max(1.0, qty)))
        row_h = max(
            base_px + 16,
            len(title_lines) * line_h + len(note_lines) * note_h + 10,
        )
        table_rows.append({
            "title_lines": title_lines,
            "note_lines": note_lines,
            "qty": f"{_fa(qty_disp)} عدد",
            "unit": fp(unit_p),
            "total": fp(tot),
            "players": [],
            "height": row_h,
        })

    sub_header_h = base_px + 6
    sub_row_h = base_px + 4
    total_height = (
        40
        + (base_px + 10)
        + (base_px + 8)
        + len(meta_rows) * (base_px + 4)
        + 20
        + th_h
        + sum(r["height"] for r in table_rows)
        + sum((sub_header_h + len(r["players"]) * sub_row_h + 6) for r in table_rows if r["players"])
        + (base_px + 6) * 5
        + 80
    )
    img = Image.new("1", (width, max(200, total_height)), color=1)
    draw = ImageDraw.Draw(img)

    x0 = margin
    x_right = margin + table_w
    w_title = int(round(table_w * 0.36))
    w_qty = int(round(table_w * 0.14))
    w_unit = int(round(table_w * 0.24))
    w_total = table_w - w_title - w_qty - w_unit
    x_title_right = x_right
    x_title_left = x_title_right - w_title
    x_qty_right = x_title_left
    x_qty_left = x_qty_right - w_qty
    x_unit_right = x_qty_left
    x_unit_left = x_unit_right - w_unit
    x_total_right = x_unit_left
    x_total_left = x0

    y = 10
    txt(draw, cafe_name, f_title, x0, x_right, y, "center")
    y += base_px + 10
    txt(draw, subtitle, f_sub, x0, x_right, y, "center")
    y += base_px + 8
    if is_voided:
        txt(draw, "باطل / لغو شده", f_sub, x0, x_right, y, "center")
        y += base_px + 6
    draw.line([(x0, y), (x_right, y)], fill=0, width=2)
    y += 6

    for right_text, left_text in meta_rows:
        txt(draw, right_text, f_meta, x0, x_right, y, "right")
        txt(draw, left_text, f_meta, x0, x_right, y, "left")
        y += base_px + 4
    draw.line([(x0, y), (x_right, y)], fill=0, width=1)
    y += 6

    draw.rectangle([(x0, y), (x_right, y + th_h)], outline=0, width=1)
    for xline in (x_title_left, x_qty_left, x_unit_left):
        draw.line([(xline, y), (xline, y + th_h)], fill=0, width=1)
    ty = y + max(3, (th_h - base_px) // 2 - 2)
    txt(draw, "شرح کالا/خدمات", f_th, x_title_left, x_title_right, ty, "center")
    txt(draw, "تعداد", f_th, x_qty_left, x_qty_right, ty, "center")
    txt(draw, "فی", f_th, x_unit_left, x_unit_right, ty, "center")
    txt(draw, f"جمع ({currency_lbl})", f_th, x_total_left, x_total_right, ty, "center")
    y += th_h

    if not table_rows:
        empty_h = base_px + 20
        draw.rectangle([(x0, y), (x_right, y + empty_h)], outline=0, width=1)
        txt(draw, "موردی ثبت نشده است", f_cell, x0, x_right, y + 6, "center")
        y += empty_h

    for row in table_rows:
        rh = row["height"]
        draw.rectangle([(x0, y), (x_right, y + rh)], outline=0, width=1)
        for xline in (x_title_left, x_qty_left, x_unit_left):
            draw.line([(xline, y), (xline, y + rh)], fill=0, width=1)

        ty = y + 5
        for line in row["title_lines"]:
            txt(draw, line, f_item, x_title_left, x_title_right, ty, "right")
            ty += line_h
        for line in row["note_lines"]:
            txt(draw, line, f_note, x_title_left, x_title_right, ty, "right")
            ty += note_h

        cy = y + max(3, (rh - base_px) // 2 - 2)
        txt(draw, row["qty"], f_cell, x_qty_left, x_qty_right, cy, "center")
        txt(draw, row["unit"], f_cell, x_unit_left, x_unit_right, cy, "left")
        txt(draw, row["total"], f_cell, x_total_left, x_total_right, cy, "left")
        y += rh

        if row["players"]:
            sub_h = sub_header_h + len(row["players"]) * sub_row_h + 6
            draw.rectangle([(x0, y), (x_right, y + sub_h)], outline=0, width=1)
            sub_player_right = x_right
            sub_player_left = x_right - int(table_w * 0.48)
            sub_dur_right = sub_player_left
            sub_dur_left = sub_dur_right - int(table_w * 0.22)
            sub_amt_right = sub_dur_left
            sub_amt_left = x0
            for xline in (sub_player_left, sub_dur_left):
                draw.line([(xline, y), (xline, y + sub_h)], fill=0, width=1)
            txt(draw, "بازیکن", f_note, sub_player_left, sub_player_right, y + 2, "right")
            txt(draw, "مدت", f_note, sub_dur_left, sub_dur_right, y + 2, "center")
            txt(draw, f"مبلغ ({currency_lbl})", f_note, sub_amt_left, sub_amt_right, y + 2, "left")
            y += sub_header_h
            draw.line([(x0, y), (x_right, y)], fill=0, width=1)
            for pl in row["players"]:
                txt(draw, pl["name"], f_note, sub_player_left, sub_player_right, y + 1, "right")
                txt(draw, pl["duration"], f_note, sub_dur_left, sub_dur_right, y + 1, "center")
                txt(draw, pl["amount"], f_note, sub_amt_left, sub_amt_right, y + 1, "left")
                y += sub_row_h
            y += 4

    y += 6
    draw.line([(x0, y), (x_right, y)], fill=0, width=2)
    y += 6

    summary_rows: List[tuple] = [
        ("جمع خدمات بازی:", f"{fp(game_fee)} {currency_lbl}"),
        ("جمع سفارشات بوفه:", f"{fp(orders_total)} {currency_lbl}"),
    ]
    tot_disc = float(data.get("discount_amount") or 0.0)
    if tot_disc > 0:
        summary_rows.append(("تخفیف اعمال‌شده:", f"- {fp(tot_disc)} {currency_lbl}"))
    if data.get("tax_enabled") and float(data.get("tax_amount") or 0.0) > 0:
        tlbl = str(data.get("tax_label") or "مالیات ارزش افزوده")
        trate = _fa(data.get("tax_rate") or 0)
        summary_rows.append((f"{tlbl} ({trate}٪):", f"+{fp(data.get('tax_amount'))} {currency_lbl}"))
    else:
        summary_rows.append(("وضعیت مالیات:", "بدون مالیات"))

    for label, value in summary_rows:
        txt(draw, label, f_meta, x0, x_right, y, "right")
        txt(draw, value, f_meta, x0, x_right, y, "left")
        y += base_px + 6

    draw.line([(x0, y), (x_right, y)], fill=0, width=2)
    y += 5
    txt(draw, "مبلغ قابل پرداخت نهایی:", f_total, x0, x_right, y, "right")
    txt(draw, f"{fp(final_amt)} {currency_lbl}", f_total, x0, x_right, y, "left")
    y += base_px + 10

    draw.line([(x0, y), (x_right, y)], fill=0, width=1)
    y += 6
    txt(draw, f"از همراهی و انتخاب شما سپاسگزاریم • {cafe_name}", f_note, x0, x_right, y, "center")
    y += base_px + 8

    return img.crop((0, 0, width, min(img.height, y + 10)))
