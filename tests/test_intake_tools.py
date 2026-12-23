from types import SimpleNamespace

import pytest

from repositories import user_intake
from tools.errors import ToolError
from tools.intake_tools import INTAKE_KEYS, get_intake_answers, save_intake_answer


def test_invalid_question_key(make_runtime):
    with pytest.raises(ToolError, match="Invalid question_key"):
        save_intake_answer.func(
            question_key="shoe_size",
            question_text="What is your shoe size?",
            user_answer="9",
            runtime=make_runtime(),
        )


def test_save_intake_answer(make_runtime, monkeypatch):
    saved = []
    monkeypatch.setattr(user_intake, "save", lambda *args: saved.append(args))

    result = save_intake_answer.func(
        question_key="allergies",
        question_text="Any allergies?",
        user_answer="Penicillin",
        runtime=make_runtime(),
    )

    assert result["status"] == "success"
    assert saved == [(1, "test-thread", "allergies", "Any allergies?", "Penicillin")]


def test_get_intake_answers_lists_what_is_missing(make_runtime, monkeypatch):
    answer = SimpleNamespace(question_key="allergies", answer="Penicillin")
    monkeypatch.setattr(user_intake, "get_open", lambda user_id, thread_id: [answer])

    result = get_intake_answers.func(runtime=make_runtime())

    assert result["answers"] == {"allergies": "Penicillin"}
    assert "allergies" not in result["missing"]
    assert len(result["missing"]) == len(INTAKE_KEYS) - 1
