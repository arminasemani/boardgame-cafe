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
from typing import Any, Dict, List, Optional

from app.core.currency import currency_label, normalize_currency_mode, to_display
from app.services.discount_service import DISCOUNT_TARGET_LABELS_FA
from app.services.print_template_service import get_css_font_stack

_ASCII_TO_PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(val: Any) -> str:
    return str(val).translate(_ASCII_TO_PERSIAN)


def _fmt_price(amount: Any) -> str:
    try:
        fv = float(amount or 0.0)
    except (ValueError, TypeError):
        fv = 0.0
    if fv.is_integer():
        s = f"{int(fv):,}"
    else:
        s = f"{fv:,.2f}".rstrip("0").rstrip(".")
    return _fa(s)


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


def render_unified_invoice_html(
    data: Dict[str, Any],
    *,
    font_family: str = "Vazirmatn",
    font_size: int = 10,
    paper_width: str = "80mm",
    currency_mode: str = "toman",
) -> str:
    """
    Single source-of-truth HTML renderer for final invoices, pre-settlement
    provisional invoices, and Settings invoice preview.
    """
    currency_mode = normalize_currency_mode(currency_mode)
    currency_lbl = currency_label(currency_mode)

    def fp(amount: Any) -> str:
        """Formats a base (Toman) amount in the active display currency."""
        return _fmt_price(to_display(amount, currency_mode))

    css_font = get_css_font_stack(font_family)
    pt = max(8, min(16, int(font_size or 10)))
    is_58 = "58" in str(paper_width)
    sheet_mm = "54mm" if is_58 else "74mm"

    cafe_name = html.escape(str(data.get("cafe_name") or "کافه بردگیم"))
    inv_num = html.escape(str(data.get("invoice_number") or "—"))
    table_disp = html.escape(str(data.get("table_display") or "سفارش خارج از میز"))
    cust_name = html.escape(str(data.get("customer_name") or "مشتری مهمان"))
    cust_phone = html.escape(_fa(data.get("customer_phone") or ""))
    date_fa = html.escape(_fa(data.get("date_fa") or ""))
    pm_disp = html.escape(str(data.get("payment_method_display") or ""))
    is_provisional = bool(data.get("is_provisional"))
    is_voided = bool(data.get("is_voided"))
    void_reason = html.escape(str(data.get("void_reason") or ""))

    badge_html = ""
    if is_provisional:
        badge_html = '<div class="prov-badge">پیش‌فاکتور موقت — تسویه‌نشده</div>'
    elif is_voided:
        badge_html = f'<div class="void-badge">باطل / لغو شده{f" ({void_reason})" if void_reason else ""}</div>'

    rows_html = ""
    row_idx = 0

    normal_mode = bool(data.get("normal_cafe_mode"))
    game_fee = 0.0 if normal_mode else float(data.get("game_service_fee") or 0.0)
    players = [] if normal_mode else (data.get("players") or [])
    if game_fee > 0 or players:
        row_idx += 1
        p_count = len(players) if players else 1
        unit_avg = round(game_fee / max(1, p_count))
        rows_html += f"""
        <tr>
          <td class="col-idx">{_fa(row_idx)}</td>
          <td class="col-title"><strong>ورودی بردگیم</strong></td>
          <td class="col-qty">{_fa(p_count)} نفر</td>
          <td class="col-num">{fp(unit_avg)}</td>
          <td class="col-num col-total">{fp(game_fee)}</td>
        </tr>"""
        if 1 <= len(players) <= 6:
            sub_rows = ""
            for pi, pl in enumerate(players, start=1):
                pname = html.escape(str(pl.get("name") or f"بازیکن {_fa(pi)}"))
                pmem = "عضو" if pl.get("membershipStatus") == "member" else "غیرعضو"
                dur = pl.get("duration", 0)
                dunit = "ساعت" if pl.get("durationUnit") == "hours" else "دقیقه"
                sub_rows += (
                    f"<tr><td>{pname} ({pmem})</td>"
                    f"<td style='text-align:center;white-space:nowrap;'>{_fa(dur)} {dunit}</td>"
                    f"<td style='text-align:left;font-weight:700;white-space:nowrap;'>{fp(pl.get('finalAmount', 0))}</td></tr>"
                )
            rows_html += f"""
        <tr class="players-subrow">
          <td colspan="5" style="padding:2px 4px;background:#f8fafc;">
            <table class="sub-table"><tbody>{sub_rows}</tbody></table>
          </td>
        </tr>"""

    from app.services.order_grouping_service import group_invoice_items_for_display
    grouped_display_items = group_invoice_items_for_display(data.get("items") or [])
    for it in grouped_display_items:
        row_idx += 1
        title = html.escape(str(it.get("title") or "آیتم"))
        note_str = html.escape(str(it.get("notes") or "").strip())
        note_html = f'<div class="item-note">{note_str}</div>' if note_str else ""
        qty = float(it.get("quantity") or 1)
        qty_disp = int(qty) if qty.is_integer() else qty
        tot = float(it.get("total_price") or 0.0)
        unit_p = float(it.get("unit_price") or (tot / max(1.0, qty)))
        rows_html += f"""
        <tr>
          <td class="col-idx">{_fa(row_idx)}</td>
          <td class="col-title">{title}{note_html}</td>
          <td class="col-qty">{_fa(qty_disp)} عدد</td>
          <td class="col-num">{fp(unit_p)}</td>
          <td class="col-num col-total">{fp(tot)}</td>
        </tr>"""

    if not rows_html:
        rows_html = '<tr><td colspan="5" style="text-align:center;padding:8px;color:#64748b;">موردی ثبت نشده است</td></tr>'

    # Discount breakdown
    disc_html = ""
    mem_disc = float(data.get("membership_discount_amount") or 0.0)
    cust_disc = float(data.get("custom_discount_amount") or 0.0)
    tot_disc = float(data.get("discount_amount") or 0.0)
    if mem_disc > 0 or cust_disc > 0:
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
        disc_html = f'<div class="summary-row disc-row"><span>تخفیف (باشگاه مشتریان / ویژه):</span><span class="num">- {fp(tot_disc)} {currency_lbl}</span></div>'

    tax_html = ""
    if data.get("tax_enabled") and float(data.get("tax_amount") or 0.0) > 0:
        tlbl = html.escape(str(data.get("tax_label") or "مالیات ارزش افزوده"))
        trate = _fa(data.get("tax_rate") or 0)
        tax_html = f'<div class="summary-row"><span>{tlbl} ({trate}٪):</span><span class="num">{fp(data.get("tax_amount"))} {currency_lbl}</span></div>'

    subtotal = float(data.get("subtotal") or 0.0)
    final_amt = float(data.get("final_amount") or 0.0)
    pm_allocs = data.get("payment_allocations") or []
    if not is_provisional and len(pm_allocs) > 1:
        alloc_parts = " | ".join(
            f"{html.escape(str(a.get('label') or a.get('payment_method') or ''))}: {fp(a.get('amount'))} {currency_lbl}"
            for a in pm_allocs
        )
        pm_row = f'<div><strong>روش پرداخت ({_fa(len(pm_allocs))} روش):</strong> {alloc_parts}</div>'
    else:
        pm_row = f'<div><strong>روش پرداخت:</strong> {pm_disp}</div>' if (pm_disp and not is_provisional) else ""
    inv_num_row = f'<div><strong>شماره فاکتور:</strong> <span dir="ltr">{inv_num}</span></div>' if not is_provisional else ""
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
    @page {{ size: {paper_width} auto; margin: 1.5mm 2mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: {css_font};
      font-size: {pt}pt;
      background: #ffffff;
      color: #0f172a;
      margin: 0;
      padding: 10px;
      line-height: 1.5;
      direction: rtl;
      unicode-bidi: embed;
    }}
    .sheet {{
      width: {sheet_mm};
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #cbd5e1;
      border-radius: 6px;
      padding: 10px;
    }}
    .hdr {{ text-align: center; border-bottom: 1.5px solid #000000; padding-bottom: 6px; margin-bottom: 8px; }}
    .hdr h1 {{ margin: 0; font-size: 1.25em; font-weight: 900; }}
    .prov-badge {{
      display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 999px;
      background: #fef3c7; border: 1px solid #d97706; color: #78350f; font-weight: 800; font-size: 0.82em;
    }}
    .void-badge {{
      display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 999px;
      background: #fee2e2; border: 1px solid #dc2626; color: #991b1b; font-weight: 800; font-size: 0.82em;
    }}
    .meta {{ font-size: 0.86em; color: #1e293b; margin-bottom: 8px; line-height: 1.65; }}
    table.inv-table {{ width: 100%; border-collapse: collapse; table-layout: fixed; margin: 6px 0; }}
    table.inv-table th, table.inv-table td {{ border-bottom: 1px dashed #94a3b8; padding: 4px 2px; vertical-align: top; }}
    table.inv-table th {{ background: #f1f5f9; font-weight: 800; font-size: 0.82em; border-top: 1px solid #000; border-bottom: 1px solid #000; }}
    .col-idx {{ width: 8%; text-align: center; font-variant-numeric: tabular-nums; }}
    .col-title {{ width: 34%; text-align: right; word-break: break-word; overflow-wrap: anywhere; }}
    .item-note {{ font-size: 0.78em; color: #475569; margin-top: 1px; line-height: 1.3; }}
    .col-qty {{ width: 14%; text-align: center; white-space: nowrap; font-variant-numeric: tabular-nums; overflow: hidden; }}
    .col-num {{ width: 22%; text-align: left; white-space: nowrap; font-variant-numeric: tabular-nums; font-size: 0.86em; overflow: hidden; }}
    .col-total {{ font-weight: 800; }}
    .sub-table {{ width: 100%; border-collapse: collapse; font-size: 0.8em; }}
    .sub-table td {{ border: none !important; padding: 1px 2px !important; }}
    .summary {{ margin-top: 6px; padding-top: 6px; border-top: 1.2px solid #000000; }}
    .summary-row {{ display: flex; justify-content: space-between; padding: 2px 0; font-size: 0.92em; gap: 6px; }}
    .disc-row {{ color: #047857; font-weight: 700; }}
    .num {{ white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }}
    .grand {{ border-top: 1.5px solid #000000; margin-top: 4px; padding-top: 5px; font-weight: 900; font-size: 1.08em; }}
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
      {badge_html}
    </div>
    <div class="meta">
      {inv_num_row}
      <div><strong>میز:</strong> {table_disp}</div>
      <div><strong>مشتری:</strong> {cust_name}{f" ({cust_phone})" if cust_phone else ""}</div>
      <div><strong>تاریخ و ساعت:</strong> {date_fa}</div>
      {pm_row}
    </div>
    <table class="inv-table">
      <thead>
        <tr>
          <th class="col-idx">#</th>
          <th class="col-title">شرح</th>
          <th class="col-qty">تعداد</th>
          <th class="col-num">فی</th>
          <th class="col-num">جمع</th>
        </tr>
      </thead>
      <tbody>{rows_html}</tbody>
    </table>
    <div class="summary">
      <div class="summary-row"><span>جمع کل:</span><span class="num">{fp(subtotal)} {currency_lbl}</span></div>
      {disc_html}
      {tax_html}
      <div class="summary-row grand"><span>{"مبلغ قابل پرداخت (پیش‌فاکتور):" if is_provisional else "مبلغ قابل پرداخت:"}</span><span class="num">{fp(final_amt)} {currency_lbl}</span></div>
    </div>
    <div class="footer-note">
      {"این برگ پیش‌فاکتور موقت قبل از تسویه است و میز همچنان باز می‌باشد." if is_provisional else "از حضور شما سپاسگزاریم — به امید دیدار مجدد"}
    </div>
  </div>
  {print_btn}
</body>
</html>"""
