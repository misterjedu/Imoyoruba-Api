from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_profile,
    get_db,
    get_optional_user,
    require_moderator,
    require_user,
)
from app.db.models import Entry, EntryRevision, Profile
from app.schemas.entries import (
    EntryCommentCreateRequest,
    EntryCommentItem,
    EntryCommentListResponse,
    EntryCreateRequest,
    EntryDetailResponse,
    EntryListResponse,
    EntryModerationRequest,
    EntryUpdateRequest,
    PendingEntryListResponse,
    RevisionDiffResponse,
    RevisionSummary,
)
from app.security.permissions import ENTRIES_APPROVE, role_has_capability
from app.services.entries import (
    approve_entry as approve_entry_service,
    create_entry,
    create_entry_comment,
    delete_entry_comment,
    delete_entry,
    get_entry_detail,
    list_entry_comments,
    list_entries,
    list_pending_review_entries,
    request_revision_from_moderator,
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


@router.get("/pending", response_model=PendingEntryListResponse)
async def list_pending_domain_entries(
    domain_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[Profile, Depends(require_moderator)],
) -> PendingEntryListResponse:
    return await list_pending_review_entries(session, domain_slug)


@router.post("/{entry_slug}/approve", response_model=EntryDetailResponse)
async def approve_domain_entry(
    domain_slug: str,
    entry_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    profile: Annotated[Profile, Depends(require_moderator)],
) -> EntryDetailResponse:
    return await approve_entry_service(session, domain_slug, entry_slug, profile.id)


@router.post(
    "/{entry_slug}/moderate",
    response_model=None,
)
async def moderate_domain_entry(
    domain_slug: str,
    entry_slug: str,
    body: EntryModerationRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    profile: Annotated[Profile, Depends(require_moderator)],
):
    if body.action == "reject":
        await delete_entry(session, domain_slug, entry_slug, profile.id, profile.role)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return await request_revision_from_moderator(
        session, domain_slug, entry_slug, profile.id, body.comment or ""
    )


@router.get("/{entry_slug}", response_model=EntryDetailResponse)
async def get_entry(
    domain_slug: str,
    entry_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    locale: str = "yo",
    public: bool = True,
    viewer_id: Annotated[Optional[UUID], Depends(get_optional_user)] = None,
) -> EntryDetailResponse:
    if not public:
        if viewer_id is None:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required when public=false",
            )
        prof = await session.get(Profile, viewer_id)
        role = prof.role if prof else "contributor"
        if not role_has_capability(role, ENTRIES_APPROVE):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail="Moderator access required when public=false",
            )
    viewer_role: Optional[str] = None
    if viewer_id is not None:
        prof = await session.get(Profile, viewer_id)
        viewer_role = prof.role if prof else None
    return await get_entry_detail(
        session,
        domain_slug,
        entry_slug,
        locale,
        public_only=public,
        viewer_id=viewer_id,
        viewer_role=viewer_role,
    )


@router.get("/{entry_slug}/comments", response_model=EntryCommentListResponse)
async def list_comments(
    domain_slug: str,
    entry_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=20),
    offset: int = Query(default=0, ge=0),
) -> EntryCommentListResponse:
    return await list_entry_comments(
        session,
        domain_slug,
        entry_slug,
        limit=limit,
        offset=offset,
    )


@router.post("/{entry_slug}/comments", response_model=EntryCommentItem, status_code=201)
async def post_comment(
    domain_slug: str,
    entry_slug: str,
    payload: EntryCommentCreateRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[UUID, Depends(require_user)],
) -> EntryCommentItem:
    return await create_entry_comment(
        session,
        domain_slug,
        entry_slug,
        body=payload.body,
        user_id=user_id,
    )


@router.delete("/{entry_slug}/comments/{comment_id}", status_code=204)
async def remove_comment(
    domain_slug: str,
    entry_slug: str,
    comment_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db)],
    profile: Annotated[Profile, Depends(get_current_profile)],
) -> None:
    await delete_entry_comment(
        session,
        domain_slug,
        entry_slug,
        comment_id,
        actor_id=profile.id,
        actor_role=profile.role,
    )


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


@router.delete("/{entry_slug}", status_code=204)
async def remove_entry(
    domain_slug: str,
    entry_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    profile: Annotated[Profile, Depends(get_current_profile)],
) -> None:
    await delete_entry(session, domain_slug, entry_slug, profile.id, profile.role)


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
