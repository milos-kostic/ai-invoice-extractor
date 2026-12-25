"""
extractor/pdf_text.py
Korak 1 obrade: iz fajla racuna izvuci tekst.

- Digitalni PDF: tekst direktno iz PDF-a (pdfplumber), brzo i tacno.
- Skeniran PDF ili slika: OCR (Tesseract), srpski latinica + engleski.

Vraca (tekst, metod), gde je metod "pdf" ili "ocr".
"""
import os

import pdfplumber
import pytesseract
from pdf2image import convert_from_path
from PIL import Image, ImageOps

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
SUPPORTED_EXT = IMAGE_EXT | {".pdf"}

# Ispod ovoliko znakova po strani smatramo da PDF nema pravi tekst (sken).
MIN_CHARS_PER_PAGE = 40
OCR_DPI = 300


def _ocr_lang() -> str:
    """srp_latn+eng ako je srpski instaliran, inace samo eng."""
    try:
        langs = set(pytesseract.get_languages(config=""))
    except Exception:
        return "eng"
    return "srp_latn+eng" if "srp_latn" in langs else "eng"


def _ocr_image(img: Image.Image, lang: str) -> str:
    gray = ImageOps.autocontrast(img.convert("L"))
    # psm 6: tekst kao jedan blok; za racune daje stabilnije redove od podrazumevanog
    return pytesseract.image_to_string(gray, lang=lang, config="--psm 6")


def extract_text(path: str) -> tuple[str, str]:
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXT:
        raise ValueError(f"Nepodrzan tip fajla: {ext}")

    if ext in IMAGE_EXT:
        with Image.open(path) as img:
            return _ocr_image(img, _ocr_lang()), "ocr"

    with pdfplumber.open(path) as pdf:
        pages = [p.extract_text() or "" for p in pdf.pages]
    if pages and all(len(t.strip()) >= MIN_CHARS_PER_PAGE for t in pages):
        return "\n".join(pages), "pdf"

    lang = _ocr_lang()
    images = convert_from_path(path, dpi=OCR_DPI)
    return "\n".join(_ocr_image(img, lang) for img in images), "ocr"


if __name__ == "__main__":
    # Brza provera: python -m extractor.pdf_text samples/04_racun_skeniran.pdf
    import sys

    for p in sys.argv[1:]:
        text, method = extract_text(p)
        print(f"===== {p}  [{method}, {len(text)} znakova]")
        print(text)
