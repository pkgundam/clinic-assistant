"""Step 2 of the search: find chunks by their exact words, so codes like NP-20 are found."""

from langsmith import traceable

from models.document_chunk import ChunkMatch
from rag.keywords import normalize
from repositories import document_chunks


@traceable(name="keyword search")
def keyword_search(question: str, k: int) -> list[ChunkMatch]:
    """The k chunks that match the question's words best."""
    # websearch_to_tsquery needs ALL the words by default. "What is NP-20 on my bill?"
    # would then miss a chunk that has NP-20 but not "bill". With "or" between the
    # words, a chunk needs ANY of them. 'english' drops the common words (what, is,
    # on, my), so np20 and bill are left.
    any_word = " or ".join(normalize(question).split())
    return document_chunks.search_by_keywords(any_word, k)
