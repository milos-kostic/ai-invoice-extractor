#!/usr/bin/env python3
"""
samples/make_samples.py
Generise IZMISLJENE racune za testiranje i demonstraciju (nijedan podatak nije stvaran).

Pravi 5 fajlova u folderu samples/:
  01_racun_digitalni.pdf        - obican srpski racun, 3 stavke
  02_racun_vise_stavki.pdf      - srpski racun, 7 stavki
  03_invoice_english.pdf        - engleski racun (EUR)
  04_racun_skeniran.pdf         - isti tip racuna, ali kao slika (kao sken): treba OCR
  05_racun_pogresan_zbir.pdf    - namerno pogresan "Ukupno" (alat mora da ga oznaci)

Pokretanje (iz korena projekta):
  python samples/make_samples.py
"""
import io
import os
import random

from PIL import Image, ImageFilter
from pdf2image import convert_from_bytes
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
random.seed(42)  # isti rezultat pri svakom pokretanju

# Font sa nasim slovima. DejaVu postoji na Linux Mint/Ubuntu.
FONT_CANDIDATES = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
]
for regular, bold in FONT_CANDIDATES:
    if os.path.exists(regular) and os.path.exists(bold):
        pdfmetrics.registerFont(TTFont("Body", regular))
        pdfmetrics.registerFont(TTFont("Body-Bold", bold))
        break
else:
    raise SystemExit("Nije pronadjen font sa nasim slovima (DejaVuSans ili Arial).")


def pib_with_check_digit(first8: str) -> str:
    """Dodaje kontrolnu cifru PIB-u (ISO 7064, MOD 11,10)."""
    p = 10
    for ch in first8:
        s = (int(ch) + p) % 10
        if s == 0:
            s = 10
        p = (2 * s) % 11
    return first8 + str((11 - p) % 10)


def fmt_rs(x: float) -> str:
    """1234.5 -> '1.234,50' (srpski format)."""
    s = f"{x:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_en(x: float) -> str:
    return f"{x:,.2f}"


SUPPLIERS = [
    {"name": "Sunčani Breg d.o.o.", "addr": "Bulevar Oslobođenja 101, 21000 Novi Sad",
     "pib": pib_with_check_digit("10834527"), "mb": "20918374", "acc": "160-0000000123456-78"},
    {"name": "Kancelarijski Svet d.o.o.", "addr": "Takovska 12, 11000 Beograd",
     "pib": pib_with_check_digit("11265930"), "mb": "21537846", "acc": "205-0000000654321-12"},
    {"name": "Digitalna Radionica Petrović PR", "addr": "Vojvode Mišića 7, 34000 Kragujevac",
     "pib": pib_with_check_digit("11098214"), "mb": "66012345", "acc": "340-0000000111222-33"},
]
BUYER = {"name": "Primer Kupac d.o.o.", "addr": "Knez Mihailova 1, 11000 Beograd",
         "pib": pib_with_check_digit("10500600")}


