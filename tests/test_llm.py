"""
tests/test_llm.py
AI rezim testiran LAZNIM odgovorom servisa: nema pravog poziva, ne treba kljuc, nema troska.
"""
import json
import os

import pytest

from extractor.cli import main, process_file
from extractor.llm import AIError, extract_fields_ai

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")
INVOICE_01 = {
    "invoice_number": "2026-0153", "issue_date": "2026-11-12", "supplier_name": "Sunčani Breg d.o.o.",
    "supplier_tax_id": "108345272", "buyer_tax_id": "105006006", "subtotal": 24500, "vat_rate": 20,
    "vat_amount": 4900, "total": 29400, "currency": "RSD",
    "items": [{"description": "Usluga održavanja sajta, novembar", "quantity": 1, "unit_price": 12000, "amount": 12000},
              {"description": "Hosting paket Biznis (12 meseci)", "quantity": 1, "unit_price": 9600, "amount": 9600},
              {"description": "Registracija domena .rs", "quantity": 2, "unit_price": 1450, "amount": 2900}],
}


def fake_api(reply_obj=None, reply_text=None, calls=None):
    """Vraca funkciju koja glumi Anthropic API i pamti sta joj je poslato."""
    def post(url, headers, body):
        if calls is not None:
            calls.append((url, headers, body))
        text = reply_text if reply_text is not None else json.dumps(reply_obj, ensure_ascii=False)
        return {"content": [{"type": "text", "text": text}]}
    return post


def test_ai_result_is_normalized_and_request_is_correct():
    calls = []
    fields = extract_fields_ai("RACUN br. 2026-0153 ...", api_key="test-key", post=fake_api(INVOICE_01, calls=calls))
    assert fields["vat_rate"] == 0.2          # "20" je pretvoreno u 0.2
    assert fields["total"] == 29400.0
    assert len(fields["items"]) == 3
    url, headers, body = calls[0]
    assert url.endswith("/v1/messages")
    assert headers["x-api-key"] == "test-key"
    assert "2026-0153" in body["messages"][0]["content"]


def test_ai_reply_inside_code_fence_is_parsed():
    reply = "Here it is:\n```json\n" + json.dumps(INVOICE_01) + "\n```"
    assert extract_fields_ai("x", api_key="k", post=fake_api(reply_text=reply))["invoice_number"] == "2026-0153"


def test_ai_mode_full_pipeline_ok(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    inv = process_file(os.path.join(SAMPLES, "01_racun_digitalni.pdf"), use_ai=True, post=fake_api(INVOICE_01))
    assert inv["method"] == "pdf+ai"
    assert inv["status"] == "OK", inv["issues"]


def test_wrong_ai_answer_is_caught_by_checks(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    wrong = {**INVOICE_01, "total": 39400}    # AI "pogresio" ukupan iznos
    inv = process_file(os.path.join(SAMPLES, "01_racun_digitalni.pdf"), use_ai=True, post=fake_api(wrong))
    assert inv["status"] == "REVIEW"
    assert any("39400.00" in i for i in inv["issues"])


def test_ai_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def broken(url, headers, body):
        raise TimeoutError("timed out")

    inv = process_file(os.path.join(SAMPLES, "01_racun_digitalni.pdf"), use_ai=True, post=broken)
    assert inv["total"] == 29400.0            # pravila su ipak izvukla podatke
    assert inv["status"] == "REVIEW"
    assert any("AI failed" in i for i in inv["issues"])


def test_missing_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(AIError):
        extract_fields_ai("x", post=fake_api(INVOICE_01))
    assert main([SAMPLES, "--ai"]) == 1       # CLI odbija bez kljuca, nista ne salje
