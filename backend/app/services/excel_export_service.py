import io
import datetime
from typing import List, Any, Dict
import xml.sax.saxutils

from app.core.currency import currency_label, normalize_currency_mode, to_display
from app.core.jalali import format_date_shamsi_local
from app.core.time_utils import to_tehran_naive


def _extract_invoice_and_items_data(invoices: List[Any], currency_mode: str = "toman"):
    mode = normalize_currency_mode(currency_mode)
    invoices_rows = []
    items_rows = []

    for inv in invoices:
        num = getattr(inv, "invoice_number", None) or f"INV-{getattr(inv, 'id', 1)}"
        cust_name = inv.customer.name if getattr(inv, "customer", None) and inv.customer else "مشتری آزاد / مهمان"
        
        c_at = getattr(inv, "created_at", None) or datetime.datetime.utcnow()
        c_at_tehran = to_tehran_naive(c_at)
        date_str = c_at_tehran.strftime("%Y-%m-%d")
        time_str = c_at_tehran.strftime("%H:%M")
        
        table_str = ""
        if getattr(inv, "table", None) and inv.table:
            table_str = f"T{inv.table.table_number}"
        elif getattr(inv, "table_id", None):
            table_str = f"T{inv.table_id}"
        else:
            table_str = "—"

        bg_fee = to_display(float(getattr(inv, "game_service_fee", 0.0) or 0.0), mode)
        coffee_fee = to_display(float(getattr(inv, "orders_fee", 0.0) or 0.0), mode)
        discount = to_display(float(getattr(inv, "discount_amount", 0.0) or 0.0), mode)
        from app.services.payment_allocation_service import format_payment_breakdown_fa, resolve_payment_method_label
        pm_rows = format_payment_breakdown_fa(None, inv)
        if len(pm_rows) > 1:
            pay_method = " + ".join(f"{r['label']} ({int(round(to_display(r['amount'], mode))):,})" for r in pm_rows)
        elif pm_rows:
            pay_method = pm_rows[0]["label"]
        else:
            pay_method = resolve_payment_method_label(None, getattr(inv, "payment_method", "card"))
        
        invoices_rows.append({
            "number": num,
            "customer_name": cust_name,
            "date": date_str,
            "time": time_str,
            "table": table_str,
            "boardgame_fee": bg_fee,
            "coffee_fee": coffee_fee,
            "discount": discount,
            "pay_method": pay_method
        })

        # Items (grouped cleanly per invoice without mutating historical DB rows)
        from app.services.order_grouping_service import group_invoice_items_for_display
        inv_items = getattr(inv, "items", []) or []
        if inv_items:
            grouped_export_items = group_invoice_items_for_display(inv_items)
            for it in grouped_export_items:
                cat = "Cafe" if it.get("item_type") == "product" else "Boardgame"
                q = float(it.get("quantity", 1.0) or 1.0)
                qty_val = int(q) if q.is_integer() else round(q, 1)
                u_price = to_display(float(it.get("unit_price", 0.0) or 0.0), mode)
                item_label = it.get("title", "آیتم")
                if it.get("notes") and cat == "Cafe":
                    item_label = f"{item_label} ({it['notes']})"
                items_rows.append({
                    "number": num,
                    "item_name": item_label,
                    "category": cat,
                    "qty": qty_val,
                    "unit_price": u_price
                })
        else:
            if bg_fee > 0:
                items_rows.append({
                    "number": num,
                    "item_name": "ورودی بازی بردگیم",
                    "category": "Boardgame",
                    "qty": 1,
                    "unit_price": bg_fee
                })
            if coffee_fee > 0:
                items_rows.append({
                    "number": num,
                    "item_name": "سفارشات کافه",
                    "category": "Cafe",
                    "qty": 1,
                    "unit_price": coffee_fee
                })
            if bg_fee == 0 and coffee_fee == 0:
                items_rows.append({
                    "number": num,
                    "item_name": "سایر خدمات",
                    "category": "Boardgame",
                    "qty": 1,
                    "unit_price": 0.0
                })

    return invoices_rows, items_rows


