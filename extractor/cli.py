"""
extractor/cli.py
Pokretanje celog toka jednom komandom:

  python -m extractor samples
  python -m extractor samples -o output/invoices.xlsx
  python -m extractor samples --ai     (AI rezim, treba ANTHROPIC_API_KEY)
"""
import argparse
import os
import sys

from extractor.excel import write_excel
from extractor.llm import AIError, extract_fields_ai
from extractor.pdf_text import SUPPORTED_EXT, extract_text
from extractor.rules import extract_fields
from extractor.validate import mark_duplicates, validate


def find_files(folder: str) -> list[str]:
    return sorted(
        os.path.join(folder, f) for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in SUPPORTED_EXT
    )


def process_file(path: str, use_ai: bool = False, post=None) -> dict:
    name = os.path.basename(path)
    try:
        text, method = extract_text(path)
    except Exception as exc:  # jedan los fajl ne sme da zaustavi ceo folder
        return {"source_file": name, "method": "-", "items": [], "status": "REVIEW",
                "issues": [f"Could not read file: {exc}"]}
    note = None
    if use_ai:
        try:
            fields, method = extract_fields_ai(text, post=post), method + "+ai"
        except AIError as exc:  # AI nije uspeo: pravila, uz napomenu u Review
            fields, note = extract_fields(text), f"AI failed ({exc}); used rules instead"
    else:
        fields = extract_fields(text)
    inv = validate({**fields, "source_file": name, "method": method})
    if note:
        inv["issues"].append(note)
        inv["status"] = "REVIEW"
    return inv


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m extractor",
                                 description="Extract invoice data from PDFs and images into Excel.")
    ap.add_argument("folder", help="folder with invoices (PDF, PNG, JPG, TIFF)")
    ap.add_argument("-o", "--output", default=os.path.join("output", "invoices.xlsx"),
                    help="output Excel file (default: output/invoices.xlsx)")
    ap.add_argument("--ai", action="store_true",
                    help="use an LLM (Anthropic API) for extraction; sends invoice text to the API")
    args = ap.parse_args(argv)

    if args.ai:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("--ai needs the ANTHROPIC_API_KEY environment variable.", file=sys.stderr)
            return 1
        print("AI mode: invoice text will be sent to the Anthropic API.")

    if not os.path.isdir(args.folder):
        print(f"Folder not found: {args.folder}", file=sys.stderr)
        return 1
    files = find_files(args.folder)
    if not files:
        print(f"No PDF or image files in {args.folder}", file=sys.stderr)
        return 1

    results = []
    for i, path in enumerate(files, 1):
        inv = process_file(path, use_ai=args.ai)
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
