import re
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db.models import (
    Category,
    Dialect,
    Domain,
    Entry,
    EntryCategory,
    EntryComment,
    EntryContributor,
    EntryRelation,
    EntrySearchIndex,
    EntrySource,
    EntryTag,
    EntryTranslation,
    EntryType,
    EntryUsageExample,
    EntryVariant,
    Profile,
    SourceType,
    Tag,
)
from app.schemas.entries import (
    ContributorOut,
    EntryCommentItem,
    EntryCommentListResponse,
    EntryCreateRequest,
    EntryDetailResponse,
    EntryListItem,
    EntryListResponse,
    EntryUpdateRequest,
    PendingEntryListItem,
    PendingEntryListResponse,
    ResolvedTranslationOut,
    TranslationIn,
    UsageExampleOut,
    VariantOut,
)
from app.schemas.admin import (
    AdminEntryBulkDeleteResponse,
    AdminEntryListItem,
    AdminEntryListResponse,
)
from app.security.permissions import ENTRIES_APPROVE, can_delete_entry, role_has_capability
from app.services.content import resolve_content
from app.services.revisions import create_revision
from app.services.search_index import query_matches_normalized, rebuild_entry_search_index

settings = get_settings()


def _viewer_may_read_unpublished(
    entry: Entry,
    viewer_id: uuid.UUID | None,
    viewer_role: str | None,
) -> bool:
    if viewer_id is None or not viewer_role:
        return False
    if entry.created_by is not None and entry.created_by == viewer_id:
        return True
    return role_has_capability(viewer_role, ENTRIES_APPROVE)


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    words = re.findall(r"[a-z0-9]+", ascii_text.lower())[:3]
    base = "-".join(words)
    return base.strip("-")[:120] or str(uuid.uuid4())


def normalize_slug(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    base = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower().strip())
    return base.strip("-")[:120] or str(uuid.uuid4())


def _avatar_seed_for_user(user_id: uuid.UUID) -> int:
    return int(user_id.hex[:8], 16)


def _profile_display_name(profile: Profile | None, user_id: uuid.UUID) -> str:
    if profile:
        for value in (profile.display_name, profile.username):
            if value and value.strip():
                return value.strip()
    return f"Contributor {str(user_id)[:8]}"


def _contributor_out_from_profile(profile: Profile | None, user_id: uuid.UUID) -> ContributorOut:
    return ContributorOut(
        name=_profile_display_name(profile, user_id),
        seed=_avatar_seed_for_user(user_id),
    )


async def _ensure_entry_contributor(
    session: AsyncSession,
    entry: Entry,
    user_id: Optional[uuid.UUID],
) -> None:
    if user_id is None:
        return

    if any(c.profile_id == user_id for c in entry.contributors):
        return

    profile = await session.get(Profile, user_id)
    contributor = EntryContributor(
        profile_id=user_id,
        display_name=_profile_display_name(profile, user_id),
        avatar_seed=_avatar_seed_for_user(user_id),
        sort_order=len(entry.contributors),
    )
    entry.contributors.append(contributor)
    session.add(contributor)
    await session.flush()


async def _lookup_id(session: AsyncSession, model, slug: str, label: str) -> int:
    result = await session.execute(select(model).where(model.slug == slug))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Unknown {label}: {slug}")
    return row.id


async def _entry_by_slug(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    *,
    public_only: bool = False,
    viewer_id: Optional[uuid.UUID] = None,
    viewer_role: Optional[str] = None,
) -> Entry:
    q = (
        select(Entry)
        .join(Domain)
        .where(Domain.slug == domain_slug, Entry.slug == entry_slug, Entry.deleted_at.is_(None))
        .options(
            selectinload(Entry.translations),
            selectinload(Entry.variants).selectinload(EntryVariant.dialect),
            selectinload(Entry.usage_examples),
            selectinload(Entry.sources).selectinload(EntrySource.source_type),
            selectinload(Entry.categories).selectinload(EntryCategory.category),
            selectinload(Entry.tags).selectinload(EntryTag.tag),
            selectinload(Entry.assets),
            selectinload(Entry.contributors),
            selectinload(Entry.relations_from),
            selectinload(Entry.primary_dialect),
            selectinload(Entry.entry_type),
            selectinload(Entry.domain),
        )
    )
    result = await session.execute(q)
    entry = result.scalar_one_or_none()
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Entry not found")

    if public_only:
        visible = [
            t
            for t in entry.translations
            if t.status in settings.public_translation_statuses
        ]
        if not visible:
            if not _viewer_may_read_unpublished(entry, viewer_id, viewer_role):
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Entry not published")
    return entry


