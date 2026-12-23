from datetime import datetime, timezone

import pytest

from repositories import user_appointments
from tools.admin_tools import get_all_bookings
from tools.errors import ToolError

BOOKING = {
    "booking_code": "APT-770460",
    "status": "booked",
    "patient_name": "Sachin",
    "doctor_name": "Dr. James Carter",
    "starts_at": datetime(2026, 11, 5, 18, 0, tzinfo=timezone.utc),
    "reason": "annual checkup",
}


def test_patient_cannot_see_all_bookings(make_runtime):
    # no fake for the repository: the role check must stop the tool before it
    with pytest.raises(ToolError):
        get_all_bookings.func(runtime=make_runtime(role="patient"))


def test_admin_gets_all_bookings(make_runtime, monkeypatch):
    monkeypatch.setattr(user_appointments, "find_all_details", lambda: [BOOKING])

    result = get_all_bookings.func(runtime=make_runtime(role="admin"))

    assert result["message"] == "1 bookings found."
    assert result["bookings"][0]["patient"] == "Sachin"
    assert result["bookings"][0]["starts_at"] == "Thursday 2026-11-05 10:00 AM PST"


def test_admin_with_no_bookings(make_runtime, monkeypatch):
    monkeypatch.setattr(user_appointments, "find_all_details", lambda: [])

    result = get_all_bookings.func(runtime=make_runtime(role="admin"))

    assert result["bookings"] == []
