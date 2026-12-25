# AI Invoice Extractor

Turn a folder of invoices (digital PDFs, scanned PDFs, photos) into one clean Excel file,
with automatic checks that tell you which invoices need a second look.

![Invoices to Excel, automatically checked](docs/demo.png)

Built for small businesses and bookkeepers who still retype invoices by hand.
Works offline by default; an optional AI mode handles unusual layouts.

## What you get

One Excel file with three sheets:

| Sheet | Contents |
|---|---|
| **Invoices** | one row per invoice: status, number, date, supplier, tax IDs, subtotal, VAT, total, currency |
| **Items** | one row per line item: description, quantity, unit price, amount |
| **Review** | invoices that failed a check, with the exact reason |

## Checks

Every invoice is marked **OK** or **REVIEW**:

- line items add up to the subtotal; subtotal + VAT = total; VAT matches the rate
- Serbian tax ID (PIB) has a valid check digit
- issue date is valid and not in the future
- the same invoice is not in the folder twice
- invoice number, date, total and at least one line item were found

The checks run on every result, including the AI result, so a wrong number never slips through silently.

## How it works

1. **Read text**: digital PDFs are read directly (pdfplumber); scans and photos go through OCR (Tesseract, Serbian Latin + English).
2. **Extract fields**: rule-based extraction for typical Serbian and English invoices, both number formats (1.234,56 and 1,234.56).
3. **Optional AI**: with `--ai`, the invoice text is sent to an LLM (Anthropic API), which returns structured JSON.
4. **Validate** and **write Excel** (openpyxl): formatted numbers and dates, filters, frozen header, colour-coded status.

## Quick start

Linux (Ubuntu / Mint):

```bash
sudo apt install tesseract-ocr tesseract-ocr-srp-latn poppler-utils
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python samples/make_samples.py      # creates 5 fictional test invoices
python -m extractor samples         # -> output/invoices.xlsx
```

Windows: install [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) (add the Serbian Latin language)
and [Poppler](https://github.com/oschwartz10612/poppler-windows), add both to `PATH`, then run the same Python commands.

## Usage

```bash
python -m extractor <folder>                        # PDF, PNG, JPG, TIFF
python -m extractor <folder> -o results/march.xlsx  # custom output file
python -m extractor <folder> --ai                   # AI mode
```

### AI mode and privacy

Without `--ai`, nothing leaves your computer.
With `--ai`, the **text** of each invoice is sent to the Anthropic API. Set the key as an environment variable
(never in code): `export ANTHROPIC_API_KEY=...`. Optional: `AIE_MODEL` to choose the model.
If the AI call fails, the tool falls back to the rules and notes it in the Review sheet.

## Tests

```bash
python -m pytest -q     # 30 tests; the AI mode is tested with a fake API, no key needed
```

## Project structure

```
extractor/
  pdf_text.py   text from PDF, OCR for scans and images
  rules.py      rule-based field extraction
  llm.py        optional AI extraction (Anthropic API)
  validate.py   checks: totals, VAT, PIB, dates, duplicates
  excel.py      Excel output (Invoices, Items, Review)
  cli.py        command line
samples/        generator for fictional test invoices
tests/          pytest suite
```

## Limitations

- Rules are tuned for common Serbian and English invoice layouts; unusual layouts need `--ai` or a new rule.
- Very poor scans (blurred, low resolution) can produce OCR errors; the checks catch most of them.
- All sample invoices are fictional.

## Author

Milos Kostic, PHP / Python developer from Belgrade, Serbia.
Need invoices, PDFs or other documents turned into structured data? Contact me on
[Fiverr](https://www.fiverr.com/milos_kostic) or [GitHub](https://github.com/milos-kostic).

## License

MIT
