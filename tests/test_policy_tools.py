import pytest

from models.document_chunk import ChunkMatch
from tools import policy_tools


@pytest.fixture
def fake_search(monkeypatch):
    """No OpenAI and no database: the searches find the chunks the test gives them.

    The reranker hands them back as they are, so the test chooses their scores.
    fuse is pure python, so it runs for real.
    """

    def fake(chunks):
        monkeypatch.setattr(policy_tools, "semantic_search", lambda question, k: chunks)
        monkeypatch.setattr(policy_tools, "keyword_search", lambda question, k: [])
        monkeypatch.setattr(policy_tools, "rerank", lambda question, candidates, top_k: chunks)

    return fake


def chunk(score, id=1, page=2):
    return ChunkMatch(id, "appointment-policy.pdf", page, "There is a $50 fee.", score)


def search():
    return policy_tools.search_clinic_policy.invoke({"question": "Can I cancel today?"})


def test_search_returns_only_the_good_chunks(fake_search):
    fake_search([chunk(50), chunk(49, id=2, page=3)])

    assert search() == {
        "status": "success",
        "message": "1 matching passages found.",
        "sources": [
            {
                "source": "appointment-policy.pdf",
                "page": 2,
                "text": "There is a $50 fee.",
                "score": 50,
            }
        ],
    }


def test_search_says_when_nothing_is_good_enough(fake_search):
    fake_search([chunk(10)])

    assert search() == {
        "status": "success",
        "message": "Nothing in the clinic's documents answers this.",
        "sources": [],
    }


def test_search_keeps_every_step_in_the_artifact(fake_search):
    fake_search([chunk(50), chunk(49, id=2, page=3)])

    # a full ToolCall, the way the agent calls it, returns a ToolMessage
    message = policy_tools.search_clinic_policy.invoke(
        {
            "type": "tool_call",
            "id": "1",
            "name": "search_clinic_policy",
            "args": {"question": "What is NP-20?"},
        }
    )
    steps = message.artifact

    assert steps["question"] == "What is NP-20?"
    assert steps["keywords"] == "what is np20?"
    assert steps["semantic"][0] == {
        "rank": 1,
        "id": 1,
        "source": "appointment-policy.pdf",
        "page": 2,
        "score": 50,
        "text": "There is a $50 fee.",
    }
    assert steps["keyword"] == []
    assert [row["id"] for row in steps["rrf"]] == [1, 2]
    assert [row["kept"] for row in steps["rerank"]] == [True, False]
    assert "search_steps" not in message.content  # the model only reads the result
