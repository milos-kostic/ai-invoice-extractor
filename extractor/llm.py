"""
extractor/llm.py
Opcioni AI rezim: tekst racuna ide LLM-u (Anthropic Messages API), odgovor je JSON
u istom obliku kao rezultat rules.extract_fields. Rezultat AI-ja prolazi iste
provere (validate.py) kao i rezultat pravila.

Kljuc se cita SAMO iz promenljive okruzenja ANTHROPIC_API_KEY.
Model se moze promeniti promenljivom AIE_MODEL.
Bez spoljnih paketa (urllib), da bi se lako testiralo lazim odgovorom (parametar post).
"""
import json
import os
import re
import urllib.request

from extractor.rules import parse_date

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-5-5"
FIELDS = ["invoice_number", "issue_date", "supplier_name", "supplier_tax_id", "buyer_tax_id",
          "subtotal", "vat_rate", "vat_amount", "total", "currency"]

SYSTEM_PROMPT = (
    "You extract data from invoice text. Reply with ONE JSON object and nothing else, with keys: "
    + ", ".join(FIELDS) + ", items. "
    "issue_date as YYYY-MM-DD; amounts as plain numbers (no thousands separators); vat_rate as a "
    "fraction (0.2 for 20%); currency as a 3-letter code; supplier_tax_id is the seller's tax ID "
    "(PIB / VAT ID), buyer_tax_id the buyer's; items is a list of objects with description, "
    "quantity, unit_price, amount. Use null for anything not present. Do not invent values."
)


class AIError(Exception):
    pass


def _http_post(url: str, headers: dict, body: dict, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _num(v):
    if v is None or v == "":
        return None
    try:
        return round(float(str(v).replace(",", "")), 2)
    except ValueError:
        return None


def _normalize(data: dict) -> dict:
    out = {k: data.get(k) for k in FIELDS}
    for k in ("subtotal", "vat_amount", "total"):
        out[k] = _num(out[k])
    rate = _num(out["vat_rate"])
    out["vat_rate"] = rate / 100 if rate and rate > 1 else rate  # "20" -> 0.2
    if out["issue_date"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(out["issue_date"])):
        out["issue_date"] = parse_date(str(out["issue_date"]))
    out["items"] = []
    for it in data.get("items") or []:
        item = {"description": str(it.get("description") or "").strip(), "quantity": _num(it.get("quantity")),
                "unit_price": _num(it.get("unit_price")), "amount": _num(it.get("amount"))}
        if item["amount"] is not None:
            out["items"].append(item)
    return out


def extract_fields_ai(text: str, api_key: str | None = None, model: str | None = None, post=None) -> dict:
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise AIError("ANTHROPIC_API_KEY is not set")
    body = {
        "model": model or os.environ.get("AIE_MODEL", DEFAULT_MODEL),
        "max_tokens": 2000,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": f"<invoice>\n{text}\n</invoice>"}],
    }
    headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    try:
        resp = (post or _http_post)(API_URL, headers, body)
        reply = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
    except Exception as exc:
        raise AIError(f"API call failed: {exc}") from exc
    m = re.search(r"\{.*\}", reply, re.S)  # JSON i kad ga model obavije u ``` blok
    if not m:
        raise AIError("AI reply contained no JSON")
    try:
        return _normalize(json.loads(m.group(0)))
    except (json.JSONDecodeError, AttributeError) as exc:
        raise AIError(f"AI reply was not valid JSON: {exc}") from exc
