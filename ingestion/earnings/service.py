import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from backend.core.config import settings
from backend.core.guardrails import validate_ticker


class TranscriptIngestionService:
    def __init__(self):
        self.api_key = settings.fmp_api_key

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.RequestError, httpx.HTTPStatusError)),
    )
    async def fetch_transcript(self, ticker: str, year: int, quarter: int) -> dict[str, object]:
        ticker = validate_ticker(ticker)
        mock_transcript = (
            f"Welcome to the {ticker} Q{quarter} {year} earnings call. Our revenue grew by 15%..."
        )
        return {
            "ticker": ticker,
            "quarter": quarter,
            "year": year,
            "content": mock_transcript,
        }

    def chunk_transcript(self, transcript: str) -> list[str]:
        paragraphs = transcript.split("\n\n")
        return [p.strip() for p in paragraphs if p.strip()]
