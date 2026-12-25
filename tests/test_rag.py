"""RAG, citation checking and confidence scoring, with fake models and a fake vector index."""

import re
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.agents.citations import Claim, score_confidence, verify_claims
from backend.agents.debate.analysts import AnalystClaims
from backend.agents.debate.committee import CommitteeVerdict
from backend.agents.debate.workflow import run_debate
from backend.rag.retriever import PineconeRetriever
from backend.rag.sections import chunk_text, extract_sections

RISK = "Our business depends on a single supplier located in one region, which could disrupt sales."
MDNA = "Net revenue increased 15 percent year over year, driven by growth in subscription services."


class FakeEmbeddings:
    def embed_documents(self, texts):
        return [[float(len(t)), 1.0] for t in texts]

    def embed_query(self, text):
        return [1.0, 1.0]


class FakeIndex:
    def __init__(self):
        self.spaces = {}

    def upsert(self, vectors, namespace):
        self.spaces.setdefault(namespace, {}).update({v["id"]: v for v in vectors})

    def fetch(self, ids, namespace):
        rows = self.spaces.get(namespace, {})
        return SimpleNamespace(vectors={i: rows[i] for i in ids if i in rows})

    def query(self, vector, top_k, namespace, include_metadata, filter=None):
        rows = list(self.spaces.get(namespace, {}).values())
        if filter:
            rows = [r for r in rows if r["metadata"]["source"] == filter["source"]["$eq"]]
        rows = rows[:top_k]
        return SimpleNamespace(
            matches=[
                SimpleNamespace(id=r["id"], score=0.8, metadata=r["metadata"]) for r in rows
            ]
        )


class FakeLLM:
    """Analysts quote the first chunk they are given and also invent one citation."""

    def with_structured_output(self, schema):
        def invoke(messages):
            prompt = messages[-1][1]
            if schema is CommitteeVerdict:
                return CommitteeVerdict(recommendation="BUY", feedback="")
            found = re.search(r'<chunk id="([^"]+)"[^>]*>\n(.+?)\n</chunk>', prompt, re.S)
            claims = [Claim(claim="Invented", chunk_id="nope:1", quote="x" * 40)]
            if found:
                claims.append(Claim(claim="Real", chunk_id=found[1], quote=found[2][:60]))
            return AnalystClaims(claims=claims)

        return SimpleNamespace(invoke=invoke)


def retriever():
    return PineconeRetriever(FakeIndex(), FakeEmbeddings())


def test_extract_sections_skips_table_of_contents():
    html = (
        "<p>Item 1A. Risk Factors 5</p><p>Item 1B. Staff 9</p>"
        "<p>Item 7. Discussion 20</p><p>Item 7A. Market 30</p>"
        f"<p>Item 1A. Risk Factors</p><p>{RISK}</p><p>Item 1B. Staff</p>"
        f"<p>Item 7. Discussion</p><p>{MDNA}</p><p>Item 7A. Market</p>"
    )
    sections = extract_sections(html)
    assert RISK in sections["Item 1A"]
    assert MDNA in sections["Item 7"]
    assert "Staff" not in sections["Item 1A"]


def test_chunks_overlap_and_cover_text():
    text = "".join(str(i % 10) for i in range(3500))
    chunks = chunk_text(text, size=1500, overlap=200)
    assert [len(c) for c in chunks] == [1500, 1500, 900]
    assert chunks[0][-200:] == chunks[1][:200]


def test_retrieval_is_isolated_by_ticker_and_reindexing_does_not_duplicate():
    r = retriever()
    r.add_filing("AAA", "10-K 1", {"Item 1A": RISK})
    r.add_filing("AAA", "10-K 1", {"Item 1A": RISK})
    r.add_filing("BBB", "10-K 2", {"Item 7": MDNA})
    docs = r.retrieve("AAA", "risk")
    assert [d.text for d in docs] == [RISK]
    assert docs[0].source == "10-K 1"
    assert docs[0].section == "Item 1A"
    assert r.retrieve("CCC", "risk") == []


def test_newer_filing_hides_the_older_one():
    r = retriever()
    r.add_filing("AAA", "10-K 2024", {"Item 1A": RISK})
    r.add_filing("AAA", "10-K 2025", {"Item 7": MDNA})
    assert [d.source for d in r.retrieve("AAA", "risk")] == ["10-K 2025"]


class LaggingIndex(FakeIndex):
    def __init__(self, misses):
        super().__init__()
        self.misses = misses

    def fetch(self, ids, namespace):
        if self.misses:
            self.misses -= 1
            return SimpleNamespace(vectors={})
        return super().fetch(ids, namespace)


def test_indexing_waits_until_chunks_are_visible():
    index = LaggingIndex(misses=2)
    PineconeRetriever(index, FakeEmbeddings()).add_filing("AAA", "10-K", {"Item 1A": RISK})
    assert index.misses == 0
    never = PineconeRetriever(LaggingIndex(misses=10**9), FakeEmbeddings(), visible_timeout=0.6)
    with pytest.raises(TimeoutError):
        never.add_filing("AAA", "10-K", {"Item 1A": RISK})


def test_verification_rejects_unknown_chunks_and_unsupported_quotes():
    r = retriever()
    r.add_filing("AAA", "10-K 1", {"Item 1A": RISK})
    docs = r.retrieve("AAA", "risk")
    good = Claim(claim="a", chunk_id=docs[0].id, quote="depends on a single   supplier located")
    wrong_id = Claim(claim="b", chunk_id="AAA:fake", quote=RISK)
    wrong_quote = Claim(claim="c", chunk_id=docs[0].id, quote="revenue doubled, margins expanded")
    too_short = Claim(claim="d", chunk_id=docs[0].id, quote="Our")
    verified = verify_claims([good, wrong_id, wrong_quote, too_short], docs)
    assert [v["claim"] for v in verified] == ["a"]
    assert verified[0]["source_document"] == "10-K 1"
    assert verified[0]["section"] == "Item 1A"


def test_confidence_comes_from_verification():
    cited = [{"chunk_id": str(i)} for i in range(4)]
    assert score_confidence(cited, proposed=4) == 1.0
    assert score_confidence(cited, proposed=8) == 0.5
    assert score_confidence(cited[:2], proposed=2) == 0.5
    assert score_confidence([], proposed=5) == 0.0


def test_debate_drops_invented_citations():
    r = retriever()
    r.add_filing("AAA", "10-K 1", {"Item 1A": RISK, "Item 7": MDNA})
    report = run_debate("AAA", r, FakeLLM())
    assert report["bull_case"] and report["risk_factors"]
    assert all(c["claim"] == "Real" for c in report["bull_case"])
    assert 0 < report["confidence"] < 1
    assert report["rounds"] == 2  # low confidence triggers one reflection, no duplicate claims
    assert len(report["bull_case"]) == 1


def test_empty_index_gives_hold_with_no_claims():
    report = run_debate("AAA", retriever(), FakeLLM())
    assert report["recommendation"] == "HOLD"
    assert report["confidence"] == 0.0
    assert report["bull_case"] == report["bear_case"] == []


@pytest.mark.parametrize("bad", ["", "abc def", "<context>"])
def test_bad_ticker_is_rejected(bad):
    with pytest.raises(HTTPException):
        run_debate(bad, retriever(), FakeLLM())