def _translation_dicts(entry: Entry, *, public_only: bool) -> list[dict[str, Any]]:
    rows = entry.translations
    if public_only:
        rows = [t for t in rows if t.status in settings.public_translation_statuses]
    return [
        {
            "locale": t.locale,
            "status": t.status,
            "headline": t.headline,
            "body": t.body,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        }
        for t in rows
    ]


def _meaning_paragraphs(body: dict) -> list[str]:
    meaning = body.get("meaning") or {}
    if meaning.get("format") == "plain":
        return list(meaning.get("paragraphs") or [])
    return []


async def _entry_revision_snapshot(
    session: AsyncSession,
    entry: Entry,
    locale: str,
) -> dict[str, Any]:
    await session.flush()

    domain_slug = await session.scalar(select(Domain.slug).where(Domain.id == entry.domain_id))
    entry_type_slug = await session.scalar(select(EntryType.slug).where(EntryType.id == entry.entry_type_id))
    primary_dialect_slug = None
    if entry.primary_dialect_id is not None:
        primary_dialect_slug = await session.scalar(
            select(Dialect.slug).where(Dialect.id == entry.primary_dialect_id)
        )

    category_rows = await session.execute(
        select(Category.slug)
        .join(EntryCategory, EntryCategory.category_id == Category.id)
        .where(EntryCategory.entry_id == entry.id)
        .order_by(Category.slug)
    )
    tag_rows = await session.execute(
        select(Tag.slug)
        .join(EntryTag, EntryTag.tag_id == Tag.id)
        .where(EntryTag.entry_id == entry.id)
        .order_by(Tag.slug)
    )
    source_rows = await session.execute(
        select(SourceType.slug, EntrySource.citation, EntrySource.sort_order)
        .join(SourceType, SourceType.id == EntrySource.source_type_id)
        .where(EntrySource.entry_id == entry.id)
        .order_by(EntrySource.sort_order, EntrySource.id)
    )
    related_rows = await session.execute(
        select(Entry.slug)
        .join(EntryRelation, EntryRelation.to_entry_id == Entry.id)
        .where(EntryRelation.from_entry_id == entry.id)
        .order_by(EntryRelation.sort_order, EntryRelation.id)
    )

    translation = await session.scalar(
        select(EntryTranslation).where(
            EntryTranslation.entry_id == entry.id,
            EntryTranslation.locale == locale,
        )
    )
    example_rows = await session.execute(
        select(EntryUsageExample)
        .where(
            EntryUsageExample.entry_id == entry.id,
            EntryUsageExample.locale == locale,
        )
        .order_by(EntryUsageExample.sort_order, EntryUsageExample.id)
    )
    variant_rows = await session.execute(
        select(EntryVariant, Dialect.slug)
        .join(Dialect, Dialect.id == EntryVariant.dialect_id)
        .where(
            EntryVariant.entry_id == entry.id,
            EntryVariant.locale == locale,
        )
        .order_by(EntryVariant.sort_order, EntryVariant.id)
    )

    return {
        "entry": {
            "slug": entry.slug,
            "domain": domain_slug,
            "entry_type": entry_type_slug,
            "primary_dialect": primary_dialect_slug or "standard",
            "category_slugs": list(category_rows.scalars().all()),
            "tag_slugs": list(tag_rows.scalars().all()),
            "sources": [
                {
                    "source_type": source_type,
                    "citation": citation,
                    "sort_order": sort_order,
                }
                for source_type, citation, sort_order in source_rows.all()
            ],
            "related_slugs": list(related_rows.scalars().all()),
        },
        "translation": {
            "locale": locale,
            "status": translation.status if translation else None,
            "headline": translation.headline if translation else "",
            "body": translation.body if translation else {},
            "examples": [
                {
                    "sentence": example.sentence,
                    "context": example.context,
                    "sort_order": example.sort_order,
                }
                for example in example_rows.scalars().all()
            ],
            "variants": [
                {
                    "dialect_slug": dialect_slug,
                    "text": variant.text,
                    "nuance": variant.nuance,
                    "sort_order": variant.sort_order,
                }
                for variant, dialect_slug in variant_rows.all()
            ],
        },
    }


