import asyncio

from backend.agents.debate.workflow import run_debate
from backend.core.celery_app import celery_app
from backend.core.config import settings
from backend.rag.retriever import build_retriever
from backend.rag.sections import extract_sections
from ingestion.sec.service import SECFilingIngestionService


@celery_app.task(name="generate_research_report")
def generate_research_report_task(ticker: str, cik: str) -> dict:
    """Index the company's latest 10-K, then run the cited debate over it."""
    from langchain_openai import ChatOpenAI

    source, filing_html = asyncio.run(SECFilingIngestionService().download_10k(ticker, cik))
    sections = extract_sections(filing_html)
    if not sections:
        raise ValueError(f"No Risk Factors or MD&A found in the latest 10-K for {ticker}")

    retriever = build_retriever()
    retriever.add_filing(ticker.upper(), source, sections)
    llm = ChatOpenAI(model="gpt-4o", temperature=0.2, api_key=settings.openai_api_key)
    return run_debate(ticker, retriever, llm)
