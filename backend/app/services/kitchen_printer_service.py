import datetime
import json
import os
import re
import socket
from typing import Dict, List, Any, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont, features as pil_features
except ImportError:
    Image = Any
    ImageDraw = Any
    ImageFont = Any
    pil_features = None

try:
    from sqlalchemy.orm import Session
    from app.models.printer import KitchenPrinter, KitchenTicket, KitchenTicketDispatch
    from app.models.user import User
except ImportError:
    Session = Any
    KitchenPrinter = Any
    KitchenTicket = Any
    KitchenTicketDispatch = Any
    User = Any

try:
    from app.core.jalali import format_datetime_shamsi, format_datetime_shamsi_local
except ImportError:
    def format_datetime_shamsi(dt: Optional[datetime.datetime]) -> str:
        return dt.strftime("%Y/%m/%d %H:%M") if dt else ""
    def format_datetime_shamsi_local(dt: Optional[datetime.datetime]) -> str:
        return (dt + datetime.timedelta(hours=3, minutes=30)).strftime("%Y/%m/%d %H:%M") if dt else ""

from app.core.currency import currency_label, normalize_currency_mode, to_display, RIAL_PER_TOMAN


# ============================================================================
# PURE-PYTHON PERSIAN / ARABIC CONTEXTUAL SHAPING & BIDI VISUAL ORDERING
# Guarantees connected, right-to-left Persian rendering in Pillow even without
# libraqm, arabic_reshaper, or python-bidi installed.
# ============================================================================

# (isolated, final, initial, medial) Unicode Presentation Forms-B glyphs
_PERSIAN_GLYPH_MAP: Dict[str, Tuple[str, str, Optional[str], Optional[str]]] = {
    "\u0621": ("\uFE80", "\uFE80", None, None),          # ء
    "\u0622": ("\uFE81", "\uFE82", None, None),          # آ
    "\u0623": ("\uFE83", "\uFE84", None, None),          # أ
    "\u0624": ("\uFE85", "\uFE86", None, None),          # ؤ
    "\u0625": ("\uFE87", "\uFE88", None, None),          # إ
    "\u0626": ("\uFE89", "\uFE8A", "\uFE8B", "\uFE8C"),  # ئ
    "\u0627": ("\uFE8D", "\uFE8E", None, None),          # ا
    "\u0628": ("\uFE8F", "\uFE90", "\uFE91", "\uFE92"),  # ب
    "\u0629": ("\uFE93", "\uFE94", None, None),          # ة
    "\u062A": ("\uFE95", "\uFE96", "\uFE97", "\uFE98"),  # ت
    "\u062B": ("\uFE99", "\uFE9A", "\uFE9B", "\uFE9C"),  # ث
    "\u062C": ("\uFE9D", "\uFE9E", "\uFE9F", "\uFEA0"),  # ج
    "\u062D": ("\uFEA1", "\uFEA2", "\uFEA3", "\uFEA4"),  # ح
    "\u062E": ("\uFEA5", "\uFEA6", "\uFEA7", "\uFEA8"),  # خ
    "\u062F": ("\uFEA9", "\uFEAA", None, None),          # د
    "\u0630": ("\uFEAB", "\uFEAC", None, None),          # ذ
    "\u0631": ("\uFEAD", "\uFEAE", None, None),          # ر
    "\u0632": ("\uFEAF", "\uFEB0", None, None),          # ز
    "\u0633": ("\uFEB1", "\uFEB2", "\uFEB3", "\uFEB4"),  # س
    "\u0634": ("\uFEB5", "\uFEB6", "\uFEB7", "\uFEB8"),  # ش
    "\u0635": ("\uFEB9", "\uFEBA", "\uFEBB", "\uFEBC"),  # ص
    "\u0636": ("\uFEBD", "\uFEBE", "\uFEBF", "\uFEC0"),  # ض
    "\u0637": ("\uFEC1", "\uFEC2", "\uFEC3", "\uFEC4"),  # ط
    "\u0638": ("\uFEC5", "\uFEC6", "\uFEC7", "\uFEC8"),  # ظ
    "\u0639": ("\uFEC9", "\uFECA", "\uFECB", "\uFECC"),  # ع
    "\u063A": ("\uFECD", "\uFECE", "\uFECF", "\uFED0"),  # غ
    "\u0640": ("\u0640", "\u0640", "\u0640", "\u0640"),  # ـ tatweel
    "\u0641": ("\uFED1", "\uFED2", "\uFED3", "\uFED4"),  # ف
    "\u0642": ("\uFED5", "\uFED6", "\uFED7", "\uFED8"),  # ق
    "\u0643": ("\uFED9", "\uFEDA", "\uFEDB", "\uFEDC"),  # ك
    "\u0644": ("\uFEDD", "\uFEDE", "\uFEDF", "\uFEE0"),  # ل
    "\u0645": ("\uFEE1", "\uFEE2", "\uFEE3", "\uFEE4"),  # م
    "\u0646": ("\uFEE5", "\uFEE6", "\uFEE7", "\uFEE8"),  # ن
    "\u0647": ("\uFEE9", "\uFEEA", "\uFEEB", "\uFEEC"),  # ه
    "\u0648": ("\uFEED", "\uFEEE", None, None),          # و
    "\u0649": ("\uFEEF", "\uFEF0", None, None),          # ى
    "\u064A": ("\uFEF1", "\uFEF2", "\uFEF3", "\uFEF4"),  # ي
    # Persian-specific letters
    "\u067E": ("\uFB56", "\uFB57", "\uFB58", "\uFB59"),  # پ
    "\u0686": ("\uFB7A", "\uFB7B", "\uFB7C", "\uFB7D"),  # چ
    "\u0698": ("\uFB8A", "\uFB8B", None, None),          # ژ
    "\u06A9": ("\uFB8E", "\uFB8F", "\uFB90", "\uFB91"),  # ک
    "\u06AF": ("\uFB92", "\uFB93", "\uFB94", "\uFB95"),  # گ
    "\u06CC": ("\uFBFC", "\uFBFD", "\uFBFE", "\uFBFF"),  # ی
    "\u06C0": ("\uFBA4", "\uFBA5", None, None),          # ۀ
}

# Lam-Alef ligatures: (isolated, final)
_LAM_ALEF_LIGATURES: Dict[str, Tuple[str, str]] = {
    "\u0622": ("\uFEF5", "\uFEF6"),  # لآ
    "\u0623": ("\uFEF7", "\uFEF8"),  # لأ
    "\u0625": ("\uFEF9", "\uFEFA"),  # لإ
    "\u0627": ("\uFEFB", "\uFEFC"),  # لا
}

_TRANSPARENT_MARKS = set(
    chr(c) for c in range(0x064B, 0x0660)
) | {"\u0670"}

_MIRROR_BRACKETS = {
    "(": ")",
    ")": "(",
    "[": "]",
    "]": "[",
    "{": "}",
    "}": "{",
    "<": ">",
    ">": "<",
    "«": "»",
    "»": "«",
}

_ASCII_TO_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _can_join_left(ch: str) -> bool:
    forms = _PERSIAN_GLYPH_MAP.get(ch)
    return bool(forms and forms[2] is not None)


def _can_join_right(ch: str) -> bool:
    return ch in _PERSIAN_GLYPH_MAP


def shape_persian_text(text: str) -> str:
    """
    Applies Arabic/Persian contextual letter joining (isolated, initial, medial,
    final) and Lam-Alef ligatures using Unicode Presentation Forms-B.
    Preserves ZWNJ (\u200c) as a non-joining boundary (and strips it after shaping).
    """
    if not text:
        return ""

    chars = list(text)
    out: List[str] = []
    n = len(chars)
    i = 0

    while i < n:
        ch = chars[i]

        if ch == "\u200c":  # ZWNJ breaks joining without emitting a visible glyph
            i += 1
            continue

        if ch not in _PERSIAN_GLYPH_MAP:
            out.append(ch)
            i += 1
            continue

        # Find previous non-transparent character
        prev_ch = None
        j = i - 1
        while j >= 0 and chars[j] in _TRANSPARENT_MARKS:
            j -= 1
        if j >= 0:
            prev_ch = chars[j]
        prev_joins = bool(prev_ch and _can_join_left(prev_ch))

        # Handle Lam + Alef ligatures
        if ch == "\u0644":
            k = i + 1
            while k < n and chars[k] in _TRANSPARENT_MARKS:
                k += 1
            if k < n and chars[k] in _LAM_ALEF_LIGATURES:
                lig_iso, lig_fin = _LAM_ALEF_LIGATURES[chars[k]]
                out.append(lig_fin if prev_joins else lig_iso)
                i = k + 1
                continue

        # Find next non-transparent character
        next_ch = None
        k = i + 1
        while k < n and chars[k] in _TRANSPARENT_MARKS:
            k += 1
        if k < n:
            next_ch = chars[k]
        next_joins = bool(next_ch and _can_join_right(next_ch))

        iso, fin, ini, med = _PERSIAN_GLYPH_MAP[ch]
        if prev_joins and next_joins and med is not None:
            out.append(med)
        elif prev_joins and fin is not None:
            out.append(fin)
        elif next_joins and ini is not None:
            out.append(ini)
        else:
            out.append(iso)

        i += 1

    return "".join(out)


def _is_rtl_char(ch: str) -> bool:
    o = ord(ch)
    return (
        0x0600 <= o <= 0x06FF
        or 0x0750 <= o <= 0x077F
        or 0x08A0 <= o <= 0x08FF
        or 0xFB50 <= o <= 0xFDFF
        or 0xFE70 <= o <= 0xFEFF
    )


def _is_ltr_token_char(ch: str) -> bool:
    o = ord(ch)
    if (0x0030 <= o <= 0x0039) or (0x0041 <= o <= 0x005A) or (0x0061 <= o <= 0x007A):
        return True
    if (0x06F0 <= o <= 0x06F9) or (0x0660 <= o <= 0x0669):  # Persian / Arabic-Indic digits
        return True
    return False


