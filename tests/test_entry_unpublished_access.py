"""Unit tests for unpublished entry viewer access (no database)."""

import uuid
from types import SimpleNamespace

import pytest

from app.services.entries import _viewer_may_read_unpublished


@pytest.fixture
def creator_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def entry(creator_id: uuid.UUID):
    return SimpleNamespace(created_by=creator_id)


def test_creator_may_read_own_unpublished(entry, creator_id):
    assert _viewer_may_read_unpublished(entry, creator_id, "contributor") is True


def test_other_contributor_may_not_read(entry):
    assert _viewer_may_read_unpublished(entry, uuid.uuid4(), "contributor") is False


def test_moderator_may_read_any_unpublished(entry, creator_id):
    assert _viewer_may_read_unpublished(entry, uuid.uuid4(), "moderator") is True


def test_admin_may_read_any_unpublished(entry):
    assert _viewer_may_read_unpublished(entry, uuid.uuid4(), "admin") is True


def test_anonymous_may_not_read(entry, creator_id):
    assert _viewer_may_read_unpublished(entry, None, None) is False
    assert _viewer_may_read_unpublished(entry, creator_id, None) is False
