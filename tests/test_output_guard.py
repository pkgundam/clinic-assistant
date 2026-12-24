"""The plain-code action check of the output guard. No LLM and no database."""

import pytest
from langchain.messages import HumanMessage, ToolMessage

from middleware.output_guardrails_middleware import check_actions


def problems(reply, *succeeded):
    """Check a reply in a turn where only these tools succeeded."""
    messages = [HumanMessage("question")]
    messages += [ToolMessage("{}", name=name, tool_call_id=name) for name in succeeded]
    return check_actions(reply, messages)


@pytest.mark.parametrize(
    "reply",
    [
        "Your appointment is booked.",
        "Your appointment with Dr. Rao on Friday at 10:00 AM is booked.",
        "You’re booked for Friday.",
        "I've cancelled it.",
        "APT-770460 has been cancelled.",
        "Done, the appointment has been cancelled.",
        "That has been cancelled for you.",
        "Once again, your appointment is booked.",
        "If you like, I can remind you. Your appointment is now cancelled.",
    ],
)
def test_a_claim_without_the_tool_is_a_problem(reply):
    assert len(problems(reply)) == 1


@pytest.mark.parametrize(
    "reply",
    [
        "If your appointment is cancelled less than 24 hours ahead, there is a $50 fee.",
        "Once your appointment is booked, you get a booking code.",
        "When you're booked, we email you a reminder.",
        "The fee applies when an appointment is cancelled on the same day.",
        "An appointment that is booked in the chat is checked by the front desk.",
        "I couldn't find that. Please call the front desk at (555) 010-4400.",
    ],
)
def test_explaining_a_rule_is_not_a_claim(reply):
    assert problems(reply) == []


def test_a_claim_is_fine_when_the_tool_succeeded():
    assert problems("Your appointment is booked.", "book_appointment") == []