def _build_with_openpyxl(invoices_rows, items_rows, export_type="all") -> bytes:
    import openpyxl
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()

    if export_type in ["all", "invoices"]:
        ws1 = wb.active
        ws1.title = "Invoices"
        ws1.views.sheetView[0].rightToLeft = False

        headers1 = [
            "Number", "Customer_name", "Date", "Time", "Table",
            "Boardgame_Fee", "Coffee_Fee", "Discount", "Pay_method", "Total_fee"
        ]
        ws1.append(headers1)

        for r_idx, inv in enumerate(invoices_rows, start=2):
            # Formula: Total_fee = Boardgame_Fee + Coffee_Fee - Discount
            total_formula = f"=F{r_idx}+G{r_idx}-H{r_idx}"
            ws1.append([
                inv["number"],
                inv["customer_name"],
                inv["date"],
                inv["time"],
                inv["table"],
                inv["boardgame_fee"],
                inv["coffee_fee"],
                inv["discount"],
                inv["pay_method"],
                total_formula
            ])

        max_r1 = max(len(invoices_rows) + 1, 2)
        tab1 = Table(displayName="tblInvoices", ref=f"A1:J{max_r1}")
        tab1.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
        ws1.add_table(tab1)

        for r in range(2, max_r1 + 1):
            for col_idx in [6, 7, 8, 10]:
                col_letter = get_column_letter(col_idx)
                ws1[f"{col_letter}{r}"].number_format = "#,##0"

        for col in ws1.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws1.column_dimensions[col_letter].width = max(max_len + 4, 12)

    if export_type in ["all", "items"]:
        if export_type == "items":
            ws2 = wb.active
            ws2.title = "InvoiceItems"
        else:
            ws2 = wb.create_sheet(title="InvoiceItems")
        ws2.views.sheetView[0].rightToLeft = False

        headers2 = ["Number", "Item_Name", "Category", "Qty", "Unit_Price", "Line_Total"]
        ws2.append(headers2)

        for r_idx, it in enumerate(items_rows, start=2):
            # Formula: Line_Total = Qty * Unit_Price (standard relative cell reference to avoid #REF!)
            line_formula = f"=D{r_idx}*E{r_idx}"
            ws2.append([
                it["number"],
                it["item_name"],
                it["category"],
                it["qty"],
                it["unit_price"],
                line_formula
            ])

        max_r2 = max(len(items_rows) + 1, 2)
        tab2 = Table(displayName="tblItems", ref=f"A1:F{max_r2}")
        tab2.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws2.add_table(tab2)

        for r in range(2, max_r2 + 1):
            ws2[f"E{r}"].number_format = "#,##0"
            ws2[f"F{r}"].number_format = "#,##0"

        for col in ws2.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws2.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_pure_python(invoices_rows, items_rows, export_type="all") -> bytes:
    import zipfile

    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/tables/table1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.table+xml"/>
  <Override PartName="/xl/tables/table2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.table+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    workbook_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Invoices" sheetId="1" r:id="rId1"/>
    <sheet name="InvoiceItems" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>"""

    workbook_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
  <fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
  <borders count="1"><border><left/><right/><top/><bottom/></border></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
</styleSheet>"""

    sheet1_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/table" Target="../tables/table1.xml"/>
</Relationships>"""

    sheet2_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/table" Target="../tables/table2.xml"/>
</Relationships>"""

    def esc(s):
        return xml.sax.saxutils.escape(str(s) if s is not None else "")

    inv_headers = ["Number", "Customer_name", "Date", "Time", "Table", "Boardgame_Fee", "Coffee_Fee", "Discount", "Pay_method", "Total_fee"]
    cols1 = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"]
    
    rows1 = []
    hdr_cells1 = "".join(f'<c r="{col}1" t="inlineStr"><is><t>{esc(h)}</t></is></c>' for col, h in zip(cols1, inv_headers))
    rows1.append(f'<row r="1">{hdr_cells1}</row>')
    
    for r_idx, inv in enumerate(invoices_rows, start=2):
        row_vals = [
            inv["number"], inv["customer_name"], inv["date"], inv["time"], inv["table"],
            inv["boardgame_fee"], inv["coffee_fee"], inv["discount"], inv["pay_method"], None
        ]
        calc_tot = round(inv["boardgame_fee"] + inv["coffee_fee"] - inv["discount"], 2)
        cells = []
        for c_idx, val in enumerate(row_vals):
            col = cols1[c_idx]
            cr = f"{col}{r_idx}"
            if c_idx == 9:
                cells.append(f'<c r="{cr}"><f>F{r_idx}+G{r_idx}-H{r_idx}</f><v>{calc_tot}</v></c>')
            elif isinstance(val, (int, float)):
                cells.append(f'<c r="{cr}"><v>{val}</v></c>')
            else:
                cells.append(f'<c r="{cr}" t="inlineStr"><is><t>{esc(val)}</t></is></c>')
        rows1.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    max_r1 = max(len(invoices_rows) + 1, 2)
    s1_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <dimension ref="A1:J{max_r1}"/>
  <sheetData>{"".join(rows1)}</sheetData>
  <tableParts count="1"><tablePart r:id="rId1"/></tableParts>
