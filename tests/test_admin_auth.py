from fastapi.testclient import TestClient

from app.api.deps import get_db, require_admin_or_super
from app.api.v1 import admin as admin_api
from app.main import app
from app.schemas.admin import (
    AdminEntryBulkDeleteResponse,
    AdminEntryListItem,
    AdminEntryListResponse,
)

client = TestClient(app)


async def _fake_db():
    yield object()


async def _fake_admin():
    return object()


def setup_function():
    app.dependency_overrides.clear()


def teardown_function():
    app.dependency_overrides.clear()


def test_admin_users_without_auth_returns_401():
    res = client.get("/v1/admin/users")
    assert res.status_code == 401


def test_admin_entries_without_auth_returns_401():
    res = client.get("/v1/admin/domains/owe/entries")
    assert res.status_code == 401


def test_admin_entries_rejects_limit_above_fifty():
    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[require_admin_or_super] = _fake_admin

    res = client.get("/v1/admin/domains/owe/entries?limit=51")

    assert res.status_code == 422


def test_admin_entries_passes_search_and_pagination(monkeypatch):
    async def fake_list_entries(session, domain_slug, *, q, limit, offset):
        assert domain_slug == "owe"
        assert q == "ile"
        assert limit == 50
        assert offset == 50
        return AdminEntryListResponse(
            items=[
                AdminEntryListItem(
                    slug="ile-la-ti-n-ko-eso-rode",
                    text="Ilé la ti ń kọ́ ẹ̀ṣọ́ ròde",
                    updated_at=None,
                )
            ],
            total=75,
            limit=limit,
            offset=offset,
        )

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[require_admin_or_super] = _fake_admin
    monkeypatch.setattr(admin_api, "list_entries_for_admin", fake_list_entries)

    res = client.get("/v1/admin/domains/owe/entries?q=ile&limit=50&offset=50")

    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 75
    assert data["limit"] == 50
    assert data["offset"] == 50
    assert data["items"][0]["text"] == "Ilé la ti ń kọ́ ẹ̀ṣọ́ ròde"


def test_admin_entries_bulk_delete_requires_auth():
    res = client.post("/v1/admin/domains/owe/entries/bulk-delete", json={"slugs": ["one"]})

    assert res.status_code == 401


def test_admin_entries_bulk_delete_passes_slugs(monkeypatch):
    async def fake_bulk_delete(session, domain_slug, *, slugs):
        assert domain_slug == "owe"
        assert slugs == ["one", "two"]
        return AdminEntryBulkDeleteResponse(deleted_count=2)

    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[require_admin_or_super] = _fake_admin
    monkeypatch.setattr(admin_api, "bulk_delete_entries_for_admin", fake_bulk_delete)

    res = client.post(
        "/v1/admin/domains/owe/entries/bulk-delete",
        json={"slugs": ["one", "two"]},
    )

    assert res.status_code == 200
    assert res.json() == {"deleted_count": 2}
