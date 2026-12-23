from types import SimpleNamespace

import pytest

from repositories import user_facts, user_notes, user_preferences
from tools.memory_tools import (
    get_user_facts,
    get_user_notes,
    get_user_preferences,
    save_user_fact,
    save_user_note,
    save_user_preference,
)

# (save tool, get tool, repository, field on the row and argument name, key in the result)
MEMORIES = [
    (save_user_fact, get_user_facts, user_facts, "fact", "facts"),
    (save_user_preference, get_user_preferences, user_preferences, "preference", "preferences"),
    (save_user_note, get_user_notes, user_notes, "note", "notes"),
]


@pytest.mark.parametrize("save_tool, get_tool, repository, field, key", MEMORIES)
def test_nothing_saved_yet(make_runtime, save_tool, get_tool, repository, field, key):
    result = get_tool.func(runtime=make_runtime())

    assert result[key] == []


@pytest.mark.parametrize("save_tool, get_tool, repository, field, key", MEMORIES)
def test_save_then_get(make_runtime, monkeypatch, save_tool, get_tool, repository, field, key):
    created = []

    def fake_create(user_id, text):
        created.append((user_id, text))
        return SimpleNamespace(**{field: text})

    monkeypatch.setattr(repository, "create", fake_create)
    runtime = make_runtime()

    save_tool.func(**{field: "Likes mornings"}, runtime=runtime)

    # written to the database, and added to the context so the next model call sees it
    assert created == [(1, "Likes mornings")]
    assert get_tool.func(runtime=runtime)[key] == ["Likes mornings"]
