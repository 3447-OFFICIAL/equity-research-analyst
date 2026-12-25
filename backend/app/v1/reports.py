from fastapi import APIRouter, Depends
from fastapi_limiter.depends import RateLimiter

from backend.agents.tasks import generate_research_report_task
from backend.core.guardrails import validate_ticker
from backend.core.security import get_current_active_user
from backend.models.user import User

router = APIRouter()


@router.post("/{ticker}", dependencies=[Depends(RateLimiter(times=5, seconds=60))])
async def create_report(
    ticker: str, cik: str, current_user: User = Depends(get_current_active_user)
) -> dict[str, str]:
    """Queue a cited research report built from the company's latest 10-K."""
    ticker = validate_ticker(ticker)
    task = generate_research_report_task.delay(ticker, cik)
    return {"ticker": ticker, "task_id": task.id, "report_status": "queued"}


@router.get("/task/{task_id}", dependencies=[Depends(RateLimiter(times=60, seconds=60))])
async def get_report(
    task_id: str, current_user: User = Depends(get_current_active_user)
) -> dict[str, object]:
    result = generate_research_report_task.AsyncResult(task_id)
    body: dict[str, object] = {"task_id": task_id, "report_status": result.status}
    if result.successful():
        body["report"] = result.result
    return body
