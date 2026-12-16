"""
Unified Kitchen & Correction Receipt Renderer (HTML + Thermal ESC/POS Pillow Raster).

Visual layout strictly matches the reference PDFs:
- `kitchen.pdf`: Standard kitchen receipt
- `kitchen edit.pdf`: Kitchen correction receipt with prominent centered `**اصلاحی**` header

Shared by:
1. Real kitchen/bar printing (network, USB, OS printer, browser print)
2. Settings Print Preview (standard & correction receipts)
3. Event Logs Kitchen Receipt History & Snapshot Resend
"""
import datetime
import html
import re
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from app.core.jalali import TEHRAN_OFFSET, gregorian_to_jalali

_ASCII_TO_PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def to_persian_digits(val: Any) -> str:
    return str(val).translate(_ASCII_TO_PERSIAN)


def extract_short_receipt_number(ticket_number: Optional[str], fallback_id: Optional[int] = None) -> str:
    """
    Extracts ONLY the final numeric portion of a receipt/ticket identifier
    (e.g., 'KT-20261127-147' -> '147'), falling back to ticket ID if trailing digits are 0 or absent.
    """
    raw = str(ticket_number or "").strip()
    matches = re.findall(r"\d+", raw)
    if matches:
        last_num = matches[-1].lstrip("0") or "0"
        # If the trailing number is '0' and we have a positive DB ticket ID, prefer the ticket ID
        if last_num == "0" and fallback_id and int(fallback_id) > 0:
            return str(int(fallback_id))
        # Avoid overly long timestamp-only numbers if a ticket ID is available
        if len(last_num) > 6 and fallback_id and int(fallback_id) > 0:
            return str(int(fallback_id))
        return last_num
    if fallback_id and int(fallback_id) > 0:
        return str(int(fallback_id))
    return "1"


def format_jalali_date_and_time(dt: Optional[datetime.datetime] = None) -> Tuple[str, str]:
    """
    Formats Jalali date and time matching the reference PDFs:
    Date: '۱۴۰۵ - ۹ - ۱۳'
    Time: '۱۸:۳۰'

    ``dt`` is a stored naive-UTC timestamp; the display is Tehran wall-clock
    (GMT+03:30).
    """
    ref = (dt or datetime.datetime.utcnow()) + TEHRAN_OFFSET
    jy, jm, jd = gregorian_to_jalali(ref.year, ref.month, ref.day)
    date_str = to_persian_digits(f"{jy} - {jm} - {jd}")
    time_str = to_persian_digits(f"{ref.hour:02d}:{ref.minute:02d}")
    return date_str, time_str


def format_status_cell_fa(
    change_type: str,
    delta: float = 0.0,
    new_quantity: float = 0.0,
    is_correction: bool = False,
) -> str:
    """
    Produces the exact Persian status cell value matching kitchen.pdf & kitchen edit.pdf:
    - Standard receipt / newly added item: 'جدید'
    - Removed / 0 quantity: 'حذف'
    - Increased: '+۱', '+۲', ...
    - Decreased: '-۱', '-۲', ...
    """
    ct = (change_type or "added").strip().lower()
    if ct in ("cancelled", "removed", "deleted") or (is_correction and float(new_quantity or 0) <= 0):
        return "حذف"
    if not is_correction or ct in ("added", "new"):
        return "جدید"
    d = float(delta or 0.0)
    if d > 0:
        d_int = int(d) if d.is_integer() else d
        return f"+{to_persian_digits(d_int)}"
    if d < 0:
        d_abs = abs(d)
        d_int = int(d_abs) if d_abs.is_integer() else d_abs
        return f"-{to_persian_digits(d_int)}"
    return "جدید"


def sanitize_item_note(note: Optional[str], max_length: int = 250) -> Optional[str]:
    if note is None:
        return None
    cleaned = str(note).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip()
    return cleaned


