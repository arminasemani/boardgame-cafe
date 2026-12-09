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
    paper_width: str = "80mm",
    normal_cafe_mode: bool = False,
    currency_mode: str = "toman",
) -> str:
    """
    Delegates directly to the real production renderers (receipt_renderer & invoice_renderer)
    so Settings previews are 100% visually and structurally identical to actual printed output.
    """
    dt = (doc_type or "invoice").strip().lower()
    if dt in ("receipt", "kitchen", "kitchen_standard"):
        from app.services.receipt_renderer import build_sample_kitchen_snapshot, render_kitchen_receipt_html
        px = validate_receipt_font_size(font_size)
        return render_kitchen_receipt_html(
            build_sample_kitchen_snapshot(is_correction=False),
            font_family=validate_font_family(font_family),
            font_size=px,
            paper_width=paper_width,
        )
    if dt in ("kitchen_edit", "correction", "receipt_edit"):
        from app.services.receipt_renderer import build_sample_kitchen_snapshot, render_kitchen_receipt_html
        px = validate_receipt_font_size(font_size)
        return render_kitchen_receipt_html(
            build_sample_kitchen_snapshot(is_correction=True),
            font_family=validate_font_family(font_family),
            font_size=px,
            paper_width=paper_width,
        )
    from app.services.invoice_renderer import build_sample_invoice_data, render_unified_invoice_html
    pt = validate_invoice_font_size(font_size)
    return render_unified_invoice_html(
        build_sample_invoice_data(cafe_name=cafe_name, normal_cafe_mode=normal_cafe_mode),
        font_family=validate_font_family(font_family),
        font_size=pt,
        paper_width=paper_width,
        currency_mode=currency_mode,
    )
