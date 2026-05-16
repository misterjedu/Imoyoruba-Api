"""Moderation API and schema tests."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.entries import EntryModerationRequest

client = TestClient(app)


def test_moderate_without_auth_returns_401():
    res = client.post("/v1/domains/owe/entries/some-slug/moderate", json={"action": "reject"})
    assert res.status_code == 401


def test_moderation_request_revision_requires_comment():
    with pytest.raises(ValidationError):
        EntryModerationRequest(action="request_revision", comment=None)


def test_moderation_request_revision_rejects_blank_comment():
    with pytest.raises(ValidationError):
        EntryModerationRequest(action="request_revision", comment="   ")


def test_moderation_reject_accepts_empty_comment():
    body = EntryModerationRequest(action="reject", comment=None)
    assert body.action == "reject"