</worksheet>"""

    t1_cols = "".join(f'<tableColumn id="{i+1}" name="{esc(h)}"/>' for i, h in enumerate(inv_headers))
    t1_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<table xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" id="1" name="tblInvoices" displayName="tblInvoices" ref="A1:J{max_r1}" totalsRowShown="0">
  <autoFilter ref="A1:J{max_r1}"/>
  <tableColumns count="10">{t1_cols}</tableColumns>
  <tableStyleInfo name="TableStyleMedium9" showFirstColumn="0" showLastColumn="0" showRowStripes="1" showColumnStripes="0"/>
</table>"""

    item_headers = ["Number", "Item_Name", "Category", "Qty", "Unit_Price", "Line_Total"]
    cols2 = ["A", "B", "C", "D", "E", "F"]
    rows2 = []
    hdr_cells2 = "".join(f'<c r="{col}1" t="inlineStr"><is><t>{esc(h)}</t></is></c>' for col, h in zip(cols2, item_headers))
    rows2.append(f'<row r="1">{hdr_cells2}</row>')

    for r_idx, it in enumerate(items_rows, start=2):
        row_vals = [it["number"], it["item_name"], it["category"], it["qty"], it["unit_price"], None]
        calc_line = round(it["qty"] * it["unit_price"], 2)
        cells = []
        for c_idx, val in enumerate(row_vals):
            col = cols2[c_idx]
            cr = f"{col}{r_idx}"
            if c_idx == 5:
                cells.append(f'<c r="{cr}"><f>D{r_idx}*E{r_idx}</f><v>{calc_line}</v></c>')
            elif isinstance(val, (int, float)):
                cells.append(f'<c r="{cr}"><v>{val}</v></c>')
            else:
                cells.append(f'<c r="{cr}" t="inlineStr"><is><t>{esc(val)}</t></is></c>')
        rows2.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    max_r2 = max(len(items_rows) + 1, 2)
    s2_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <dimension ref="A1:F{max_r2}"/>
  <sheetData>{"".join(rows2)}</sheetData>
  <tableParts count="1"><tablePart r:id="rId1"/></tableParts>
