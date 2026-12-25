"""
tests/test_extractor.py
Automatski testovi na izmisljenim racunima iz samples/.

Pokretanje (iz korena projekta):  python -m pytest -q
"""
import os

import pytest
from openpyxl import load_workbook

from extractor.cli import process_file
from extractor.excel import write_excel
from extractor.rules import parse_amount, parse_date
from extractor.validate import mark_duplicates, pib_is_valid, validate

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")

# fajl: (broj racuna, datum, PIB dobavljaca, osnovica, ukupno, valuta, broj stavki, status)
EXPECTED = {
    "01_racun_digitalni.pdf": ("2026-0153", "2026-11-12", "108345272", 24500.00, 29400.00, "RSD", 3, "OK"),
    "02_racun_vise_stavki.pdf": ("KS-4471/26", "2026-12-03", "112659305", 22344.40, 26813.28, "RSD", 7, "OK"),
    "03_invoice_english.pdf": ("NW-2026-0912", "2026-11-28", "IE9876543X", 281.50, 337.80, "EUR", 3, "OK"),
    "04_racun_skeniran.pdf": ("17/2026", "2026-12-21", "110982140", 41400.00, 49680.00, "RSD", 2, "OK"),
    "05_racun_pogresan_zbir.pdf": ("2026-0161", "2026-12-18", "108345272", 19500.00, 24300.00, "RSD", 2, "REVIEW"),
}


@pytest.mark.parametrize("raw, value", [
    ("1.234,56", 1234.56), ("1,234.56", 1234.56), ("35.000,00", 35000.0), ("35.000", 35000.0),
    ("281.50", 281.5), ("549,99", 549.99), ("7", 7.0), ("", None), ("abc", None),
])
def test_parse_amount(raw, value):
    assert parse_amount(raw) == value


@pytest.mark.parametrize("raw, value", [
    ("21.12.2026", "2026-12-21"), ("2026-11-28", "2026-11-28"), ("3/12/2026", "2026-12-03"),
    ("31.02.2026", None), ("nije datum", None),
])
def test_parse_date(raw, value):
    assert parse_date(raw) == value


def test_pib_check_digit():
    assert pib_is_valid("108345272")
    assert not pib_is_valid("108345273")  # pogresna kontrolna cifra
    assert not pib_is_valid("12345678")   # 8 cifara
    assert not pib_is_valid(None)


@pytest.mark.parametrize("filename", sorted(EXPECTED))
def test_sample_invoice(filename):
    number, issue_date, tax_id, subtotal, total, currency, n_items, status = EXPECTED[filename]
    inv = process_file(os.path.join(SAMPLES, filename))
    assert inv["invoice_number"] == number
    assert inv["issue_date"] == issue_date
    assert inv["supplier_tax_id"] == tax_id
    assert inv["subtotal"] == pytest.approx(subtotal)
    assert inv["total"] == pytest.approx(total)
    assert inv["currency"] == currency
    assert len(inv["items"]) == n_items
    assert inv["status"] == status, inv["issues"]


def test_wrong_total_has_clear_reason():
    inv = process_file(os.path.join(SAMPLES, "05_racun_pogresan_zbir.pdf"))
    assert any("23400.00" in i and "24300.00" in i for i in inv["issues"])


def test_future_date_and_missing_fields_go_to_review():
    inv = validate({"invoice_number": "X-1", "issue_date": "2099-01-01", "total": 10.0, "items": []})
    assert inv["status"] == "REVIEW"
    assert any("future" in i for i in inv["issues"])
    assert validate({"items": []})["status"] == "REVIEW"


def test_duplicates_are_marked():
    a = process_file(os.path.join(SAMPLES, "01_racun_digitalni.pdf"))
    b = {**process_file(os.path.join(SAMPLES, "01_racun_digitalni.pdf")), "source_file": "copy.pdf"}
    b["issues"] = list(b["issues"])
    mark_duplicates([a, b])
    assert a["status"] == "OK"
    assert b["status"] == "REVIEW"


def test_excel_has_three_sheets(tmp_path):
    invoices = [process_file(os.path.join(SAMPLES, f)) for f in sorted(EXPECTED)]
    out = tmp_path / "invoices.xlsx"
    write_excel(invoices, str(out))
    wb = load_workbook(out)
    assert wb.sheetnames == ["Invoices", "Items", "Review"]
    assert wb["Invoices"].max_row == 1 + len(EXPECTED)
    assert wb["Items"].max_row == 1 + sum(e[6] for e in EXPECTED.values())
    assert wb["Review"].max_row == 2  # samo racun 05
