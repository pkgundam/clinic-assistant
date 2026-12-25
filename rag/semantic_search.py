"""Step 1 of the search: find chunks by meaning (vector search)."""

from langsmith import traceable

from models.document_chunk import ChunkMatch
from rag.embeddings import embeddings, to_pgvector
from repositories import document_chunks


@traceable(name="semantic search")
def semantic_search(question: str, k: int) -> list[ChunkMatch]:
    """The k chunks whose meaning is closest to the question."""
    vector = embeddings.embed_query(question)
    return document_chunks.search_by_meaning(to_pgvector(vector), k)
