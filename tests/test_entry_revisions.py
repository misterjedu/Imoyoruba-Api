from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.schemas.entries import EntryUpdateRequest, TranslationIn
from app.services import entries
from app.services.entries import _apply_translation, _entry_revision_snapshot, update_entry
from app.services.revisions import diff_snapshots


class ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class ScalarRows:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self):
        return self

    def all(self):
        return self.rows


class TupleRows:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSnapshotSession:
    def __init__(self):
        self.scalar_values = ["owe", "proverb", "standard", self.translation]
        self.execute_values = [
            ScalarRows(["philosophy", "wisdom"]),
            ScalarRows(["community"]),
            TupleRows([("book", "Collected Proverbs", 0)]),
            ScalarRows(["related-proverb"]),
            ScalarRows([SimpleNamespace(sentence="Example sentence", context="Example context", sort_order=0)]),
            TupleRows(
                [
                    (
                        SimpleNamespace(text="Variant text", nuance="Variant nuance", sort_order=0),
                        "oyo",
                    )
                ]
            ),
        ]
        self.flushed = False

    @property
    def translation(self):
        return SimpleNamespace(
            locale="yo",
            status="DRAFT",
            headline="Ile la ti n ko eso rode",
            body={"meaning": {"format": "plain", "paragraphs": ["Character begins at home."]}},
        )

    async def flush(self):
        self.flushed = True

    async def scalar(self, _stmt):
        return self.scalar_values.pop(0)

    async def execute(self, _stmt):
        return self.execute_values.pop(0)


@pytest.mark.asyncio
async def test_entry_revision_snapshot_includes_editable_metadata_and_children():
    entry = SimpleNamespace(
        id=uuid4(),
        slug="ile-la-ti-n-ko",
        domain_id=1,
        entry_type_id=1,
        primary_dialect_id=1,
    )
    session = FakeSnapshotSession()

    snapshot = await _entry_revision_snapshot(session, entry, "yo")

    assert session.flushed is True
    assert snapshot["entry"] == {
        "slug": "ile-la-ti-n-ko",
        "domain": "owe",
        "entry_type": "proverb",
        "primary_dialect": "standard",
        "category_slugs": ["philosophy", "wisdom"],
        "tag_slugs": ["community"],
        "sources": [{"source_type": "book", "citation": "Collected Proverbs", "sort_order": 0}],
        "related_slugs": ["related-proverb"],
    }
    assert snapshot["translation"]["headline"] == "Ile la ti n ko eso rode"
    assert snapshot["translation"]["examples"] == [
        {"sentence": "Example sentence", "context": "Example context", "sort_order": 0}
    ]
    assert snapshot["translation"]["variants"] == [
        {
            "dialect_slug": "oyo",
            "text": "Variant text",
            "nuance": "Variant nuance",
            "sort_order": 0,
        }
    ]


@pytest.mark.asyncio
async def test_apply_translation_records_full_snapshot_after_children(monkeypatch):
    user_id = uuid4()
    entry = SimpleNamespace(id=uuid4())
    added = []
    created = {}

    class FakeSession:
        async def execute(self, _stmt):
            return ScalarResult(None)

        def add(self, row):
            added.append(row)

    async def fake_lookup_id(_session, _model, slug, _label):
        assert slug == "oyo"
        return 42

    async def fake_snapshot(_session, _entry, locale):
        assert locale == "yo"
        assert any(getattr(row, "sentence", None) == "Example sentence" for row in added)
        assert any(getattr(row, "text", None) == "Variant text" for row in added)
        return {"entry": {"slug": "full"}, "translation": {"locale": locale}}

    async def fake_create_revision(_session, entry_id, locale, snapshot, created_by):
        created.update(
            entry_id=entry_id,
            locale=locale,
            snapshot=snapshot,
            created_by=created_by,
        )

    monkeypatch.setattr(entries, "_lookup_id", fake_lookup_id)
    monkeypatch.setattr(entries, "_entry_revision_snapshot", fake_snapshot)
    monkeypatch.setattr(entries, "create_revision", fake_create_revision)

    await _apply_translation(
        FakeSession(),
        entry,
        TranslationIn(
            locale="yo",
            headline="Headline",
            body={"meaning": {"format": "plain", "paragraphs": ["Meaning"]}},
            examples=[{"sentence": "Example sentence", "context": "Example context", "sort_order": 0}],
            variants=[
                {
                    "dialect_slug": "oyo",
                    "text": "Variant text",
                    "nuance": "Variant nuance",
                    "sort_order": 0,
                }
            ],
        ),
        user_id,
    )

    assert created == {
        "entry_id": entry.id,
        "locale": "yo",
        "snapshot": {"entry": {"slug": "full"}, "translation": {"locale": "yo"}},
        "created_by": user_id,
    }