def draw_invoice_rs(c, sup, number, date, items, vat_rate=0.20, total_override=None):
    w, h = A4
    y = h - 25 * mm
    c.setFont("Body-Bold", 15)
    c.drawString(20 * mm, y, sup["name"])
    c.setFont("Body", 9.5)
    y -= 6 * mm
    c.drawString(20 * mm, y, sup["addr"])
    y -= 5 * mm
    c.drawString(20 * mm, y, f"PIB: {sup['pib']}    Matični broj: {sup['mb']}")
    y -= 5 * mm
    c.drawString(20 * mm, y, f"Tekući račun: {sup['acc']}")

    y -= 16 * mm
    c.setFont("Body-Bold", 17)
    c.drawString(20 * mm, y, f"RAČUN br. {number}")
    c.setFont("Body", 10)
    c.drawRightString(w - 20 * mm, y + 1 * mm, f"Datum izdavanja: {date}")
    c.drawRightString(w - 20 * mm, y - 4 * mm, f"Datum prometa: {date}")
    c.drawRightString(w - 20 * mm, y - 9 * mm, "Mesto izdavanja: Beograd")

    y -= 18 * mm
    c.setFont("Body-Bold", 10)
    c.drawString(20 * mm, y, "Kupac:")
    c.setFont("Body", 10)
    c.drawString(38 * mm, y, BUYER["name"])
    c.drawString(38 * mm, y - 5 * mm, BUYER["addr"])
    c.drawString(38 * mm, y - 10 * mm, f"PIB kupca: {BUYER['pib']}")

    y -= 24 * mm
    cols = [20, 32, 120, 140, 167]
    c.setFont("Body-Bold", 9.5)
    for x, t in zip(cols, ["R.br.", "Opis", "Kol.", "Jed. cena", "Iznos"]):
        c.drawString(x * mm, y, t)
    c.line(20 * mm, y - 2 * mm, w - 20 * mm, y - 2 * mm)
    c.setFont("Body", 9.5)
    subtotal = 0.0
    for i, (desc, qty, price) in enumerate(items, 1):
        y -= 7 * mm
        amount = round(qty * price, 2)
        subtotal += amount
        c.drawString(cols[0] * mm, y, f"{i}.")
        c.drawString(cols[1] * mm, y, desc)
        c.drawString(cols[2] * mm, y, f"{qty:g}")
        c.drawString(cols[3] * mm, y, fmt_rs(price))
        c.drawRightString(w - 20 * mm, y, fmt_rs(amount))
    c.line(20 * mm, y - 3 * mm, w - 20 * mm, y - 3 * mm)

    subtotal = round(subtotal, 2)
    vat = round(subtotal * vat_rate, 2)
    total = round(subtotal + vat, 2) if total_override is None else total_override
    y -= 10 * mm
    for label, val, bold in [("Osnovica:", subtotal, False),
                             (f"PDV {int(vat_rate * 100)}%:", vat, False),
                             ("UKUPNO ZA UPLATU (RSD):", total, True)]:
        c.setFont("Body-Bold" if bold else "Body", 11 if bold else 10)
        c.drawRightString(150 * mm, y, label)
        c.drawRightString(w - 20 * mm, y, fmt_rs(val))
        y -= 6.5 * mm

    y -= 8 * mm
    c.setFont("Body", 9)
    c.drawString(20 * mm, y, f"Poziv na broj: {number}.   Rok plaćanja: 15 dana od datuma izdavanja.")
    c.drawString(20 * mm, y - 5 * mm, "Račun je izrađen na računaru i punovažan je bez pečata i potpisa.")
    c.setFont("Body", 7.5)
    c.drawString(20 * mm, 12 * mm, "IZMIŠLJEN RAČUN - samo za testiranje (ai-invoice-extractor)")


def draw_invoice_en(c, number, date, items, vat_rate=0.20):
    w, h = A4
    y = h - 25 * mm
    c.setFont("Body-Bold", 15)
    c.drawString(20 * mm, y, "Northwind Cloud Services Ltd")
    c.setFont("Body", 9.5)
    c.drawString(20 * mm, y - 6 * mm, "48 Harbour Street, Dublin D02, Ireland")
    c.drawString(20 * mm, y - 11 * mm, "VAT ID: IE9876543X")
    y -= 28 * mm
    c.setFont("Body-Bold", 17)
    c.drawString(20 * mm, y, "INVOICE")
    c.setFont("Body", 10)
    c.drawRightString(w - 20 * mm, y + 1 * mm, f"Invoice No: {number}")
    c.drawRightString(w - 20 * mm, y - 4 * mm, f"Invoice Date: {date}")
    c.drawRightString(w - 20 * mm, y - 9 * mm, "Due Date: 30 days")
    y -= 18 * mm
    c.setFont("Body-Bold", 10)
    c.drawString(20 * mm, y, "Bill to:")
    c.setFont("Body", 10)
    c.drawString(38 * mm, y, BUYER["name"])
    c.drawString(38 * mm, y - 5 * mm, f"Tax ID: {BUYER['pib']}")
    y -= 20 * mm
    cols = [20, 32, 120, 140]
    c.setFont("Body-Bold", 9.5)
    for x, t in zip(cols, ["No.", "Description", "Qty", "Unit price"]):
        c.drawString(x * mm, y, t)
    c.drawRightString(w - 20 * mm, y, "Amount")
    c.line(20 * mm, y - 2 * mm, w - 20 * mm, y - 2 * mm)
    c.setFont("Body", 9.5)
    subtotal = 0.0
    for i, (desc, qty, price) in enumerate(items, 1):
        y -= 7 * mm
        amount = round(qty * price, 2)
        subtotal += amount
        c.drawString(cols[0] * mm, y, f"{i}.")
        c.drawString(cols[1] * mm, y, desc)
        c.drawString(cols[2] * mm, y, f"{qty:g}")
        c.drawString(cols[3] * mm, y, fmt_en(price))
        c.drawRightString(w - 20 * mm, y, fmt_en(amount))
    c.line(20 * mm, y - 3 * mm, w - 20 * mm, y - 3 * mm)
    subtotal = round(subtotal, 2)
    vat = round(subtotal * vat_rate, 2)
    y -= 10 * mm
    for label, val, bold in [("Subtotal:", subtotal, False), (f"VAT {int(vat_rate * 100)}%:", vat, False),
                             ("TOTAL DUE (EUR):", round(subtotal + vat, 2), True)]:
        c.setFont("Body-Bold" if bold else "Body", 11 if bold else 10)
        c.drawRightString(150 * mm, y, label)
        c.drawRightString(w - 20 * mm, y, fmt_en(val))
        y -= 6.5 * mm
    c.setFont("Body", 7.5)
    c.drawString(20 * mm, 12 * mm, "FICTIONAL INVOICE - for testing only (ai-invoice-extractor)")


