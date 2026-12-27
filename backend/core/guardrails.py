import html
import re

from fastapi import HTTPException
from pydantic import BaseModel

_TICKER_RE = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?\Z")
_CIK_RE = re.compile(r"^\d{1,10}\Z")


class TickerInput(BaseModel):
    ticker: str


def validate_ticker(ticker: str) -> str:
    candidate = ticker.upper()
    if not _TICKER_RE.match(candidate):
        raise HTTPException(
            status_code=400, detail="Invalid ticker format. Potential Injection detected."
        )
    return candidate


def validate_cik(cik: str) -> str:
    if not _CIK_RE.match(cik):
        raise HTTPException(status_code=400, detail="Invalid CIK format")
    return cik


def sanitize_context(context: str) -> str:
    """Escape XML/HTML delimiters so untrusted filing text cannot break out of <context> blocks."""
    if not context:
        return ""
    return html.escape(context, quote=False)