async def list_entries(
    session: AsyncSession,
    domain_slug: str = "owe",
    *,
    public_only: bool = True,
    category: Optional[str] = None,
    dialect: Optional[str] = None,
    q: Optional[str] = None,
) -> EntryListResponse:
    domain_id = await _lookup_id(session, Domain, domain_slug, "domain")

    stmt = (
        select(Entry)
        .where(Entry.domain_id == domain_id, Entry.deleted_at.is_(None))
        .options(
            selectinload(Entry.translations),
            selectinload(Entry.categories).selectinload(EntryCategory.category),
            selectinload(Entry.primary_dialect),
            selectinload(Entry.assets),
        )
    )

    if category:
        cat_id = await _lookup_id(session, Category, category, "category")
        stmt = stmt.join(EntryCategory).where(EntryCategory.category_id == cat_id)

    if dialect:
        dia_id = await _lookup_id(session, Dialect, dialect, "dialect")
        stmt = stmt.where(Entry.primary_dialect_id == dia_id)

    result = await session.execute(stmt)
    entries = list(result.scalars().unique().all())

    items: list[EntryListItem] = []
    for entry in entries:
        trans = _translation_dicts(entry, public_only=public_only)
        yo = next((t for t in trans if t["locale"] == "yo"), None)
        en = next((t for t in trans if t["locale"] == "en"), None)
        if public_only and not yo and not en:
            continue

        if q:
            idx_result = await session.execute(
                select(EntrySearchIndex).where(
                    EntrySearchIndex.entry_id == entry.id,
                )
            )
            indexes = idx_result.scalars().all()
            if indexes and not any(query_matches_normalized(q, idx.normalized_forms) for idx in indexes):
                folded_q = q.lower()
                hay = " ".join(
                    [t["headline"] for t in trans] + [idx.search_text for idx in indexes]
                ).lower()
                if folded_q not in hay:
                    continue

        cat_slug = entry.categories[0].category.slug if entry.categories else "philosophy"
        items.append(
            EntryListItem(
                slug=entry.slug,
                yoruba=yo["headline"] if yo else "",
                english=en["headline"] if en else "",
                category=cat_slug,
                dialect=entry.primary_dialect.slug if entry.primary_dialect else "standard",
                has_audio=any(a.kind == "audio" for a in entry.assets),
            )
        )

    return EntryListResponse(items=items, total=len(items))


def _admin_entry_text(entry: Entry) -> str:
    translations = _translation_dicts(entry, public_only=False)
    yo = next((t for t in translations if t["locale"] == "yo"), None)
    en = next((t for t in translations if t["locale"] == "en"), None)
    fallback = next((t for t in translations if t["headline"]), None)
    return (yo or en or fallback or {}).get("headline") or entry.slug


def _admin_entry_updated_at(entry: Entry) -> datetime | None:
    translation_updates = [t.updated_at for t in entry.translations if t.updated_at is not None]
    if translation_updates:
        return max(translation_updates)
    return entry.updated_at


