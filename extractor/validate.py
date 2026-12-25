"""
extractor/validate.py
Korak 3 obrade: provera izvucenih podataka.

Svaki racun dobija status "OK" ili "REVIEW" i listu razloga. Provere vaze
podjednako za rezultat pravila i za rezultat AI-ja, jer i jedno i drugo
moze da pogresi.
"""
from datetime import date

TOLERANCE = 0.05  # dozvoljena razlika zbog zaokruzivanja (0,05 u valuti racuna)


def pib_is_valid(pib: str | None) -> bool:
    """Srpski PIB: 9 cifara, kontrolna cifra po ISO 7064 (MOD 11,10)."""
    if not pib or len(pib) != 9 or not pib.isdigit():
        return False
    p = 10
    for ch in pib[:8]:
        s = (int(ch) + p) % 10
        if s == 0:
            s = 10
        p = (2 * s) % 11
    return (11 - p) % 10 == int(pib[8])


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(TOLERANCE, abs(b) * 0.0005)


def validate(inv: dict, today: date | None = None) -> dict:
    """Vraca isti recnik dopunjen poljima 'status' i 'issues'."""
    today = today or date.today()
    issues = []

    missing = [k for k in ("invoice_number", "issue_date", "total") if inv.get(k) is None]
    if missing:
        issues.append("Missing: " + ", ".join(missing))

    items = inv.get("items") or []
    sub, vat, total = inv.get("subtotal"), inv.get("vat_amount"), inv.get("total")

    if items and sub is not None:
        items_sum = round(sum(i["amount"] for i in items), 2)
        if not _close(items_sum, sub):
            issues.append(f"Items sum {items_sum:.2f} != subtotal {sub:.2f}")
    if sub is not None and vat is not None and total is not None and not _close(sub + vat, total):
        issues.append(f"Subtotal + VAT = {sub + vat:.2f}, but total says {total:.2f}")
    if sub is not None and vat is not None and inv.get("vat_rate") and not _close(sub * inv["vat_rate"], vat):
        issues.append(f"VAT {vat:.2f} is not {int(inv['vat_rate'] * 100)}% of subtotal")
    if not items:
        issues.append("No line items found")

    for key, label in (("supplier_tax_id", "Supplier"), ("buyer_tax_id", "Buyer")):
        tax_id = inv.get(key)
        # proveravamo samo srpske PIB-ove (9 cifara); strani VAT ID ima drugi format
        if tax_id and tax_id.isdigit() and not pib_is_valid(tax_id):
            issues.append(f"{label} PIB {tax_id} has an invalid check digit")

    if inv.get("issue_date"):
        d = date.fromisoformat(inv["issue_date"])
        if d > today:
            issues.append(f"Issue date {d.isoformat()} is in the future")
        elif d.year < 2000:
            issues.append(f"Issue date {d.isoformat()} looks wrong")

    return {**inv, "status": "REVIEW" if issues else "OK", "issues": issues}


def mark_duplicates(invoices: list[dict]) -> list[dict]:
    """Isti dobavljac + isti broj racuna vise puta = verovatno duplikat."""
    seen = {}
    for inv in invoices:
        key = (inv.get("supplier_tax_id"), inv.get("invoice_number"))
        if None in key:
            continue
        if key in seen:
            inv["issues"].append(f"Duplicate of {seen[key]}")
            inv["status"] = "REVIEW"
        else:
            seen[key] = inv.get("source_file", "an earlier invoice")
    return invoices


if __name__ == "__main__":
    # Brza provera: python -m extractor.validate samples/*.pdf
    import os
    import sys

    from extractor.pdf_text import extract_text
    from extractor.rules import extract_fields

    results = []
    for p in sys.argv[1:]:
        text, method = extract_text(p)
        inv = validate({**extract_fields(text), "source_file": os.path.basename(p)})
        results.append(inv)
    for inv in mark_duplicates(results):
        print(f"{inv['status']:<7} {inv['source_file']:<30} {'; '.join(inv['issues'])}")
