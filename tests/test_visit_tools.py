from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from repositories import user_visits
from tools.errors import ToolError
from tools.visit_tools import get_past_visits, get_past_visits_by_id

VISIT = SimpleNamespace(
    id=3, updated_at=datetime(2026, 11, 5, 17, 0, tzinfo=timezone.utc), summary="Knee pain"
)


def test_no_visits(make_runtime, monkeypatch):
    monkeypatch.setattr(user_visits, "get_by_user", lambda user_id: [])

    result = get_past_visits.func(runtime=make_runtime())

    assert result["visits"] == []


def test_some_visits(make_runtime, monkeypatch):
    monkeypatch.setattr(user_visits, "get_by_user", lambda user_id: [VISIT])

    result = get_past_visits.func(runtime=make_runtime())

    assert result["visits"][0]["summary"] == "Knee pain"


def test_visit_by_id(make_runtime, monkeypatch):
    monkeypatch.setattr(user_visits, "find_by_id", lambda user_id, visit_id: VISIT)

    result = get_past_visits_by_id.func(visit_id=3, runtime=make_runtime())

    assert result["visit"]["visit_id"] == 3


def test_visit_that_is_not_mine(make_runtime, monkeypatch):
    monkeypatch.setattr(user_visits, "find_by_id", lambda user_id, visit_id: None)

    with pytest.raises(ToolError, match="No visit with ID 99"):
        get_past_visits_by_id.func(visit_id=99, runtime=make_runtime())
