"""The one place that says which embedding model we use.

The question must be embedded with the SAME model as the chunks, so both
rag/ingest.py and the search tool import from here.
"""

from langchain_openai import OpenAIEmbeddings

EMBEDDING_MODEL = "text-embedding-3-small"
embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)


def to_pgvector(vector: list[float]) -> str:
    """The text pgvector reads, e.g. "[0.1, 0.2, ...]"."""
    return str(vector)
