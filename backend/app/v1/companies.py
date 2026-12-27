from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.core.guardrails import validate_ticker
from backend.core.rate_limit import RateLimiter
from backend.core.security import DbSession, get_current_active_user
from backend.models.company import Company
from backend.models.user import User

router = APIRouter()


@router.get("/{ticker}", dependencies=[Depends(RateLimiter(times=20, seconds=60))])
async def get_company(
    ticker: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: DbSession,
) -> dict[str, object]:
    clean_ticker = validate_ticker(ticker)
    company = db.query(Company).filter(Company.ticker == clean_ticker).first()
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company {clean_ticker} has not been ingested yet",
        )
    return {
        "id": company.id,
        "ticker": company.ticker,
        "name": company.name,
        "sector": company.sector,
    }
