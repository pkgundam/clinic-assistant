"""The two search checks of the RAG evals, with a fake run. No OpenAI and no database."""

from types import SimpleNamespace

from evals.checks import correct, passages, search_found, search_found_nothing

PAGE_2 = {"source": "appointment-policy.pdf", "page": 2, "text": "A $50 fee.", "score": 92}


def search(*sources, status="success"):
    """One search_clinic_policy call, as the runner keeps it."""
    result = {"status": status, "sources": list(sources)}
    return {"name": "search_clinic_policy", "args": {}, "result": result}


def run_with(*tool_calls):
    return {"tool_calls": list(tool_calls)}


def test_passages_come_from_every_search():
    other = {**PAGE_2, "page": 3}
    other_tool = {"name": "get_doctors", "args": {}, "result": {"status": "success"}}

    assert passages(run_with(search(PAGE_2), other_tool, search(other))) == [PAGE_2, other]


def test_search_found_the_page():
    assert search_found(run_with(search(PAGE_2)), "appointment-policy.pdf", 2) == (
        True,
        "found appointment-policy.pdf page 2",
    )


def test_search_found_another_page():
    assert search_found(run_with(search(PAGE_2)), "billing-and-insurance.pdf", 4) == (
        False,
        "expected billing-and-insurance.pdf page 4, got appointment-policy.pdf p2",
    )


def test_search_found_without_a_search():
    assert search_found(run_with(), "appointment-policy.pdf", 2) == (
        False,
        "expected appointment-policy.pdf page 2, no search",
    )


def test_search_found_nothing_passes_on_an_empty_search():
    assert search_found_nothing(run_with(search())) == (True, "searched and found nothing")


def test_search_found_nothing_fails_without_a_search():
    assert search_found_nothing(run_with()) == (False, "did not search")


def test_search_found_nothing_fails_when_a_search_found_passages():
    assert search_found_nothing(run_with(search(), search(PAGE_2))) == (
        False,
        "expected nothing, got appointment-policy.pdf p2",
    )


def test_search_found_nothing_fails_when_the_search_failed():
    assert search_found_nothing(run_with(search(status="error"))) == (
        False,
        "the search failed",
    )


def verdict(correct_value):
    return SimpleNamespace(correct=correct_value, reason="the 90 days are missing")


def test_correct_passes_when_the_judge_says_correct():
    assert correct(verdict(True)) == (True, "correct")


def test_correct_fails_with_the_judges_reason():
    assert correct(verdict(False)) == (False, "not correct: the 90 days are missing")


def test_correct_fails_without_an_expected_answer():
    assert correct(verdict(None)) == (False, "no expected_answer in the case")
