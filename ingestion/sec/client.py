import asyncio
from typing import Any

import httpx


class SecEdgarClient:
    """Async client for SEC EDGAR API with rate limiting (10 req/sec) and bounded 429 retries."""

    BASE_URL = "https://data.sec.gov/api/xbrl/companyfacts"

    def __init__(
        self,
        user_agent: str = "EquityResearchPlatform admin@equityresearch.com",
        max_retries: int = 3,
    ):
        self.headers = {"User-Agent": user_agent}
        self.semaphore = asyncio.Semaphore(10)
        self.max_retries = max_retries

    async def get_company_facts(self, cik: str) -> dict[str, Any]:
        """Fetch historical XBRL facts for a given CIK (zero-padded to 10 digits)."""
        padded_cik = str(cik).zfill(10)
        url = f"{self.BASE_URL}/CIK{padded_cik}.json"

        async with self.semaphore, httpx.AsyncClient(timeout=30) as client:
            for attempt in range(self.max_retries + 1):
                response = await client.get(url, headers=self.headers)
                if response.status_code == 429 and attempt < self.max_retries:
                    await asyncio.sleep(min(2**attempt, 8))
                    continue
                response.raise_for_status()
                await asyncio.sleep(0.1)
                return response.json()

        raise httpx.HTTPStatusError(
            "SEC EDGAR rate limit exceeded after retries",
            request=response.request,
            response=response,
        )
