from dataclasses import dataclass
from datetime import datetime


@dataclass
class DocumentChunk:
    id: int
    source: str
    page: int
    chunk_index: int
    content: str
    embedding: str  # without the pgvector python package, Postgres gives the vector back as text
    keywords: str  # Postgres gives the tsvector back as text
    quarantined: bool  # True: the search skips it
    quarantined_reason: str | None  # the judge's reason, None when clean
    created_at: datetime
    created_by: int
    updated_at: datetime
    updated_by: int
    void_sw: bool


@dataclass
class ChunkMatch:
    """One search result. It has no embedding: a search only needs how good the match is.

    Each search step fills score with its own number, higher is better:
    semantic = similarity (0 to 1), keyword = ts_rank, rrf = fused score, reranker = 0-100.
    """

    id: int
    source: str
    page: int
    content: str
    score: float
