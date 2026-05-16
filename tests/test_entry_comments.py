"""Entry discussion/comment API tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.deps import get_current_profile, get_db, get_optional_user
from app.api.v1 import entries as entries_api
from app.main import app
from app.schemas.entries import (
    EntryCommentCreateRequest,
    EntryCommentItem,
    EntryCommentListResponse,
)
from app.services import entries as entry_service

client = TestClient(app)


async def _fake_db():
    yield object()


@pytest.fixture(autouse=True)
def clear_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_comment_create_request_rejects_blank_body():
    with pytest.raises(ValidationError):
        EntryCommentCreateRequest(body="   ")


def test_comment_create_request_trims_body():
    body = EntryCommentCreateRequest(body="  Ẹ káàbọ̀  ")
    assert body.body == "Ẹ káàbọ̀"


def test_list_comments_is_public_and_preserves_newest_first(monkeypatch):
    first_id = uuid4()
    second_id = uuid4()
    author_id = uuid4()

    async def fake_list_comments(session, domain_slug, entry_slug, *, limit, offset):
        assert domain_slug == "owe"
        assert entry_slug == "some-slug"
        assert limit == 20
        assert offset == 0
        return EntryCommentListResponse(
            items=[
                EntryCommentItem(
                    id=first_id,
                    body="Newest",
                    created_at="2026-05-16T09:00:00+00:00",
                    author_id=author_id,
                    author_name="Ayo",
                ),
                EntryCommentItem(
                    id=second_id,
                    body="Older",
                    created_at="2026-05-15T09:00:00+00:00",
                    author_id=author_id,
                    author_name="Ayo",
                ),
            ],
            total=2,
            limit=20,
            offset=0,
        )

    app.dependency_overrides[get_db] = _fake_db
    monkeypatch.setattr(entries_api, "list_entry_comments", fake_list_comments)

    res = client.get("/v1/domains/owe/entries/some-slug/comments")

    assert res.status_code == 200
    data = res.json()
    assert [item["body"] for item in data["items"]] == ["Newest", "Older"]


def test_list_comments_rejects_limit_above_twenty():
    res = client.get("/v1/domains/owe/entries/some-slug/comments?limit=21")
    assert res.status_code == 422


def test_post_comment_without_auth_returns_401():
    app.dependency_overrides[get_db] = _fake_db

    res = client.post(
        "/v1/domains/owe/entries/some-slug/comments",
        json={"body": "Ẹ káàbọ̀"},
    )

    assert res.status_code == 401


def test_post_comment_requires_non_blank_body():
    async def fake_user():
        return UUID("00000000-0000-0000-0000-000000000001")

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_optional_user] = fake_user

    res = client.post(
        "/v1/domains/owe/entries/some-slug/comments",
        json={"body": "   "},
    )

    assert res.status_code == 422


def test_delete_comment_without_auth_returns_401():
    app.dependency_overrides[get_db] = _fake_db

    res = client.delete(f"/v1/domains/owe/entries/some-slug/comments/{uuid4()}")

    assert res.status_code == 401


def test_delete_comment_uses_current_profile(monkeypatch):
    expected_actor_id = UUID("00000000-0000-0000-0000-000000000002")
    comment_id = uuid4()

    async def fake_profile():
        return SimpleNamespace(id=expected_actor_id, role="moderator")

    async def fake_delete_comment(
        session,
        domain_slug,
        entry_slug,
        passed_comment_id,
        *,
        actor_id: UUID,
        actor_role: str,
    ):
        assert domain_slug == "owe"
        assert entry_slug == "some-slug"
        assert passed_comment_id == comment_id
        assert actor_id == expected_actor_id
        assert actor_role == "moderator"

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_current_profile] = fake_profile
    monkeypatch.setattr(entries_api, "delete_entry_comment", fake_delete_comment)

    res = client.delete(f"/v1/domains/owe/entries/some-slug/comments/{comment_id}")

    assert res.status_code == 204


@pytest.mark.asyncio
async def test_list_comments_uses_entry_comment_count(monkeypatch):
    entry_id = uuid4()
    author_id = uuid4()

    async def fake_entry_by_slug(session, domain_slug, entry_slug, *, public_only):
        return SimpleNamespace(id=entry_id, comment_count=13)

    class FakeResult:
        def all(self):
            return [
                (
                    SimpleNamespace(
                        id=uuid4(),
                        body="Comment",
                        created_at=datetime.now(timezone.utc),
                        author_id=author_id,
                    ),
                    "Ayo",
                )
            ]

    class FakeSession:
        async def execute(self, statement):
            assert "count" not in str(statement).lower()
            return FakeResult()

    monkeypatch.setattr(entry_service, "_entry_by_slug", fake_entry_by_slug)

    response = await entry_service.list_entry_comments(
        FakeSession(),
        "owe",
        "some-slug",
        limit=20,
        offset=0,
    )

    assert response.total == 13
    assert len(response.items) == 1


@pytest.mark.asyncio
async def test_create_comment_updates_entry_counter(monkeypatch):
    entry_id = uuid4()
    user_id = uuid4()
    comment_id = uuid4()

    async def fake_entry_by_slug(session, domain_slug, entry_slug, *, public_only):
        return SimpleNamespace(id=entry_id, comment_count=0)

    class FakeSession:
        def __init__(self):
            self.executed = []
            self.comment = None

        def add(self, comment):
            self.comment = comment

        async def flush(self):
            return None

        async def execute(self, statement):
            self.executed.append(statement)

        async def refresh(self, comment):
            comment.id = comment_id
            comment.created_at = datetime.now(timezone.utc)

        async def get(self, model, key):
            return SimpleNamespace(display_name="Ayo")

    monkeypatch.setattr(entry_service, "_entry_by_slug", fake_entry_by_slug)
    session = FakeSession()

    response = await entry_service.create_entry_comment(
        session,
        "owe",
        "some-slug",
        body="Ẹ káàbọ̀",
        user_id=user_id,
    )

    assert response.id == comment_id
    assert len(session.executed) == 1
    assert getattr(session.executed[0], "table").name == "entries"


@pytest.mark.asyncio
async def test_delete_comment_updates_entry_counter(monkeypatch):
    entry_id = uuid4()
    actor_id = uuid4()
    comment_id = uuid4()

    async def fake_entry_by_slug(session, domain_slug, entry_slug, *, public_only):
        return SimpleNamespace(id=entry_id, comment_count=1)

    class FakeResult:
        def scalar_one_or_none(self):
            return SimpleNamespace(id=comment_id, entry_id=entry_id, author_id=actor_id)

    class FakeSession:
        def __init__(self):
            self.executed = []
            self.deleted = None

        async def execute(self, statement):
            self.executed.append(statement)
            return FakeResult()

        async def delete(self, comment):
            self.deleted = comment

    monkeypatch.setattr(entry_service, "_entry_by_slug", fake_entry_by_slug)
    session = FakeSession()

    await entry_service.delete_entry_comment(
        session,
        "owe",
        "some-slug",
        comment_id,
        actor_id=actor_id,
        actor_role="contributor",
    )

    assert session.deleted is not None
    assert len(session.executed) == 2
    assert getattr(session.executed[1], "table").name == "entries"
