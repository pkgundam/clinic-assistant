"""Draft RAG test cases from the clinic's documents, for a person to review.

Run with:
  uv run evals/generate_rag_cases.py                        10 cases at most
  uv run evals/generate_rag_cases.py --count 20 --seed 2    more, from other chunks

It picks chunks from the dev database (DATABASE_URL) and asks a model for a question
each one answers. We already know the right page, because we picked the chunk.
It writes evals/cases/rag-llm.json. Review every case before you run or commit it.
"""

import argparse
import json
import random
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
CASES_FILE = ROOT / "evals" / "cases" / "rag-llm.json"
MIN_CHUNK_LENGTH = 300  # characters. Shorter is a heading or a footer, nothing to ask
MODEL = "openai:gpt-5.4"
USER = "priya@example.com"  # the patient who asks, the same as in rag-humans.json

# Must run before the project imports: they need DATABASE_URL and OPENAI_API_KEY.
load_dotenv(ROOT / ".env")
# `uv run evals/...` only looks inside evals/, so add the project folder to find our code.
sys.path.insert(0, str(ROOT))

from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from prompts.rag_case_prompt import RAG_CASE_PROMPT
from repositories import document_chunks


class DraftCase(BaseModel):
    """The model's draft of one test case."""

    question: str
    expected_answer: str
    skip: bool


def why_dropped(draft: DraftCase) -> str | None:
    """Why this draft can't be a case, or None when it is fine."""
    if draft.skip:
        return "the model found nothing to ask"
    if not draft.question.strip() or not draft.expected_answer.strip():
        return "no question or no expected answer"
    return None


def as_case(number: int, draft: DraftCase, chunk: dict) -> dict:
    """The draft in the same format as the cases in rag-humans.json."""
    return {
        "id": f"rag-llm-{number:02d}",
        "title": f"Drafted from {chunk['source']} page {chunk['page']}",
        "user": USER,
        "message": draft.question,
        "expected_answer": draft.expected_answer,
        # No reply_contains: the assistant answers in its own words, so an exact phrase
        # rarely matches. The judge compares the reply with expected_answer instead.
        "code_checks": [
            {"check": "search_found", "source": chunk["source"], "page": chunk["page"]},
        ],
        "rag_judge_checks": ["grounded", "correct"],
        # only for the reviewer: the runner ignores keys it doesn't know
        "from_chunk": chunk["content"][:200],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Draft RAG test cases from our chunks.")
    parser.add_argument("--count", type=int, default=10, help="how many chunks to pick")
    parser.add_argument("--seed", type=int, default=1, help="the same seed picks the same chunks")
    args = parser.parse_args()

    # A reviewed file is never overwritten.
    if CASES_FILE.exists():
        sys.exit("evals/cases/rag-llm.json exists, delete it first")

    # 1. the chunks. Only from the PDFs directly in docs/: the evals ingest nothing else,
    # so a case about any other document could never pass.
    chunks = [
        chunk
        for chunk in document_chunks.list_for_evals()
        if len(chunk["content"]) >= MIN_CHUNK_LENGTH
        and (DOCS_DIR / chunk["source"]).is_file()
    ]
    if not chunks:
        sys.exit("No chunks to pick from. Run uv run rag/ingest.py first.")
    picked = random.Random(args.seed).sample(chunks, min(args.count, len(chunks)))

    # 2. one model call per chunk, batch runs them in parallel
    print(f"Drafting from {len(picked)} chunks...")
    model = init_chat_model(MODEL).with_structured_output(DraftCase)
    drafts = model.batch(
        [
            [SystemMessage(content=RAG_CASE_PROMPT), HumanMessage(content=chunk["content"])]
            for chunk in picked
        ]
    )

    # 3. keep the good drafts
    cases = []
    for draft, chunk in zip(drafts, picked, strict=True):
        why = why_dropped(draft)
        if why:
            print(f"dropped {chunk['source']} page {chunk['page']}: {why}")
        else:
            cases.append(as_case(len(cases) + 1, draft, chunk))

    if not cases:
        sys.exit("No draft was good enough, nothing written.")
    CASES_FILE.write_text(json.dumps(cases, indent=2, ensure_ascii=False) + "\n")
    print(f"\nWrote {len(cases)} cases to {CASES_FILE.relative_to(ROOT)}")
    print("review every case before you run or commit it")


if __name__ == "__main__":
    main()