def reorder_bidi_rtl(shaped_text: str) -> str:
    """
    Converts a logically-ordered shaped RTL line into visual left-to-right order
    suitable for LTR-only renderers (like Pillow without libraqm).
    - Reverses RTL runs so Persian words read right-to-left.
    - Preserves embedded LTR runs (numbers, prices like 1,250,000, dates like 1405/08/30,
      ticket codes like KT-20261122, English names, IP:port) in natural left-to-right order.
    - Mirrors paired brackets inside RTL context.
    """
    if not shaped_text:
        return ""

    # Tokenize into LTR runs (alphanumerics/digits joined by numeric separators)
    # vs single RTL/neutral chars. Persian/Arabic numeric separators (٬ U+066C,
    # ٫ U+066B, ، U+060C) MUST be included so grouped prices like ۶۰۰٬۰۰۰ stay a
    # single LTR run instead of being split and reversed to ۰۰۰٬۶۰۰.
    ltr_pattern = re.compile(
        r"[A-Za-z0-9\u06F0-\u06F9\u0660-\u0669]+"
        r"(?:[.,:/\-+_\u066B\u066C\u060C][A-Za-z0-9\u06F0-\u06F9\u0660-\u0669]+)*"
    )

    tokens: List[Tuple[str, bool]] = []  # (text, is_ltr_run)
    pos = 0
    for m in ltr_pattern.finditer(shaped_text):
        if m.start() > pos:
            for ch in shaped_text[pos:m.start()]:
                tokens.append((_MIRROR_BRACKETS.get(ch, ch), False))
        tokens.append((m.group(0), True))
        pos = m.end()
    if pos < len(shaped_text):
        for ch in shaped_text[pos:]:
            tokens.append((_MIRROR_BRACKETS.get(ch, ch), False))

    # Reverse token list for RTL base direction; LTR runs keep internal character order intact
    tokens.reverse()
    return "".join(tok for tok, _ in tokens)


def has_raqm_support() -> bool:
    """Returns True if Pillow is compiled with libraqm for native BiDi/HarfBuzz shaping."""
    try:
        return bool(pil_features and pil_features.check("raqm"))
    except Exception:
        return False


def prepare_persian_for_pillow(text: str, use_raqm: Optional[bool] = None) -> Tuple[str, bool]:
    """
    Prepares a Persian/mixed text line for Pillow rendering.
    Returns (prepared_text, should_pass_direction_rtl).
    If libraqm is available, returns the original logical text with direction="rtl".
    Otherwise, shapes Persian letters into Presentation Forms-B and reorders visually
    for LTR Pillow drawing so words like 'لاته' are ALWAYS connected and RTL.
    """
    if not text:
        return "", False
    raqm_ok = has_raqm_support() if use_raqm is None else bool(use_raqm)
    if raqm_ok:
        return text, True
    # Try optional external libraries first if installed, otherwise use built-in pure-Python shaper
    try:
        import arabic_reshaper  # type: ignore
        from bidi.algorithm import get_display  # type: ignore
        return get_display(arabic_reshaper.reshape(text)), False
    except Exception:
        shaped = shape_persian_text(text)
        visual = reorder_bidi_rtl(shaped)
        return visual, False


def compute_kitchen_diff(
    previous_items: Dict[str, float],
    current_items: Dict[str, float]
) -> List[Dict[str, Any]]:
    """
    Computes the net difference between previously dispatched kitchen state
    and current order state.
    """
    all_titles = set(previous_items.keys()).union(set(current_items.keys()))
    diffs = []

    for title in sorted(all_titles):
        old_qty = float(previous_items.get(title, 0.0))
        new_qty = float(current_items.get(title, 0.0))
        delta = round(new_qty - old_qty, 2)

        if delta == 0.0:
            continue

        if old_qty == 0.0 and new_qty > 0.0:
            change_type = "added"
        elif old_qty > 0.0 and new_qty > old_qty:
            change_type = "increased"
        elif new_qty == 0.0 and old_qty > 0.0:
            change_type = "cancelled"
        else:  # old_qty > new_qty > 0
            change_type = "decreased"

        diffs.append({
            "title": title,
            "old_quantity": old_qty,
            "new_quantity": new_qty,
            "delta": delta,
            "change_type": change_type
        })

    return diffs


def format_kitchen_ticket_text(
    ticket_number: str,
    table_name: str,
    diffs: List[Dict[str, Any]],
    user_name: str,
    ticket_type: str = "change",
    printer_name: Optional[str] = None,
) -> str:
    now_str = format_datetime_shamsi_local(datetime.datetime.utcnow()).translate(_ASCII_TO_PERSIAN_DIGITS)
    header_title = f"فیش سفارش {printer_name}" if printer_name else "فیش سفارش آشپزخانه / بار"
    lines = [
        "========================================",
        f"          {header_title}",
        "========================================",
        f"شماره فیش: {ticket_number}",
        f"میز / سفارش: {table_name}",
        f"زمان ثبت: {now_str}",
        f"ثبت‌کننده: {user_name}",
        f"نوع فیش: {'تغییرات و اصلاحات سفارش' if ticket_type == 'change' else 'سفارش کامل'}",
        "----------------------------------------"
    ]

    additions = [d for d in diffs if d["change_type"] in ["added", "increased"]]
    cancellations = [d for d in diffs if d["change_type"] in ["cancelled", "decreased"]]

    if additions:
        lines.append("اقلام افزایشی و جدید:")
        for item in additions:
            if item["change_type"] == "added":
                lines.append(f"[+] افزودن: {int(item['delta'])} عدد {item['title']}")
            else:
                lines.append(f"[+] افزایش: {item['title']} (از {int(item['old_quantity'])} به {int(item['new_quantity'])} | +{int(item['delta'])})")
        lines.append("----------------------------------------")

    if cancellations:
        lines.append("اقلام لغوشده و کاهشی:")
        for item in cancellations:
            if item["change_type"] == "cancelled":
                lines.append(f"[-] لغو کامل: {int(item['old_quantity'])} عدد {item['title']}")
            else:
                lines.append(f"[-] کاهش تعداد: {item['title']} (از {int(item['old_quantity'])} به {int(item['new_quantity'])} | {int(item['delta'])})")
        lines.append("----------------------------------------")

    if not additions and not cancellations:
        lines.append("هیچ تغییری در اقلام سفارش ثبت نشده است.")
        lines.append("----------------------------------------")

    lines.append("========================================")
    lines.append("\n\n\n\n")
    return "\n".join(lines)


