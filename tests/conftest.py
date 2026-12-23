"""Shared helpers for the unit tests. No LLM and no database queries."""

import contextlib
import os
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

# Set this before any project import, so the tests never send traces to LangSmith.
# (load_dotenv in config/database.py does not overwrite a variable that is already set.)
os.environ["LANGSMITH_TRACING"] = "false"

from config.database import conn
from models.clinic_user import ClinicUser
from models.user import User


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    """Fail a test that forgets to fake a repository function, so it never touches real data."""

    def fail(*args, **kwargs):
        raise AssertionError("This test reached the database. Fake the repository function.")

    monkeypatch.setattr(conn, "execute", fail)


@pytest.fixture
def fake_transaction(monkeypatch):
    """For the tools that do `with conn.transaction():`."""
    monkeypatch.setattr(conn, "transaction", contextlib.nullcontext)


@pytest.fixture
def make_runtime():
    """A logged-in user, so we can call a tool the way the agent would."""

    def make(role="patient"):
        now = datetime(2026, 11, 1, tzinfo=timezone.utc)
        profile = User(
            id=1,
            role=role,
            full_name="Test User",
            email="test@example.com",
            phone="555-0000",
            date_of_birth=None,
            insurance_plan_id=1,
            insurance_member_id="TEST-1",
            password_hash=None,
            created_at=now,
            created_by=1,
            updated_at=now,
            updated_by=1,
            void_sw=False,
        )
        # A stand-in for ToolRuntime, with only what our tools read.
        return SimpleNamespace(
            context=SimpleNamespace(user=ClinicUser(profile=profile)),
            config={"configurable": {"thread_id": "test-thread"}},
        )

    return make
