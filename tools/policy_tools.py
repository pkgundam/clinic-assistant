from langchain.tools import tool

from rag.embeddings import embeddings, to_pgvector
from repositories import document_chunks

# Below this similarity a chunk is not close enough to count.
MIN_SIMILARITY = 0.3


@tool
def search_clinic_policy(question: str) -> dict:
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
    vector = embeddings.embed_query(question)
    chunks = document_chunks.search(to_pgvector(vector), k=3)
    sources = [
        {
            "source": chunk.source,
            "page": chunk.page,
            "text": chunk.content,
            "similarity": round(chunk.similarity, 2),
        }
        for chunk in chunks
        if chunk.similarity >= MIN_SIMILARITY
    ]

    if not sources:
        return {
            "status": "success",
            "message": "Nothing in the clinic's documents answers this.",
            "sources": [],
        }
    return {
        "status": "success",
        "message": f"{len(sources)} matching passages found.",
        "sources": sources,
    }
