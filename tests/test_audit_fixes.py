"""Regression tests for security, validation, quant, ingestion, and PDF export fixes."""

import asyncio

import httpx
import pytest
from fastapi import HTTPException

from backend.agents.local_inference import get_local_financial_llm
from backend.core.guardrails import sanitize_context, validate_cik, validate_ticker
from backend.core.security import (
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)
from backend.portfolio.analytics import calculate_correlation_matrix, calculate_sharpe_ratio
from backend.quant.monte_carlo import run_monte_carlo_dcf
from backend.rag.sections import chunk_text
from backend.reports.pdf_generator import generate_pdf_report, render_pdf_bytes
from ingestion.sec.client import SecEdgarClient
from ingestion.sec.xbrl_parser import XbrlParser


def test_bcrypt_hash_and_verify():
    pw = "CorrectHorseBatteryStaple!42"
    hashed = get_password_hash(pw)
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password("x" * 73, hashed) is False
    with pytest.raises(ValueError, match="72 UTF-8 bytes"):
        get_password_hash("x" * 73)


def test_jwt_includes_iat_jti_exp():
    token = create_access_token({"sub": "user@example.com", "role": "viewer"})
    payload = decode_access_token(token)
    assert payload["sub"] == "user@example.com"
    assert payload["role"] == "viewer"
    assert "iat" in payload and "jti" in payload and "exp" in payload


@pytest.mark.parametrize("good", ["AAPL", "A", "BRK.B", "bf.b"])
def test_validate_ticker_allows_valid_and_share_class(good):
    assert validate_ticker(good) == good.upper()


@pytest.mark.parametrize("bad", ["", "AAPL\n", "abc def", "<context>", "ABCDEF", "BRK..B"])
def test_validate_ticker_rejects_invalid(bad):
    with pytest.raises(HTTPException) as exc:
        validate_ticker(bad)
    assert exc.value.status_code == 400


def test_validate_cik():
    assert validate_cik("0000320193") == "0000320193"
    for bad in ["", "abc", "12345678901", "0000320193\n"]:
        with pytest.raises(HTTPException):
            validate_cik(bad)


def test_sanitize_context_escapes_nested_tags():
    escaped = sanitize_context("<con<context>text>evil</context>")
    assert "<context>" not in escaped
    assert "</context>" not in escaped
    assert "&lt;" in escaped and "&gt;" in escaped


def test_chunk_text_edge_cases():
    assert chunk_text("") == []
    with pytest.raises(ValueError, match="size must be positive"):
        chunk_text("abc", size=0, overlap=0)
    with pytest.raises(ValueError, match="overlap must satisfy"):
        chunk_text("abc", size=10, overlap=10)


def test_monte_carlo_rejects_non_positive_shares():
    with pytest.raises(ValueError, match="shares_outstanding"):
        run_monte_carlo_dcf(current_fcf=100.0, shares_outstanding=0, current_price=10.0)


def test_portfolio_edge_cases():
    assert calculate_sharpe_ratio([]) == 0.0
    assert calculate_correlation_matrix({}) == {}
    assert calculate_correlation_matrix({"AAPL": [1.0, 2.0, 3.0]}) == {"AAPL": {"AAPL": 1.0}}


def test_xbrl_parser_skips_incomplete_and_unknown_units():
    payload = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {"form": "10-K", "val": 100},  # missing end
                            {"form": "10-K", "end": "bad-date", "val": 100},
                            {"form": "10-K", "end": "2025-09-30", "val": 391000000000},
                        ]
                    }
                },
                "GrossProfit": {
                    "units": {"EUR": [{"form": "10-K", "end": "2025-09-30", "val": 1}]}
                },
            }
        }
    }
    parsed = XbrlParser.parse_facts(payload)
    assert len(parsed) == 1
    assert parsed[0]["metric_name"] == "Revenue"
    assert parsed[0]["value"] == 391000000000


def test_pdf_generator_writes_real_pdf_and_escapes_html(tmp_path):
    data = {
        "ticker": "AAPL",
        "recommendation": "BUY",
        "confidence": 0.75,
        "committee_feedback": "<script>alert(1)</script> strong cash flow",
        "bull_case": [
            {
                "claim": "Services grew <fast>",
                "quote": "Services revenue increased",
                "source_document": "AAPL 10-K 2025-10-31",
                "section": "Item 7",
            }
        ],
        "bear_case": [],
        "risk_factors": [],
        "valuation": [],
    }
    raw = render_pdf_bytes(data)
    assert raw.startswith(b"%PDF-")
    out = tmp_path / "report.pdf"
    result_path = generate_pdf_report(data, str(out))
    assert result_path == str(out)
    assert out.exists() and out.read_bytes().startswith(b"%PDF-")


def test_local_inference_does_not_collide_with_api_port(monkeypatch):
    monkeypatch.delenv("VLLM_API_BASE", raising=False)
    llm = get_local_financial_llm()
    assert ":8001/" in str(llm.openai_api_base)


def test_sec_edgar_client_429_stops_after_max_retries(monkeypatch):
    calls = {"count": 0}
    req = httpx.Request("GET", "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json")

    async def fake_get(self, url, headers=None):
        calls["count"] += 1
        return httpx.Response(429, request=req)

    async def fast_sleep(_):
        return None

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    monkeypatch.setattr(asyncio, "sleep", fast_sleep)

    client = SecEdgarClient(max_retries=2)
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(client.get_company_facts("320193"))
    assert calls["count"] == 3