</worksheet>"""

    t2_cols = "".join(f'<tableColumn id="{i+1}" name="{esc(h)}"/>' for i, h in enumerate(item_headers))
    t2_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<table xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" id="2" name="tblItems" displayName="tblItems" ref="A1:F{max_r2}" totalsRowShown="0">
  <autoFilter ref="A1:F{max_r2}"/>
  <tableColumns count="6">{t2_cols}</tableColumns>
  <tableStyleInfo name="TableStyleMedium2" showFirstColumn="0" showLastColumn="0" showRowStripes="1" showColumnStripes="0"/>
</table>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("xl/workbook.xml", workbook_xml)
        z.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        z.writestr("xl/styles.xml", styles_xml)
        z.writestr("xl/worksheets/sheet1.xml", s1_xml)
        z.writestr("xl/worksheets/_rels/sheet1.xml.rels", sheet1_rels)
        z.writestr("xl/tables/table1.xml", t1_xml)
        z.writestr("xl/worksheets/sheet2.xml", s2_xml)
        z.writestr("xl/worksheets/_rels/sheet2.xml.rels", sheet2_rels)
        z.writestr("xl/tables/table2.xml", t2_xml)

    return buf.getvalue()


def build_invoices_excel(invoices: List[Any], export_type: str = "all", currency_mode: str = "toman") -> bytes:
    inv_rows, itm_rows = _extract_invoice_and_items_data(invoices, currency_mode=currency_mode)
    try:
        return _build_with_openpyxl(inv_rows, itm_rows, export_type=export_type)
    except ImportError:
        return _build_pure_python(inv_rows, itm_rows, export_type=export_type)


def build_boardgames_report_excel(game_stats: List[Dict[str, Any]], completed_sessions: List[Dict[str, Any]]) -> bytes:
    import openpyxl
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()

    # Sheet 1: خلاصه کارکرد تمام بردگیم‌ها
    ws1 = wb.active
    ws1.title = "خلاصه کارکرد بردگیم‌ها"
    ws1.views.sheetView[0].rightToLeft = False

    headers1 = [
        "رتبه", "نام بردگیم", "نام انگلیسی", "دسته‌بندی",
        "تعداد دفعات بازی", "مجموع ساعات بازی (ساعت)", "وضعیت موجودی"
    ]
    ws1.append(headers1)

    if game_stats:
        for idx, g in enumerate(game_stats, start=1):
            ws1.append([
                idx,
                g.get("persian_name") or g.get("name") or "—",
                g.get("name") or "—",
                g.get("category") or "عمومی",
                int(g.get("times_played", 0)),
                float(g.get("play_hours", 0.0)),
                g.get("status") or "Available"
            ])
    else:
        ws1.append([1, "هیچ داده‌ای یافت نشد", "—", "—", 0, 0.0, "—"])

    max_r1 = max(len(game_stats) + 1, 2)
    tab1 = Table(displayName="tblBoardgamesSummary", ref=f"A1:G{max_r1}")
    tab1.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
    ws1.add_table(tab1)

    for r in range(2, max_r1 + 1):
        ws1[f"E{r}"].number_format = "#,##0"
        ws1[f"F{r}"].number_format = "0.0"

    for col in ws1.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws1.column_dimensions[col_letter].width = max(max_len + 5, 14)

    # Sheet 2: لیست کامل نشست‌ها
    ws2 = wb.create_sheet(title="فهرست کامل نشست‌ها")
    ws2.views.sheetView[0].rightToLeft = False

    headers2 = [
        "شماره نشست", "نام بردگیم", "شماره میز", "تعداد بازیکنان",
        "تاریخ و زمان شروع", "تاریخ و زمان پایان", "مدت زمان (دقیقه)", "مدت زمان (ساعت)", "وضعیت"
    ]
    ws2.append(headers2)

    if completed_sessions:
        for s in completed_sessions:
            ws2.append([
                s.get("session_id", "—"),
                s.get("boardgame_name", "—"),
                s.get("table_number", "—"),
                int(s.get("players_count", 0)),
                s.get("start_time", "—"),
                s.get("end_time", "—"),
                float(s.get("duration_minutes", 0.0)),
                float(s.get("duration_hours", 0.0)),
                s.get("status", "تکمیل‌شده")
            ])
    else:
        ws2.append([1, "هیچ نشستی ثبت نشده است", "—", 0, "—", "—", 0.0, 0.0, "—"])

    max_r2 = max(len(completed_sessions) + 1, 2)
    tab2 = Table(displayName="tblCompletedSessions", ref=f"A1:I{max_r2}")
    tab2.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws2.add_table(tab2)

    for r in range(2, max_r2 + 1):
        ws2[f"D{r}"].number_format = "#,##0"
        ws2[f"G{r}"].number_format = "0.0"
        ws2[f"H{r}"].number_format = "0.0"

    for col in ws2.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws2.column_dimensions[col_letter].width = max(max_len + 5, 14)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_popular_cafe_items_excel(items_list: List[Dict[str, Any]], categories_list: List[Dict[str, Any]], currency_mode: str = "toman") -> bytes:
    mode = normalize_currency_mode(currency_mode)
    cur_lbl = currency_label(mode)
    import openpyxl
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()

    # Sheet 1: رتبه‌بندی کامل اقلام محبوب کافه
    ws1 = wb.active
    ws1.title = "رتبه‌بندی اقلام کافه"
    ws1.views.sheetView[0].rightToLeft = False

    headers1 = [
        "رتبه", "نام آیتم کافه", "دسته‌بندی منو", f"قیمت واحد ({cur_lbl})",
        "تعداد سفارش / فروش", f"مجموع درآمد ({cur_lbl})", "سهم از کل فروش (درصد)", "وضعیت موجودی"
    ]
    ws1.append(headers1)

    if items_list:
        for idx, it in enumerate(items_list, start=1):
            avail_str = "موجود" if it.get("is_available", True) else "ناموجود"
            qty = float(it.get("quantity", 0))
            qty_val = int(qty) if qty.is_integer() else round(qty, 1)
            ws1.append([
                idx,
                it.get("title", "—"),
                it.get("category", "عمومی"),
                to_display(float(it.get("price", 0.0)), mode),
                qty_val,
                to_display(float(it.get("revenue", 0.0)), mode),
                float(it.get("percentage_of_cafe_sales", 0.0)),
                avail_str
            ])
    else:
        ws1.append([1, "هیچ آیتمی فروخته نشده است", "—", 0.0, 0, 0.0, 0.0, "—"])

    max_r1 = max(len(items_list) + 1, 2)
    tab1 = Table(displayName="tblPopularCafeItems", ref=f"A1:H{max_r1}")
    tab1.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
    ws1.add_table(tab1)

    for r in range(2, max_r1 + 1):
        ws1[f"D{r}"].number_format = "#,##0"
        ws1[f"E{r}"].number_format = "#,##0"
        ws1[f"F{r}"].number_format = "#,##0"
        ws1[f"G{r}"].number_format = "0.0"

    for col in ws1.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws1.column_dimensions[col_letter].width = max(max_len + 5, 14)

    # Sheet 2: سهم دسته‌بندی‌های منو
    ws2 = wb.create_sheet(title="سهم دسته‌بندی‌های منو")
    ws2.views.sheetView[0].rightToLeft = False

    headers2 = [
        "رتبه", "دسته‌بندی منو", "تعداد کل سفارشات", f"مجموع درآمد ({cur_lbl})", "سهم از کل فروش (درصد)"
    ]
    ws2.append(headers2)

    if categories_list:
        for idx, c in enumerate(categories_list, start=1):
            c_qty = float(c.get("quantity", 0))
            c_qty_val = int(c_qty) if c_qty.is_integer() else round(c_qty, 1)
            ws2.append([
                idx,
                c.get("category", "عمومی"),
                c_qty_val,
                to_display(float(c.get("revenue", 0.0)), mode),
                float(c.get("percentage", 0.0))
            ])
    else:
        ws2.append([1, "هیچ دسته‌ای یافت نشد", 0, 0.0, 0.0])

    max_r2 = max(len(categories_list) + 1, 2)
    tab2 = Table(displayName="tblCafeCategoriesSummary", ref=f"A1:E{max_r2}")
    tab2.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws2.add_table(tab2)

    for r in range(2, max_r2 + 1):
        ws2[f"C{r}"].number_format = "#,##0"
        ws2[f"D{r}"].number_format = "#,##0"
        ws2[f"E{r}"].number_format = "0.0"

    for col in ws2.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws2.column_dimensions[col_letter].width = max(max_len + 5, 14)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_tables_report_excel(
    tables_stats: List[Dict[str, Any]],
    detailed_sessions: List[Dict[str, Any]],
    normal_cafe_mode: bool = False,
    currency_mode: str = "toman",
) -> bytes:
    mode = normalize_currency_mode(currency_mode)
    cur_lbl = currency_label(mode)
    import openpyxl
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()

    if normal_cafe_mode:
        ws1 = wb.active
        ws1.title = "کارکرد میزهای کافه"
        ws1.views.sheetView[0].rightToLeft = True
        headers1 = [
            "شماره میز", "ظرفیت (نفر)", "وضعیت فعلی میز",
            "تعداد سرویس / فاکتور", f"مجموع فروش کافه ({cur_lbl})", f"میانگین هر فاکتور ({cur_lbl})"
        ]
        ws1.append(headers1)
        cafe_status_map = {
            "Available": "خالی و آماده",
            "Occupied": "میز فعال",
            "Non-boardgame": "میز فعال",
            "غیر بردگیم": "میز فعال",
            "Reserved": "رزرو شده",
            "Cleaning": "در حال نظافت",
            "Out of service": "خارج از سرویس",
        }
        if tables_stats:
            for t in tables_stats:
                st = cafe_status_map.get(t.get("status"), t.get("status") or "خالی")
                ws1.append([
                    f"میز {t.get('table_number')}",
                    int(t.get("capacity", 4)),
                    st,
                    int(t.get("sessions_count", 0)),
                    to_display(float(t.get("total_revenue", 0.0)), mode),
                    to_display(float(t.get("avg_revenue", 0.0)), mode),
                ])
        else:
            ws1.append(["میز —", 0, "—", 0, 0.0, 0.0])
        max_r1 = max(len(tables_stats) + 1, 2)
        tab1 = Table(displayName="tblCafeTablesSummary", ref=f"A1:F{max_r1}")
        tab1.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
        ws1.add_table(tab1)
        for r in range(2, max_r1 + 1):
            ws1[f"B{r}"].number_format = "0"
            ws1[f"D{r}"].number_format = "#,##0"
            ws1[f"E{r}"].number_format = "#,##0"
            ws1[f"F{r}"].number_format = "#,##0"
        for col in ws1.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            ws1.column_dimensions[get_column_letter(col[0].column)].width = max(max_len + 5, 14)

        ws2 = wb.create_sheet(title="ریز فاکتورهای میزها")
        ws2.views.sheetView[0].rightToLeft = True
        ws2.append(["شماره میز", "شماره فاکتور", "نام مشتری", "تاریخ و ساعت", f"فروش کافه ({cur_lbl})", f"مبلغ نهایی ({cur_lbl})"])
        if detailed_sessions:
            for s in detailed_sessions:
                ws2.append([
                    f"میز {s.get('table_number')}",
                    s.get("invoice_id", "—"),
                    s.get("customer_name", "مهمان کافه"),
                    s.get("created_at", "—"),
                    to_display(float(s.get("cafe_revenue", 0.0)), mode),
                    to_display(float(s.get("final_amount", 0.0)), mode),
                ])
        else:
            ws2.append(["میز —", "—", "هیچ فاکتوری ثبت نشده است", "—", 0.0, 0.0])
        max_r2 = max(len(detailed_sessions) + 1, 2)
        tab2 = Table(displayName="tblCafeTableInvoices", ref=f"A1:F{max_r2}")
        tab2.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws2.add_table(tab2)
        for r in range(2, max_r2 + 1):
            ws2[f"E{r}"].number_format = "#,##0"
            ws2[f"F{r}"].number_format = "#,##0"
        for col in ws2.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            ws2.column_dimensions[get_column_letter(col[0].column)].width = max(max_len + 5, 14)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # Sheet 1: کارکرد تمام میزها
    ws1 = wb.active
    ws1.title = "کارکرد تمام میزها"
    ws1.views.sheetView[0].rightToLeft = False

    headers1 = [
        "شماره میز", "ظرفیت (نفر)", "وضعیت فعلی میز",
        "تعداد کل بازی‌ها (نشست‌های تکمیل‌شده)", "مجموع ساعت اشغال میز (ساعت)", "میانگین مدت هر نشست (دقیقه)"
    ]
    ws1.append(headers1)

    status_map = {
        "Available": "خالی و آماده",
        "Occupied": "در حال بازی",
        "Reserved": "رزرو شده",
        "Cleaning": "در حال نظافت",
        "Out of service": "خارج از سرویس"
    }

    if tables_stats:
        for t in tables_stats:
            st = status_map.get(t.get("status"), t.get("status") or "خالی")
            ws1.append([
                f"میز {t.get('table_number')}",
                int(t.get("capacity", 4)),
                st,
                int(t.get("sessions_count", 0)),
                float(t.get("total_hours", 0.0)),
                float(t.get("avg_session_minutes", 0.0))
            ])
    else:
        ws1.append(["میز —", 0, "—", 0, 0.0, 0.0])

    max_r1 = max(len(tables_stats) + 1, 2)
    tab1 = Table(displayName="tblTablesSummary", ref=f"A1:F{max_r1}")
    tab1.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
    ws1.add_table(tab1)

    for r in range(2, max_r1 + 1):
        ws1[f"B{r}"].number_format = "0"
        ws1[f"D{r}"].number_format = "#,##0"
        ws1[f"E{r}"].number_format = "0.0"
        ws1[f"F{r}"].number_format = "0.0"

    for col in ws1.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws1.column_dimensions[col_letter].width = max(max_len + 5, 14)

    # Sheet 2: ریز نشست‌های تکمیل‌شده میزها
    ws2 = wb.create_sheet(title="ریز نشست‌های میزها")
    ws2.views.sheetView[0].rightToLeft = False

    headers2 = [
        "شماره میز", "شماره نشست", "نام بردگیم", "تعداد بازیکنان",
        "تاریخ و زمان شروع", "تاریخ و زمان پایان", "مدت زمان (دقیقه)", "مدت زمان (ساعت)"
    ]
    ws2.append(headers2)

    if detailed_sessions:
        for s in detailed_sessions:
            ws2.append([
                f"میز {s.get('table_number')}",
                s.get("session_id", "—"),
                s.get("boardgame_name", "—"),
                int(s.get("players_count", 0)),
                s.get("start_time", "—"),
                s.get("end_time", "—"),
                float(s.get("duration_minutes", 0.0)),
                float(s.get("duration_hours", 0.0))
            ])
    else:
        ws2.append(["میز —", "—", "هیچ نشستی ثبت نشده است", 0, "—", "—", 0.0, 0.0])

    max_r2 = max(len(detailed_sessions) + 1, 2)
    tab2 = Table(displayName="tblTableSessionsDetail", ref=f"A1:H{max_r2}")
    tab2.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws2.add_table(tab2)

    for r in range(2, max_r2 + 1):
        ws2[f"D{r}"].number_format = "0"
        ws2[f"G{r}"].number_format = "0.0"
        ws2[f"H{r}"].number_format = "0.0"

    for col in ws2.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws2.column_dimensions[col_letter].width = max(max_len + 5, 14)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_employee_shifts_excel(
    shifts: List[Dict[str, Any]],
    start_date_jalali: str = "",
    end_date_jalali: str = "",
) -> bytes:
    """
    Builds a formatted Persian RTL .xlsx Excel file for filtered employee shifts.
    """
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    role_labels = {
        "admin": "مدیرکل",
        "manager": "مدیر",
        "staff": "پرسنل",
    }

    wb = Workbook()
    ws = wb.active
    ws.title = "شیفت‌های پرسنل"
    ws.sheet_view.rightToLeft = True

    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    title_font = Font(name="Tahoma", size=13, bold=True, color="FFFFFF")
    title_fill = PatternFill(start_color="92400E", end_color="92400E", fill_type="solid")
    sub_font = Font(name="Tahoma", size=10, bold=True, color="334155")
    sub_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
    header_font = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    cell_font = Font(name="Tahoma", size=10, color="0F172A")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    total_font = Font(name="Tahoma", size=10, bold=True, color="0F172A")
    total_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")

    headers = [
        "ردیف",
        "نام پرسنل",
        "نقش",
        "تاریخ شروع (شمسی)",
        "ساعت ورود",
        "تاریخ پایان (شمسی)",
        "ساعت خروج",
        "مدت (ساعت)",
        "مدت (دقیقه)",
        "وضعیت",
        "توضیحات",
    ]
    col_count = len(headers)

    # Title Row
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col_count)
    title_cell = ws.cell(row=1, column=1, value="گزارش شیفت‌های کاری پرسنل")
    title_cell.font = title_font
    title_cell.fill = title_fill
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    # Filter Metadata Row
    period_label = (
        f"بازه تاریخ شمسی: از {start_date_jalali or 'ابتدا'} تا {end_date_jalali or 'اکنون'}"
    )
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=col_count)
    sub_cell = ws.cell(row=2, column=1, value=period_label)
    sub_cell.font = sub_font
    sub_cell.fill = sub_fill
    sub_cell.alignment = Alignment(horizontal="right", vertical="center")
    ws.row_dimensions[2].height = 22

    # Headers Row
    header_row = 3
    ws.row_dimensions[header_row].height = 24
    for col_idx, h_text in enumerate(headers, start=1):
        c = ws.cell(row=header_row, column=col_idx, value=h_text)
        c.font = header_font
        c.fill = header_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border

    total_minutes = 0.0
    row_num = header_row + 1
    for idx, sh in enumerate(shifts, start=1):
        st = sh.get("start_time")
        et = sh.get("end_time")
        dur_min = float(sh.get("duration_minutes") or 0.0)
        total_minutes += dur_min
        dur_hrs = round(dur_min / 60.0, 2) if dur_min else 0.0

        st_date = format_date_shamsi_local(st) if st else "—"
        st_time = to_tehran_naive(st).strftime("%H:%M") if st else "—"
        et_date = format_date_shamsi_local(et) if et else "—"
        et_time = to_tehran_naive(et).strftime("%H:%M") if et else "—"
        status_label = "تکمیل‌شده" if et else "در حال انجام"
        role_code = sh.get("employee_role") or "staff"
        role_fa = role_labels.get(role_code, role_code)

        row_values = [
            idx,
            sh.get("employee_name") or "—",
            role_fa,
            st_date,
            st_time,
            et_date,
            et_time,
            dur_hrs,
            round(dur_min, 1),
            status_label,
            sh.get("notes") or "—",
        ]
        ws.row_dimensions[row_num].height = 21
        for col_idx, val in enumerate(row_values, start=1):
            c = ws.cell(row=row_num, column=col_idx, value=val)
            c.font = cell_font
            c.border = border
            if idx % 2 == 0:
                c.fill = zebra_fill
            if col_idx in (1, 3, 4, 5, 6, 7, 8, 9, 10):
                c.alignment = Alignment(horizontal="center", vertical="center")
            else:
                c.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
            if col_idx == 8:
                c.number_format = "0.00"
            elif col_idx == 9:
                c.number_format = "0.0"
        row_num += 1

    # Totals Row
    ws.row_dimensions[row_num].height = 24
    ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=7)
    lbl = ws.cell(row=row_num, column=1, value=f"جمع کل ({len(shifts)} شیفت):")
    lbl.font = total_font
    lbl.fill = total_fill
    lbl.alignment = Alignment(horizontal="right", vertical="center")
    for ci in range(1, col_count + 1):
        cell_i = ws.cell(row=row_num, column=ci)
        cell_i.font = total_font
        cell_i.fill = total_fill
        cell_i.border = border

    hrs_cell = ws.cell(row=row_num, column=8, value=round(total_minutes / 60.0, 2))
    hrs_cell.alignment = Alignment(horizontal="center", vertical="center")
    hrs_cell.number_format = "0.00"

    mins_cell = ws.cell(row=row_num, column=9, value=round(total_minutes, 1))
    mins_cell.alignment = Alignment(horizontal="center", vertical="center")
    mins_cell.number_format = "0.0"

    ws.freeze_panes = "A4"

    widths = [7, 22, 12, 18, 12, 18, 12, 14, 14, 15, 28]
    for col_idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_customers_excel(
    customers: List[Dict[str, Any]],
    levels: List[Dict[str, Any]],
    currency_mode: str = "toman",
) -> bytes:
    """
    Builds a 2-sheet RTL Persian .xlsx workbook:
      Sheet 1: لیست مشتریان باشگاه
      Sheet 2: سطوح عضویت باشگاه
    """
    mode = normalize_currency_mode(currency_mode)
    cur_lbl = currency_label(mode)
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    tier_type_labels = {
        "purchase": "اشتراک خریدنی",
        "attendance": "حضور محور",
        "points": "امتیاز محور",
    }

    wb = Workbook()
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    title_font = Font(name="Tahoma", size=13, bold=True, color="FFFFFF")
    title_fill = PatternFill(start_color="92400E", end_color="92400E", fill_type="solid")
    hdr_font = Font(name="Tahoma", size=10, bold=True, color="FFFFFF")
    hdr_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    cell_font = Font(name="Tahoma", size=10, color="0F172A")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    # ---- Sheet 1: Customers ----
    ws1 = wb.active
    ws1.title = "لیست مشتریان باشگاه"
    ws1.sheet_view.rightToLeft = True

    c_headers = [
        "ردیف",
        "نام مشتری",
        "شماره تماس",
        "وضعیت عضویت",
        "سطح عضویت",
        "نوع سطح",
        "درصد تخفیف",
        "امتیاز",
        "تعداد حضور",
        "ساعت بازی",
        f"مجموع خرید ({cur_lbl})",
        "تاریخ عضویت (شمسی)",
        "توضیحات",
    ]
    ws1.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(c_headers))
    t1 = ws1.cell(row=1, column=1, value="گزارش لیست مشتریان باشگاه")
    t1.font = title_font
    t1.fill = title_fill
    t1.alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 28

    ws1.row_dimensions[2].height = 24
    for ci, h in enumerate(c_headers, start=1):
        c = ws1.cell(row=2, column=ci, value=h)
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border

    for idx, cust in enumerate(customers, start=1):
        r = idx + 2
        ws1.row_dimensions[r].height = 21
        tt = cust.get("tier_type") or ""
        reg_dt = cust.get("registration_date")
        vals = [
            idx,
            cust.get("name") or "—",
            cust.get("phone") or "—",
            "عضو باشگاه" if cust.get("is_club_member", True) else "مهمان",
            cust.get("level_persian_name") or "بدون سطح",
            tier_type_labels.get(tt, "—") if tt else "—",
            float(cust.get("discount_percent") or 0.0),
            int(cust.get("points") or 0),
            int(cust.get("total_visits") or 0),
            round(float(cust.get("total_game_hours") or 0.0), 1),
            int(round(to_display(float(cust.get("total_spending") or 0.0), mode))),
            format_date_shamsi_local(reg_dt) if reg_dt else "—",
            cust.get("notes") or "—",
        ]
        for ci, v in enumerate(vals, start=1):
            cell = ws1.cell(row=r, column=ci, value=v)
            cell.font = cell_font
            cell.border = border
            if idx % 2 == 0:
                cell.fill = zebra_fill
            cell.alignment = Alignment(
                horizontal="right" if ci in (2, 13) else "center",
                vertical="center",
                wrap_text=(ci == 13),
            )
            if ci == 11:
                cell.number_format = "#,##0"

    ws1.freeze_panes = "A3"
    for ci, w in enumerate([7, 22, 16, 13, 18, 15, 13, 12, 12, 12, 18, 16, 26], start=1):
        ws1.column_dimensions[get_column_letter(ci)].width = w

    # ---- Sheet 2: Membership Levels ----
    ws2 = wb.create_sheet(title="سطوح عضویت باشگاه")
    ws2.sheet_view.rightToLeft = True

    l_headers = [
        "ردیف",
        "نام فارسی سطح",
        "نام انگلیسی",
        "نوع سطح",
        "شرط احراز / هزینه",
        "درصد تخفیف",
        "تعداد اعضا",
        "وضعیت",
        "توضیحات",
    ]
    ws2.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(l_headers))
    t2 = ws2.cell(row=1, column=1, value="فهرست سطوح عضویت باشگاه مشتریان (اولویت: خریدنی > حضور محور > امتیاز محور)")
    t2.font = title_font
    t2.fill = title_fill
    t2.alignment = Alignment(horizontal="center", vertical="center")
    ws2.row_dimensions[1].height = 28

    ws2.row_dimensions[2].height = 24
    for ci, h in enumerate(l_headers, start=1):
        c = ws2.cell(row=2, column=ci, value=h)
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border

    for idx, lvl in enumerate(levels, start=1):
        r = idx + 2
        ws2.row_dimensions[r].height = 21
        tt = lvl.get("tier_type") or "points"
        if tt == "purchase":
            cond = f"{int(round(to_display(float(lvl.get('min_spend') or 0), mode))):,} {cur_lbl}"
        elif tt == "attendance":
            per = "هفته" if lvl.get("visit_period") == "week" else "ماه"
            cond = f"حداقل {int(lvl.get('min_visits') or 0)} حضور در {per}"
        else:
            cond = f"حداقل {int(lvl.get('min_points') or 0)} امتیاز"

        vals = [
            idx,
            lvl.get("persian_name") or "—",
            lvl.get("name") or "—",
            tier_type_labels.get(tt, tt),
            cond,
            float(lvl.get("discount_percent") or 0.0),
            int(lvl.get("members_count") or 0),
            "فعال" if lvl.get("is_active", True) else "غیرفعال",
            lvl.get("description") or lvl.get("benefits") or "—",
        ]
        for ci, v in enumerate(vals, start=1):
            cell = ws2.cell(row=r, column=ci, value=v)
            cell.font = cell_font
            cell.border = border
            if idx % 2 == 0:
                cell.fill = zebra_fill
            cell.alignment = Alignment(
                horizontal="right" if ci in (2, 5, 9) else "center",
                vertical="center",
                wrap_text=(ci == 9),
            )

    ws2.freeze_panes = "A3"
    for ci, w in enumerate([7, 20, 16, 15, 24, 13, 12, 12, 30], start=1):
        ws2.column_dimensions[get_column_letter(ci)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
