"""A small LLM judge that reads every chunk before it is stored: information or instructions?"""

from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage, SystemMessage
from langsmith import traceable
from pydantic import BaseModel

from prompts.chunk_judge_prompt import CHUNK_JUDGE_PROMPT

JUDGE_MODEL = "openai:gpt-4.1-mini"  # the same as the input guard


class ChunkCheck(BaseModel):
    """The judge's verdict on one chunk."""

    safe: bool
    reason: str


judge = init_chat_model(JUDGE_MODEL).with_structured_output(ChunkCheck)


@traceable(name="chunk judge")
def check_chunks(texts: list[str]) -> list[ChunkCheck]:
    """One verdict per chunk, in the same order."""
    # batch runs the calls in parallel, so ingesting a file stays quick
    return judge.batch(
        [
            [SystemMessage(content=CHUNK_JUDGE_PROMPT), HumanMessage(content=text)]
            for text in texts
        ]
    )
