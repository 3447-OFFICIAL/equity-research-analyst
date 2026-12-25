import re

import httpx
from fastapi import HTTPException
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from backend.core.config import settings
from backend.core.guardrails import validate_ticker


class SECFilingIngestionService:
    def __init__(self):
        self.headers = {"User-Agent": settings.sec_user_agent}
        self.base_url = "https://data.sec.gov/submissions"

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.RequestError, httpx.HTTPStatusError)),
    )
    async def download_10k(self, ticker: str, cik: str) -> tuple[str, str]:
        """Return (document label, HTML) for the company's latest 10-K."""
        ticker = validate_ticker(ticker)
        if not re.match(r"^\d{1,10}$", cik):
            raise HTTPException(status_code=400, detail="Invalid CIK format")

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.base_url}/CIK{cik.zfill(10)}.json", headers=self.headers
            )
            response.raise_for_status()
            data = response.json()
            if ticker not in data.get("tickers", []):
                raise HTTPException(status_code=400, detail="CIK does not belong to this ticker")

            filings = data.get("filings", {}).get("recent", {})
            for idx, form in enumerate(filings.get("form", [])):
                if form == "10-K":
                    accession = filings["accessionNumber"][idx].replace("-", "")
                    url = (
                        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/"
                        f"{filings['primaryDocument'][idx]}"
                    )
                    document = await client.get(url, headers=self.headers)
                    document.raise_for_status()
                    return f"{ticker} 10-K {filings['filingDate'][idx]}", document.text
        raise HTTPException(status_code=404, detail="No 10-K found for this company")
