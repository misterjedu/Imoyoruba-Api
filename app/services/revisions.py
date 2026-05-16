import difflib
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EntryRevision


async def next_revision_number(session: AsyncSession, entry_id, locale: str) -> int:
    result = await session.execute(
        select(func.coalesce(func.max(EntryRevision.revision_number), 0)).where(
            EntryRevision.entry_id == entry_id,
            EntryRevision.locale == locale,
        )
    )
    current = result.scalar_one()
    return int(current) + 1


async def create_revision(
    session: AsyncSession,
    entry_id,
    locale: str,
    snapshot: dict[str, Any],
    created_by,
    change_summary: str | None = None,
) -> EntryRevision:
    rev_num = await next_revision_number(session, entry_id, locale)
    revision = EntryRevision(
        entry_id=entry_id,
        locale=locale,
        revision_number=rev_num,
        snapshot=snapshot,
        change_summary=change_summary,
        created_by=created_by,
    )
    session.add(revision)
    await session.flush()
    return revision


def diff_snapshots(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    """Structured diff for editable revision snapshot fields."""
    old_meaning = _meaning_text(old)
    new_meaning = _meaning_text(new)
    differ = difflib.unified_diff(
        old_meaning.splitlines(),
        new_meaning.splitlines(),
        lineterm="",
    )
    lines = list(differ)
    diffs: list[dict[str, Any]] = [{"type": "unified_diff", "lines": lines}]

    for path in _METADATA_DIFF_PATHS:
        old_value = _snapshot_value(old, path)
        new_value = _snapshot_value(new, path)
        if old_value != new_value:
            diffs.append(
                {
                    "type": "field_change",
                    "path": ".".join(path),
                    "old": old_value,
                    "new": new_value,
                }
            )

    return diffs


_METADATA_DIFF_PATHS: tuple[tuple[str, ...], ...] = (
    ("entry", "slug"),
    ("entry", "domain"),
    ("entry", "entry_type"),
    ("entry", "primary_dialect"),
    ("entry", "category_slugs"),
    ("entry", "tag_slugs"),
    ("entry", "sources"),
    ("entry", "related_slugs"),
    ("translation", "status"),
    ("translation", "headline"),
    ("translation", "examples"),
    ("translation", "variants"),
)


def _snapshot_value(snapshot: dict[str, Any], path: tuple[str, ...]) -> Any:
    value: Any = snapshot
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _meaning_text(snapshot: dict[str, Any]) -> str:
    translation = snapshot.get("translation") or {}
    body = translation.get("body") or {}
    meaning = body.get("meaning") or {}
    if meaning.get("format") == "plain":
        return "\n\n".join(meaning.get("paragraphs") or [])
    return str(meaning)