async def list_entries_for_admin(
    session: AsyncSession,
    domain_slug: str = "owe",
    *,
    q: Optional[str] = None,
    limit: int,
    offset: int,
) -> AdminEntryListResponse:
    domain_id = await _lookup_id(session, Domain, domain_slug, "domain")
    conditions = [Entry.domain_id == domain_id, Entry.deleted_at.is_(None)]

    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        conditions.append(
            or_(
                func.lower(Entry.slug).like(term),
                func.lower(EntryTranslation.headline).like(term),
                func.lower(EntrySearchIndex.search_text).like(term),
            )
        )

    count_stmt = (
        select(func.count(func.distinct(Entry.id)))
        .select_from(Entry)
        .outerjoin(EntryTranslation, EntryTranslation.entry_id == Entry.id)
        .outerjoin(EntrySearchIndex, EntrySearchIndex.entry_id == Entry.id)
        .where(*conditions)
    )
    total = int((await session.execute(count_stmt)).scalar_one())

    id_stmt = (
        select(Entry.id)
        .outerjoin(EntryTranslation, EntryTranslation.entry_id == Entry.id)
        .outerjoin(EntrySearchIndex, EntrySearchIndex.entry_id == Entry.id)
        .where(*conditions)
        .group_by(Entry.id, Entry.updated_at)
        .order_by(Entry.updated_at.desc(), Entry.id)
        .limit(limit)
        .offset(offset)
    )
    id_rows = await session.execute(id_stmt)
    entry_ids = list(id_rows.scalars().all())
    if not entry_ids:
        return AdminEntryListResponse(items=[], total=total, limit=limit, offset=offset)

    entry_rows = await session.execute(
        select(Entry)
        .where(Entry.id.in_(entry_ids))
        .options(selectinload(Entry.translations))
    )
    entries_by_id = {entry.id: entry for entry in entry_rows.scalars().unique().all()}
    items = [
        AdminEntryListItem(
            slug=entry.slug,
            text=_admin_entry_text(entry),
            updated_at=_admin_entry_updated_at(entry),
        )
        for entry_id in entry_ids
        if (entry := entries_by_id.get(entry_id)) is not None
    ]
    return AdminEntryListResponse(items=items, total=total, limit=limit, offset=offset)


async def bulk_delete_entries_for_admin(
    session: AsyncSession,
    domain_slug: str = "owe",
    *,
    slugs: list[str],
) -> AdminEntryBulkDeleteResponse:
    normalized_slugs = list(dict.fromkeys(slug.strip() for slug in slugs if slug.strip()))
    if not normalized_slugs:
        return AdminEntryBulkDeleteResponse(deleted_count=0)

    domain_id = await _lookup_id(session, Domain, domain_slug, "domain")
    result = await session.execute(
        update(Entry)
        .where(
            Entry.domain_id == domain_id,
            Entry.slug.in_(normalized_slugs),
            Entry.deleted_at.is_(None),
        )
        .values(deleted_at=datetime.now(timezone.utc))
        .returning(Entry.id)
    )
    deleted_count = len(result.scalars().all())
    return AdminEntryBulkDeleteResponse(deleted_count=deleted_count)


def _entry_has_non_public_translation(entry: Entry) -> bool:
    return any(t.status not in settings.public_translation_statuses for t in entry.translations)


async def list_pending_review_entries(
    session: AsyncSession,
    domain_slug: str,
) -> PendingEntryListResponse:
    domain_id = await _lookup_id(session, Domain, domain_slug, "domain")
    stmt = (
        select(Entry)
        .where(Entry.domain_id == domain_id, Entry.deleted_at.is_(None))
        .options(
            selectinload(Entry.translations),
            selectinload(Entry.categories).selectinload(EntryCategory.category),
            selectinload(Entry.primary_dialect),
            selectinload(Entry.assets),
        )
    )
    result = await session.execute(stmt)
    entries = list(result.scalars().unique().all())
    pending = [e for e in entries if _entry_has_non_public_translation(e)]

    def sort_key(e: Entry) -> datetime:
        if not e.translations:
            return datetime.min.replace(tzinfo=timezone.utc)
        return max(
            (t.updated_at or datetime.min.replace(tzinfo=timezone.utc)) for t in e.translations
        )

    pending.sort(key=sort_key, reverse=True)

    items: list[PendingEntryListItem] = []
    for entry in pending:
        trans = _translation_dicts(entry, public_only=False)
        yo = next((t for t in trans if t["locale"] == "yo"), None)
        en = next((t for t in trans if t["locale"] == "en"), None)
        cat_slug = entry.categories[0].category.slug if entry.categories else "philosophy"
        latest = max(
            (t.updated_at or datetime.min.replace(tzinfo=timezone.utc)) for t in entry.translations
        )
        items.append(
            PendingEntryListItem(
                slug=entry.slug,
                yoruba=yo["headline"] if yo else "",
                english=en["headline"] if en else "",
                category=cat_slug,
                dialect=entry.primary_dialect.slug if entry.primary_dialect else "standard",
                has_audio=any(a.kind == "audio" for a in entry.assets),
                created_by_user_id=str(entry.created_by) if entry.created_by else None,
                updated_at=latest.isoformat(),
            )
        )

    return PendingEntryListResponse(items=items, total=len(items))


