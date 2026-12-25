"""Step 3 of the search: merge the ranked lists into one (reciprocal rank fusion)."""

from dataclasses import replace

from langsmith import traceable

from models.document_chunk import ChunkMatch

# The usual constant. It keeps the 1st place from counting far more than the 2nd.
RRF_K = 60


@traceable(name="rrf")
def fuse(*ranked_lists: list[ChunkMatch]) -> list[ChunkMatch]:
    """Every chunk of all the lists, once each, the best first.

    A chunk gets 1 / (RRF_K + rank) from every list it is in, so a chunk that both
    searches found moves up.
    """
    # We use positions, not scores: similarity (0 to 1) and ts_rank are on
    # different scales, so we can't add them up.
    scores = {}
    chunks = {}  # one copy per chunk id
    for ranked in ranked_lists:
        for rank, chunk in enumerate(ranked, start=1):
            scores[chunk.id] = scores.get(chunk.id, 0) + 1 / (RRF_K + rank)
            chunks[chunk.id] = chunk

    best_ids = sorted(scores, key=scores.get, reverse=True)
    return [replace(chunks[chunk_id], score=scores[chunk_id]) for chunk_id in best_ids]
