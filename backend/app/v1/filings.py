from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backend.core.guardrails import validate_ticker
from backend.core.rate_limit import RateLimiter
from backend.core.security import DbSession, get_current_active_user
from backend.models.company import Company
from backend.models.filing import Filing
from backend.models.user import User

router = APIRouter()


@router.get("/{ticker}", dependencies=[Depends(RateLimiter(times=20, seconds=60))])
async def get_filings(
    ticker: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    clean_ticker = validate_ticker(ticker)
    company = db.query(Company).filter(Company.ticker == clean_ticker).first()
    if company is None:
        return {"ticker": clean_ticker, "total": 0, "filings": []}

    query = db.query(Filing).filter(Filing.company_id == company.id)
    total = query.count()
    rows = query.order_by(Filing.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "ticker": clean_ticker,
        "total": total,
        "filings": [
            {
                "id": f.id,
                "accession_number": f.accession_number,
                "form_type": f.form_type,
                "filing_date": f.filing_date.isoformat() if f.filing_date else None,
                "has_risk_factors": bool(f.risk_factors),
                "has_mda": bool(f.mda),
                "raw_source_url": f.raw_source_url,
            }
            for f in rows
        ],
    }