async def approve_entry(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    moderator_id: uuid.UUID,
) -> EntryDetailResponse:
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=False)
    for locale in ("yo", "en"):
        row = next((t for t in entry.translations if t.locale == locale), None)
        if row is None:
            continue
        row.status = "COMMUNITY_REVIEWED"
        row.updated_by = moderator_id
        await rebuild_entry_search_index(session, entry.id, locale, row.headline, row.body)
    await session.refresh(entry, ["translations"])
    return await get_entry_detail(
        session,
        domain_slug,
        entry_slug,
        "yo",
        public_only=False,
    )


async def request_revision_from_moderator(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    moderator_id: uuid.UUID,
    message: str,
) -> EntryDetailResponse:
    """Append moderator feedback to each translation's submission_note and record revisions."""
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=False)
    msg = message.strip()
    if not msg:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Comment is required")

    for row in entry.translations:
        body = dict(row.body) if row.body else {}
        prev = (body.get("submission_note") or "").strip()
        block = f"[Moderator feedback]\n{msg}"
        body["submission_note"] = f"{prev}\n\n{block}" if prev else block
        row.body = body
        row.updated_by = moderator_id
        snapshot = await _entry_revision_snapshot(session, entry, row.locale)
        await create_revision(
            session,
            entry.id,
            row.locale,
            snapshot,
            moderator_id,
            change_summary=msg[:5000],
        )

    await session.refresh(entry, ["translations"])
    return await get_entry_detail(
        session,
        domain_slug,
        entry_slug,
        "yo",
        public_only=False,
    )