@pytest.mark.asyncio
async def test_update_entry_metadata_only_creates_yo_revision(monkeypatch):
    user_id = uuid4()
    entry = SimpleNamespace(id=uuid4(), slug="old-slug", domain_id=1)
    created = {}

    class FakeSession:
        async def execute(self, _stmt):
            return ScalarResult(None)

    async def fake_entry_by_slug(*_args, **_kwargs):
        return entry

    async def fake_noop(*_args, **_kwargs):
        return None

    async def fake_snapshot(_session, _entry, locale):
        assert _entry.slug == "new-slug"
        assert locale == "yo"
        return {"entry": {"slug": "new-slug"}, "translation": {"locale": "yo"}}

    async def fake_create_revision(_session, entry_id, locale, snapshot, created_by):
        created.update(
            entry_id=entry_id,
            locale=locale,
            snapshot=snapshot,
            created_by=created_by,
        )

    async def fake_detail(*_args, **_kwargs):
        return SimpleNamespace(slug="new-slug")

    monkeypatch.setattr(entries, "_entry_by_slug", fake_entry_by_slug)
    monkeypatch.setattr(entries, "_ensure_entry_contributor", fake_noop)
    monkeypatch.setattr(entries, "_entry_revision_snapshot", fake_snapshot)
    monkeypatch.setattr(entries, "create_revision", fake_create_revision)
    monkeypatch.setattr(entries, "get_entry_detail", fake_detail)

    await update_entry(
        FakeSession(),
        "owe",
        "old-slug",
        EntryUpdateRequest(slug="new-slug", translations=None),
        user_id,
    )

    assert created == {
        "entry_id": entry.id,
        "locale": "yo",
        "snapshot": {"entry": {"slug": "new-slug"}, "translation": {"locale": "yo"}},
        "created_by": user_id,
    }


def test_diff_snapshots_reports_metadata_changes_and_meaning_diff():
    old = {
        "entry": {"slug": "old-slug", "category_slugs": ["philosophy"]},
        "translation": {
            "headline": "Old headline",
            "body": {"meaning": {"format": "plain", "paragraphs": ["Old meaning"]}},
            "examples": [],
        },
    }
    new = {
        "entry": {"slug": "new-slug", "category_slugs": ["wisdom"]},
        "translation": {
            "headline": "New headline",
            "body": {"meaning": {"format": "plain", "paragraphs": ["New meaning"]}},
            "examples": [{"sentence": "Example", "context": "", "sort_order": 0}],
        },
    }

    diff = diff_snapshots(old, new)

    unified = diff[0]
    assert unified["type"] == "unified_diff"
    assert "-Old meaning" in unified["lines"]
    assert "+New meaning" in unified["lines"]
    scalar_changes = {
        (item["path"], item["old"], item["new"])
        for item in diff[1:]
        if isinstance(item["old"], str) and isinstance(item["new"], str)
    }
    assert ("entry.slug", "old-slug", "new-slug") in scalar_changes
    assert ("translation.headline", "Old headline", "New headline") in scalar_changes
    assert any(item["path"] == "translation.examples" for item in diff[1:])
