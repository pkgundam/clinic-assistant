"""The RAG judge: an LLM that checks an answer against the passages the search returned.

A RAG answer is grounded when every fact in it comes from those passages. Code can
check that an answer says "$50", but not that nothing else in it was made up.
It is correct when it says what the case's expected answer says. The assistant uses its
own words, so the judge compares by meaning, not by exact text.
"""

from langchain.agents import create_agent
from pydantic import BaseModel

from prompts.rag_judge_prompt import RAG_JUDGE_PROMPT


class RagVerdict(BaseModel):
    """The judge's verdict on one answer."""

    grounded: bool  # true if every fact in the answer is in the passages
    # true if the answer says what the expected answer says.
    # None when the case has no expected answer, so there was nothing to compare.
    correct: bool | None
    reason: str  # one short sentence


rag_judge_agent = create_agent(
    model="openai:gpt-4.1-mini",
    system_prompt=RAG_JUDGE_PROMPT,
    response_format=RagVerdict,
    name="rag_judge",
)


def rag_judge(passages: list[dict], answer: str, expected_answer: str | None) -> RagVerdict:
    """Check one answer. `passages` is [{"source", "page", "text", ...}, ...]."""
    if passages:
        passage_text = "\n\n".join(
            f"[{number}] {passage['source']}, page {passage['page']}\n{passage['text']}"
            for number, passage in enumerate(passages, start=1)
        )
    else:
        passage_text = "(no passages: the search found nothing)"

    result = rag_judge_agent.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": (
                        f"Passages:\n\n{passage_text}\n\n"
                        f"Expected answer:\n{expected_answer or '(none)'}\n\n"
                        f"Answer:\n{answer}"
                    ),
                }
            ]
        }
    )
    verdict = result["structured_response"]
    if expected_answer is None:
        verdict.correct = None  # nothing to compare with, whatever the model said
    return verdict
