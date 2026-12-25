import pytest
from langchain.messages import AIMessage, HumanMessage, ToolMessage

from util.redact import redact
from util.token_usage import get_token_usage
from util.tool_calls import get_search_steps, get_sources, get_tool_calls

# ---------------------------------------------------------------- redact


@pytest.mark.parametrize("ssn", ["123-45-6789", "123 45 6789"])
def test_redact_replaces_an_ssn(ssn):
    assert redact(f"My SSN is {ssn}, ok?") == "My SSN is [REDACTED SSN], ok?"


def test_redact_leaves_other_numbers_alone():
    text = "Call 555-0101 about APT-770460 on 2026-11-05."

    assert redact(text) == text


# ---------------------------------------------------------------- token usage


def ai_message(input_tokens, output_tokens, tool_calls=()):
    return AIMessage(
        content="ok",
        tool_calls=list(tool_calls),
        usage_metadata={
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        },
    )


def test_get_token_usage_only_counts_this_turn():
    messages = [
        HumanMessage("first question"),
        ai_message(1000, 100),  # the earlier turn
        HumanMessage("second question"),
        ai_message(10, 1),
        ai_message(20, 2),
    ]

    assert get_token_usage(messages) == {"input_tokens": 30, "output_tokens": 3}


# ---------------------------------------------------------------- tool calls


def test_get_tool_calls_pairs_each_call_with_its_result():
    calls = [
        {"name": "get_doctors", "args": {}, "id": "call-1"},
        {"name": "get_open_slots_for_doctor", "args": {"doctor_id": 1}, "id": "call-2"},
    ]
    messages = [
        HumanMessage("earlier question"),
        ai_message(1, 1, [{"name": "get_user_facts", "args": {}, "id": "call-0"}]),
        ToolMessage("{}", tool_call_id="call-0"),
        HumanMessage("who can look at my knee?"),
        ai_message(1, 1, calls),
        # the results in the other order, so they can only be matched by their id
        ToolMessage("No doctor with ID 1.", tool_call_id="call-2"),
        ToolMessage('{"status": "success"}', tool_call_id="call-1"),
    ]

    assert get_tool_calls(messages) == [
        {"name": "get_doctors", "args": {}, "result": {"status": "success"}},
        {
            "name": "get_open_slots_for_doctor",
            "args": {"doctor_id": 1},
            "result": "No doctor with ID 1.",
        },
    ]


# ---------------------------------------------------------------- sources


def search_call(*pages):
    sources = [{"source": "a.pdf", "page": page, "text": "...", "score": 80} for page in pages]
    return {"name": "search_clinic_policy", "args": {}, "result": {"sources": sources}}


def test_get_sources_keeps_each_page_once_in_order():
    calls = [search_call(2, 1, 2), search_call(1, 3)]

    assert get_sources(calls) == [
        {"source": "a.pdf", "page": 2},
        {"source": "a.pdf", "page": 1},
        {"source": "a.pdf", "page": 3},
    ]


def test_get_sources_is_empty_without_a_successful_search():
    calls = [
        {"name": "get_doctors", "args": {}, "result": {"status": "success"}},
        {"name": "search_clinic_policy", "args": {}, "result": {"status": "error"}},
        {"name": "search_clinic_policy", "args": {}, "result": None},  # paused before it ran
        search_call(),
    ]

    assert get_sources(calls) == []


# ---------------------------------------------------------------- search steps


def tool_message(name, artifact=None):
    return ToolMessage("{}", name=name, tool_call_id="call-1", artifact=artifact)


def test_get_search_steps_takes_the_artifact_of_every_search_in_order():
    messages = [
        HumanMessage("what is NP-20?"),
        tool_message("search_clinic_policy", {"question": "first"}),
        tool_message("search_clinic_policy", {"question": "second"}),
    ]

    assert get_search_steps(messages) == [{"question": "first"}, {"question": "second"}]


def test_get_search_steps_skips_other_tools_and_failed_searches():
    messages = [
        HumanMessage("who can look at my knee?"),
        tool_message("get_doctors", {"question": "not a search"}),
        tool_message("search_clinic_policy"),  # it failed, so it has no artifact
    ]

    assert get_search_steps(messages) == []


def test_get_search_steps_only_looks_at_this_turn():
    messages = [
        HumanMessage("what is NP-20?"),
        tool_message("search_clinic_policy", {"question": "earlier"}),
        HumanMessage("can I book for my knee?"),
    ]

    assert get_search_steps(messages) == []
