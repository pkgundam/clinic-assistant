from types import SimpleNamespace

import pytest

from models.document_chunk import ChunkMatch
from tools import policy_tools


@pytest.fixture
def fake_search(monkeypatch):
    """No OpenAI and no database: the search returns the chunks the test gives it."""

    def fake(chunks):
        fake_embeddings = SimpleNamespace(embed_query=lambda question: [0.1, 0.2])
        monkeypatch.setattr(policy_tools, "embeddings", fake_embeddings)
        monkeypatch.setattr(policy_tools.document_chunks, "search", lambda vector, k: chunks)

    return fake


def chunk(similarity, page=2):
    return ChunkMatch("appointment-policy.pdf", page, "There is a $50 fee.", similarity)


def search():
    return policy_tools.search_clinic_policy.invoke({"question": "Can I cancel today?"})


def test_search_returns_only_the_close_chunks(fake_search):
    fake_search([chunk(0.5678), chunk(0.2999, page=3)])

    assert search() == {
        "status": "success",
        "message": "1 matching passages found.",
        "sources": [
            {
                "source": "appointment-policy.pdf",
                "page": 2,
                "text": "There is a $50 fee.",
                "similarity": 0.57,
            }
        ],
    }


def test_search_says_when_nothing_is_close(fake_search):
    fake_search([chunk(0.1)])

    assert search() == {
        "status": "success",
        "message": "Nothing in the clinic's documents answers this.",
        "sources": [],
    }
