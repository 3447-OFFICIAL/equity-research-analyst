import asyncio
import json

import redis

from backend.agents.debate.analysts import ANALYSTS
from backend.agents.debate.workflow import run_debate
from backend.core.celery_app import celery_app
from backend.core.config import settings
from backend.core.logger import get_logger, setup_logging
from backend.database.session import SessionLocal
from backend.models.citation import Citation
from backend.models.company import Company
from backend.models.filing import Filing
from backend.models.report import Report
from backend.rag.retriever import build_retriever
from backend.rag.sections import extract_sections
from ingestion.sec.service import SECFilingIngestionService

setup_logging()
logger = get_logger(__name__)


def publish_progress(task_id: str, status: str, stage: str, progress: int, **extra) -> None:
    """Publish real-time task progress to Redis Pub/Sub for WebSocket subscribers."""
    payload = {
        "task_id": task_id,
        "status": status,
        "current_agent": stage,
        "progress": progress,
        **extra,
    }
    try:
        client = redis.from_url(settings.celery_broker_url, decode_responses=True)
        try:
            client.publish(f"report_progress:{task_id}", json.dumps(payload))
        finally:
            client.close()
    except Exception as exc:
        logger.warning("progress_publish_failed", task_id=task_id, error=str(exc))


def _update_report_row(task_id: str, **fields) -> Report | None:
    db = SessionLocal()
    try:
        report = db.query(Report).filter(Report.task_id == task_id).first()
        if report is None:
            return None
        for key, value in fields.items():
            setattr(report, key, value)
        db.commit()
        db.refresh(report)
        return report
    finally:
        db.close()


def _persist_filing_and_citations(
    task_id: str, ticker: str, source: str, sections: dict[str, str], result: dict
) -> None:
    db = SessionLocal()
    try:
        company = db.query(Company).filter(Company.ticker == ticker).first()
        if company is None:
            company = Company(ticker=ticker, name=ticker)
            db.add(company)
            db.flush()

        existing_filing = db.query(Filing).filter(Filing.accession_number == source).first()
        if existing_filing is None:
            db.add(
                Filing(
                    company_id=company.id,
                    accession_number=source,
                    form_type="10-K",
                    risk_factors=sections.get("Item 1A"),
                    mda=sections.get("Item 7"),
                )
            )

        report = db.query(Report).filter(Report.task_id == task_id).first()
        if report is not None:
            report.status = "SUCCESS"
            report.recommendation = result.get("recommendation")
            report.confidence = result.get("confidence")
            report.rounds = result.get("rounds")
            report.committee_feedback = result.get("committee_feedback")
            report.error_message = None
            report.result_json = result
            db.query(Citation).filter(Citation.report_id == report.id).delete()
            for state_key, _, _ in ANALYSTS.values():
                for claim in result.get(state_key, []):
                    db.add(
                        Citation(
                            report_id=report.id,
                            claim_text=claim.get("claim", ""),
                            quote=claim.get("quote"),
                            source_document=claim.get("source_document"),
                            section_name=claim.get("section"),
                            chunk_id=claim.get("chunk_id"),
                            confidence=claim.get("retrieval_score"),
                        )
                    )
        db.commit()
    finally:
        db.close()


@celery_app.task(bind=True, name="generate_research_report")
def generate_research_report_task(self, ticker: str, cik: str) -> dict:
    """Index the company's latest 10-K, run the cited debate, and persist report + citations."""
    from langchain_openai import ChatOpenAI

    task_id = self.request.id or "unknown"
    upper_ticker = ticker.upper()
    try:
        _update_report_row(task_id, status="STARTED")
        publish_progress(task_id, "processing", "Downloading SEC 10-K filing", 15)

        source, filing_html = asyncio.run(
            SECFilingIngestionService().download_10k(upper_ticker, cik)
        )
        publish_progress(task_id, "processing", "Extracting Item 1A & Item 7 sections", 35)

        sections = extract_sections(filing_html)
        if not sections:
            raise ValueError(f"No Risk Factors or MD&A found in the latest 10-K for {upper_ticker}")

        publish_progress(task_id, "processing", "Indexing filing chunks in Pinecone", 55)
        retriever = build_retriever()
        retriever.add_filing(upper_ticker, source, sections)

        publish_progress(task_id, "processing", "Running multi-agent cited debate", 75)
        llm = ChatOpenAI(
            model="gpt-4o",
            temperature=0.2,
            api_key=settings.openai_api_key,
            timeout=60,
            max_retries=2,
        )
        result = run_debate(upper_ticker, retriever, llm)

        publish_progress(task_id, "processing", "Saving report and citations", 92)
        _persist_filing_and_citations(task_id, upper_ticker, source, sections, result)
        publish_progress(task_id, "completed", "Report ready", 100)
        return result
    except Exception as exc:
        logger.error("report_task_failed", task_id=task_id, ticker=upper_ticker, error=str(exc))
        _update_report_row(task_id, status="FAILURE", error_message=str(exc)[:500])
        publish_progress(task_id, "failed", str(exc)[:200], 100)
        raise
