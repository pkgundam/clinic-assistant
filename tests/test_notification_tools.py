from datetime import datetime, timezone

import pytest

from repositories import sent_emails, user_appointments
from tools.errors import ToolError
from tools.notification_tools import send_email

APPOINTMENT = {
    "id": 7,
    "booking_code": "APT-770460",
    "status": "booked",
    "reason": "knee",
    "doctor_name": "Dr. Anita Rao",
    "speciality": "Orthopedics",
    "starts_at": datetime(2026, 11, 5, 17, 0, tzinfo=timezone.utc),
}


@pytest.mark.parametrize("note", ["", "Please bring your X-ray."])
def test_send_email(make_runtime, monkeypatch, note):
    sent = []
    monkeypatch.setattr(
        user_appointments, "find_details_by_booking_code", lambda user_id, code: APPOINTMENT
    )
    monkeypatch.setattr(sent_emails, "create", lambda *args: sent.append(args))

    result = send_email.func(booking_code="apt-770460", note=note, runtime=make_runtime())

    assert result["to"] == "test@example.com"
    user_id, appointment_id, to, subject, body = sent[0]
    assert subject == "Your appointment APT-770460"
    assert "Doctor: Dr. Anita Rao (Orthopedics)" in body
    assert ("Note from the clinic" in body) == bool(note)


def test_send_email_for_a_code_that_is_not_mine(make_runtime, monkeypatch):
    monkeypatch.setattr(user_appointments, "find_details_by_booking_code", lambda user_id, code: None)

    with pytest.raises(ToolError, match="No appointment"):
        send_email.func(booking_code="APT-999999", runtime=make_runtime())
