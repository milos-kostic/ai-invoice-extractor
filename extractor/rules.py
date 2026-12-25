"""
extractor/rules.py
Korak 2 obrade: iz teksta racuna izvuci polja pravilima (bez AI-ja).

Radi za tipicne srpske i engleske racune. Ono sto ne prepozna ostavlja prazno
(None), a validate.py takve racune salje na listu "Provera".
"""
import re
from datetime import date

NUM = r"\d[\d.,]*\d|\d"  # broj sa tackama/zarezima: 1.234,56 / 1,234.56 / 35.000,00 / 7


def parse_amount(s: str | None) -> float | None:
    """'1.234,56' / '1,234.56' / '1234,56' / '35.000' -> float."""
    if not s:
        return None
    s = s.strip().replace(" ", "")
    if "," in s and "." in s:
        # poslednji znak od ta dva je decimalni separator
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = f"{head.replace(',', '')}.{tail}" if len(tail) == 2 else s.replace(",", "")
    elif "." in s:
        head, _, tail = s.rpartition(".")
        s = f"{head.replace('.', '')}.{tail}" if len(tail) == 2 else s.replace(".", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def parse_date(s: str | None) -> str | None:
    """'21.12.2026' / '2026-11-28' / '21/12/2026' -> '2026-12-21' (ISO)."""
    if not s:
        return None
    m = re.fullmatch(r"(\d{1,2})[./](\d{1,2})[./](\d{4})\.?", s.strip())
    if m:
        d, mo, y = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s.strip())
        if not m:
            return None
        y, mo, d = map(int, m.groups())
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def _last_number(line: str) -> float | None:
    nums = re.findall(NUM, line)
    return parse_amount(nums[-1]) if nums else None


def _find_line(lines, pattern):
    rx = re.compile(pattern, re.IGNORECASE)
    for ln in lines:
        if rx.search(ln):
            return ln
    return None


DATE_RX = r"(\d{1,2}[./]\d{1,2}[./]\d{4}|\d{4}-\d{1,2}-\d{1,2})"
NUMBER_PATTERNS = [
    r"Invoice\s*(?:No\.?|Number|#)\s*:?\s*([A-Z0-9][\w\-/.]*)",
    r"RA[CČ]UN\s*(?:br\.?|broj)\s*:?\s*([A-Z0-9][\w\-/.]*)",
    r"Faktura\s*(?:br\.?|broj)?\s*:?\s*([A-Z0-9][\w\-/.]*)",
    r"Broj\s+ra[cč]una\s*:?\s*([A-Z0-9][\w\-/.]*)",
]
DATE_PATTERNS = [
    r"Datum\s+(?:izdavanja|ra[cč]una)\s*:?\s*" + DATE_RX,
    r"Invoice\s+Date\s*:?\s*" + DATE_RX,
    r"\bDatum\s*:?\s*" + DATE_RX,
    r"\bDate\s*:?\s*" + DATE_RX,
]
ITEM_RX = re.compile(rf"^(?P<desc>.+?)\s+(?P<qty>\d+(?:[.,]\d+)?)\s+(?P<price>{NUM})\s+(?P<amount>{NUM})\s*$")


def _items(lines):
    """Stavke su redovi izmedju zaglavlja tabele i osnovice: opis, kolicina, cena, iznos."""
    start = next((i for i, ln in enumerate(lines) if re.search(r"\b(Opis|Description)\b", ln, re.I)), None)
    if start is None:
        return []
    items = []
    for ln in lines[start + 1:]:
        if re.search(r"Osnovica|Subtotal|UKUPNO|TOTAL|PDV|VAT", ln, re.I):
            break
        m = ITEM_RX.match(ln.strip())
        if not m:
            continue
        qty, price, amount = (parse_amount(m[k]) for k in ("qty", "price", "amount"))
        if None in (qty, price, amount):
            continue
        # red je stavka samo ako se kolicina x cena slaze sa iznosom
        if abs(qty * price - amount) > max(0.05, amount * 0.005):
            continue
        desc = m["desc"].strip()
        desc = re.sub(r"^(\d+\.|[|\W]+)\s*", "", desc)  # redni broj ili OCR smece na pocetku
        # OCR ponekad redni broj "1." procita kao kratku rec ("abe", "Pap"): kratak token
        # (do 3 slova, nije skracenica kao "HP") ispred reci sa velikim slovom se odbacuje
        parts = desc.split(maxsplit=1)
        if len(parts) == 2 and len(parts[0]) <= 3 and not parts[0].isupper() and parts[1][:1].isupper():
            desc = parts[1]
        items.append({"description": desc, "quantity": qty, "unit_price": price, "amount": amount})
    return items


def extract_fields(text: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    joined = "\n".join(lines)

    number = next((m[1] for p in NUMBER_PATTERNS
                   if (m := re.search(p, joined, re.I)) and re.search(r"\d", m[1])), None)
    issue_date = next((parse_date(m[1]) for p in DATE_PATTERNS if (m := re.search(p, joined, re.I))), None)

    supplier_tax = None
    for ln in lines:
        if re.search(r"kupc|bill to", ln, re.I):
            continue
        m = re.search(r"\bPIB\s*:?\s*(\d{9})\b", ln) or re.search(r"\bVAT\s*ID\s*:?\s*([A-Z]{2}[\w]+)", ln, re.I)
        if m:
            supplier_tax = m[1]
            break
    m = re.search(r"PIB\s+kupca\s*:?\s*(\d{9})", joined, re.I) or re.search(r"Tax\s*ID\s*:?\s*(\w+)", joined, re.I)
    buyer_tax = m[1] if m else None

    sub_line = _find_line(lines, r"Osnovica|Subtotal|Iznos\s+bez\s+PDV")
    vat_line = _find_line(lines, r"\b(PDV|VAT)\b\s*\d{1,2}\s*%")
    total_line = _find_line(lines, r"UKUPNO|TOTAL\s+DUE|\bTOTAL\b|Za\s+uplatu")
    vat_rate = None
    if vat_line and (m := re.search(r"(\d{1,2})\s*%", vat_line)):
        vat_rate = int(m[1]) / 100

    cur = re.search(r"\b(RSD|EUR|USD|GBP|CHF)\b", total_line or "") or re.search(r"\b(RSD|EUR|USD|GBP|CHF)\b", joined)
    currency = cur[1] if cur else ("RSD" if re.search(r"RA[CČ]UN|PDV", joined) else None)

    return {
        "invoice_number": number,
        "issue_date": issue_date,
        "supplier_name": lines[0] if lines else None,
        "supplier_tax_id": supplier_tax,
        "buyer_tax_id": buyer_tax,
        "subtotal": _last_number(sub_line) if sub_line else None,
        "vat_rate": vat_rate,
        "vat_amount": _last_number(vat_line) if vat_line else None,
        "total": _last_number(total_line) if total_line else None,
        "currency": currency,
        "items": _items(lines),
    }


if __name__ == "__main__":
    # Brza provera: python -m extractor.rules samples/*.pdf
    import json
    import sys

    from extractor.pdf_text import extract_text

    for p in sys.argv[1:]:
        text, method = extract_text(p)
        print(f"===== {p}  [{method}]")
        print(json.dumps(extract_fields(text), ensure_ascii=False, indent=2))
