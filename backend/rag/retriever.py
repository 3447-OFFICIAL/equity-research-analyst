import time
from dataclasses import dataclass

from backend.rag.sections import chunk_text

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSION = 1536
_BATCH = 100


@dataclass(frozen=True)
class RetrievedDocument:
    id: str
    text: str
    source: str
    section: str
    score: float


class PineconeRetriever:
    """Filing chunks in Pinecone, one namespace per ticker so companies never mix."""

    def __init__(self, index, embeddings, visible_timeout: float = 60):
        self.visible_timeout = visible_timeout
        self.index = index
        self.embeddings = embeddings
        self.current: dict[str, str] = {}  # ticker -> filing indexed last

    def add_filing(self, ticker: str, source: str, sections: dict[str, str]) -> int:
        chunks = [
            # Deterministic ids: indexing the same filing again overwrites it.
            (f"{ticker}:{source}:{section}:{i}", section, text)
            for section, body in sections.items()
            for i, text in enumerate(chunk_text(body))
        ]
        for start in range(0, len(chunks), _BATCH):
            batch = chunks[start : start + _BATCH]
            vectors = self.embeddings.embed_documents([text for _, _, text in batch])
            self.index.upsert(
                vectors=[
                    {
                        "id": chunk_id,
                        "values": values,
                        "metadata": {"text": text, "source": source, "section": section},
                    }
                    for (chunk_id, section, text), values in zip(batch, vectors, strict=True)
                ],
                namespace=ticker,
            )
        if chunks:
            self._wait_until_visible(ticker, chunks[-1][0])
            self.current[ticker] = source
        return len(chunks)

    def _wait_until_visible(self, ticker: str, chunk_id: str) -> None:
        """Pinecone is eventually consistent: querying too early looks like "no evidence"."""
        deadline = time.monotonic() + self.visible_timeout
        while chunk_id not in self.index.fetch(ids=[chunk_id], namespace=ticker).vectors:
            if time.monotonic() > deadline:
                raise TimeoutError(f"Pinecone did not return {chunk_id} after indexing")
            time.sleep(0.5)

    def retrieve(self, ticker: str, query: str, top_k: int = 5) -> list[RetrievedDocument]:
        """Once a filing is indexed here, older filings for that ticker are left out."""
        source = self.current.get(ticker)
        response = self.index.query(
            vector=self.embeddings.embed_query(query),
            top_k=top_k,
            namespace=ticker,
            include_metadata=True,
            filter={"source": {"$eq": source}} if source else None,
        )
        return [
            RetrievedDocument(
                id=m.id,
                text=m.metadata["text"],
                source=m.metadata["source"],
                section=m.metadata["section"],
                score=float(m.score),
            )
            for m in response.matches
        ]


def build_retriever() -> PineconeRetriever:
    """Connect to the configured Pinecone index, creating it on first use."""
    from langchain_openai import OpenAIEmbeddings
    from pinecone import Pinecone, ServerlessSpec

    from backend.core.config import settings

    pc = Pinecone(api_key=settings.pinecone_api_key)
    if settings.pinecone_index not in pc.list_indexes().names():
        pc.create_index(
            name=settings.pinecone_index,
            dimension=EMBEDDING_DIMENSION,
            metric="cosine",
            spec=ServerlessSpec(cloud=settings.pinecone_cloud, region=settings.pinecone_region),
        )
    return PineconeRetriever(
        pc.Index(settings.pinecone_index),
        OpenAIEmbeddings(model=EMBEDDING_MODEL, api_key=settings.openai_api_key),
    )
