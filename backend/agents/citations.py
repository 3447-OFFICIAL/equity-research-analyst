from pydantic import BaseModel, Field

from backend.rag.retriever import RetrievedDocument

MIN_QUOTE_CHARS = 20
FULL_COVERAGE_CHUNKS = 4


class Claim(BaseModel):
    claim: str = Field(..., description="The claim made by the analyst.")
    chunk_id: str = Field(..., description="id of the <chunk> that supports the claim.")
    quote: str = Field(..., description="Text copied word for word from that chunk.")


def _normalise(text: str) -> str:
    return " ".join(text.split()).lower()


def verify_claims(claims: list[Claim], documents: list[RetrievedDocument]) -> list[dict]:
    """Keep only claims whose quote really appears in a chunk that was retrieved.

    This proves the quoted words are in the filing, not that they imply the claim.
    """
    by_id = {d.id: d for d in documents}
    verified = []
    for claim in claims:
        doc = by_id.get(claim.chunk_id)
        quote = _normalise(claim.quote)
        if doc is None or len(quote) < MIN_QUOTE_CHARS or quote not in _normalise(doc.text):
            continue
        verified.append(
            {
                "claim": claim.claim,
                "quote": claim.quote,
                "chunk_id": doc.id,
                "source_document": doc.source,
                "section": doc.section,
                "retrieval_score": round(doc.score, 3),
            }
        )
    return verified


def score_confidence(verified: list[dict], proposed: int) -> float:
    """Share of claims that passed verification, scaled down when evidence is thin."""
    if not verified or not proposed:
        return 0.0
    cited = len({c["chunk_id"] for c in verified})
    coverage = min(1.0, cited / FULL_COVERAGE_CHUNKS)
    return round(len(verified) / proposed * coverage, 2)


def save_citation(db_session, report_id: int, citation: dict):
    from backend.models.citation import Citation

    db_session.add(
        Citation(
            report_id=report_id,
            claim_text=citation["claim"],
            source_document=citation["source_document"],
            section_name=citation["section"],
            chunk_id=citation["chunk_id"],
        )
    )
    db_session.commit()
