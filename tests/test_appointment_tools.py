from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from repositories import doctor_calendar, user_appointments, user_intake, user_visits
from tools.appointment_tools import book_appointment, cancel_appointment, get_my_appointments
from tools.errors import ToolError


def appointment(status="booked"):
    """One appointment, the way the repository returns it."""
    return {
        "id": 7,
        "booking_code": "APT-770460",
        "status": status,
        "reason": "knee",
        "calendar_id": 412,
        "doctor_name": "Dr. Anita Rao",
        "speciality": "Orthopedics",
        "starts_at": datetime(2026, 11, 5, 17, 0, tzinfo=timezone.utc),
    }


# ---------------------------------------------------------------- book_appointment


def test_book_a_slot_that_is_taken(make_runtime, monkeypatch, fake_transaction):
    monkeypatch.setattr(doctor_calendar, "book_if_open", lambda calendar_id, user_id: None)

    with pytest.raises(ToolError, match="not available"):
        book_appointment.func(calendar_id=412, reason="knee", runtime=make_runtime())


def test_book_appointment(make_runtime, monkeypatch, fake_transaction):
    visits = []
    linked = []
    answer = SimpleNamespace(question_key="severity", answer="6")
    created = SimpleNamespace(id=7, booking_code="APT-770460")

    monkeypatch.setattr(doctor_calendar, "book_if_open", lambda calendar_id, user_id: object())
    monkeypatch.setattr(user_appointments, "create", lambda user_id, calendar_id, reason: created)
    monkeypatch.setattr(user_intake, "link_to_appointment", lambda *args: linked.append(args))
    monkeypatch.setattr(
        user_appointments, "find_details_by_booking_code", lambda user_id, code: appointment()
    )
    monkeypatch.setattr(user_intake, "get_by_appointment", lambda appointment_id: [answer])
    monkeypatch.setattr(user_visits, "create", lambda *args: visits.append(args))

    result = book_appointment.func(calendar_id=412, reason="knee", runtime=make_runtime())

    assert result["booking_code"] == "APT-770460"
    assert "APT-770460" in result["message"]
    assert linked == [(1, "test-thread", 7)]
    assert "Intake: severity: 6." in visits[0][2]  # the visit summary


# ---------------------------------------------------------------- cancel_appointment


def test_cancel_a_code_that_is_not_mine(make_runtime, monkeypatch):
    monkeypatch.setattr(user_appointments, "find_details_by_booking_code", lambda user_id, code: None)

    with pytest.raises(ToolError, match="No appointment"):
        cancel_appointment.func(booking_code="APT-999999", runtime=make_runtime())


def test_cancel_an_already_cancelled_appointment(make_runtime, monkeypatch):
    monkeypatch.setattr(
        user_appointments,
        "find_details_by_booking_code",
        lambda user_id, code: appointment(status="cancelled"),
    )

    with pytest.raises(ToolError, match="already cancelled"):
        cancel_appointment.func(booking_code="APT-770460", runtime=make_runtime())


def test_cancel_appointment(make_runtime, monkeypatch, fake_transaction):
    cancelled = []
    opened = []
    monkeypatch.setattr(
        user_appointments, "find_details_by_booking_code", lambda user_id, code: appointment()
    )
    monkeypatch.setattr(user_appointments, "cancel", lambda *args: cancelled.append(args))
    monkeypatch.setattr(doctor_calendar, "set_open", lambda *args: opened.append(args))

    result = cancel_appointment.func(booking_code="APT-770460", runtime=make_runtime())

    assert result["status"] == "success"
    assert cancelled == [(7, 1)]  # appointment id, user id
    assert opened == [(412, 1)]  # calendar id, user id


# ---------------------------------------------------------------- get_my_appointments


def test_no_appointments(make_runtime, monkeypatch):
    monkeypatch.setattr(user_appointments, "get_details_by_user", lambda user_id: [])

    result = get_my_appointments.func(runtime=make_runtime())

    assert result["appointments"] == []


def test_some_appointments(make_runtime, monkeypatch):
    monkeypatch.setattr(user_appointments, "get_details_by_user", lambda user_id: [appointment()])

    result = get_my_appointments.func(runtime=make_runtime())

    assert result["message"] == "1 appointments found."
    assert result["appointments"][0]["booking_code"] == "APT-770460"
