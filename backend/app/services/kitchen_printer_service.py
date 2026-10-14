import json
import socket
import datetime
from typing import Dict, List, Any, Optional, Tuple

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
    Returns list of item diff dicts:
    [
        {
            "title": "قهوه اسپرسو",
            "old_quantity": 3.0,
            "new_quantity": 4.0,
            "delta": 1.0,
            "change_type": "increased"  # "added" | "increased" | "decreased" | "cancelled"
        }
    ]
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
        "          🎲 فیش سفارش آشپزخانه / بار",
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
        lines.append("🟢 اقلام افزایشی و جدید:")
        for item in additions:
            if item["change_type"] == "added":
                lines.append(f"  [+] افزودن: {int(item['delta'])} عدد {item['title']}")
            else:
                lines.append(f"  [+] افزایش: {item['title']} (از {int(item['old_quantity'])} به {int(item['new_quantity'])} | +{int(item['delta'])} عدد)")
        lines.append("----------------------------------------")

    if cancellations:
        lines.append("🔴 اقلام لغوشده و کاهشی:")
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
    lines.append("\n\n\n\n")  # Feed for paper cut
    return "\n".join(lines)

def send_to_network_printer(ip_address: str, port: int, text_content: str, timeout: int = 3) -> Tuple[bool, Optional[str]]:
    """
    Sends raw text content to network thermal printer over TCP socket.
    Returns (success, error_message)
    """
    if not ip_address:
        return False, "آدرس IP پرینتر وارد نشده است"

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((ip_address.strip(), port))
        
        # ESC/POS Initialize: ESC @
        init_cmd = b"\x1b@"
        # Encode UTF-8
        data = init_cmd + text_content.encode("utf-8", errors="replace")
        # ESC/POS Paper cut command: GS V 66 0
        cut_cmd = b"\x1d\x56\x42\x00"
        
        sock.sendall(data + cut_cmd)
        sock.close()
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
    For network: tests TCP socket connection.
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

    # Network socket test
    ip = printer.ip_address or ""
    port = printer.port or 9100
    ok, err = send_to_network_printer(ip, port, f"تست اتصال چاپگر {printer.name}\n\n", timeout=3)
    return {
        "success": ok,
        "printer_id": printer.id,
        "printer_name": printer.name,
        "connection_type": "network",
        "ip_address": ip,
        "port": port,
        "message": "اتصال به چاپگر شبکه با موفقیت برقرار شد" if ok else err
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
        # Default fallback to browser printing if no physical printers are configured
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
            ok, err_msg = send_to_network_printer(pr.ip_address or "", pr.port or 9100, ticket.raw_content)
            if ok:
                dispatch.status = "printed"
                dispatch.error_message = None
                succeeded += 1
            else:
                dispatch.status = "failed"
                dispatch.error_message = err_msg
                failed += 1

    # Update overall ticket status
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
