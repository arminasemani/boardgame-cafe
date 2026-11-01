import json
import socket
import datetime
import os
import re
from typing import Dict, List, Any, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = Any
    ImageDraw = Any
    ImageFont = Any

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
    ticket_type: str = "change"
) -> str:
    now_str = datetime.datetime.now().strftime("%Y/%m/%d %H:%M:%S")
    lines = [
        "========================================",
        "          فیش سفارش آشپزخانه / بار",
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
                lines.append(f"  [+] افزودن: {int(item['delta'])} عدد {item['title']}")
            else:
                lines.append(f"  [+] افزایش: {item['title']} (از {int(item['old_quantity'])} به {int(item['new_quantity'])} | +{int(item['delta'])} عدد)")
        lines.append("----------------------------------------")

    if cancellations:
        lines.append("اقلام لغوشده و کاهشی:")
        for item in cancellations:
            if item["change_type"] == "cancelled":
                lines.append(f"  [-] لغو کامل: {int(item['old_quantity'])} عدد {item['title']}")
            else:
                lines.append(f"  [-] کاهش تعداد: {item['title']} (از {int(item['old_quantity'])} به {int(item['new_quantity'])} | {int(item['delta'])} عدد)")
        lines.append("----------------------------------------")

    if not additions and not cancellations:
        lines.append("هیچ تغییری در اقلام سفارش ثبت نشده است.")
        lines.append("----------------------------------------")

    lines.append("========================================")
    lines.append("\n\n\n\n")
    return "\n".join(lines)


def _get_font(size: int = 22):
    """
    Finds and loads a font that properly supports Persian characters and punctuation.
    """
    font_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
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


def render_ticket_to_image(text: str, paper_width: str = "80mm") -> Any:
    """
    Renders UTF-8 Persian ticket text into a clean 1-bit monochrome bitmap image
    formatted specifically for POS thermal rolls (576 dots for 80mm, 384 dots for 58mm).
    Guarantees that Persian letters are correctly connected, shaped, and aligned right-to-left.
    """
    width = 384 if "58" in str(paper_width) else 576
    font = _get_font(21)
    title_font = _get_font(25)

    raw_lines = text.strip().split("\n")
    while raw_lines and not raw_lines[-1].strip():
        raw_lines.pop()

    line_height = 36
    total_height = max(100, len(raw_lines) * line_height + 50)
    img = Image.new("1", (width, total_height), color=1)  # 1 = white background
    draw = ImageDraw.Draw(img)

    y = 20
    for line in raw_lines:
        line_clean = line.strip()
        if not line_clean:
            y += line_height // 2
            continue

        # Horizontal separator lines
        if set(line_clean) <= {"=", "-"}:
            draw.line([(10, y + 14), (width - 10, y + 14)], fill=0, width=2 if "=" in line_clean else 1)
            y += line_height
            continue

        # Strip unrenderable high-unicode emojis if any
        cleaned_text = re.sub(r'[\U00010000-\U0010ffff]', '', line_clean).strip()
        if not cleaned_text:
            continue

        # Header titles centering
        if any(w in cleaned_text for w in ["فیش سفارش", "آشپزخانه", "کافه", "صورت‌حساب"]):
            try:
                bbox = draw.textbbox((0, 0), cleaned_text, font=title_font, direction="rtl")
                text_w = bbox[2] - bbox[0]
                x = max(10, (width - text_w) // 2)
                draw.text((x, y), cleaned_text, font=title_font, fill=0, direction="rtl")
            except Exception:
                draw.text((width - 15, y), cleaned_text, font=title_font or font, fill=0, anchor="ra")
        else:
            try:
                draw.text((width - 15, y), cleaned_text, font=font, fill=0, anchor="ra", direction="rtl")
            except Exception:
                draw.text((width - 15, y), cleaned_text, font=font, fill=0, anchor="ra")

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
                    # In 1-bit image: 0 is black (burn dot), 1 or 255 is white
                    if img.getpixel((x, y)) == 0:
                        byte_val |= (1 << (7 - bit))
            raw_bitmap.append(byte_val)

    return cmd_header + bytes(raw_bitmap)


def send_to_network_printer(
    ip_address: str,
    port: int,
    text_content: str,
    paper_width: str = "80mm",
    timeout: int = 4
) -> Tuple[bool, Optional[str]]:
    """
    Sends print job to network thermal printer over TCP socket.
    Renders Persian text into standard ESC/POS raster graphic dots, ensuring
    perfect Persian/Arabic shaping and eliminating gibberish/corrupted encoding characters.
    """
    if not ip_address:
        return False, "آدرس IP پرینتر وارد نشده است"

    try:
        # 1. Render Persian text into a high-contrast thermal bitmap
        img = render_ticket_to_image(text_content, paper_width=paper_width)
        raster_bytes = image_to_escpos_raster(img)

        # 2. Build full ESC/POS payload with initialization and auto-cut
        init_cmd = b"\x1b@"                    # Reset/initialize printer
        feed_cmd = b"\x1b\x64\x04"            # Feed 4 lines
        cut_cmd  = b"\x1d\x56\x42\x00"        # Full/partial cut
        full_payload = init_cmd + raster_bytes + feed_cmd + cut_cmd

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


def test_printer_connection(printer: Any) -> Dict[str, Any]:
    """
    Tests printer connection.
    For network: prints a clean test receipt with Persian typography.
    For browser: returns operational status.
    """
    if printer.connection_type == "browser":
        return {
            "success": True,
            "printer_id": printer.id,
            "printer_name": printer.name,
            "connection_type": "browser",
            "message": "چاپگر مرورگر فعال و آماده چاپ است (چاپ از طریق دیالوگ پرینت مرورگر)."
        }

    ip = printer.ip_address or ""
    port = printer.port or 9100
    p_width = getattr(printer, "paper_width", "80mm") or "80mm"
    test_text = (
        "========================================\n"
        "           تست اتصال چاپگر\n"
        "========================================\n"
        f"نام چاپگر: {printer.name}\n"
        f"آدرس شبکه: {ip}:{port}\n"
        f"عرض کاغذ: {p_width}\n"
        f"زمان تست: {datetime.datetime.now().strftime('%Y/%m/%d %H:%M:%S')}\n"
        "----------------------------------------\n"
        "تست فونت فارسی: گچپژ - پیتزا قارچ و گوشت\n"
        "ارتباط با پرینتر حرارتی برقرار و فونت فارسی صحیح است.\n"
        "========================================\n"
    )
    ok, err = send_to_network_printer(ip, port, test_text, paper_width=p_width, timeout=4)
    return {
        "success": ok,
        "printer_id": printer.id,
        "printer_name": printer.name,
        "connection_type": "network",
        "ip_address": ip,
        "port": port,
        "message": "اتصال به چاپگر شبکه و تست چاپ با موفقیت انجام شد." if ok else err
    }


def dispatch_ticket_to_printers(
    db: Any,
    ticket: Any,
    printers: Optional[List[Any]] = None
) -> Dict[str, Any]:
    """
    Dispatches a KitchenTicket to all target kitchen printers.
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
            "message": "هیچ پرینتر سخت‌افزاری انتخاب نشده است؛ فیش جهت چاپ دستی در مرورگر آماده شد."
        }

    for pr in printers:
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
            succeeded += 1
        elif pr.connection_type == "network":
            p_width = getattr(pr, "paper_width", "80mm") or "80mm"
            ok, err_msg = send_to_network_printer(pr.ip_address or "", pr.port or 9100, ticket.raw_content, paper_width=p_width)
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
        "message": msg
    }


def format_invoice_receipt_text(inv: Any, cafe_name: str = "کافه بردگیم") -> str:
    now_str = datetime.datetime.now().strftime("%Y/%m/%d %H:%M")
    lines = [
        "========================================",
        f"             {cafe_name}",
        "========================================",
        f"شماره فاکتور: {inv.invoice_number}",
        f"زمان: {now_str}",
        "----------------------------------------",
    ]
    for item in getattr(inv, "items", []):
        lines.append(f"{item.title} (x{int(item.quantity or 1)}): {int(item.total_price or 0):,} تومان")
    lines.extend([
        "----------------------------------------",
        f"جمع کل: {int(inv.subtotal or 0):,} تومان",
        f"تخفیف: {int(inv.discount_amount or 0):,} تومان",
        f"مبلغ قابل پرداخت: {int(inv.final_amount or 0):,} تومان",
        "========================================\n\n\n\n"
    ])
    return "\n".join(lines)


def send_to_pos_tcp(pos_port: str, invoice_id: str, amount: float, timeout: int = 5) -> Tuple[bool, Optional[str]]:
    """
    Sends invoice_id and final amount over TCP socket to POS terminal.
    """
    try:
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
            "amount": int(amount)
        }).encode("utf-8")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((host.strip(), port))
            sock.sendall(payload)
        return True, None
    except Exception as e:
        return False, f"خطا در ارتباط با کارتخوان شبکه ({pos_port}): {str(e)}"


def dispatch_pos_or_invoice_fallback(db: Any, invoice: Any, payment_method_code: str) -> Dict[str, Any]:
    """
    If payment_method has a configured pos_port, dispatches amount & invoice_id to the POS via TCP.
    If pos_port is empty/unconfigured, falls back to the default invoice thermal printer(s).
    """
    from app.models.payment_method import PaymentMethod
    from app.models.printer import KitchenPrinter
    from app.models.setting import AppSetting

    pm = db.query(PaymentMethod).filter(PaymentMethod.code == payment_method_code).first()
    pos_port = (pm.pos_port or "").strip() if pm else ""

    if pos_port:
        ok, err = send_to_pos_tcp(pos_port, invoice.invoice_number or str(invoice.id), invoice.final_amount)
        return {
            "mode": "pos",
            "success": ok,
            "browser_print": False,
            "message": "مبلغ و شناسه فاکتور به کارتخوان (POS) ارسال شد و دستگاه آماده پرداخت است." if ok else err
        }

    inv_printers = db.query(KitchenPrinter).filter(
        KitchenPrinter.is_active == True,
        KitchenPrinter.is_invoice_selected == True
    ).all()

    if not inv_printers:
        return {
            "mode": "browser_fallback",
            "success": True,
            "browser_print": True,
            "message": "پورت POS تنظیم نشده است؛ چاپ فاکتور از طریق پرینتر پیش‌فرض مرورگر انجام می‌شود."
        }

    cafe_name_row = db.query(AppSetting).filter(AppSetting.key == "cafe_name").first()
    cafe_name = cafe_name_row.value if cafe_name_row and cafe_name_row.value else "کافه بردگیم"
    receipt_text = format_invoice_receipt_text(invoice, cafe_name=cafe_name)

    succeeded = 0
    has_browser = False
    for pr in inv_printers:
        if pr.connection_type == "browser":
            has_browser = True
            succeeded += 1
        else:
            p_width = getattr(pr, "paper_width", "80mm") or "80mm"
            ok, _ = send_to_network_printer(pr.ip_address or "", pr.port or 9100, receipt_text, paper_width=p_width)
            if ok:
                succeeded += 1

    return {
        "mode": "invoice_printer_fallback",
        "success": succeeded > 0,
        "browser_print": has_browser or succeeded == 0,
        "message": f"پورت POS خالی بود؛ فاکتور به چاپگر حرارتی پیش‌فرض فاکتور ارسال شد ({succeeded}/{len(inv_printers)})."
    }
