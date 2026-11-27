"""
Customizable Invoice & Kitchen/Bar Receipt Print Template Service.

Provides:
- Supported Persian-capable fonts mapped cleanly to both CSS font stacks (for HTML/browser print)
  and local TTF font paths (for Pillow thermal ESC/POS raster printing).
- Validated font-size ranges for invoices (8..16 pt) and receipts (14..28 px).
- Persistence via AppSetting rows with safe defaults.
- Realistic Persian RTL HTML previews for both invoices and kitchen/bar receipts.
"""
import html
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.setting import AppSetting

SUPPORTED_PRINT_FONTS: List[Dict[str, Any]] = [
    {
        "id": "Vazirmatn",
        "label_fa": "وزیرمتن (Vazirmatn - پیش‌فرض)",
        "css_stack": "'Vazirmatn', 'Vazir', 'Tahoma', 'DejaVu Sans', sans-serif",
        "ttf_candidates": [
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ],
    },
    {
        "id": "DejaVuSans",
        "label_fa": "دژاوو سنس (DejaVu Sans - خوانای حرارتی)",
        "css_stack": "'DejaVu Sans', 'Vazirmatn', 'Tahoma', sans-serif",
        "ttf_candidates": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
        ],
    },
    {
        "id": "NotoSansArabic",
        "label_fa": "نوتو سنس فارسی (Noto Sans Arabic)",
        "css_stack": "'Noto Sans Arabic', 'Vazirmatn', 'Tahoma', sans-serif",
        "ttf_candidates": [
            "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
    },
    {
        "id": "NotoNaskhArabic",
        "label_fa": "نوتو نسخ فارسی (Noto Naskh Arabic)",
        "css_stack": "'Noto Naskh Arabic', 'Vazirmatn', 'Tahoma', serif",
        "ttf_candidates": [
            "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
    },
    {
        "id": "Tahoma",
        "label_fa": "تاهوما (Tahoma - کلاسیک)",
        "css_stack": "'Tahoma', 'Vazirmatn', 'DejaVu Sans', sans-serif",
        "ttf_candidates": [
            "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ],
    },
]

SUPPORTED_FONT_IDS = {f["id"] for f in SUPPORTED_PRINT_FONTS}
FONT_BY_ID = {f["id"]: f for f in SUPPORTED_PRINT_FONTS}

DEFAULT_INVOICE_FONT_FAMILY = "Vazirmatn"
DEFAULT_INVOICE_FONT_SIZE = 10  # pt (range 8..16)
DEFAULT_RECEIPT_FONT_FAMILY = "Vazirmatn"
DEFAULT_RECEIPT_FONT_SIZE = 20  # px for 80mm thermal raster (range 14..28)

INVOICE_FONT_SIZE_MIN, INVOICE_FONT_SIZE_MAX = 8, 16
RECEIPT_FONT_SIZE_MIN, RECEIPT_FONT_SIZE_MAX = 14, 28


def validate_font_family(font_family: Optional[str], default: str = DEFAULT_INVOICE_FONT_FAMILY) -> str:
    if not font_family:
        return default
    cleaned = str(font_family).strip()
    if cleaned not in SUPPORTED_FONT_IDS:
        raise ValueError(f"فونت انتخاب‌شده ({cleaned}) پشتیبانی نمی‌شود")
    return cleaned


def validate_invoice_font_size(size: Optional[int]) -> int:
    if size is None:
        return DEFAULT_INVOICE_FONT_SIZE
    val = int(size)
    if val < INVOICE_FONT_SIZE_MIN or val > INVOICE_FONT_SIZE_MAX:
        raise ValueError(
            f"اندازه فونت فاکتور باید بین {INVOICE_FONT_SIZE_MIN} تا {INVOICE_FONT_SIZE_MAX} پوینت باشد"
        )
    return val


def validate_receipt_font_size(size: Optional[int]) -> int:
    if size is None:
        return DEFAULT_RECEIPT_FONT_SIZE
    val = int(size)
    if val < RECEIPT_FONT_SIZE_MIN or val > RECEIPT_FONT_SIZE_MAX:
        raise ValueError(
            f"اندازه فونت فیش آشپزخانه/بار باید بین {RECEIPT_FONT_SIZE_MIN} تا {RECEIPT_FONT_SIZE_MAX} پیکسل باشد"
        )
    return val


def get_css_font_stack(font_family: Optional[str]) -> str:
    meta = FONT_BY_ID.get(str(font_family or "").strip()) or FONT_BY_ID[DEFAULT_INVOICE_FONT_FAMILY]
    return meta["css_stack"]


def get_ttf_candidates(font_family: Optional[str]) -> List[str]:
    meta = FONT_BY_ID.get(str(font_family or "").strip()) or FONT_BY_ID[DEFAULT_RECEIPT_FONT_FAMILY]
    return list(meta["ttf_candidates"])


def get_print_template_settings(db: Optional[Session]) -> Dict[str, Any]:
    inv_family = DEFAULT_INVOICE_FONT_FAMILY
    inv_size = DEFAULT_INVOICE_FONT_SIZE
    rec_family = DEFAULT_RECEIPT_FONT_FAMILY
    rec_size = DEFAULT_RECEIPT_FONT_SIZE

    if db is not None:
        keys = (
            "invoice_font_family",
            "invoice_font_size",
            "receipt_font_family",
            "receipt_font_size",
        )
        rows = db.query(AppSetting).filter(AppSetting.key.in_(keys)).all()
        kv = {r.key: r.value for r in rows}
        if kv.get("invoice_font_family") in SUPPORTED_FONT_IDS:
            inv_family = kv["invoice_font_family"]
        if kv.get("receipt_font_family") in SUPPORTED_FONT_IDS:
            rec_family = kv["receipt_font_family"]
        try:
            if kv.get("invoice_font_size"):
                cand = int(float(kv["invoice_font_size"]))
                if INVOICE_FONT_SIZE_MIN <= cand <= INVOICE_FONT_SIZE_MAX:
                    inv_size = cand
        except (ValueError, TypeError):
            pass
        try:
            if kv.get("receipt_font_size"):
                cand = int(float(kv["receipt_font_size"]))
                if RECEIPT_FONT_SIZE_MIN <= cand <= RECEIPT_FONT_SIZE_MAX:
                    rec_size = cand
        except (ValueError, TypeError):
            pass

    return {
        "invoice_font_family": inv_family,
        "invoice_font_size": inv_size,
        "receipt_font_family": rec_family,
        "receipt_font_size": rec_size,
        "supported_fonts": [
            {"id": f["id"], "label_fa": f["label_fa"]} for f in SUPPORTED_PRINT_FONTS
        ],
        "limits": {
            "invoice_font_size_min": INVOICE_FONT_SIZE_MIN,
            "invoice_font_size_max": INVOICE_FONT_SIZE_MAX,
            "receipt_font_size_min": RECEIPT_FONT_SIZE_MIN,
            "receipt_font_size_max": RECEIPT_FONT_SIZE_MAX,
        },
    }


def save_print_template_settings(
    db: Session,
    *,
    invoice_font_family: Optional[str] = None,
    invoice_font_size: Optional[int] = None,
    receipt_font_family: Optional[str] = None,
    receipt_font_size: Optional[int] = None,
) -> Dict[str, Any]:
    def _upsert(k: str, v: str, desc: str):
        row = db.query(AppSetting).filter(AppSetting.key == k).first()
        if row:
            row.value = v
        else:
            db.add(AppSetting(key=k, value=v, description=desc))

    if invoice_font_family is not None:
        _upsert("invoice_font_family", validate_font_family(invoice_font_family), "فونت چاپ فاکتور")
    if invoice_font_size is not None:
        _upsert("invoice_font_size", str(validate_invoice_font_size(invoice_font_size)), "اندازه فونت چاپ فاکتور")
    if receipt_font_family is not None:
        _upsert("receipt_font_family", validate_font_family(receipt_font_family), "فونت چاپ فیش آشپزخانه/بار")
    if receipt_font_size is not None:
        _upsert("receipt_font_size", str(validate_receipt_font_size(receipt_font_size)), "اندازه فونت چاپ فیش آشپزخانه/بار")

    db.commit()
    return get_print_template_settings(db)


def render_print_preview_html(
    *,
    doc_type: str,
    cafe_name: str,
    font_family: str,
    font_size: int,
) -> str:
    safe_cafe = html.escape(cafe_name or "کافه بردگیم")
    css_stack = get_css_font_stack(font_family)

    if doc_type == "receipt":
        px = validate_receipt_font_size(font_size)
        # Scale preview pt cleanly relative to 80mm thermal width
        pt_body = max(8.0, min(14.5, round(px * 0.52, 1)))
        pt_title = round(pt_body * 1.25, 1)
        return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8" />
<style>
  body {{
    font-family: {css_stack};
    font-size: {pt_body}pt;
    margin: 0; padding: 12px; background: #fff; color: #0f172a;
    direction: rtl; unicode-bidi: embed;
  }}
  .receipt {{
    width: 72mm; margin: 0 auto; border: 1px dashed #94a3b8; border-radius: 6px; padding: 10px;
  }}
  .title {{ text-align: center; font-size: {pt_title}pt; font-weight: 900; margin-bottom: 4px; }}
  .meta {{ font-size: 0.85em; color: #334155; border-top: 1px dashed #64748b; border-bottom: 1px dashed #64748b; padding: 5px 0; margin: 6px 0; }}
  .item {{ display: flex; justify-content: space-between; gap: 6px; padding: 3px 0; font-weight: 800; }}
  .badge {{ background: #0f172a; color: #fff; padding: 1px 5px; border-radius: 4px; font-size: 0.8em; white-space: nowrap; }}
</style>
</head>
<body>
  <div class="receipt">
    <div class="title">فیش سفارش بار و آشپزخانه</div>
    <div style="text-align:center;font-weight:700;font-size:0.9em;">{safe_cafe}</div>
    <div class="meta">
      <div>میز: میز ۴ (سالن اصلی)</div>
      <div>شماره فیش: KT-14050905-0012 • ساعت: ۱۹:۳۵</div>
    </div>
    <div class="item"><span>لاته فندقی (گرم)</span><span class="badge">+ ۲ عدد</span></div>
    <div class="item"><span>اسپرسو دبل</span><span class="badge">+ ۱ عدد</span></div>
    <div class="item"><span>سیب‌زمینی ویژه با پنیر</span><span class="badge">+ ۱ عدد</span></div>
    <div style="border-top:1px dashed #64748b;margin-top:8px;padding-top:5px;text-align:center;font-size:0.8em;color:#475569;">
      توضیحات: لاته کم‌شکر آماده شود
    </div>
  </div>
</body>
</html>"""

    pt = validate_invoice_font_size(font_size)
    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8" />
<style>
  body {{
    font-family: {css_stack};
    font-size: {pt}pt;
    margin: 0; padding: 12px; background: #fff; color: #0f172a;
    direction: rtl;
  }}
  .inv {{
    width: 74mm; margin: 0 auto; border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px;
  }}
  .hdr {{ text-align: center; border-bottom: 1.5px solid #0f172a; padding-bottom: 6px; margin-bottom: 6px; }}
  .hdr h2 {{ margin: 0; font-size: 1.25em; font-weight: 900; }}
  table {{ width: 100%; border-collapse: collapse; table-layout: fixed; margin: 6px 0; }}
  th, td {{ border-bottom: 1px dashed #cbd5e1; padding: 3px 2px; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 800; font-size: 0.85em; }}
  .col-title {{ width: 46%; word-break: break-word; }}
  .col-qty {{ width: 16%; text-align: center; white-space: nowrap; }}
  .col-num {{ width: 38%; text-align: left; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; }}
  .row {{ display: flex; justify-content: space-between; padding: 2px 0; font-size: 0.92em; }}
  .total {{ border-top: 1.5px solid #0f172a; margin-top: 4px; padding-top: 5px; font-weight: 900; font-size: 1.1em; }}
</style>
</head>
<body>
  <div class="inv">
    <div class="hdr">
      <h2>{safe_cafe}</h2>
      <div style="font-size:0.82em;color:#475569;">فاکتور نمونه • میز ۴ • تاریخ: ۱۴۰۵/۰۹/۰۵</div>
    </div>
    <table>
      <thead>
        <tr>
          <th class="col-title" style="text-align:right;">شرح</th>
          <th class="col-qty">تعداد</th>
          <th class="col-num">مبلغ (تومان)</th>
        </tr>
      </thead>
      <tbody>
        <tr><td class="col-title">ورودی بردگیم (۴ نفر)</td><td class="col-qty">۲ ساعت</td><td class="col-num">۶۴۰,۰۰۰</td></tr>
        <tr><td class="col-title">لاته فندقی</td><td class="col-qty">۲ عدد</td><td class="col-num">۲۵۰,۰۰۰</td></tr>
        <tr><td class="col-title">سیب‌زمینی ویژه</td><td class="col-qty">۱ عدد</td><td class="col-num">۳۸۵,۵۰۰</td></tr>
      </tbody>
    </table>
    <div class="row"><span>جمع کل:</span><span>۱,۲۷۵,۵۰۰</span></div>
    <div class="row" style="color:#047857;"><span>تخفیف ۱۰٪ روی هزینه بردگیم:</span><span>- ۶۴,۰۰۰</span></div>
    <div class="row total"><span>مبلغ قابل پرداخت:</span><span>۱,۲۱۱,۵۰۰ تومان</span></div>
  </div>
</body>
</html>"""