async def get_entry_detail(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    locale: str,
    *,
    public_only: bool = True,
    viewer_id: Optional[uuid.UUID] = None,
    viewer_role: Optional[str] = None,
) -> EntryDetailResponse:
    entry = await _entry_by_slug(
        session,
        domain_slug,
        entry_slug,
        public_only=public_only,
        viewer_id=viewer_id,
        viewer_role=viewer_role,
    )
    trans_filter_public = public_only and not _viewer_may_read_unpublished(entry, viewer_id, viewer_role)
    trans_dicts = _translation_dicts(entry, public_only=trans_filter_public)
    resolved = resolve_content(trans_dicts, locale)
    if not resolved:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Content not available")

    yo_t = next((t for t in entry.translations if t.locale == "yo"), None)
    en_t = next((t for t in entry.translations if t.locale == "en"), None)

    locale_examples = [e for e in entry.usage_examples if e.locale == resolved["locale"]]
    if not locale_examples and yo_t:
        locale_examples = [e for e in entry.usage_examples if e.locale == "yo"]

    variants = [
        VariantOut(dialect_slug=v.dialect.slug, text=v.text, nuance=v.nuance)
        for v in sorted(entry.variants, key=lambda x: x.sort_order)
        if v.locale == "yo"
    ]

    contributors = [
        ContributorOut(name=c.display_name, title=c.title, seed=c.avatar_seed)
        for c in sorted(entry.contributors, key=lambda x: x.sort_order)
    ]
    if not contributors and entry.created_by:
        creator = await session.get(Profile, entry.created_by)
        contributors = [_contributor_out_from_profile(creator, entry.created_by)]

    related_slugs: list[str] = []
    if entry.relations_from:
        id_to_slug = {}
        rel_ids = [r.to_entry_id for r in entry.relations_from]
        if rel_ids:
            res = await session.execute(select(Entry.id, Entry.slug).where(Entry.id.in_(rel_ids)))
            id_to_slug = {row[0]: row[1] for row in res.all()}
        related_slugs = [
            id_to_slug[r.to_entry_id]
            for r in sorted(entry.relations_from, key=lambda x: x.sort_order)
            if r.to_entry_id in id_to_slug
        ]

    body = resolved["body"] or {}
    ipa = body.get("ipa")
    if not ipa and yo_t and yo_t.body:
        ipa = yo_t.body.get("ipa")

    last_edited_days = None
    last_edited_by = None
    if entry.translations:
        latest = max(entry.translations, key=lambda t: t.updated_at or datetime.min.replace(tzinfo=timezone.utc))
        if latest.updated_at:
            delta = datetime.now(timezone.utc) - latest.updated_at
            last_edited_days = max(0, delta.days)
        if latest.updated_by:
            prof = await session.get(Profile, latest.updated_by)
            if prof and prof.display_name:
                last_edited_by = prof.display_name

    hist_count = sum(
        1 for a in entry.assets if a.kind == "image" and (a.metadata_ or {}).get("role") == "historical"
    )

    return EntryDetailResponse(
        slug=entry.slug,
        domain=entry.domain.slug,
        entry_type=entry.entry_type.slug,
        primary_dialect=entry.primary_dialect.slug if entry.primary_dialect else "standard",
        categories=[ec.category.slug for ec in entry.categories],
        tag_keys=[et.tag.slug for et in entry.tags],
        has_audio=any(a.kind == "audio" for a in entry.assets),
        resolved=ResolvedTranslationOut(
            locale=resolved["locale"],
            status=resolved["status"],
            headline=resolved["headline"],
            body=body,
            is_fallback=resolved["is_fallback"],
        ),
        subtitle=en_t.headline if en_t and locale == "yo" else (yo_t.headline if yo_t and locale == "en" else None),
        yo_headline=yo_t.headline if yo_t else None,
        en_headline=en_t.headline if en_t else None,
        meaning=_meaning_paragraphs(body),
        usage=[
            UsageExampleOut(sentence=e.sentence, context=e.context)
            for e in sorted(locale_examples, key=lambda x: x.sort_order)
        ],
        variants=variants,
        sources=[s.citation for s in sorted(entry.sources, key=lambda x: x.sort_order)],
        related_slugs=related_slugs,
        contributors=contributors,
        contributor_overflow_more=max(0, len(contributors) - 3) if len(contributors) > 3 else None,
        last_edited_days_ago=last_edited_days,
        last_edited_by=last_edited_by,
        historical_photo_count=hist_count,
        created_by_user_id=str(entry.created_by) if entry.created_by else None,
        comment_count=entry.comment_count,
    )


async def list_entry_comments(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    *,
    limit: int = 20,
    offset: int = 0,
) -> EntryCommentListResponse:
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=True)
    result = await session.execute(
        select(EntryComment, Profile.display_name)
        .outerjoin(Profile, Profile.id == EntryComment.author_id)
        .where(EntryComment.entry_id == entry.id)
        .order_by(EntryComment.created_at.desc(), EntryComment.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = result.all()
    return EntryCommentListResponse(
        items=[
            EntryCommentItem(
                id=comment.id,
                body=comment.body,
                created_at=comment.created_at.isoformat(),
                author_id=comment.author_id,
                author_name=display_name,
            )
            for comment, display_name in rows
        ],
        total=entry.comment_count,
        limit=limit,
        offset=offset,
    )


async def create_entry_comment(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    *,
    body: str,
    user_id: uuid.UUID,
) -> EntryCommentItem:
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=True)
    comment = EntryComment(entry_id=entry.id, author_id=user_id, body=body)
    session.add(comment)
    await session.flush()
    await session.execute(
        update(Entry)
        .where(Entry.id == entry.id)
        .values(comment_count=Entry.comment_count + 1)
    )
    await session.refresh(comment)

    prof = await session.get(Profile, user_id)
    return EntryCommentItem(
        id=comment.id,
        body=comment.body,
        created_at=comment.created_at.isoformat(),
        author_id=comment.author_id,
        author_name=prof.display_name if prof else None,
    )


async def delete_entry_comment(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    comment_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
    actor_role: str,
) -> None:
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=True)
    result = await session.execute(
        select(EntryComment).where(
            EntryComment.id == comment_id,
            EntryComment.entry_id == entry.id,
        )
    )
    comment = result.scalar_one_or_none()
    if comment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Comment not found")
    if not can_delete_entry(actor_id, actor_role, comment.author_id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Only the comment creator or a moderator can delete this comment",
        )
    await session.delete(comment)
    await session.execute(
        update(Entry)
        .where(Entry.id == entry.id)
        .values(comment_count=func.greatest(Entry.comment_count - 1, 0))
    )