def save_pdf(filename, draw_fn):
    path = os.path.join(OUT_DIR, filename)
    c = canvas.Canvas(path, pagesize=A4)
    c.setTitle(filename)
    draw_fn(c)
    c.showPage()
    c.save()
    return path


def make_scanned(filename, draw_fn):
    """Isti racun, ali kao slika: blago iskosen, sivkast, sa sumom. Nema teksta u PDF-u."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    draw_fn(c)
    c.showPage()
    c.save()
    page = convert_from_bytes(buf.getvalue(), dpi=200)[0].convert("L")
    page = page.rotate(0.8, expand=False, fillcolor=255, resample=Image.BICUBIC)
    page = page.filter(ImageFilter.GaussianBlur(0.6))
    px = page.load()
    for _ in range(page.width * page.height // 400):
        x, y = random.randrange(page.width), random.randrange(page.height)
        px[x, y] = random.randint(120, 200)
    page = page.point(lambda v: int(v * 0.93 + 8))
    path = os.path.join(OUT_DIR, filename)
    page.save(path, "PDF", resolution=200)
    return path


def main():
    made = []
    made.append(save_pdf("01_racun_digitalni.pdf", lambda c: draw_invoice_rs(
        c, SUPPLIERS[0], "2026-0153", "12.11.2026",
        [("Usluga održavanja sajta, novembar", 1, 12000.00),
         ("Hosting paket Biznis (12 meseci)", 1, 9600.00),
         ("Registracija domena .rs", 2, 1450.00)])))

    made.append(save_pdf("02_racun_vise_stavki.pdf", lambda c: draw_invoice_rs(
        c, SUPPLIERS[1], "KS-4471/26", "03.12.2026",
        [("Papir A4 80g, ris", 10, 549.99),
         ("Toner HP 85A, kompatibilni", 2, 2890.00),
         ("Fascikla PVC sa mehanizmom", 25, 89.50),
         ("Hemijska olovka, plava", 50, 39.90),
         ("Registrator A4 široki", 12, 329.00),
         ("Spajalice 28mm, kutija", 6, 74.00),
         ("Koverte B5 samolepljive, 50 kom", 4, 610.00)])))

    made.append(save_pdf("03_invoice_english.pdf", lambda c: draw_invoice_en(
        c, "NW-2026-0912", "2026-11-28",
        [("Cloud server, 4 vCPU / 8 GB, monthly", 2, 64.00),
         ("Managed backups, 200 GB", 1, 18.50),
         ("Support hours", 3, 45.00)])))

    made.append(make_scanned("04_racun_skeniran.pdf", lambda c: draw_invoice_rs(
        c, SUPPLIERS[2], "17/2026", "21.12.2026",
        [("Izrada logotipa i vizuelnog identiteta", 1, 35000.00),
         ("Štampa vizit karti, 500 kom", 2, 3200.00)])))

    made.append(save_pdf("05_racun_pogresan_zbir.pdf", lambda c: draw_invoice_rs(
        c, SUPPLIERS[0], "2026-0161", "18.12.2026",
        [("Usluga održavanja sajta, decembar", 1, 12000.00),
         ("Izmena kontakt forme", 3, 2500.00)],
        total_override=24300.00)))  # tacno bi bilo 23.400,00

    for p in made:
        print("napravljen:", os.path.relpath(p, os.path.dirname(OUT_DIR)))


if __name__ == "__main__":
    main()
