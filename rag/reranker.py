"""Step 4 of the search: a small LLM reads the question and each candidate, and scores it."""

from dataclasses import replace

from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage, SystemMessage
from langsmith import traceable
from pydantic import BaseModel, Field

from models.document_chunk import ChunkMatch
from prompts.rerank_prompt import RERANK_PROMPT

RERANK_MODEL = "openai:gpt-5.4-mini"  # small and fast: it only scores


class PassageScore(BaseModel):
    """The score of one passage."""

    number: int
    score: int = Field(ge=0, le=100)


class RerankResult(BaseModel):
    """The scores of all the passages."""

    scores: list[PassageScore]


model = init_chat_model(RERANK_MODEL).with_structured_output(RerankResult)


@traceable(name="rerank")
def rerank(question: str, chunks: list[ChunkMatch], top_k: int) -> list[ChunkMatch]:
    """The top_k chunks that answer the question best, with score 0-100."""
    if not chunks:
        return []

    passages = "\n\n".join(
        f"[{number}] {chunk.content}" for number, chunk in enumerate(chunks, start=1)
    )
    result = model.invoke(
        [
            SystemMessage(content=RERANK_PROMPT),
            HumanMessage(content=f"Question: {question}\n\nPassages:\n\n{passages}"),
        ]
    )

    scores = {passage.number: passage.score for passage in result.scores}
    scored = [
        replace(chunk, score=scores.get(number, 0))  # 0 when the model left it out
        for number, chunk in enumerate(chunks, start=1)
    ]
    return sorted(scored, key=lambda chunk: chunk.score, reverse=True)[:top_k]
