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
    created_at: datetime
    created_by: int
    updated_at: datetime
    updated_by: int
    void_sw: bool


@dataclass
class ChunkMatch:
    """One search result. It has no embedding: a search only needs how close the chunk is."""

    source: str
    page: int
    content: str
    similarity: float
