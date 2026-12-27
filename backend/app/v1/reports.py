from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.agents.tasks import generate_research_report_task
from backend.core.guardrails import validate_cik, validate_ticker
from backend.core.rate_limit import RateLimiter
from backend.core.security import DbSession, get_current_active_user
from backend.models.report import Report
from backend.models.user import User
from backend.reports.pdf_generator import render_pdf_bytes

router = APIRouter()


def _get_owned_report(db, task_id: str, current_user: User) -> Report:
    report = db.query(Report).filter(Report.task_id == task_id).first()
    if report is None or (report.user_id != current_user.id and current_user.role != "admin"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report task not found")
    return report


@router.get("", dependencies=[Depends(RateLimiter(times=30, seconds=60))])
async def list_reports(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, object]:
    query = db.query(Report).filter(Report.user_id == current_user.id)
    total = query.count()
    rows = query.order_by(Report.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "task_id": r.task_id,
                "ticker": r.ticker,
                "cik": r.cik,
                "report_status": r.status,
                "recommendation": r.recommendation,
                "confidence": float(r.confidence) if r.confidence is not None else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/{ticker}", dependencies=[Depends(RateLimiter(times=5, seconds=60))])
async def create_report(
    ticker: str,
    cik: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: DbSession,
) -> dict[str, str]:
    """Queue a cited research report built from the company's latest 10-K."""
    clean_ticker = validate_ticker(ticker)
    clean_cik = validate_cik(cik)
    task = generate_research_report_task.delay(clean_ticker, clean_cik)
    report = Report(
        task_id=task.id,
        user_id=current_user.id,
        ticker=clean_ticker,
        cik=clean_cik,
        status="PENDING",
    )
    db.add(report)
    db.commit()
    return {"ticker": clean_ticker, "task_id": task.id, "report_status": "queued"}


@router.get("/task/{task_id}", dependencies=[Depends(RateLimiter(times=60, seconds=60))])
async def get_report(
    task_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: DbSession,
) -> dict[str, object]:
    report = _get_owned_report(db, task_id, current_user)
    body: dict[str, object] = {
        "task_id": report.task_id,
        "ticker": report.ticker,
        "report_status": report.status,
    }
    if report.status == "PENDING" or report.status == "STARTED":
        result = generate_research_report_task.AsyncResult(task_id)
        if result.status in {"STARTED", "SUCCESS", "FAILURE"}:
            body["report_status"] = result.status
        if result.successful() and result.result:
            body["report"] = result.result
        elif result.failed():
            body["error"] = "Report generation failed. Check worker logs for details."
        return body

    if report.status == "SUCCESS" and report.result_json is not None:
        body["report"] = report.result_json
    elif report.status == "FAILURE":
        body["error"] = report.error_message or "Report generation failed."
    return body


@router.get("/task/{task_id}/pdf", dependencies=[Depends(RateLimiter(times=20, seconds=60))])
async def download_report_pdf(
    task_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: DbSession,
) -> Response:
    report = _get_owned_report(db, task_id, current_user)
    if report.status != "SUCCESS" or report.result_json is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Report is not ready for PDF export",
        )
    pdf_bytes = render_pdf_bytes(report.result_json)
    filename = f"{report.ticker}-research-report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
