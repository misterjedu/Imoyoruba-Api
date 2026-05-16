from datetime import datetime, timezone
from types import SimpleNamespace
import uuid

from app.services.profile_dashboard import _is_initial_entry_revision, _revision_activity_key


def test_revision_activity_key_collapses_same_multilocale_action():
    entry_id = uuid.uuid4()
    occurred_at = datetime(2026, 5, 16, 10, 0, tzinfo=timezone.utc)

    yo_revision = SimpleNamespace(
        entry_id=entry_id,
        created_at=occurred_at,
        change_summary="Remove the dash",
        locale="yo",
    )
    en_revision = SimpleNamespace(
        entry_id=entry_id,
        created_at=occurred_at,
        change_summary="Remove the dash",
        locale="en",
    )

    assert _revision_activity_key(yo_revision) == _revision_activity_key(en_revision)


def test_revision_activity_key_keeps_separate_updates():
    entry_id = uuid.uuid4()
    occurred_at = datetime(2026, 5, 16, 10, 0, tzinfo=timezone.utc)

    first_revision = SimpleNamespace(
        entry_id=entry_id,
        created_at=occurred_at,
        change_summary="Remove the dash",
    )
    second_revision = SimpleNamespace(
        entry_id=entry_id,
        created_at=occurred_at,
        change_summary="Fix tone marks",
    )

    assert _revision_activity_key(first_revision) != _revision_activity_key(second_revision)


def test_initial_entry_revision_is_not_profile_update_activity():
    user_id = uuid.uuid4()
    occurred_at = datetime(2026, 5, 16, 10, 0, tzinfo=timezone.utc)
    entry = SimpleNamespace(created_by=user_id, created_at=occurred_at)
    revision = SimpleNamespace(entry=entry, created_by=user_id, created_at=occurred_at)

    assert _is_initial_entry_revision(revision) is True


def test_later_revision_is_profile_update_activity():
    user_id = uuid.uuid4()
    entry = SimpleNamespace(
        created_by=user_id,
        created_at=datetime(2026, 5, 16, 10, 0, tzinfo=timezone.utc),
    )
    revision = SimpleNamespace(
        entry=entry,
        created_by=user_id,
        created_at=datetime(2026, 5, 16, 10, 5, tzinfo=timezone.utc),
    )

    assert _is_initial_entry_revision(revision) is False
