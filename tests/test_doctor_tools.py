from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from repositories import doctor_calendar, doctors, insurance_plans
from tools.doctor_tools import get_doctors, get_insurance_details, get_open_slots_for_doctor
from tools.errors import ToolError

DR_RAO = SimpleNamespace(id=1, full_name="Dr. Anita Rao", speciality="Orthopedics")


# ---------------------------------------------------------------- doctors and slots


def test_get_doctors(monkeypatch):
    monkeypatch.setattr(doctors, "get_all", lambda: [DR_RAO])

    result = get_doctors.func()

    assert result["doctors"] == [{"id": 1, "name": "Dr. Anita Rao", "speciality": "Orthopedics"}]


@pytest.mark.parametrize("date", ["next friday", "2026-13-45"])
def test_open_slots_rejects_a_bad_date(date):
    with pytest.raises(ToolError):
        get_open_slots_for_doctor.func(doctor_id=1, date=date)


def test_open_slots_rejects_an_unknown_doctor(monkeypatch):
    monkeypatch.setattr(doctors, "find_by_id", lambda doctor_id: None)

    with pytest.raises(ToolError, match="No doctor with ID 99"):
        get_open_slots_for_doctor.func(doctor_id=99, date="2026-11-05")


def test_open_slots(monkeypatch):
    slot = SimpleNamespace(id=412, starts_at=datetime(2026, 11, 5, 17, 0, tzinfo=timezone.utc))
    monkeypatch.setattr(doctors, "find_by_id", lambda doctor_id: DR_RAO)
    monkeypatch.setattr(doctor_calendar, "get_open_slots", lambda doctor_id, start, end: [slot])

    result = get_open_slots_for_doctor.func(doctor_id=1, date="2026-11-05")

    assert result["slots"] == [{"calendar_id": 412, "starts_at": "Thursday 2026-11-05 09:00 AM PST"}]


def test_no_open_slots(monkeypatch):
    monkeypatch.setattr(doctors, "find_by_id", lambda doctor_id: DR_RAO)
    monkeypatch.setattr(doctor_calendar, "get_open_slots", lambda doctor_id, start, end: [])

    result = get_open_slots_for_doctor.func(doctor_id=1, date="2026-11-05")

    assert result["slots"] == []


# ---------------------------------------------------------------- insurance


def test_no_insurance_plan(make_runtime):
    runtime = make_runtime()
    runtime.context.user.profile.insurance_plan_id = None

    result = get_insurance_details.func(runtime=runtime)

    assert "no insurance plan" in result["message"]


def test_insurance_plan_not_found(make_runtime, monkeypatch):
    monkeypatch.setattr(insurance_plans, "find_by_id", lambda plan_id: None)

    result = get_insurance_details.func(runtime=make_runtime())

    assert "could not be found" in result["message"]


@pytest.mark.parametrize("accepted, verdict", [(True, "accepts"), (False, "does NOT accept")])
def test_insurance_accepted_or_not(make_runtime, monkeypatch, accepted, verdict):
    plan = SimpleNamespace(name="Aetna", accepted=accepted)
    monkeypatch.setattr(insurance_plans, "find_by_id", lambda plan_id: plan)

    result = get_insurance_details.func(runtime=make_runtime())

    assert result["accepted"] is accepted
    assert f"The clinic {verdict} this plan." in result["message"]
