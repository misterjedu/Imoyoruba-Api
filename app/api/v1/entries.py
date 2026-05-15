from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_optional_user, require_user
from app.db.models import Entry, EntryRevision
from app.schemas.entries import (
    EntryCreateRequest,
    EntryDetailResponse,
    EntryListResponse,
    EntryUpdateRequest,
    RevisionDiffResponse,
    RevisionSummary,
)
from app.services.entries import (
    create_entry,
    get_entry_detail,
    list_entries,
    search_entries,
    update_entry,
)
from app.services.revisions import diff_snapshots

router = APIRouter(prefix="/domains/{domain_slug}/entries", tags=["entries"])


@router.get("", response_model=EntryListResponse)
async def list_domain_entries(
    domain_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    category: Optional[str] = None,
    dialect: Optional[str] = None,
    q: Optional[str] = None,
    public: bool = True,
) -> EntryListResponse:
    return await list_entries(
        session,
        domain_slug,
        public_only=public,
        category=category,
        dialect=dialect,
        q=q,
    )


@router.get("/search", response_model=EntryListResponse)
async def search_domain_entries(
    domain_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    q: str = Query(min_length=1),
    locale: str = "yo",
) -> EntryListResponse:
    return await search_entries(session, q, domain_slug, locale)


@router.get("/{entry_slug}", response_model=EntryDetailResponse)
async def get_entry(
    domain_slug: str,
    entry_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    locale: str = "yo",
    public: bool = True,
) -> EntryDetailResponse:
    return await get_entry_detail(session, domain_slug, entry_slug, locale, public_only=public)


@router.post("", response_model=EntryDetailResponse, status_code=201)
async def post_entry(
    domain_slug: str,
    payload: EntryCreateRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[UUID, Depends(require_user)],
) -> EntryDetailResponse:
    payload.domain = domain_slug
    return await create_entry(session, payload, user_id)


@router.patch("/{entry_slug}", response_model=EntryDetailResponse)
async def patch_entry(
    domain_slug: str,
    entry_slug: str,
    payload: EntryUpdateRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[UUID, Depends(require_user)],
) -> EntryDetailResponse:
    return await update_entry(session, domain_slug, entry_slug, payload, user_id)


@router.get("/{entry_slug}/revisions", response_model=list[RevisionSummary])
async def list_revisions(
    domain_slug: str,
    entry_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    locale: str = "yo",
    user_id: Annotated[Optional[UUID], Depends(get_optional_user)] = None,
) -> list[RevisionSummary]:
    from app.services.entries import _entry_by_slug

    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=user_id is None)
    result = await session.execute(
        select(EntryRevision)
        .where(EntryRevision.entry_id == entry.id, EntryRevision.locale == locale)
        .order_by(EntryRevision.revision_number.desc())
    )
    rows = result.scalars().all()
    return [
        RevisionSummary(
            revision_number=r.revision_number,
            locale=r.locale,
            change_summary=r.change_summary,
            created_at=r.created_at.isoformat(),
            created_by=r.created_by,
        )
        for r in rows
    ]


@router.get("/{entry_slug}/revisions/diff", response_model=RevisionDiffResponse)
async def revision_diff(
    domain_slug: str,
    entry_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    locale: str = "yo",
    from_revision: int = Query(alias="from"),
    to_revision: int = Query(alias="to"),
    _: Annotated[UUID, Depends(require_user)] = None,
) -> RevisionDiffResponse:
    from app.services.entries import _entry_by_slug

    entry = await _entry_by_slug(session, domain_slug, entry_slug, public_only=False)
    result = await session.execute(
        select(EntryRevision).where(
            EntryRevision.entry_id == entry.id,
            EntryRevision.locale == locale,
            EntryRevision.revision_number.in_([from_revision, to_revision]),
        )
    )
    revs = {r.revision_number: r for r in result.scalars().all()}
    if from_revision not in revs or to_revision not in revs:
        from fastapi import HTTPException

        raise HTTPException(404, detail="Revision not found")
    return RevisionDiffResponse(
        from_revision=from_revision,
        to_revision=to_revision,
        locale=locale,
        diff=diff_snapshots(revs[from_revision].snapshot, revs[to_revision].snapshot),
    )