def build_kitchen_receipt_snapshot(
    *,
    ticket_number: str,
    ticket_id: Optional[int] = None,
    table_label: str = "میز ۱",
    recipient_name: str = "پرسنل",
    items: List[Dict[str, Any]],
    is_correction: bool = False,
    event_type: str = "normal",
    source_table_label: Optional[str] = None,
    target_table_label: Optional[str] = None,
    reference_number: Optional[str] = None,
    reason_note: Optional[str] = None,
    created_at: Optional[datetime.datetime] = None,
    printer_names: Optional[List[str]] = None,
    printer_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """
    Builds the canonical, immutable receipt snapshot dictionary stored in DB
    and consumed identically by HTML preview, browser print, thermal raster, and resend.
    """
    short_num = extract_short_receipt_number(ticket_number, fallback_id=ticket_id)
    date_fa, time_fa = format_jalali_date_and_time(created_at)

    # Extract concise table number display (e.g. "میز ۱۴" -> "۱۴", or keep label cleanly)
    table_clean = str(table_label or "").strip()
    m_tbl = re.search(r"(\d+|[۰-۹]+)", table_clean)
    table_num_display = to_persian_digits(m_tbl.group(1)) if m_tbl else table_clean

    normalized_items: List[Dict[str, Any]] = []
    for idx, it in enumerate(items, start=1):
        title = str(it.get("title") or it.get("persian_name") or it.get("name") or "").strip() or "آیتم"
        note = sanitize_item_note(it.get("notes") or it.get("note"))
        raw_qty = it.get("new_quantity") if it.get("new_quantity") is not None else it.get("quantity", 1)
        qty_f = float(raw_qty or 0.0)
        qty_val = int(qty_f) if qty_f.is_integer() else round(qty_f, 2)
        delta_f = float(it.get("delta") if it.get("delta") is not None else qty_f)
        change_type = str(it.get("change_type") or ("added" if not is_correction else "increased"))
        status_fa = str(it.get("status_fa") or format_status_cell_fa(change_type, delta_f, qty_f, is_correction=is_correction))
        normalized_items.append({
            "row": idx,
            "product_id": it.get("product_id"),
            "title": title,
            "notes": note,
            "quantity": qty_val,
            "quantity_fa": to_persian_digits(qty_val),
            "delta": delta_f,
            "change_type": change_type,
            "status_fa": status_fa,
        })

    ev = (event_type or ("correction" if is_correction else "normal")).strip().lower()
    banner_text = None
    if ev == "cancel":
        banner_text = "**لغو سفارش**"
    elif ev == "transfer":
        banner_text = "**انتقال میز**"
    elif is_correction or ev == "correction":
        banner_text = "**اصلاحی**"

    return {
        "short_receipt_number": short_num,
        "short_receipt_number_fa": to_persian_digits(short_num),
        "ticket_number": ticket_number,
        "is_correction": bool(is_correction or ev in ("cancel", "transfer", "correction")),
        "event_type": ev,
        "banner_text": banner_text,
        "source_table_label": str(source_table_label).strip() if source_table_label else None,
        "target_table_label": str(target_table_label).strip() if target_table_label else None,
        "reference_number": str(reference_number).strip() if reference_number else None,
        "reason_note": sanitize_item_note(reason_note),
        "recipient_name": (recipient_name or "پرسنل").strip(),
        "table_label": table_clean or "سفارش کافه",
        "table_number_display": table_num_display or "—",
        "jalali_date_fa": date_fa,
        "time_fa": time_fa,
        "items": normalized_items,
        "printer_names": list(printer_names or []),
        "printer_ids": list(printer_ids or []),
    }


def build_sample_kitchen_snapshot(is_correction: bool = False) -> Dict[str, Any]:
    """Sample snapshots mirroring kitchen.pdf and kitchen edit.pdf for Settings previews."""
    if is_correction:
        items = [
            {"title": "برگر کلاسیک", "quantity": 2, "delta": -1, "change_type": "decreased"},
            {"title": "پیتزا پپرونی", "quantity": 3, "delta": 1, "change_type": "increased"},
            {"title": "ماشروم برگر", "notes": "بدون سس", "quantity": 0, "delta": -1, "change_type": "cancelled"},
            {"title": "پنینی مرغ", "quantity": 1, "delta": 1, "change_type": "added"},
            {"title": "سیب زمینی خلالی", "notes": "بسیار برشته", "quantity": 4, "delta": 2, "change_type": "increased"},
        ]
    else:
        items = [
            {"title": "لاته فندقی", "notes": "کم شکر آماده شود", "quantity": 1, "delta": 1, "change_type": "added"},
            {"title": "برگر کلاسیک", "quantity": 3, "delta": 3, "change_type": "added"},
            {"title": "پیتزا پپرونی", "quantity": 2, "delta": 2, "change_type": "added"},
            {"title": "ماشروم برگر", "notes": "بدون سس", "quantity": 1, "delta": 1, "change_type": "added"},
            {"title": "پنینی مرغ", "quantity": 1, "delta": 1, "change_type": "added"},
            {"title": "سیب زمینی خلالی", "notes": "بسیار برشته", "quantity": 2, "delta": 2, "change_type": "added"},
        ]
    snap = build_kitchen_receipt_snapshot(
        ticket_number="KT-14050913-147",
        ticket_id=147,
        table_label="میز ۱۴",
        recipient_name="مهیار",
        items=items,
        is_correction=is_correction,
    )
    snap["jalali_date_fa"] = "۱۴۰۵ - ۹ - ۱۳"
    snap["time_fa"] = "۱۸:۳۰"
    return snap


def render_kitchen_receipt_html(
    snapshot: Dict[str, Any],
    *,
    font_family: str = "Vazirmatn",
    font_size: int = 20,
    paper_width: str = "80mm",
) -> str:
    """
    Renders the exact kitchen.pdf / kitchen edit.pdf layout as standalone Persian RTL HTML.
    Used identically for Settings preview, browser print, and history viewing.
    """
    from app.services.print_template_service import get_css_font_stack

    css_font = get_css_font_stack(font_family)
    is_58 = "58" in str(paper_width)
    sheet_mm = "54mm" if is_58 else "74mm"
    px = max(14, min(28, int(font_size or 20)))
    base_pt = round(px * (0.46 if is_58 else 0.54), 1)
    item_pt = round(base_pt * 1.15, 1)
    note_pt = round(base_pt * 0.80, 1)
    num_pt = round(base_pt * 0.92, 1)

    is_corr = bool(snapshot.get("is_correction"))
    short_num_fa = html.escape(str(snapshot.get("short_receipt_number_fa") or to_persian_digits(snapshot.get("short_receipt_number", "1"))))
    recipient = html.escape(str(snapshot.get("recipient_name") or "پرسنل"))
    table_disp = html.escape(str(snapshot.get("table_number_display") or snapshot.get("table_label") or "—"))
    date_fa = html.escape(str(snapshot.get("jalali_date_fa") or ""))
    time_fa = html.escape(str(snapshot.get("time_fa") or ""))

    banner_label = snapshot.get("banner_text") or ("**اصلاحی**" if is_corr else "")
    corr_banner = f'<div class="correction-banner">{html.escape(str(banner_label))}</div>' if banner_label else ""
    transfer_info_html = ""
    if snapshot.get("source_table_label") and snapshot.get("target_table_label"):
        transfer_info_html = (
            f'<div style="font-weight:800;margin-bottom:6px;padding:4px 6px;border:1px dashed #000;">'
            f'انتقال از {html.escape(str(snapshot["source_table_label"]))} ← به {html.escape(str(snapshot["target_table_label"]))}'
            f'</div>'
        )
    if snapshot.get("reference_number"):
        transfer_info_html += f'<div style="font-size:0.85em;margin-bottom:4px;">مرجع سفارش/فیش: <span dir="ltr">{html.escape(to_persian_digits(snapshot["reference_number"]))}</span></div>'
    if snapshot.get("reason_note"):
        transfer_info_html += f'<div style="font-size:0.85em;margin-bottom:6px;">توضیحات: {html.escape(str(snapshot["reason_note"]))}</div>' 

    rows_html = ""
    for idx, it in enumerate(snapshot.get("items") or [], start=1):
        row_fa = to_persian_digits(it.get("row") or idx)
        title = html.escape(str(it.get("title") or ""))
        note_raw = sanitize_item_note(it.get("notes"))
        note_html = ""
        if note_raw:
            safe_note = "<br/>".join(html.escape(line) for line in note_raw.split("\n"))
            note_html = f'<div class="item-note">{safe_note}</div>'
        qty_fa = html.escape(str(it.get("quantity_fa") or to_persian_digits(it.get("quantity", 0))))
        status_fa = html.escape(str(it.get("status_fa") or "جدید"))
        rows_html += f"""
        <tr>
          <td class="col-row">{row_fa}</td>
          <td class="col-item">
            <div class="item-title">{title}</div>
            {note_html}
          </td>
          <td class="col-qty" dir="ltr">{qty_fa}</td>
          <td class="col-status" dir="ltr">{status_fa}</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8" />
  <title>فیش آشپزخانه #{short_num_fa}</title>
  <style>
    @page {{ size: {paper_width} auto; margin: 1.5mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 10px;
      background: #ffffff;
      color: #000000;
      font-family: {css_font};
      font-size: {base_pt}pt;
      direction: rtl;
      unicode-bidi: embed;
    }}
    .receipt {{
      width: {sheet_mm};
      margin: 0 auto;
      background: #ffffff;
      color: #000000;
    }}
    .correction-banner {{
      text-align: center;
      font-size: {round(base_pt * 1.35, 1)}pt;
      font-weight: 900;
      margin-bottom: 8px;
      letter-spacing: 0.01em;
    }}
    .receipt-num {{
      text-align: right;
      font-size: {num_pt}pt;
      font-weight: 700;
      color: #1e293b;
      margin-bottom: 8px;
    }}
    .meta-grid {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
      margin-bottom: 10px;
      font-size: {round(base_pt * 0.94, 1)}pt;
      line-height: 1.7;
    }}
    .meta-right {{ text-align: right; font-weight: 600; }}
    .meta-left {{ text-align: left; direction: ltr; font-variant-numeric: tabular-nums; font-weight: 600; white-space: nowrap; }}
    table.kt-table {{
      width: 100%;
      border-collapse: collapse;
      table-layout: fixed;
      border: 1.2px solid #000000;
    }}
    table.kt-table thead th {{
      background: #000000;
      color: #ffffff;
      font-weight: 800;
      padding: 6px 4px;
      text-align: center;
      border: 1px solid #000000;
      font-size: {round(base_pt * 0.92, 1)}pt;
    }}
    table.kt-table tbody td {{
      border: 1px solid #000000;
      padding: 7px 4px;
      vertical-align: middle;
      overflow-wrap: break-word;
      word-break: break-word;
    }}
    .col-row {{ width: 13%; text-align: center; font-weight: 700; font-variant-numeric: tabular-nums; }}
    .col-item {{ width: 47%; text-align: right; padding-right: 6px !important; }}
    .col-qty {{ width: 18%; text-align: center; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .col-status {{ width: 22%; text-align: center; font-weight: 700; white-space: nowrap; }}
    .item-title {{
      font-size: {item_pt}pt;
      font-weight: 900;
      line-height: 1.45;
      color: #000000;
    }}
    .item-note {{
      margin-top: 3px;
      font-size: {note_pt}pt;
      font-weight: 500;
      color: #475569;
      line-height: 1.4;
    }}
    @media print {{
      body {{ padding: 0 !important; }}
      .receipt {{ width: 100%; }}
    }}
  </style>
</head>
<body>
  <div class="receipt">
    {corr_banner}
    <div class="receipt-num">شماره: {short_num_fa}</div>
    {transfer_info_html}
    <div class="meta-grid">
      <div class="meta-right">
        <div>سفارش گیرنده: {recipient}</div>
        <div>میز: {table_disp}</div>
      </div>
      <div class="meta-left">
        <div>{date_fa}</div>
        <div>{time_fa}</div>
      </div>
    </div>
    <table class="kt-table">
      <thead>
        <tr>
          <th class="col-row">ردیف</th>
          <th class="col-item" style="text-align:center;">آیتم</th>
          <th class="col-qty">تعداد</th>
          <th class="col-status">وضعیت</th>
        </tr>
      </thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>
  </div>
</body>
</html>"""


def render_kitchen_receipt_to_image(
    snapshot: Dict[str, Any],
    *,
    paper_width: str = "80mm",
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
    use_raqm: Optional[bool] = None,
) -> Image.Image:
    """
    Renders the exact kitchen.pdf / kitchen edit.pdf bordered table layout directly
    into a crisp 1-bit monochrome thermal printer bitmap (576px for 80mm, 384px for 58mm)
    with guaranteed Persian RTL shaping and zero glyph reversal.
    """
    from app.services.kitchen_printer_service import (
        _get_font,
        _measure_text_width,
        _wrap_logical_line,
        has_raqm_support,
        prepare_persian_for_pillow,
    )

    width = 384 if "58" in str(paper_width) else 576
    margin = 10
    table_w = width - (margin * 2)
    raqm_ok = has_raqm_support() if use_raqm is None else bool(use_raqm)

    base_px = max(14, min(28, int(font_size or (20 if width == 576 else 16))))
    if width == 384 and font_size is not None:
        base_px = max(13, int(round(base_px * 0.82)))

    f_corr = _get_font(min(34, base_px + 8), font_family=font_family)
    f_num = _get_font(max(13, base_px - 2), font_family=font_family)
    f_meta = _get_font(max(13, base_px - 1), font_family=font_family)
    f_th = _get_font(max(13, base_px - 1), font_family=font_family)
    f_item = _get_font(min(30, base_px + 3), font_family=font_family)
    f_note = _get_font(max(12, base_px - 4), font_family=font_family)
    f_cell = _get_font(base_px, font_family=font_family)

    # RTL column x-coordinates (from left to right on canvas):
    # [status | qty | item | row] -> right-most column is ردیف!
    w_status = int(round(table_w * 0.22))
    w_qty = int(round(table_w * 0.17))
    w_row = int(round(table_w * 0.13))
    w_item = table_w - w_status - w_qty - w_row

    x0 = margin
    x_status_end = x0 + w_status
    x_qty_end = x_status_end + w_qty
    x_item_end = x_qty_end + w_item
    x_right = x0 + table_w

    scratch = ImageDraw.Draw(Image.new("1", (width, 64), color=1))

    def _draw_text_aligned(draw: ImageDraw.ImageDraw, text: str, font: Any, box_x0: int, box_x1: int, y: int, align: str = "center", fill: int = 0):
        prepared, use_rtl = prepare_persian_for_pillow(text, use_raqm=raqm_ok)
        tw = _measure_text_width(draw, prepared, font, use_rtl)
        pad = 6
        if align == "right":
            tx = max(box_x0 + pad, box_x1 - pad - tw)
        elif align == "left":
            tx = box_x0 + pad
        else:
            tx = box_x0 + max(2, (box_x1 - box_x0 - tw) // 2)
        try:
            if use_rtl:
                draw.text((tx, y), prepared, font=font, fill=fill, direction="rtl")
            else:
                draw.text((tx, y), prepared, font=font, fill=fill)
        except Exception:
            draw.text((tx, y), prepared, font=font, fill=fill)

    # Pre-wrap every row so we know exact canvas height
    prepared_rows: List[Dict[str, Any]] = []
    item_inner_w = max(40, w_item - 14)
    for idx, it in enumerate(snapshot.get("items") or [], start=1):
        title = str(it.get("title") or "")
        title_lines = _wrap_logical_line(scratch, title, f_item, item_inner_w, raqm_ok)
        note_lines: List[str] = []
        note_raw = sanitize_item_note(it.get("notes"))
        if note_raw:
            for nl in note_raw.split("\n"):
                note_lines.extend(_wrap_logical_line(scratch, nl, f_note, item_inner_w, raqm_ok))
        row_h = 14 + len(title_lines) * (base_px + 10) + (6 + len(note_lines) * (max(12, base_px - 4) + 8) if note_lines else 0)
        row_h = max(row_h, base_px + 24)
        prepared_rows.append({
            "row_fa": to_persian_digits(it.get("row") or idx),
            "title_lines": title_lines,
            "note_lines": note_lines,
            "qty_fa": str(it.get("quantity_fa") or to_persian_digits(it.get("quantity", 0))),
            "status_fa": str(it.get("status_fa") or "جدید"),
            "height": row_h,
        })

    banner_label = snapshot.get("banner_text") or ("**اصلاحی**" if snapshot.get("is_correction") else "")
    has_transfer_line = bool(snapshot.get("source_table_label") and snapshot.get("target_table_label"))
    has_ref_line = bool(snapshot.get("reference_number"))
    has_reason_line = bool(snapshot.get("reason_note"))
    header_h = 16
    if banner_label:
        header_h += base_px + 20
    if has_transfer_line:
        header_h += base_px + 14
    if has_ref_line:
        header_h += base_px + 12
    if has_reason_line:
        header_h += base_px + 12
    header_h += base_px + 12  # شماره: ۱۴۷
    header_h += (base_px + 12) * 2 + 12  # recipient/date + table/time
    th_h = base_px + 20
    total_h = header_h + th_h + sum(r["height"] for r in prepared_rows) + 24

    img = Image.new("1", (width, max(120, total_h)), color=1)
    draw = ImageDraw.Draw(img)

    y = 12
    if banner_label:
        _draw_text_aligned(draw, str(banner_label), f_corr, x0, x_right, y, align="center", fill=0)
        y += base_px + 18
    if has_transfer_line:
        _draw_text_aligned(draw, f"از {snapshot['source_table_label']} به {snapshot['target_table_label']}", f_meta, x0, x_right, y, align="center", fill=0)
        y += base_px + 12
    if has_ref_line:
        _draw_text_aligned(draw, f"مرجع: {to_persian_digits(snapshot['reference_number'])}", f_note, x0, x_right, y, align="right", fill=0)
        y += base_px + 10
    if has_reason_line:
        _draw_text_aligned(draw, f"توضیح: {snapshot['reason_note']}", f_note, x0, x_right, y, align="right", fill=0)
        y += base_px + 10

    short_num_fa = str(snapshot.get("short_receipt_number_fa") or to_persian_digits(snapshot.get("short_receipt_number", "1")))
    _draw_text_aligned(draw, f"شماره: {short_num_fa}", f_num, x0, x_right, y, align="right", fill=0)
    y += base_px + 10

    recipient = str(snapshot.get("recipient_name") or "پرسنل")
    table_disp = str(snapshot.get("table_number_display") or snapshot.get("table_label") or "—")
    date_fa = str(snapshot.get("jalali_date_fa") or "")
    time_fa = str(snapshot.get("time_fa") or "")

    mid_x = x0 + table_w // 2
    _draw_text_aligned(draw, f"سفارش گیرنده: {recipient}", f_meta, mid_x - 20, x_right, y, align="right", fill=0)
    _draw_text_aligned(draw, date_fa, f_meta, x0, mid_x, y, align="left", fill=0)
    y += base_px + 10

    _draw_text_aligned(draw, f"میز: {table_disp}", f_meta, mid_x, x_right, y, align="right", fill=0)
    _draw_text_aligned(draw, time_fa, f_meta, x0, mid_x, y, align="left", fill=0)
    y += base_px + 16

    # Solid black header bar with white Persian labels
    draw.rectangle([(x0, y), (x_right, y + th_h)], fill=0, outline=0)
    th_y = y + max(4, (th_h - base_px) // 2 - 2)
    _draw_text_aligned(draw, "وضعیت", f_th, x0, x_status_end, th_y, align="center", fill=1)
    _draw_text_aligned(draw, "تعداد", f_th, x_status_end, x_qty_end, th_y, align="center", fill=1)
    _draw_text_aligned(draw, "آیتم", f_th, x_qty_end, x_item_end, th_y, align="center", fill=1)
    _draw_text_aligned(draw, "ردیف", f_th, x_item_end, x_right, th_y, align="center", fill=1)
    y += th_h

    # Table rows with crisp black grid borders
    for pr in prepared_rows:
        rh = pr["height"]
        draw.rectangle([(x0, y), (x_right, y + rh)], outline=0, width=1)
        draw.line([(x_status_end, y), (x_status_end, y + rh)], fill=0, width=1)
        draw.line([(x_qty_end, y), (x_qty_end, y + rh)], fill=0, width=1)
        draw.line([(x_item_end, y), (x_item_end, y + rh)], fill=0, width=1)

        mid_y = y + max(4, (rh - base_px) // 2 - 2)
        _draw_text_aligned(draw, pr["status_fa"], f_cell, x0, x_status_end, mid_y, align="center", fill=0)
        _draw_text_aligned(draw, pr["qty_fa"], f_cell, x_status_end, x_qty_end, mid_y, align="center", fill=0)
        _draw_text_aligned(draw, pr["row_fa"], f_cell, x_item_end, x_right, mid_y, align="center", fill=0)

        # Draw item name + secondary note lines inside item cell (right-aligned)
        iy = y + 8
        for tl in pr["title_lines"]:
            _draw_text_aligned(draw, tl, f_item, x_qty_end, x_item_end, iy, align="right", fill=0)
            iy += base_px + 10
        if pr["note_lines"]:
            iy += 2
            for nl in pr["note_lines"]:
                _draw_text_aligned(draw, nl, f_note, x_qty_end, x_item_end, iy, align="right", fill=0)
                iy += max(12, base_px - 4) + 8

        y += rh

    return img