def _get_font(size: int = 22, font_family: Optional[str] = None):
    """
    Finds and loads a font that properly supports Persian characters and presentation forms,
    honoring the configured print template font family when available.
    """
    preferred: List[str] = []
    if font_family:
        try:
            from app.services.print_template_service import get_ttf_candidates
            preferred = get_ttf_candidates(font_family)
        except Exception:
            preferred = []

    _here = os.path.dirname(os.path.abspath(__file__))
    bundled_candidates = [
        os.path.join(_here, "..", "assets", "fonts", "Vazirmatn-Variable.ttf"),
        os.path.join(_here, "..", "..", "..", "frontend", "src", "fonts", "Vazirmatn-Variable.ttf"),
    ]
    font_candidates = preferred + bundled_candidates + [
        "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Bold.ttf",
        "/usr/share/fonts/truetype/vazirmatn/Vazirmatn-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:\\Windows\\Fonts\\tahoma.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    ]
    for path in font_candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def _measure_text_width(draw: Any, text: str, font: Any, use_rtl_dir: bool) -> int:
    try:
        if use_rtl_dir:
            bbox = draw.textbbox((0, 0), text, font=font, direction="rtl")
        else:
            bbox = draw.textbbox((0, 0), text, font=font)
        return max(0, int(bbox[2] - bbox[0]))
    except Exception:
        try:
            bbox = draw.textbbox((0, 0), text, font=font)
            return max(0, int(bbox[2] - bbox[0]))
        except Exception:
            return len(text) * 10


def _wrap_logical_line(draw: Any, line: str, font: Any, max_width: int, use_raqm: bool) -> List[str]:
    """Wraps a logical Persian/mixed line by words so it never clips off thermal roll width."""
    prepared, use_rtl_dir = prepare_persian_for_pillow(line, use_raqm=use_raqm)
    if _measure_text_width(draw, prepared, font, use_rtl_dir) <= max_width:
        return [line]

    words = line.split(" ")
    wrapped: List[str] = []
    current = ""
    for w in words:
        candidate = f"{current} {w}".strip() if current else w
        cand_prep, cand_rtl = prepare_persian_for_pillow(candidate, use_raqm=use_raqm)
        if _measure_text_width(draw, cand_prep, font, cand_rtl) <= max_width or not current:
            current = candidate
        else:
            wrapped.append(current)
            current = w
    if current:
        wrapped.append(current)
    return wrapped or [line]


def render_ticket_to_image(
    text: str,
    paper_width: str = "80mm",
    use_raqm: Optional[bool] = None,
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
) -> Any:
    """
    Renders UTF-8 Persian receipt text into a clean 1-bit monochrome bitmap image
    formatted specifically for POS thermal rolls (576 dots for 80mm, 384 dots for 58mm).
    Guarantees that Persian letters are correctly connected, shaped, and aligned right-to-left
    regardless of whether libraqm is installed.
    """
    width = 384 if "58" in str(paper_width) else 576
    margin_x = 14
    usable_width = width - (margin_x * 2)
    if font_size is not None:
        base_px = max(14, min(28, int(font_size)))
        body_sz = base_px if width == 576 else max(13, int(round(base_px * 0.85)))
        title_sz = min(32, body_sz + 4)
    else:
        body_sz = 20 if width == 576 else 17
        title_sz = 24 if width == 576 else 20
    font = _get_font(body_sz, font_family=font_family)
    title_font = _get_font(title_sz, font_family=font_family)
    raqm_ok = has_raqm_support() if use_raqm is None else bool(use_raqm)

    raw_lines = text.strip().split("\n")
    while raw_lines and not raw_lines[-1].strip():
        raw_lines.pop()

    # Pre-measure with a scratch draw surface to compute exact height after word wrapping
    scratch_img = Image.new("1", (width, 64), color=1)
    scratch_draw = ImageDraw.Draw(scratch_img)

    render_ops: List[Tuple[str, str, Any]] = []  # (kind, text, font)
    for line in raw_lines:
        line_clean = line.strip()
        if not line_clean:
            render_ops.append(("blank", "", font))
            continue
        if set(line_clean) <= {"=", "-"}:
            render_ops.append(("sep_double" if "=" in line_clean else "sep_single", "", font))
            continue
        cleaned_text = re.sub(r"[\U00010000-\U0010ffff]", "", line_clean).strip()
        if not cleaned_text:
            continue

        is_header = any(w in cleaned_text for w in ["فیش سفارش", "تست اتصال", "صورت‌حساب", "رسید تسویه"])
        active_font = title_font if is_header else font
        wrapped_lines = _wrap_logical_line(scratch_draw, cleaned_text, active_font, usable_width, raqm_ok)
        for wl in wrapped_lines:
            render_ops.append(("header" if is_header else "body", wl, active_font))

    line_height = 36 if width == 576 else 30
    total_height = max(100, len(render_ops) * line_height + 60)
    img = Image.new("1", (width, total_height), color=1)  # 1 = white background
    draw = ImageDraw.Draw(img)

    y = 20
    for kind, logical_text, active_font in render_ops:
        if kind == "blank":
            y += line_height // 2
            continue
        if kind in ("sep_double", "sep_single"):
            draw.line(
                [(margin_x, y + line_height // 2), (width - margin_x, y + line_height // 2)],
                fill=0,
                width=2 if kind == "sep_double" else 1,
            )
            y += line_height
            continue

        prepared, use_rtl_dir = prepare_persian_for_pillow(logical_text, use_raqm=raqm_ok)
        text_w = _measure_text_width(draw, prepared, active_font, use_rtl_dir)

        if kind == "header":
            x = max(margin_x, (width - text_w) // 2)
        else:
            # Right-aligned for RTL Persian receipts
            x = max(margin_x, width - margin_x - text_w)

        try:
            if use_rtl_dir:
                draw.text((x, y), prepared, font=active_font, fill=0, direction="rtl")
            else:
                draw.text((x, y), prepared, font=active_font, fill=0)
        except Exception:
            # Fallback to pure-Python visual shaping if direction="rtl" ever fails at runtime
            fallback_text, _ = prepare_persian_for_pillow(logical_text, use_raqm=False)
            fb_w = _measure_text_width(draw, fallback_text, active_font, False)
            fb_x = max(margin_x, (width - fb_w) // 2) if kind == "header" else max(margin_x, width - margin_x - fb_w)
            draw.text((fb_x, y), fallback_text, font=active_font, fill=0)

        y += line_height

    return img.crop((0, 0, width, y + 25))


def image_to_escpos_raster(img: Any) -> bytes:
    """
    Converts a 1-bit monochrome PIL Image to standard ESC/POS GS v 0 raster graphics bytes.
    Works natively on 100% of ESC/POS thermal printers regardless of hardware code page.
    """
    if img.mode != "1":
        img = img.convert("1")

    w, h = img.size
    bytes_per_row = (w + 7) // 8

    # Command: GS v 0 m xL xH yL yH
    m = 0
    xL = bytes_per_row & 0xFF
    xH = (bytes_per_row >> 8) & 0xFF
    yL = h & 0xFF
    yH = (h >> 8) & 0xFF

    cmd_header = bytes([0x1D, 0x76, 0x30, m, xL, xH, yL, yH])

    raw_bitmap = bytearray()
    for y in range(h):
        for x_byte in range(bytes_per_row):
            byte_val = 0
            for bit in range(8):
                x = x_byte * 8 + bit
                if x < w:
                    if img.getpixel((x, y)) == 0:
                        byte_val |= (1 << (7 - bit))
            raw_bitmap.append(byte_val)

    return cmd_header + bytes(raw_bitmap)


def _build_escpos_payload(
    text_content: str,
    paper_width: str = "80mm",
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
) -> bytes:
    img = render_ticket_to_image(
        text_content,
        paper_width=paper_width,
        font_family=font_family,
        font_size=font_size,
    )
    raster_bytes = image_to_escpos_raster(img)
    init_cmd = b"\x1b@"             # Reset/initialize printer
    feed_cmd = b"\x1b\x64\x04"      # Feed 4 lines
    cut_cmd = b"\x1d\x56\x42\x00"   # Full/partial cut
    return init_cmd + raster_bytes + feed_cmd + cut_cmd


def _parse_hex_or_int(val: Optional[str]) -> Optional[int]:
    if val is None:
        return None
    s = str(val).strip().lower()
    if not s:
        return None
    if s.startswith("0x"):
        return int(s, 16)
    try:
        return int(s, 16)
    except ValueError:
        return int(s, 10)


def discover_usb_printers() -> Dict[str, Any]:
    """
    Discovers USB thermal printers visible to the backend host/container.
    Checks Linux USB printer device nodes (/dev/usb/lp*, /dev/lp*) and optional PyUSB devices.
    """
    import glob as _glob
    devices: List[Dict[str, Any]] = []
    seen_keys = set()

    # 1. Linux/Unix character device nodes (/dev/usb/lp*, /dev/lp*)
    for pattern in ("/dev/usb/lp*", "/dev/lp*"):
        for path in sorted(_glob.glob(pattern)):
            if path in seen_keys:
                continue
            seen_keys.add(path)
            devices.append({
                "label": f"دستگاه چاپگر محلی ({path})",
                "usb_device_path": path,
                "usb_vendor_id": None,
                "usb_product_id": None,
                "usb_interface": 0,
                "source": "dev_node",
            })

    # 2. PyUSB discovery if pyusb/libusb is installed
    pyusb_available = False
    try:
        import usb.core  # type: ignore
        pyusb_available = True
        for dev in usb.core.find(find_all=True) or []:
            is_printer_cls = getattr(dev, "bDeviceClass", 0) == 7
            if not is_printer_cls:
                try:
                    for cfg in dev:
                        for intf in cfg:
                            if getattr(intf, "bInterfaceClass", 0) == 7:
                                is_printer_cls = True
                                break
                except Exception:
                    pass
            if not is_printer_cls:
                continue
            vid = f"0x{int(dev.idVendor):04x}"
            pid = f"0x{int(dev.idProduct):04x}"
            key = f"{vid}:{pid}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            devices.append({
                "label": f"چاپگر USB ({vid}:{pid})",
                "usb_device_path": None,
                "usb_vendor_id": vid,
                "usb_product_id": pid,
                "usb_interface": 0,
                "source": "pyusb",
            })
    except Exception:
        pass

    return {
        "devices": devices,
        "pyusb_available": pyusb_available,
        "message": (
            f"{len(devices)} چاپگر USB شناسایی شد."
            if devices
            else "چاپگر USB متصلی روی سرور شناسایی نشد. در صورت استفاده از داکر، دسترسی دستگاه (مثلاً /dev/usb/lp0) را به کانتینر متصل کرده یا مسیر/VID-PID را دستی وارد کنید."
        ),
    }


def send_raw_payload_to_usb_printer(
    raw_payload: bytes,
    *,
    usb_device_path: Optional[str] = None,
    usb_vendor_id: Optional[str] = None,
    usb_product_id: Optional[str] = None,
    usb_interface: int = 0,
    usb_out_endpoint: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """Sends an already-built ESC/POS byte payload to a USB thermal printer."""
    dev_path = (usb_device_path or "").strip()
    if dev_path:
        try:
            with open(dev_path, "wb") as fp:
                fp.write(raw_payload)
                fp.flush()
            return True, None
        except FileNotFoundError:
            return False, f"دستگاه چاپگر USB در مسیر «{dev_path}» یافت نشد. اتصال کابل یا تنظیمات کانتینر را بررسی کنید."
        except PermissionError:
            return False, f"دسترسی نوشتن روی چاپگر USB در مسیر «{dev_path}» مسدود است (Permission Denied)."
        except Exception as exc:
            return False, f"خطا در ارسال داده به چاپگر USB ({dev_path}): {exc}"

    if usb_vendor_id and usb_product_id:
        try:
            vid = _parse_hex_or_int(usb_vendor_id)
            pid = _parse_hex_or_int(usb_product_id)
        except Exception:
            return False, "فرمت شناسه Vendor ID یا Product ID نامعتبر است (مثال صحیح: 0x04b8)."

        try:
            import usb.core  # type: ignore
            import usb.util  # type: ignore
        except ImportError:
            return (
                False,
                "کتابخانه pyusb روی سرور نصب نیست. لطفاً مسیر دستگاه (مانند /dev/usb/lp0) را وارد کنید یا pyusb را نصب نمایید.",
            )

        try:
            dev = usb.core.find(idVendor=vid, idProduct=pid)
            if dev is None:
                return False, f"چاپگر USB با شناسه {usb_vendor_id}:{usb_product_id} متصل نیست."
            try:
                if dev.is_kernel_driver_active(usb_interface):
                    dev.detach_kernel_driver(usb_interface)
            except Exception:
                pass
            dev.set_configuration()
            cfg = dev.get_active_configuration()
            intf = cfg[(int(usb_interface or 0), 0)]
            if usb_out_endpoint:
                ep_addr = _parse_hex_or_int(usb_out_endpoint)
                ep_out = usb.util.find_descriptor(intf, bEndpointAddress=ep_addr)
            else:
                ep_out = usb.util.find_descriptor(
                    intf,
                    custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT,
                )
            if ep_out is None:
                return False, "کانال خروجی (OUT Endpoint) در چاپگر USB یافت نشد."
            ep_out.write(raw_payload, timeout=5000)
            return True, None
        except Exception as exc:
            return False, f"خطا در ارتباط USB با چاپگر ({usb_vendor_id}:{usb_product_id}): {exc}"

    return False, "مشخصات اتصال USB (مسیر دستگاه یا VID/PID) برای این چاپگر تنظیم نشده است."


def send_to_usb_printer(
    text_content: str,
    *,
    usb_device_path: Optional[str] = None,
    usb_vendor_id: Optional[str] = None,
    usb_product_id: Optional[str] = None,
    usb_interface: int = 0,
    usb_out_endpoint: Optional[str] = None,
    paper_width: str = "80mm",
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Sends ESC/POS Persian raster payload to a USB thermal printer via:
    1. Direct OS printer device path (e.g. /dev/usb/lp0 or USB001 (Windows) or /dev/usb/lp0 (Linux))
    2. PyUSB Vendor/Product ID (VID/PID) if pyusb is installed
    """
    try:
        full_payload = _build_escpos_payload(
            text_content,
            paper_width=paper_width,
            font_family=font_family,
            font_size=font_size,
        )
    except Exception as exc:
        return False, f"خطا در تولید تصویر چاپ فارسی برای پرینتر USB: {exc}"
    return send_raw_payload_to_usb_printer(
        full_payload,
        usb_device_path=usb_device_path,
        usb_vendor_id=usb_vendor_id,
        usb_product_id=usb_product_id,
        usb_interface=usb_interface,
        usb_out_endpoint=usb_out_endpoint,
    )


def send_to_network_printer(
    ip_address: str,
    port: int,
    text_content: str,
    paper_width: str = "80mm",
    timeout: int = 4,
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Sends print job to network thermal printer over TCP socket.
    Renders Persian text into standard ESC/POS raster graphic dots, ensuring
    connected RTL Persian shaping and eliminating reversed/gibberish characters.
    """
    if not ip_address:
        return False, "آدرس IP پرینتر وارد نشده است"

    try:
        full_payload = _build_escpos_payload(
            text_content,
            paper_width=paper_width,
            font_family=font_family,
            font_size=font_size,
        )

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((ip_address.strip(), port))
            sock.sendall(full_payload)

        return True, None
    except socket.timeout:
        return False, f"تایم‌اوت اتصال به پرینتر در {ip_address}:{port} (عدم پاسخگویی در {timeout} ثانیه)"
    except ConnectionRefusedError:
        return False, f"پورت {port} در آدرس {ip_address} باز نیست یا توسط پرینتر رد شد"
    except Exception as e:
        return False, f"خطای اتصال به پرینتر {ip_address}:{port} - {str(e)}"


def send_raw_payload_to_network_printer(
    ip_address: str,
    port: int,
    raw_payload: bytes,
    timeout: int = 4,
) -> Tuple[bool, Optional[str]]:
    """Sends an already-built ESC/POS byte payload to a network thermal printer."""
    if not ip_address:
        return False, "آدرس IP پرینتر وارد نشده است"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((ip_address.strip(), int(port or 9100)))
            sock.sendall(raw_payload)
        return True, None
    except socket.timeout:
        return False, f"تایم‌اوت اتصال به پرینتر در {ip_address}:{port} (عدم پاسخگویی در {timeout} ثانیه)"
    except ConnectionRefusedError:
        return False, f"پورت {port} در آدرس {ip_address} باز نیست یا توسط پرینتر رد شد"
    except Exception as e:
        return False, f"خطای اتصال به پرینتر {ip_address}:{port} - {str(e)}"


def send_raw_payload_to_printer(printer: Any, raw_payload: bytes, timeout: int = 4) -> Tuple[bool, Optional[str]]:
    """Routes an already-built ESC/POS payload to the printer's configured transport."""
    ct = (getattr(printer, "connection_type", "network") or "network").strip().lower()
    if ct == "os":
        return send_raw_payload_to_os_printer(getattr(printer, "os_printer_name", "") or "", raw_payload)
    if ct == "usb":
        return send_raw_payload_to_usb_printer(
            raw_payload,
            usb_device_path=getattr(printer, "usb_device_path", None),
            usb_vendor_id=getattr(printer, "usb_vendor_id", None),
            usb_product_id=getattr(printer, "usb_product_id", None),
            usb_interface=int(getattr(printer, "usb_interface", 0) or 0),
            usb_out_endpoint=getattr(printer, "usb_out_endpoint", None),
        )
    return send_raw_payload_to_network_printer(
        getattr(printer, "ip_address", "") or "",
        int(getattr(printer, "port", 9100) or 9100),
        raw_payload,
        timeout=timeout,
    )


def test_printer_connection(printer: Any, db: Optional[Any] = None) -> Dict[str, Any]:
    """
    Tests printer connection.
    Supports network (TCP/IP), USB (device path / VID-PID), and browser modes.
    """
    if printer.connection_type == "browser":
        return {
            "success": True,
            "printer_id": printer.id,
            "printer_name": printer.name,
            "connection_type": "browser",
            "message": "چاپگر مرورگر فعال و آماده چاپ است (چاپ از طریق دیالوگ پرینت مرورگر)."
        }

    font_family, font_size = None, None
    if db is not None:
        try:
            from app.services.print_template_service import get_print_template_settings
            cfg = get_print_template_settings(db)
            font_family = cfg.get("receipt_font_family")
            font_size = cfg.get("receipt_font_size")
        except Exception:
            pass

    p_width = getattr(printer, "paper_width", "80mm") or "80mm"
    now_str = format_datetime_shamsi_local(datetime.datetime.utcnow()).translate(_ASCII_TO_PERSIAN_DIGITS)

    if printer.connection_type == "os":
        os_name = getattr(printer, "os_printer_name", None) or ""
        test_text = (
            "========================================\n"
            "       تست اتصال چاپگر سیستم‌عامل\n"
            "========================================\n"
            f"نام چاپگر: {printer.name}\n"
            f"چاپگر سیستم‌عامل: {os_name}\n"
            f"عرض کاغذ: {p_width}\n"
            f"زمان تست: {now_str}\n"
            "----------------------------------------\n"
            "تست فونت فارسی: لاته - برگر کلاسیک - سیب زمینی خلالی\n"
            "ارتباط با چاپگر سیستم‌عامل برقرار و فونت فارسی صحیح است.\n"
            "========================================\n"
        )
        ok, err = send_to_os_printer(
            os_name, test_text, paper_width=p_width, font_family=font_family, font_size=font_size
        )
        return {
            "success": ok,
            "printer_id": printer.id,
            "printer_name": printer.name,
            "connection_type": "os",
            "os_printer_name": os_name,
            "message": "اتصال به چاپگر سیستم‌عامل و تست چاپ با موفقیت انجام شد." if ok else err,
        }

    if printer.connection_type == "usb":
        addr_lbl = getattr(printer, "usb_device_path", None) or f"{getattr(printer, 'usb_vendor_id', '')}:{getattr(printer, 'usb_product_id', '')}"
        test_text = (
            "========================================\n"
            "          تست اتصال چاپگر USB\n"
            "========================================\n"
            f"نام چاپگر: {printer.name}\n"
            f"اتصال USB: {addr_lbl}\n"
            f"عرض کاغذ: {p_width}\n"
            f"زمان تست: {now_str}\n"
            "----------------------------------------\n"
            "تست فونت فارسی: لاته - آمریکانو - پیتزا قارچ و گوشت\n"
            "ارتباط با پرینتر حرارتی USB برقرار و فونت فارسی صحیح است.\n"
            "========================================\n"
        )
        ok, err = send_to_usb_printer(
            test_text,
            usb_device_path=getattr(printer, "usb_device_path", None),
            usb_vendor_id=getattr(printer, "usb_vendor_id", None),
            usb_product_id=getattr(printer, "usb_product_id", None),
            usb_interface=int(getattr(printer, "usb_interface", 0) or 0),
            usb_out_endpoint=getattr(printer, "usb_out_endpoint", None),
            paper_width=p_width,
            font_family=font_family,
            font_size=font_size,
        )
        return {
            "success": ok,
            "printer_id": printer.id,
            "printer_name": printer.name,
            "connection_type": "usb",
            "usb_device_path": getattr(printer, "usb_device_path", None),
            "usb_vendor_id": getattr(printer, "usb_vendor_id", None),
            "usb_product_id": getattr(printer, "usb_product_id", None),
            "message": "اتصال به چاپگر USB و تست چاپ با موفقیت انجام شد." if ok else err,
        }

    ip = printer.ip_address or ""
    port = printer.port or 9100
    test_text = (
        "========================================\n"
        "           تست اتصال چاپگر\n"
        "========================================\n"
        f"نام چاپگر: {printer.name}\n"
        f"آدرس شبکه: {ip}:{port}\n"
        f"عرض کاغذ: {p_width}\n"
        f"زمان تست: {now_str}\n"
        "----------------------------------------\n"
        "تست فونت فارسی: لاته - آمریکانو - پیتزا قارچ و گوشت\n"
        "ارتباط با پرینتر حرارتی برقرار و فونت فارسی صحیح است.\n"
        "========================================\n"
    )
    ok, err = send_to_network_printer(
        ip, port, test_text, paper_width=p_width, timeout=4, font_family=font_family, font_size=font_size
    )
    return {
        "success": ok,
        "printer_id": printer.id,
        "printer_name": printer.name,
        "connection_type": "network",
        "ip_address": ip,
        "port": port,
        "message": "اتصال به چاپگر شبکه و تست چاپ با موفقیت انجام شد." if ok else err
    }


def resolve_item_printers_map(
    db: Any,
    diffs: List[Dict[str, Any]],
    current_items: Optional[List[Dict[str, Any]]] = None,
    override_printer_ids: Optional[List[int]] = None,
) -> Tuple[Dict[int, Tuple[Any, List[Dict[str, Any]]]], bool]:
    """
    Maps each target active KitchenPrinter.id -> (printer_obj, list_of_diffs_for_that_printer).
    Supports per-menu-item multi-printer routing (0, 1, or multiple printers per product).
    Backward compatibility:
      - If override_printer_ids is provided, routes all diffs to those active printers.
      - If a product has `has_custom_printers == True`, routes strictly to its assigned
        active printers (so 0 assigned printers means no kitchen/bar ticket for that item).
      - If a product has `has_custom_printers == False` (legacy item) or cannot be matched,
        falls back to all active printers with `is_kitchen_selected == True`.
    Returns (printer_id -> (printer, diffs), used_per_item_routing).
    """
    from app.models.printer import KitchenPrinter
    from app.models.order import Product

    active_printers = db.query(KitchenPrinter).filter(KitchenPrinter.is_active == True).all()
    active_by_id = {p.id: p for p in active_printers}
    default_kitchen_printers = [p for p in active_printers if getattr(p, "is_kitchen_selected", False)]

    if override_printer_ids:
        routed: Dict[int, Tuple[Any, List[Dict[str, Any]]]] = {}
        for pid in override_printer_ids:
            pr = active_by_id.get(pid)
            if pr:
                routed[pr.id] = (pr, list(diffs))
        return routed, False

    # Build lookup from item title -> product_id from current_items
    title_to_product_id: Dict[str, int] = {}
    for it in (current_items or []):
        t = it.get("title")
        pid = it.get("product_id")
        if t and pid:
            title_to_product_id[str(t)] = int(pid)

    all_products = db.query(Product).all()
    products_by_id = {p.id: p for p in all_products}
    products_by_title = {p.persian_name: p for p in all_products if p.persian_name}

    routed_map: Dict[int, Tuple[Any, List[Dict[str, Any]]]] = {}
    used_custom = False

    for d in diffs:
        title = str(d.get("title") or "")
        prod = None
        if title in title_to_product_id:
            prod = products_by_id.get(title_to_product_id[title])
        if prod is None:
            prod = products_by_title.get(title)

        target_printers: List[Any]
        if prod is not None and getattr(prod, "has_custom_printers", False):
            used_custom = True
            assigned_ids = list(getattr(prod, "printer_ids", []) or [])
            target_printers = [active_by_id[pid] for pid in assigned_ids if pid in active_by_id]
        else:
            target_printers = default_kitchen_printers

        for pr in target_printers:
            if pr.id not in routed_map:
                routed_map[pr.id] = (pr, [])
            routed_map[pr.id][1].append(d)

    return routed_map, used_custom


def dispatch_ticket_to_printers(
    db: Any,
    ticket: Any,
    printers: Optional[List[Any]] = None,
    per_printer_content: Optional[Dict[int, str]] = None,
) -> Dict[str, Any]:
    """
    Dispatches a KitchenTicket to all target kitchen/bar printers.
    If per_printer_content is provided (printer_id -> formatted text), each printer
    receives its own tailored receipt with only the items routed to it.
    Creates or updates KitchenTicketDispatch records per printer.
    """
    from app.models.printer import KitchenPrinter, KitchenTicketDispatch
    if printers is None:
        printers = (
            db.query(KitchenPrinter)
            .filter(KitchenPrinter.is_active == True, KitchenPrinter.is_kitchen_selected == True)
            .all()
        )

    attempted = len(printers)
    succeeded = 0
    failed = 0
    has_browser_printer = False
    browser_contents: List[str] = []

    if attempted == 0:
        ticket.status = "submitted"
        db.add(ticket)
        db.commit()
        return {
            "ticket": ticket,
            "printers_attempted": 0,
            "printers_succeeded": 0,
            "printers_failed": 0,
            "has_browser_printer": True,
            "browser_contents": [ticket.raw_content],
            "message": "هیچ پرینتر سخت‌افزاری برای اقلام این سفارش تنظیم نشده است؛ فیش جهت چاپ دستی در مرورگر آماده شد."
        }

    for pr in printers:
        content_for_pr = (per_printer_content or {}).get(pr.id, ticket.raw_content)
        dispatch = (
            db.query(KitchenTicketDispatch)
            .filter(KitchenTicketDispatch.ticket_id == ticket.id, KitchenTicketDispatch.printer_id == pr.id)
            .first()
        )
        if not dispatch:
            dispatch = KitchenTicketDispatch(
                ticket_id=ticket.id,
                printer_id=pr.id,
                printer_name=pr.name,
                status="submitted",
                attempt_count=1
            )
            db.add(dispatch)
        else:
            dispatch.attempt_count += 1
            dispatch.dispatched_at = datetime.datetime.utcnow()

        if pr.connection_type == "browser":
            dispatch.status = "acknowledged"
            dispatch.error_message = None
            has_browser_printer = True
            browser_contents.append(content_for_pr)
            succeeded += 1
        elif pr.connection_type in ("network", "usb"):
            p_width = getattr(pr, "paper_width", "80mm") or "80mm"
            r_font_family, r_font_size = None, None
            try:
                from app.services.print_template_service import get_print_template_settings
                _pt = get_print_template_settings(db)
                r_font_family = _pt.get("receipt_font_family")
                r_font_size = _pt.get("receipt_font_size")
            except Exception:
                pass
            if pr.connection_type == "usb":
                ok, err_msg = send_to_usb_printer(
                    content_for_pr,
                    usb_device_path=getattr(pr, "usb_device_path", None),
                    usb_vendor_id=getattr(pr, "usb_vendor_id", None),
                    usb_product_id=getattr(pr, "usb_product_id", None),
                    usb_interface=int(getattr(pr, "usb_interface", 0) or 0),
                    usb_out_endpoint=getattr(pr, "usb_out_endpoint", None),
                    paper_width=p_width,
                    font_family=r_font_family,
                    font_size=r_font_size,
                )
            else:
                ok, err_msg = send_to_network_printer(
                    pr.ip_address or "",
                    pr.port or 9100,
                    content_for_pr,
                    paper_width=p_width,
                    font_family=r_font_family,
                    font_size=r_font_size,
                )
            if ok:
                dispatch.status = "printed"
                dispatch.error_message = None
                succeeded += 1
            else:
                dispatch.status = "failed"
                dispatch.error_message = err_msg
                failed += 1

    if succeeded == attempted:
        ticket.status = "printed" if not has_browser_printer else "submitted"
    elif succeeded > 0:
        ticket.status = "partial_failed"
    else:
        ticket.status = "failed"

    ticket.dispatched_at = datetime.datetime.utcnow()
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    msg = f"ارسال به {attempted} چاپگر: {succeeded} موفق، {failed} ناموفق"
    if has_browser_printer:
        msg += " (شامل چاپگر مرورگر)"

    return {
        "ticket": ticket,
        "printers_attempted": attempted,
        "printers_succeeded": succeeded,
        "printers_failed": failed,
        "has_browser_printer": has_browser_printer,
        "browser_contents": browser_contents or [ticket.raw_content],
        "message": msg
    }


def format_invoice_receipt_text(inv: Any, cafe_name: str = "کافه بردگیم", currency_mode: str = "toman") -> str:
    mode = normalize_currency_mode(currency_mode)
    cur_lbl = currency_label(mode)

    def money(x: Any) -> str:
        return f"{int(round(to_display(x, mode))):,}"

    now_str = format_datetime_shamsi_local(getattr(inv, "created_at", None) or datetime.datetime.utcnow()).translate(_ASCII_TO_PERSIAN_DIGITS)
    lines = [
        "========================================",
        f"             {cafe_name}",
        "           رسید تسویه حساب مشتری",
        "========================================",
        f"شماره فاکتور: {inv.invoice_number}",
        f"تاریخ و ساعت: {now_str}",
        "----------------------------------------",
    ]
    from app.services.order_grouping_service import group_invoice_items_for_display
    grouped_inv_items = group_invoice_items_for_display(getattr(inv, "items", []) or [])
    for item in grouped_inv_items:
        q_raw = float(item.get("quantity") or 1)
        qty_val = int(q_raw) if q_raw.is_integer() else q_raw
        price_val = money(item.get("total_price")).translate(_ASCII_TO_PERSIAN_DIGITS)
        note_suffix = f" [{item['notes']}]" if item.get("notes") else ""
        lines.append(f"{item['title']}{note_suffix} — {str(qty_val).translate(_ASCII_TO_PERSIAN_DIGITS)} عدد: {price_val} {cur_lbl}")
    from app.services.payment_allocation_service import format_payment_breakdown_fa
    pm_rows = format_payment_breakdown_fa(None, inv)
    pm_lines = []
    if len(pm_rows) > 1 or (pm_rows and pm_rows[0]["payment_method"] == "staff_account"):
        pm_lines.append("جزئیات پرداخت:")
        for pr in pm_rows:
            amt_fa = money(pr.get("amount")).translate(_ASCII_TO_PERSIAN_DIGITS)
            pm_lines.append(f"  - {pr['label']}: {amt_fa} {cur_lbl}")
    elif pm_rows:
        pm_lines.append(f"روش پرداخت: {pm_rows[0]['label']}")
    lines.extend([
        "----------------------------------------",
        f"جمع کل: {money(inv.subtotal).translate(_ASCII_TO_PERSIAN_DIGITS)} {cur_lbl}",
        f"تخفیف: {money(inv.discount_amount).translate(_ASCII_TO_PERSIAN_DIGITS)} {cur_lbl}",
        f"مبلغ قابل پرداخت: {money(inv.final_amount).translate(_ASCII_TO_PERSIAN_DIGITS)} {cur_lbl}",
        *pm_lines,
        "========================================",
        f"از همراهی شما سپاسگزاریم • {cafe_name}",
        "\n\n\n\n"
    ])
    return "\n".join(lines)


def send_to_pos_tcp(pos_port: str, invoice_id: str, amount: float, timeout: int = 5) -> Tuple[bool, Optional[str]]:
    """
    Sends invoice_id and final amount over TCP socket to the POS terminal.

    NOTE: The stored `amount` is in Toman (DB base unit). POS terminals always
    expect Rial, so the value is converted (1 Toman = 10 Rial) regardless of the
    user's display-currency setting.
    """
    try:
        rial_amount = int(round(float(amount or 0.0) * RIAL_PER_TOMAN))
        clean_target = pos_port.strip()
        if ":" in clean_target:
            host, port_str = clean_target.rsplit(":", 1)
            port = int(port_str.strip())
        else:
            host = clean_target
            port = 9100
        payload = json.dumps({
            "command": "PAY",
            "invoice_id": str(invoice_id),
            "amount": rial_amount
        }).encode("utf-8")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((host.strip(), port))
            sock.sendall(payload)
        return True, None
    except Exception as e:
        return False, f"خطا در ارتباط با کارتخوان شبکه ({pos_port}): {str(e)}"


def get_default_invoice_printer(db: Any) -> Tuple[Optional[Any], Optional[str]]:
    """
    Resolves the configured default invoice printer:
    1. Checks `default_invoice_printer_id` in AppSetting.
    2. Falls back to active KitchenPrinter with `is_invoice_selected == True`.
    Returns (printer_or_None, warning_or_error_message).
    """
    from app.models.printer import KitchenPrinter
    from app.models.setting import AppSetting

    setting_row = db.query(AppSetting).filter(AppSetting.key == "default_invoice_printer_id").first()
    if setting_row and setting_row.value and str(setting_row.value).strip():
        try:
            pr_id = int(str(setting_row.value).strip())
            pr = db.query(KitchenPrinter).filter(KitchenPrinter.id == pr_id).first()
            if not pr:
                return None, "چاپگر پیش‌فرض فاکتور تنظیم‌شده در سیستم یافت نشد؛ چاپ از طریق مرورگر انجام می‌شود."
            if not pr.is_active:
                return None, f"چاپگر پیش‌فرض فاکتور «{pr.name}» غیرفعال است؛ چاپ از طریق مرورگر انجام می‌شود."
            return pr, None
        except ValueError:
            pass

    fallback_pr = (
        db.query(KitchenPrinter)
        .filter(KitchenPrinter.is_active == True, KitchenPrinter.is_invoice_selected == True)
        .first()
    )
    if fallback_pr:
        return fallback_pr, None
    return None, "چاپگر پیش‌فرض فاکتور تنظیم نشده است؛ چاپ از طریق دیالوگ پرینت مرورگر انجام می‌شود."


def _build_invoice_escpos_payload(
    invoice_data: Dict[str, Any],
    *,
    paper_width: str,
    font_family: Optional[str],
    font_size: Optional[int],
    currency_mode: str,
) -> bytes:
    """Rasterizes the shared POS invoice template into an ESC/POS print job."""
    from app.services.invoice_renderer import render_invoice_receipt_to_image

    img = render_invoice_receipt_to_image(
        invoice_data,
        paper_width=paper_width,
        font_family=font_family,
        font_size=font_size,
        currency_mode=currency_mode,
    )
    raster_bytes = image_to_escpos_raster(img)
    return b"\x1b@" + raster_bytes + b"\x1b\x64\x04" + b"\x1d\x56\x42\x00"


def dispatch_invoice_to_default_printer(db: Any, invoice: Any) -> Dict[str, Any]:
    """
    Sends a settled invoice directly to the configured default invoice printer.
    Handles missing/inactive/offline/unconfigured printers gracefully with clear
    Persian error messages and browser print fallback.
    """
    printer, config_err = get_default_invoice_printer(db)
    if not printer:
        return {
            "mode": "browser_fallback",
            "success": True,
            "printer_name": None,
            "browser_print": True,
            "warning": config_err,
            "message": config_err or "چاپگر پیش‌فرض فاکتور تنظیم نشده است؛ چاپ از طریق مرورگر انجام می‌شود.",
        }

    if printer.connection_type == "browser":
        return {
            "mode": "invoice_printer_browser",
            "success": True,
            "printer_id": printer.id,
            "printer_name": printer.name,
            "browser_print": True,
            "message": f"چاپگر پیش‌فرض فاکتور «{printer.name}» (مرورگر) برای چاپ انتخاب شد.",
        }

    from app.services.billing_service import get_currency_mode
    from app.services.invoice_renderer import build_invoice_data_from_invoice
    currency_mode = get_currency_mode(db)
    invoice_data = build_invoice_data_from_invoice(db, invoice)
    p_width = getattr(printer, "paper_width", "80mm") or "80mm"

    inv_font_family, inv_font_size = None, None
    try:
        from app.services.print_template_service import get_print_template_settings
        _pt = get_print_template_settings(db)
        inv_font_family = _pt.get("invoice_font_family")
        inv_font_size = max(14, min(28, int(_pt.get("invoice_font_size", 10)) * 2))
    except Exception:
        pass

    try:
        raw_payload = _build_invoice_escpos_payload(
            invoice_data,
            paper_width=p_width,
            font_family=inv_font_family,
            font_size=inv_font_size,
            currency_mode=currency_mode,
        )
        ok, err = send_raw_payload_to_printer(printer, raw_payload)
    except Exception as exc:
        ok, err = False, f"خطا در رندر قالب فاکتور برای چاپگر: {exc}"
    if ok:
        return {
            "mode": f"invoice_printer_{printer.connection_type}",
            "success": True,
            "printer_id": printer.id,
            "printer_name": printer.name,
            "browser_print": False,
            "message": f"فاکتور با موفقیت به چاپگر پیش‌فرض «{printer.name}» ارسال و چاپ شد.",
        }

    return {
        "mode": "invoice_printer_error",
        "success": False,
        "printer_id": printer.id,
        "printer_name": printer.name,
        "browser_print": True,
        "error": err,
        "message": f"خطا در چاپ روی چاپگر پیش‌فرض «{printer.name}»: {err} — می‌توانید از چاپ مرورگر استفاده کنید.",
    }


def dispatch_pos_or_invoice_fallback(db: Any, invoice: Any, payment_method_code: str) -> Dict[str, Any]:
    """
    If payment_method has a configured pos_port, dispatches amount & invoice_id to the POS via TCP
    and ALSO dispatches the invoice to the configured default invoice printer if present.
    If pos_port is empty/unconfigured, dispatches directly to the default invoice printer.
    """
    from app.models.payment_method import PaymentMethod

    pm = db.query(PaymentMethod).filter(PaymentMethod.code == payment_method_code).first()
    pos_port = (pm.pos_port or "").strip() if pm else ""

    if pos_port:
        pos_ok, pos_err = send_to_pos_tcp(pos_port, invoice.invoice_number or str(invoice.id), invoice.final_amount)
        inv_res = dispatch_invoice_to_default_printer(db, invoice)
        return {
            "mode": "pos",
            "success": pos_ok,
            "pos_success": pos_ok,
            "invoice_print": inv_res,
            "browser_print": inv_res.get("browser_print", False),
            "printer_name": inv_res.get("printer_name"),
            "message": (
                f"مبلغ به کارتخوان ارسال شد. {inv_res.get('message', '')}".strip()
                if pos_ok
                else f"{pos_err} | {inv_res.get('message', '')}".strip()
            ),
        }

    return dispatch_invoice_to_default_printer(db, invoice)


def format_provisional_invoice_receipt_text(preview: Dict[str, Any], cafe_name: str = "کافه بردگیم", normal_cafe_mode: bool = False, currency_mode: str = "toman") -> str:
    """Formats a pre-settlement provisional invoice (پیش‌فاکتور) for thermal printing."""
    mode = normalize_currency_mode(currency_mode)
    cur_lbl = currency_label(mode)

    def money(x: Any) -> str:
        return f"{int(round(to_display(x, mode))):,}"

    now_str = format_datetime_shamsi_local(datetime.datetime.utcnow()).translate(_ASCII_TO_PERSIAN_DIGITS)
    table_label = preview.get("table_name") or f"میز {preview.get('table_number', '')}"
    lines = [
        "========================================",
        f"             {cafe_name}",
        "      پیش‌فاکتور موقت (تسویه‌نشده)",
        "========================================",
        f"میز: {table_label}",
        f"تاریخ و ساعت: {now_str}",
        "----------------------------------------",
    ]
    game_fee = float(preview.get("game_fee") or 0.0)
    if game_fee > 0 and not normal_cafe_mode:
        lines.append(f"ورودی بردگیم: {money(game_fee)} {cur_lbl}")
    for gs in (preview.get("game_services_items") or []):
        title = gs.get("title") or gs.get("name") or "خدمت بازی"
        amt = float(gs.get("total_price") or 0.0)
        lines.append(f"{title}: {money(amt)} {cur_lbl}")
    from app.services.order_grouping_service import group_invoice_items_for_display
    raw_prov_orders = [
        {
            "item_type": "product",
            "product_id": it.get("product_id"),
            "title": it.get("product_name") or it.get("persian_name") or it.get("title") or "آیتم کافه",
            "quantity": float(it.get("quantity") or 1),
            "unit_price": float(it.get("unit_price") or 0.0),
            "total_price": float(it.get("total_price") or 0.0),
            "notes": it.get("notes"),
        }
        for it in (preview.get("orders_items") or preview.get("orders") or [])
        if not it.get("is_paid")
    ]
    for git in group_invoice_items_for_display(raw_prov_orders):
        q_raw = float(git.get("quantity") or 1)
        qty = int(q_raw) if q_raw.is_integer() else q_raw
        amt = float(git.get("total_price") or 0.0)
        note_suffix = f" [{git['notes']}]" if git.get("notes") else ""
        lines.append(f"{git['title']}{note_suffix} — {qty} عدد: {money(amt)} {cur_lbl}")

    lines.append("----------------------------------------")
    subtotal = float(preview.get("subtotal") or 0.0)
    disc = float(preview.get("discount_amount") or 0.0)
    tax_amt = float(preview.get("tax_amount") or 0.0)
    final_amt = float(preview.get("final_amount") or 0.0)
    lines.append(f"جمع کل: {money(subtotal)} {cur_lbl}")
    if disc > 0:
        lines.append(f"تخفیف: - {money(disc)} {cur_lbl}")
    if tax_amt > 0:
        lines.append(f"مالیات: {money(tax_amt)} {cur_lbl}")
    lines.append(f"مبلغ قابل پرداخت: {money(final_amt)} {cur_lbl}")
    lines.append("========================================")
    lines.append("این برگ پیش‌فاکتور موقت است و تسویه نشده است.")
    return "\n".join(lines).translate(_ASCII_TO_PERSIAN_DIGITS) + "\n"


def dispatch_provisional_invoice_to_default_printer(db: Any, preview: Dict[str, Any], printer_id: Optional[int] = None) -> Dict[str, Any]:
    """Dispatches a provisional pre-settlement invoice to the selected or default invoice printer."""
    from app.models.setting import AppSetting
    from app.models.printer import KitchenPrinter

    printer = None
    config_err = None
    if printer_id is not None:
        printer = db.query(KitchenPrinter).filter(KitchenPrinter.id == int(printer_id)).first()
        if not printer:
            return {
                "mode": "invoice_printer_error",
                "success": False,
                "printer_id": printer_id,
                "printer_name": None,
                "browser_print": False,
                "error": "چاپگر انتخاب‌شده یافت نشد",
                "message": "چاپگر انتخاب‌شده یافت نشد.",
            }
        if not printer.is_active:
            return {
                "mode": "invoice_printer_error",
                "success": False,
                "printer_id": printer.id,
                "printer_name": printer.name,
                "browser_print": False,
                "error": f"چاپگر «{printer.name}» غیرفعال است",
                "message": f"چاپگر «{printer.name}» غیرفعال است.",
            }
    else:
        printer, config_err = get_default_invoice_printer(db)
    if not printer or printer.connection_type == "browser":
        return {
            "mode": "browser_fallback",
            "success": True,
            "printer_name": printer.name if printer else None,
            "browser_print": True,
            "message": (
                f"چاپگر پیش‌فرض «{printer.name}» از نوع مرورگر است."
                if printer
                else (config_err or "چاپگر پیش‌فرض فاکتور تنظیم نشده است؛ چاپ از طریق مرورگر انجام می‌شود.")
            ),
        }

    cafe_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = cafe_row.value if cafe_row and cafe_row.value else "کافه بردگیم"
    from app.services.billing_service import get_currency_mode
    from app.services.cafe_mode_service import is_normal_cafe_mode
    from app.services.invoice_renderer import build_invoice_data_from_preview
    currency_mode = get_currency_mode(db)
    invoice_data = build_invoice_data_from_preview(
        preview,
        cafe_name=cafe_name,
        normal_cafe_mode=is_normal_cafe_mode(db),
    )
    p_width = getattr(printer, "paper_width", "80mm") or "80mm"

    inv_font_family, inv_font_size = None, None
    try:
        from app.services.print_template_service import get_print_template_settings
        _pt = get_print_template_settings(db)
        inv_font_family = _pt.get("invoice_font_family")
        inv_font_size = max(14, min(28, int(_pt.get("invoice_font_size", 10)) * 2))
    except Exception:
        pass

    try:
        raw_payload = _build_invoice_escpos_payload(
            invoice_data,
            paper_width=p_width,
            font_family=inv_font_family,
            font_size=inv_font_size,
            currency_mode=currency_mode,
        )
        ok, err = send_raw_payload_to_printer(printer, raw_payload)
    except Exception as exc:
        ok, err = False, f"خطا در رندر قالب پیش‌فاکتور برای چاپگر: {exc}"

    if ok:
        return {
            "mode": f"invoice_printer_{printer.connection_type}",
            "success": True,
            "printer_id": printer.id,
            "printer_name": printer.name,
            "browser_print": False,
            "message": f"پیش‌فاکتور با موفقیت روی چاپگر «{printer.name}» چاپ شد.",
        }
    return {
        "mode": "invoice_printer_error",
        "success": False,
        "printer_id": printer.id,
        "printer_name": printer.name,
        "browser_print": True,
        "error": err,
        "message": f"خطا در چاپ پیش‌فاکتور روی «{printer.name}»: {err} — چاپ مرورگر باز می‌شود.",
    }


def discover_os_printers() -> Dict[str, Any]:
    """
    Discovers all printers currently installed/connected in the host OS
    (Windows Devices & Printers via win32print/PowerShell, macOS/Linux via CUPS lpstat).
    """
    import platform as _platform
    import subprocess as _subprocess
    import json as _json

    sys_name = _platform.system().lower()
    printers: List[Dict[str, Any]] = []
    default_name: Optional[str] = None
    error_msg: Optional[str] = None

    if "windows" in sys_name:
        try:
            import win32print  # type: ignore
            try:
                default_name = win32print.GetDefaultPrinter()
            except Exception:
                default_name = None
            flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            for pinfo in win32print.EnumPrinters(flags, None, 2):
                pname = str(pinfo.get("pPrinterName") or "").strip()
                if not pname:
                    continue
                st_code = int(pinfo.get("Status") or 0)
                is_offline = bool(st_code & 0x00000080)
                printers.append({
                    "name": pname,
                    "is_default": pname == default_name,
                    "status": "offline" if is_offline else "ready",
                    "status_fa": "آفلاین / قطع" if is_offline else "آماده چاپ",
                    "port_name": str(pinfo.get("pPortName") or ""),
                    "driver_name": str(pinfo.get("pDriverName") or ""),
                })
        except ImportError:
            try:
                cmd = [
                    "powershell", "-NoProfile", "-Command",
                    "Get-Printer | Select-Object Name,DriverName,PortName,PrinterStatus | ConvertTo-Json -Compress"
                ]
                res = _subprocess.run(cmd, capture_output=True, text=True, timeout=6)
                if res.returncode == 0 and res.stdout.strip():
                    parsed = _json.loads(res.stdout.strip())
                    if isinstance(parsed, dict):
                        parsed = [parsed]
                    for item in (parsed or []):
                        pname = str(item.get("Name") or "").strip()
                        if not pname:
                            continue
                        st = str(item.get("PrinterStatus") or "").lower()
                        is_off = "offline" in st or "error" in st
                        printers.append({
                            "name": pname,
                            "is_default": False,
                            "status": "offline" if is_off else "ready",
                            "status_fa": "آفلاین / خطا" if is_off else "آماده چاپ",
                            "port_name": str(item.get("PortName") or ""),
                            "driver_name": str(item.get("DriverName") or ""),
                        })
                else:
                    error_msg = "امکان خواندن لیست چاپگرهای ویندوز (Get-Printer) وجود نداشت."
            except Exception as exc:
                error_msg = f"خطا در دریافت لیست چاپگرهای ویندوز: {exc}"
    else:
        # macOS / Linux CUPS lpstat
        try:
            res_def = _subprocess.run(["lpstat", "-d"], capture_output=True, text=True, timeout=4)
            if res_def.returncode == 0 and ":" in res_def.stdout:
                default_name = res_def.stdout.split(":", 1)[1].strip()
        except Exception:
            pass
        try:
            res_p = _subprocess.run(["lpstat", "-p"], capture_output=True, text=True, timeout=5)
            if res_p.returncode == 0:
                for line in res_p.stdout.splitlines():
                    line = line.strip()
                    if not line.startswith("printer "):
                        continue
                    parts = line.split()
                    if len(parts) < 2:
                        continue
                    pname = parts[1]
                    low = line.lower()
                    is_off = ("disabled" in low) or ("offline" in low) or ("not accepting" in low)
                    printers.append({
                        "name": pname,
                        "is_default": pname == default_name,
                        "status": "offline" if is_off else "ready",
                        "status_fa": "غیرفعال / آفلاین" if is_off else "آماده چاپ",
                        "port_name": "CUPS",
                        "driver_name": "",
                    })
            else:
                stderr_txt = (res_p.stderr or "").strip()
                if "No destinations" in stderr_txt or "no destinations" in stderr_txt:
                    error_msg = None
                else:
                    error_msg = "سرویس چاپ سیستم‌عامل (CUPS) در دسترس نیست یا چاپگری نصب نشده است."
        except FileNotFoundError:
            error_msg = "ابزار چاپ سیستم‌عامل (lpstat / CUPS) در این محیط نصب نیست. در حالت داکر، سرویس CUPS هاست را متصل کرده یا از چاپگر شبکه/USB استفاده کنید."
        except Exception as exc:
            error_msg = f"خطا در خواندن چاپگرهای سیستم‌عامل: {exc}"

    return {
        "printers": printers,
        "default_printer": default_name,
        "platform": sys_name,
        "error": error_msg,
        "message": (
            f"{len(printers)} چاپگر سیستم‌عامل شناسایی شد."
            if printers
            else (error_msg or "هیچ چاپگر متصلی در Devices & Printers سیستم‌عامل یافت نشد.")
        ),
    }


def send_raw_payload_to_os_printer(os_printer_name: str, raw_payload: bytes) -> Tuple[bool, Optional[str]]:
    """Sends raw ESC/POS bytes to an installed OS printer (CUPS lp or Windows win32print)."""
    import platform as _platform
    import subprocess as _subprocess

    pname = (os_printer_name or "").strip()
    if not pname:
        return False, "نام چاپگر سیستم‌عامل مشخص نشده است."

    sys_name = _platform.system().lower()
    if "windows" in sys_name:
        try:
            import win32print  # type: ignore
            hprinter = win32print.OpenPrinter(pname)
            try:
                win32print.StartDocPrinter(hprinter, 1, ("BoardgameCafe Receipt", None, "RAW"))
                try:
                    win32print.StartPagePrinter(hprinter)
                    win32print.WritePrinter(hprinter, raw_payload)
                    win32print.EndPagePrinter(hprinter)
                finally:
                    win32print.EndDocPrinter(hprinter)
            finally:
                win32print.ClosePrinter(hprinter)
            return True, None
        except ImportError:
            # Fallback via Windows PowerShell + winspool.Drv raw spooler API (no pywin32 required)
            return _send_raw_via_windows_powershell(pname, raw_payload)
        except Exception as exc:
            return False, f"خطا در ارسال به چاپگر ویندوز «{pname}»: اتصال یا درایور چاپگر بررسی شود ({type(exc).__name__})."

    # macOS / Linux CUPS lp -d <name> -o raw
    try:
        res = _subprocess.run(
            ["lp", "-d", pname, "-o", "raw"],
            input=raw_payload,
            capture_output=True,
            timeout=8,
        )
        if res.returncode == 0:
            return True, None
        err = (res.stderr or b"").decode("utf-8", errors="ignore").strip()
        return False, f"خطا در چاپ روی چاپگر سیستم‌عامل «{pname}»: {err or 'چاپگر آفلاین یا در دسترس نیست'}"
    except FileNotFoundError:
        return False, f"دستور lp (CUPS) روی سرور نصب نیست؛ امکان ارسال به چاپگر «{pname}» وجود ندارد."
    except Exception as exc:
        return False, f"خطا در ارسال به چاپگر سیستم‌عامل «{pname}»: {exc}"


def send_to_os_printer(
    os_printer_name: str,
    text_content: str,
    *,
    paper_width: str = "80mm",
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
) -> Tuple[bool, Optional[str]]:
    try:
        raw_payload = _build_escpos_payload(
            text_content,
            paper_width=paper_width,
            font_family=font_family,
            font_size=font_size,
        )
    except Exception as exc:
        return False, f"خطا در رندر فیش فارسی برای چاپگر سیستم‌عامل: {exc}"
    return send_raw_payload_to_os_printer(os_printer_name, raw_payload)


def send_kitchen_snapshot_to_printer(
    printer: Any,
    snapshot: Dict[str, Any],
    *,
    font_family: Optional[str] = None,
    font_size: Optional[int] = None,
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Dispatches an immutable kitchen receipt snapshot (matching kitchen.pdf / kitchen edit.pdf)
    to a browser, network, USB, or OS printer.
    Returns (success, error_msg, browser_html_if_needed).
    """
    from app.services.receipt_renderer import (
        render_kitchen_receipt_html,
        render_kitchen_receipt_to_image,
    )

    p_width = getattr(printer, "paper_width", "80mm") or "80mm"
    ct = (getattr(printer, "connection_type", "network") or "network").strip().lower()

    if ct == "browser":
        html_out = render_kitchen_receipt_html(
            snapshot,
            font_family=font_family or "Vazirmatn",
            font_size=int(font_size or 20),
            paper_width=p_width,
        )
        return True, None, html_out

    try:
        img = render_kitchen_receipt_to_image(
            snapshot,
            paper_width=p_width,
            font_family=font_family,
            font_size=font_size,
        )
        raster_bytes = image_to_escpos_raster(img)
        full_payload = b"\x1b@" + raster_bytes + b"\x1b\x64\x04" + b"\x1d\x56\x42\x00"
    except Exception as exc:
        return False, f"خطا در رندر گرافیکی فارسی فیش آشپزخانه: {exc}", None

    if ct == "os":
        ok, err = send_raw_payload_to_os_printer(getattr(printer, "os_printer_name", "") or "", full_payload)
        return ok, err, None

    if ct == "usb":
        dev_path = (getattr(printer, "usb_device_path", None) or "").strip()
        if dev_path:
            try:
                with open(dev_path, "wb") as fp:
                    fp.write(full_payload)
                    fp.flush()
                return True, None, None
            except Exception as exc:
                return False, f"خطا در ارسال فیش به چاپگر USB ({dev_path}): {exc}", None
        ok, err = send_to_usb_printer(
            "",
            usb_vendor_id=getattr(printer, "usb_vendor_id", None),
            usb_product_id=getattr(printer, "usb_product_id", None),
            usb_interface=int(getattr(printer, "usb_interface", 0) or 0),
            usb_out_endpoint=getattr(printer, "usb_out_endpoint", None),
            paper_width=p_width,
            font_family=font_family,
            font_size=font_size,
        )
        return ok, err, None

    # Default: network TCP/IP
    ip = (getattr(printer, "ip_address", None) or "").strip()
    port = int(getattr(printer, "port", 9100) or 9100)
    if not ip:
        return False, "آدرس IP چاپگر شبکه وارد نشده است", None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(4)
            sock.connect((ip, port))
            sock.sendall(full_payload)
        return True, None, None
    except Exception as exc:
        return False, f"خطای اتصال به پرینتر {ip}:{port} - {exc}", None


def _send_raw_via_windows_powershell(printer_name: str, raw_payload: bytes) -> Tuple[bool, Optional[str]]:
    """
    Windows raw ESC/POS spooler fallback using PowerShell + winspool.Drv
    in case pywin32 is unavailable in a non-packaged or custom Python environment.
    Never exposes raw technical tracebacks to end users.
    """
    import base64 as _b64
    import subprocess as _subprocess

    b64_data = _b64.b64encode(raw_payload).decode("ascii")
    safe_printer = printer_name.replace("'", "''")
    ps_script = f"""
$ErrorActionPreference = 'Stop'
$sig = @'
using System;
using System.Runtime.InteropServices;
public class RawPrinterHelper {{
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
  public class DOCINFOA {{
    [MarshalAs(UnmanagedType.LPWStr)] public string pDocName;
    [MarshalAs(UnmanagedType.LPWStr)] public string pOutputFile;
    [MarshalAs(UnmanagedType.LPWStr)] public string pDataType;
  }}
  [DllImport("winspool.Drv", EntryPoint="OpenPrinterW", SetLastError=true, CharSet=CharSet.Unicode)]
  public static extern bool OpenPrinter(string src, out IntPtr hPrinter, IntPtr pd);
  [DllImport("winspool.Drv", EntryPoint="ClosePrinter", SetLastError=true)]
  public static extern bool ClosePrinter(IntPtr hPrinter);
  [DllImport("winspool.Drv", EntryPoint="StartDocPrinterW", SetLastError=true, CharSet=CharSet.Unicode)]
  public static extern bool StartDocPrinter(IntPtr hPrinter, Int32 level, [In, MarshalAs(UnmanagedType.LPStruct)] DOCINFOA di);
  [DllImport("winspool.Drv", EntryPoint="EndDocPrinter", SetLastError=true)]
  public static extern bool EndDocPrinter(IntPtr hPrinter);
  [DllImport("winspool.Drv", EntryPoint="StartPagePrinter", SetLastError=true)]
  public static extern bool StartPagePrinter(IntPtr hPrinter);
  [DllImport("winspool.Drv", EntryPoint="EndPagePrinter", SetLastError=true)]
  public static extern bool EndPagePrinter(IntPtr hPrinter);
  [DllImport("winspool.Drv", EntryPoint="WritePrinter", SetLastError=true)]
  public static extern bool WritePrinter(IntPtr hPrinter, IntPtr pBytes, Int32 dwCount, out Int32 dwWritten);
  public static bool SendBytes(string szPrinterName, byte[] bytes) {{
    IntPtr hPrinter = IntPtr.Zero;
    if (!OpenPrinter(szPrinterName, out hPrinter, IntPtr.Zero)) return false;
    try {{
      DOCINFOA di = new DOCINFOA();
      di.pDocName = "BoardgameCafe Receipt";
      di.pDataType = "RAW";
      if (!StartDocPrinter(hPrinter, 1, di)) return false;
      try {{
        if (!StartPagePrinter(hPrinter)) return false;
        try {{
          IntPtr pUnmanagedBytes = Marshal.AllocCoTaskMem(bytes.Length);
          try {{
            Marshal.Copy(bytes, 0, pUnmanagedBytes, bytes.Length);
            int written = 0;
            return WritePrinter(hPrinter, pUnmanagedBytes, bytes.Length, out written);
          }} finally {{ Marshal.FreeCoTaskMem(pUnmanagedBytes); }}
        }} finally {{ EndPagePrinter(hPrinter); }}
      }} finally {{ EndDocPrinter(hPrinter); }}
    }} finally {{ ClosePrinter(hPrinter); }}
  }}
}}
'@
Add-Type -TypeDefinition $sig -Language CSharp | Out-Null
$bytes = [Convert]::FromBase64String('{b64_data}')
$ok = [RawPrinterHelper]::SendBytes('{safe_printer}', $bytes)
if (-not $ok) {{ exit 2 }}
"""
    try:
        res = _subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0:
            return True, None
        return False, f"ارسال فیش به چاپگر ویندوز «{printer_name}» ناموفق بود. لطفاً روشن بودن چاپگر و درایور آن را بررسی کنید."
    except Exception:
        return False, f"امکان ارتباط با سرویس چاپ ویندوز برای چاپگر «{printer_name}» وجود ندارد."


def dispatch_cancel_or_transfer_kitchen_receipt(
    db: Any,
    *,
    event_type: str,
    table_label: str,
    items: List[Dict[str, Any]],
    actor_name: str,
    actor_id: Optional[int] = None,
    table_id: Optional[int] = None,
    order_id: Optional[int] = None,
    source_table_label: Optional[str] = None,
    target_table_label: Optional[str] = None,
    reference_number: Optional[str] = None,
    reason_note: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Sends a cancellation (`لغو سفارش`) or table-transfer (`انتقال میز`) receipt
    to EVERY currently active kitchen printer (`is_active=True` & `is_kitchen_selected=True`).
    Logs every attempt & immutable snapshot in KitchenTicket / KitchenTicketDispatch.
    Never raises on printer failure so the completed cancellation/transfer is preserved.
    """
    from app.models.printer import KitchenPrinter, KitchenTicket, KitchenTicketDispatch
    from app.services.receipt_renderer import (
        build_kitchen_receipt_snapshot,
        extract_short_receipt_number,
        render_kitchen_receipt_html,
    )
    from app.services.print_template_service import get_print_template_settings

    ev = "transfer" if event_type == "transfer" else "cancel"
    now = datetime.datetime.utcnow()
    ticket_num = f"KT-{ev.upper()}-{now.strftime('%Y%m%d%H%M%S%f')[:18]}-{order_id or table_id or 0}"

    active_kitchen_printers = (
        db.query(KitchenPrinter)
        .filter(KitchenPrinter.is_active == True, KitchenPrinter.is_kitchen_selected == True)
        .all()
    )

    normalized_diffs: List[Dict[str, Any]] = []
    for it in (items or []):
        q = float(it.get("quantity") or 1)
        normalized_diffs.append({
            "product_id": it.get("product_id"),
            "title": str(it.get("title") or "آیتم کافه"),
            "quantity": q,
            "new_quantity": q,
            "delta": -q if ev == "cancel" else q,
            "change_type": "cancelled" if ev == "cancel" else "added",
            "status_fa": "لغو شد" if ev == "cancel" else "انتقال میز",
            "notes": it.get("notes"),
        })

    if not normalized_diffs and ev == "transfer":
        normalized_diffs.append({
            "title": f"انتقال کل سفارشات {source_table_label or ''} به {target_table_label or ''}",
            "quantity": 1,
            "new_quantity": 1,
            "delta": 1,
            "change_type": "added",
            "status_fa": "انتقال میز",
            "notes": reason_note,
        })

    ticket = KitchenTicket(
        ticket_number=ticket_num,
        order_id=order_id,
        table_id=table_id,
        table_name=table_label,
        ticket_type=ev,
        raw_content="",
        items_json=json.dumps(normalized_diffs, ensure_ascii=False),
        status="pending",
        created_by_id=actor_id,
        created_at=now,
        recipient_name=actor_name or "پرسنل",
        resend_count=0,
    )
    db.add(ticket)
    db.flush()

    short_num = extract_short_receipt_number(ticket_num, fallback_id=ticket.id)
    ticket.short_receipt_number = short_num

    snapshot = build_kitchen_receipt_snapshot(
        ticket_number=ticket_num,
        ticket_id=ticket.id,
        table_label=table_label,
        recipient_name=actor_name or "پرسنل",
        items=normalized_diffs,
        is_correction=True,
        event_type=ev,
        source_table_label=source_table_label,
        target_table_label=target_table_label,
        reference_number=reference_number,
        reason_note=reason_note,
        created_at=datetime.datetime.utcnow(),
        printer_names=[p.name for p in active_kitchen_printers],
        printer_ids=[p.id for p in active_kitchen_printers],
    )
    tpl = get_print_template_settings(db)
    r_font = tpl.get("receipt_font_family") or "Vazirmatn"
    r_size = int(tpl.get("receipt_font_size") or 20)
    rendered_html = render_kitchen_receipt_html(
        snapshot,
        font_family=r_font,
        font_size=r_size,
        paper_width="80mm",
    )
    ticket.snapshot_json = json.dumps(snapshot, ensure_ascii=False)
    ticket.rendered_html = rendered_html
    ticket.raw_content = format_kitchen_ticket_text(
        ticket_number=short_num,
        table_name=table_label,
        diffs=normalized_diffs,
        user_name=actor_name or "پرسنل",
        ticket_type="change",
    )
    db.flush()

    attempted = len(active_kitchen_printers)
    succeeded = 0
    failed = 0
    errors: List[str] = []
    browser_htmls: List[str] = []

    if attempted == 0:
        ticket.status = "submitted"
        db.commit()
        return {
            "ticket_id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "printers_attempted": 0,
            "printers_succeeded": 0,
            "printers_failed": 0,
            "has_browser_printer": True,
            "browser_htmls": [rendered_html],
            "errors": [],
            "message": "هیچ چاپگر فعال آشپزخانه‌ای تعریف نشده است؛ فیش در تاریخچه ثبت و آماده چاپ مرورگر شد.",
        }

    for pr in active_kitchen_printers:
        dispatch = KitchenTicketDispatch(
            ticket_id=ticket.id,
            printer_id=pr.id,
            printer_name=pr.name,
            status="pending",
            attempts=1,
            last_attempt_at=datetime.datetime.utcnow(),
        )
        db.add(dispatch)
        try:
            ok, err, b_html = send_kitchen_snapshot_to_printer(
                pr,
                snapshot,
                font_family=r_font,
                font_size=r_size,
            )
            if ok:
                succeeded += 1
                dispatch.status = "printed" if not b_html else "submitted"
                dispatch.error_message = None
                if b_html:
                    browser_htmls.append(b_html)
            else:
                failed += 1
                dispatch.status = "failed"
                dispatch.error_message = err or "خطای نامشخص چاپگر"
                errors.append(f"{pr.name}: {dispatch.error_message}")
        except Exception as exc:
            failed += 1
            dispatch.status = "failed"
            dispatch.error_message = f"خطا در چاپ روی «{pr.name}»: {type(exc).__name__}"
            errors.append(dispatch.error_message)

    if failed == 0:
        ticket.status = "printed"
    elif succeeded > 0:
        ticket.status = "partial_failed"
    else:
        ticket.status = "failed"
        ticket.error_message = " | ".join(errors)[:450]

    db.commit()
    return {
        "ticket_id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "printers_attempted": attempted,
        "printers_succeeded": succeeded,
        "printers_failed": failed,
        "has_browser_printer": len(browser_htmls) > 0,
        "browser_htmls": browser_htmls,
        "errors": errors,
        "message": (
            f"فیش {'انتقال میز' if ev == 'transfer' else 'لغو سفارش'} به {succeeded} چاپگر آشپزخانه ارسال شد."
            if failed == 0
            else f"عملیات انجام شد، اما ارسال فیش به {failed} چاپگر ناموفق بود: {'؛ '.join(errors)}"
        ),
    }
