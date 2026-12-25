"""
extractor/excel.py
Korak 4 obrade: upis rezultata u Excel sa tri lista.

  Invoices - jedan red po racunu (status, broj, datum, dobavljac, iznosi...)
  Items    - jedan red po stavci
  Review   - racuni za rucnu proveru i razlog
"""
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1E3D3A")
HEADER_FONT = Font(bold=True, color="FFFFFF")
OK_FILL = PatternFill("solid", fgColor="D9F2E3")
REVIEW_FILL = PatternFill("solid", fgColor="FBE3C8")
MONEY = "#,##0.00"
DATE_FMT = "dd.mm.yyyy"


def _sheet(wb, title, headers, widths, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(headers)
    for col, (cell, width) in enumerate(zip(ws[1], widths), 1):
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 22
    return ws


def _finish(ws):
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions


def write_excel(invoices: list[dict], path: str) -> None:
    wb = Workbook()

    inv_ws = _sheet(wb, "Invoices",
                    ["Status", "File", "Read by", "Invoice no.", "Issue date", "Supplier", "Supplier tax ID",
                     "Buyer tax ID", "Subtotal", "VAT %", "VAT", "Total", "Currency", "Items"],
                    [10, 28, 9, 16, 12, 32, 16, 14, 13, 8, 12, 13, 9, 7], first=True)
    for inv in invoices:
        d = date.fromisoformat(inv["issue_date"]) if inv.get("issue_date") else None
        inv_ws.append([
            inv["status"], inv.get("source_file"), inv.get("method"), inv.get("invoice_number"), d,
            inv.get("supplier_name"), inv.get("supplier_tax_id"), inv.get("buyer_tax_id"),
            inv.get("subtotal"), inv.get("vat_rate"), inv.get("vat_amount"), inv.get("total"),
            inv.get("currency"), len(inv.get("items") or []),
        ])
        r = inv_ws.max_row
        inv_ws.cell(r, 1).fill = OK_FILL if inv["status"] == "OK" else REVIEW_FILL
        inv_ws.cell(r, 5).number_format = DATE_FMT
        inv_ws.cell(r, 10).number_format = "0%"
        for c in (9, 11, 12):
            inv_ws.cell(r, c).number_format = MONEY
    _finish(inv_ws)

    item_ws = _sheet(wb, "Items", ["File", "Invoice no.", "#", "Description", "Quantity", "Unit price", "Amount",
                                   "Currency"], [28, 16, 5, 44, 10, 13, 13, 9])
    for inv in invoices:
        for n, it in enumerate(inv.get("items") or [], 1):
            item_ws.append([inv.get("source_file"), inv.get("invoice_number"), n, it["description"],
                            it["quantity"], it["unit_price"], it["amount"], inv.get("currency")])
            r = item_ws.max_row
            item_ws.cell(r, 6).number_format = item_ws.cell(r, 7).number_format = MONEY
    _finish(item_ws)

    rev_ws = _sheet(wb, "Review", ["File", "Invoice no.", "Issue to check"], [28, 16, 70])
    for inv in invoices:
        for issue in inv.get("issues") or []:
            rev_ws.append([inv.get("source_file"), inv.get("invoice_number"), issue])
            rev_ws.cell(rev_ws.max_row, 3).fill = REVIEW_FILL
    if rev_ws.max_row == 1:
        rev_ws.append(["", "", "Nothing to review - all invoices passed the checks."])
    _finish(rev_ws)

    wb.save(path)
