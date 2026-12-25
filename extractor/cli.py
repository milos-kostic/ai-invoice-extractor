"""
extractor/cli.py
Pokretanje celog toka jednom komandom:

  python -m extractor samples
  python -m extractor samples -o output/invoices.xlsx
"""
import argparse
import os
import sys

from extractor.excel import write_excel
from extractor.pdf_text import SUPPORTED_EXT, extract_text
from extractor.rules import extract_fields
from extractor.validate import mark_duplicates, validate


def find_files(folder: str) -> list[str]:
    return sorted(
        os.path.join(folder, f) for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in SUPPORTED_EXT
    )


def process_file(path: str) -> dict:
    name = os.path.basename(path)
    try:
        text, method = extract_text(path)
        fields = extract_fields(text)
    except Exception as exc:  # jedan los fajl ne sme da zaustavi ceo folder
        return {"source_file": name, "method": "-", "items": [], "status": "REVIEW",
                "issues": [f"Could not read file: {exc}"]}
    return validate({**fields, "source_file": name, "method": method})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m extractor",
                                 description="Extract invoice data from PDFs and images into Excel.")
    ap.add_argument("folder", help="folder with invoices (PDF, PNG, JPG, TIFF)")
    ap.add_argument("-o", "--output", default=os.path.join("output", "invoices.xlsx"),
                    help="output Excel file (default: output/invoices.xlsx)")
    args = ap.parse_args(argv)

    if not os.path.isdir(args.folder):
        print(f"Folder not found: {args.folder}", file=sys.stderr)
        return 1
    files = find_files(args.folder)
    if not files:
        print(f"No PDF or image files in {args.folder}", file=sys.stderr)
        return 1

    results = []
    for i, path in enumerate(files, 1):
        inv = process_file(path)
        results.append(inv)
        print(f"[{i}/{len(files)}] {inv['status']:<6} {inv['source_file']}")
    mark_duplicates(results)

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    write_excel(results, args.output)
    ok = sum(r["status"] == "OK" for r in results)
    print(f"\nDone: {len(results)} invoices, {ok} OK, {len(results) - ok} to review -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
