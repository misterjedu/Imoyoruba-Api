"""Unit tests for entry contributor attribution."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.entries import _contributor_out_from_profile, _ensure_entry_contributor


@pytest.mark.asyncio
async def test_ensure_entry_contributor_adds_profile_display_name():
    user_id = uuid4()
    entry = SimpleNamespace(id=uuid4(), contributors=[])

    class FakeSession:
        def __init__(self):
            self.added = None
            self.flushed = False

        async def get(self, model, key):
            return SimpleNamespace(display_name="Ayo Adebayo", username="ayo")

        def add(self, row):
            self.added = row

        async def flush(self):
            self.flushed = True

    session = FakeSession()

    await _ensure_entry_contributor(session, entry, user_id)

    assert session.flushed is True
    assert session.added is entry.contributors[0]
    assert entry.contributors[0].profile_id == user_id
    assert entry.contributors[0].display_name == "Ayo Adebayo"
    assert entry.contributors[0].sort_order == 0


@pytest.mark.asyncio
async def test_ensure_entry_contributor_does_not_duplicate_profile():
    user_id = uuid4()
    entry = SimpleNamespace(
        id=uuid4(),
        contributors=[SimpleNamespace(profile_id=user_id, display_name="Existing")],
    )

    class FakeSession:
        async def get(self, model, key):
            raise AssertionError("profile lookup should not run for existing contributors")

        def add(self, row):
            raise AssertionError("existing contributors should not be added again")

        async def flush(self):
            raise AssertionError("existing contributors should not trigger a flush")

    await _ensure_entry_contributor(FakeSession(), entry, user_id)

    assert len(entry.contributors) == 1


def test_contributor_out_falls_back_to_creator_profile():
    user_id = uuid4()
    profile = SimpleNamespace(display_name=None, username="ayo")

    contributor = _contributor_out_from_profile(profile, user_id)

    assert contributor.name == "ayo"
    assert contributor.seed == int(user_id.hex[:8], 16)

