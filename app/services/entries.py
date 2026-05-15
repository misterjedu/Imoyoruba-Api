import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db.models import (
    Category,
    Dialect,
    Domain,
    Entry,
    EntryAsset,
    EntryCategory,
    EntryContributor,
    EntryRelation,
    EntrySearchIndex,
    EntrySource,
    EntryTag,
    EntryTranslation,
    EntryType,
    EntryUsageExample,
    EntryVariant,
    SourceType,
    Tag,
)
from app.schemas.entries import (
    ContributorOut,
    EntryCreateRequest,
    EntryDetailResponse,
    EntryListItem,
    EntryListResponse,
    EntryUpdateRequest,
    ResolvedTranslationOut,
    TranslationIn,
    UsageExampleOut,
    VariantOut,
)
from app.services.content import resolve_content
from app.services.revisions import create_revision
from app.services.search_index import query_matches_normalized, rebuild_entry_search_index

settings = get_settings()


def slugify(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower().strip())
    return base.strip("-")[:120] or str(uuid.uuid4())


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


async def get_entry_detail(
    session: AsyncSession,
    domain_slug: str,
    entry_slug: str,
    locale: str,
    *,
    public_only: bool = True,
) -> EntryDetailResponse:
    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=public_only)
    trans_dicts = _translation_dicts(entry, public_only=public_only)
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
            from app.db.models import Profile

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

    if data.locale == "yo" and data.variants:
        await session.execute(
            EntryVariant.__table__.delete().where(
                EntryVariant.entry_id == entry.id,
                EntryVariant.locale == "yo",
            )
        )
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

    snapshot = {
        "translation": {
            "locale": row.locale,
            "status": row.status,
            "headline": row.headline,
            "body": row.body,
        }
    }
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

    slug = payload.slug or slugify(
        next((t.headline for t in payload.translations if t.locale == "yo"), "entry")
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

    for trans in payload.translations:
        await _apply_translation(session, entry, trans, user_id)

    if payload.related_slugs:
        await _set_relations(session, entry, payload.domain, payload.related_slugs)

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

    if payload.primary_dialect:
        entry.primary_dialect_id = await _lookup_id(session, Dialect, payload.primary_dialect, "dialect")

    if payload.category_slugs is not None:
        await session.execute(EntryCategory.__table__.delete().where(EntryCategory.entry_id == entry.id))
        for cat_slug in payload.category_slugs:
            cat_id = await _lookup_id(session, Category, cat_slug, "category")
            session.add(EntryCategory(entry_id=entry.id, category_id=cat_id))

    if payload.tag_slugs is not None:
        await session.execute(EntryTag.__table__.delete().where(EntryTag.entry_id == entry.id))
        for tag_slug in payload.tag_slugs:
            tag_id = await _lookup_id(session, Tag, tag_slug, "tag")
            session.add(EntryTag(entry_id=entry.id, tag_id=tag_id))

    if payload.sources is not None:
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

    if payload.translations:
        for trans in payload.translations:
            await _apply_translation(session, entry, trans, user_id)

    if payload.related_slugs is not None:
        await _set_relations(session, entry, domain_slug, payload.related_slugs)

    return await get_entry_detail(session, domain_slug, entry_slug, "yo", public_only=False)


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
