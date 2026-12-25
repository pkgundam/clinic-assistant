from langchain.tools import tool

from models.document_chunk import ChunkMatch
from rag.keyword_search import keyword_search
from rag.keywords import normalize
from rag.reranker import rerank
from rag.rrf import fuse
from rag.semantic_search import semantic_search

SEARCH_K = 20  # each search returns its 20 best
RERANK_K = 10  # the reranker reads the 10 best after fusion
TOP_K = 3  # how many passages the assistant gets
MIN_SCORE = 50  # out of 100, below this a chunk does not answer the question
SHOW_K = 5  # how many rows of each step the UI shows


def as_rows(chunks: list[ChunkMatch], digits: int) -> list[dict]:
    """One search step's chunks, as the rows the UI shows. `digits` rounds the score."""
    return [
        {
            "rank": rank,
            "id": chunk.id,
            "source": chunk.source,
            "page": chunk.page,
            "score": round(chunk.score, digits),
            "text": chunk.content[:100],
        }
        for rank, chunk in enumerate(chunks, start=1)
    ]


# "content_and_artifact": the tool returns two things. The content is what the model
# reads. The artifact is kept on the ToolMessage for our own code, here the UI, and is
# never sent to the model, so it costs no tokens.
@tool(response_format="content_and_artifact")
def search_clinic_policy(question: str) -> tuple[dict, dict]:
    """Search the clinic's documents (appointment policy, billing and insurance guide,
    patient handbook) for policies, fees, bill codes, insurance rules, referrals,
    opening hours, prescriptions, records and privacy.

    Pass the patient's question in plain words.

    Examples:
    - "Can I cancel on the same day?"
    - "What is NP-20 on my bill?"

    Args:
        question: The patient's question in plain words.
    """
    by_meaning = semantic_search(question, k=SEARCH_K)
    by_keywords = keyword_search(question, k=SEARCH_K)
    fused = fuse(by_meaning, by_keywords)
    candidates = fused[:RERANK_K]
    best = rerank(question, candidates, top_k=TOP_K)

    search_steps = {
        "question": question,  # the model's own words, not always the patient's
        "keywords": normalize(question),
        "semantic": as_rows(by_meaning[:SHOW_K], digits=2),
        "keyword": as_rows(by_keywords[:SHOW_K], digits=3),
        "rrf": as_rows(fused[:SHOW_K], digits=4),
        "rerank": [
            {**row, "kept": row["score"] >= MIN_SCORE} for row in as_rows(best, digits=0)
        ],
    }

    sources = [
        {
            "source": chunk.source,
            "page": chunk.page,
            "text": chunk.content,
            "score": chunk.score,
        }
        for chunk in best
        if chunk.score >= MIN_SCORE
    ]

    if not sources:
        result = {
            "status": "success",
            "message": "Nothing in the clinic's documents answers this.",
            "sources": [],
        }
    else:
        result = {
            "status": "success",
            "message": f"{len(sources)} matching passages found.",
            "sources": sources,
        }
    return result, search_steps