async def _apply_translation(
    session: AsyncSession,
    entry: Entry,
    data: TranslationIn,
    user_id: Optional[uuid.UUID],
) -> EntryTranslation:
    result = await session.execute(
        select(EntryTranslation).where(
            EntryTranslation.entry_id == entry.id,
            EntryTranslation.locale == data.locale,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        row = EntryTranslation(entry_id=entry.id, locale=data.locale)
        session.add(row)

    row.headline = data.headline
    row.body = data.body.model_dump()
    row.status = data.status
    row.updated_by = user_id

    await session.execute(
        EntryUsageExample.__table__.delete().where(
            EntryUsageExample.entry_id == entry.id,
            EntryUsageExample.locale == data.locale,
        )
    )
    for ex in data.examples:
        session.add(
            EntryUsageExample(
                entry_id=entry.id,
                locale=data.locale,
                sentence=ex.sentence,
                context=ex.context,
                sort_order=ex.sort_order,
            )
        )

    if data.locale == "yo":
        await session.execute(
            EntryVariant.__table__.delete().where(
                EntryVariant.entry_id == entry.id,
                EntryVariant.locale == "yo",
            )
        )
        if data.variants:
            for var in data.variants:
                dialect_id = await _lookup_id(session, Dialect, var.dialect_slug, "dialect")
                session.add(
                    EntryVariant(
                        entry_id=entry.id,
                        locale="yo",
                        dialect_id=dialect_id,
                        text=var.text,
                        nuance=var.nuance,
                        sort_order=var.sort_order,
                    )
                )

    snapshot = await _entry_revision_snapshot(session, entry, data.locale)
    await create_revision(session, entry.id, data.locale, snapshot, user_id)

    if row.status in settings.public_translation_statuses:
        await rebuild_entry_search_index(session, entry.id, data.locale, row.headline, row.body)

    return row


async def create_entry(
    session: AsyncSession,
    payload: EntryCreateRequest,
    user_id: Optional[uuid.UUID],
) -> EntryDetailResponse:
    domain_id = await _lookup_id(session, Domain, payload.domain, "domain")
    entry_type_id = await _lookup_id(session, EntryType, payload.entry_type, "entry_type")
    dialect_id = await _lookup_id(session, Dialect, payload.primary_dialect, "dialect")

    slug = (
        normalize_slug(payload.slug)
        if payload.slug
        else slugify(next((t.headline for t in payload.translations if t.locale == "yo"), "entry"))
    )

    existing = await session.execute(
        select(Entry).where(Entry.domain_id == domain_id, Entry.slug == slug)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Slug already exists")

    entry = Entry(
        slug=slug,
        domain_id=domain_id,
        entry_type_id=entry_type_id,
        primary_dialect_id=dialect_id,
        created_by=user_id,
    )
    session.add(entry)
    await session.flush()
    await _ensure_entry_contributor(session, entry, user_id)

    for cat_slug in payload.category_slugs:
        cat_id = await _lookup_id(session, Category, cat_slug, "category")
        session.add(EntryCategory(entry_id=entry.id, category_id=cat_id))

    for tag_slug in payload.tag_slugs:
        tag_id = await _lookup_id(session, Tag, tag_slug, "tag")
        session.add(EntryTag(entry_id=entry.id, tag_id=tag_id))

    for src in payload.sources:
        st_id = await _lookup_id(session, SourceType, src.source_type, "source_type")
        session.add(
            EntrySource(
                entry_id=entry.id,
                source_type_id=st_id,
                citation=src.citation,
                sort_order=src.sort_order,
            )
        )

    if payload.related_slugs:
        await _set_relations(session, entry, payload.domain, payload.related_slugs)

    for trans in payload.translations:
        await _apply_translation(session, entry, trans, user_id)

    await session.refresh(entry, ["translations"])
    return await get_entry_detail(session, payload.domain, slug, "yo", public_only=False)


async def update_entry(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    payload: EntryUpdateRequest,
    user_id: Optional[uuid.UUID],
) -> EntryDetailResponse:
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=False)
    await _ensure_entry_contributor(session, entry, user_id)
    metadata_touched = False

    if payload.slug is not None and payload.slug.strip():
        new_slug = normalize_slug(payload.slug)
        if new_slug != entry.slug:
            existing = await session.execute(
                select(Entry.id).where(
                    Entry.domain_id == entry.domain_id,
                    Entry.slug == new_slug,
                    Entry.id != entry.id,
                )
            )
            if existing.scalar_one_or_none():
                raise HTTPException(status.HTTP_409_CONFLICT, detail="Slug already exists")
            entry.slug = new_slug
            metadata_touched = True

    if payload.primary_dialect:
        entry.primary_dialect_id = await _lookup_id(session, Dialect, payload.primary_dialect, "dialect")
        metadata_touched = True

    if payload.category_slugs is not None:
        metadata_touched = True
        await session.execute(EntryCategory.__table__.delete().where(EntryCategory.entry_id == entry.id))
        for cat_slug in payload.category_slugs:
            cat_id = await _lookup_id(session, Category, cat_slug, "category")
            session.add(EntryCategory(entry_id=entry.id, category_id=cat_id))

    if payload.tag_slugs is not None:
        metadata_touched = True
        await session.execute(EntryTag.__table__.delete().where(EntryTag.entry_id == entry.id))
        for tag_slug in payload.tag_slugs:
            tag_id = await _lookup_id(session, Tag, tag_slug, "tag")
            session.add(EntryTag(entry_id=entry.id, tag_id=tag_id))

    if payload.sources is not None:
        metadata_touched = True
        await session.execute(EntrySource.__table__.delete().where(EntrySource.entry_id == entry.id))
        for src in payload.sources:
            st_id = await _lookup_id(session, SourceType, src.source_type, "source_type")
            session.add(
                EntrySource(
                    entry_id=entry.id,
                    source_type_id=st_id,
                    citation=src.citation,
                    sort_order=src.sort_order,
                )
            )

    if payload.related_slugs is not None:
        metadata_touched = True
        await _set_relations(session, entry, domain_slug, payload.related_slugs)

    if payload.translations:
        for trans in payload.translations:
            await _apply_translation(session, entry, trans, user_id)
    elif metadata_touched:
        snapshot = await _entry_revision_snapshot(session, entry, "yo")
        await create_revision(session, entry.id, "yo", snapshot, user_id)

    return await get_entry_detail(session, domain_slug, entry.slug, "yo", public_only=False)


async def delete_entry(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    user_id: uuid.UUID,
    actor_role: str,
) -> None:
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=False)
    if not can_delete_entry(user_id, actor_role, entry.created_by):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Only the entry creator or a moderator can delete this entry",
        )
    entry.deleted_at = datetime.now(timezone.utc)


async def _set_relations(
    session: AsyncSession,
    entry: Entry,
    domain_slug: str,
    related_slugs: list[str],
) -> None:
    await session.execute(EntryRelation.__table__.delete().where(EntryRelation.from_entry_id == entry.id))
    domain_id = await _lookup_id(session, Domain, domain_slug, "domain")
    for i, rel_slug in enumerate(related_slugs):
        res = await session.execute(
            select(Entry).where(Entry.domain_id == domain_id, Entry.slug == rel_slug)
        )
        target = res.scalar_one_or_none()
        if target:
            session.add(
                EntryRelation(
                    from_entry_id=entry.id,
                    to_entry_id=target.id,
                    sort_order=i,
                )
            )


async def search_entries(
    session: AsyncSession,
    query: str,
    domain_slug: str = "owe",
    locale: str = "yo",
    limit: int = 20,
) -> EntryListResponse:
    return await list_entries(session, domain_slug, public_only=True, q=query)
