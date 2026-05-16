import re
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    Category,
    Domain,
    Entry,
    EntryCategory,
    EntryRevision,
    Profile,
)
from app.schemas.profile import (
    FocusArea,
    MeProfileResponse,
    ProfileDashboardActivity,
    ProfileDashboardEntry,
    ProfileDashboardResponse,
    ProfileStats,
    ProfileUpdateRequest,
    RecognitionBadge,
)

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_]{2,31}$")

ACTIVITY_LIMIT = 40
MERGED_ACTIVITY_SHOW = 20
ENTRIES_GRID_LIMIT = 20
FOCUS_TOP_N = 5


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def days_since(dt: datetime) -> int:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    delta = utc_now() - dt
    return max(0, delta.days)


def profile_to_me(p: Profile) -> MeProfileResponse:
    return MeProfileResponse(
        user_id=str(p.id),
        display_name=p.display_name,
        username=p.username,
        bio=p.bio,
        location=p.location,
        avatar_url=p.avatar_url,
        role=p.role,
        created_at=p.created_at,
    )


def normalize_username_input(raw: str | None) -> str | None:
    """
    Return None to clear; otherwise lowercase handle matching USERNAME_RE.
    """
    if raw is None:
        return None
    s = raw.strip().lower()
    if not s:
        return None
    if not USERNAME_RE.fullmatch(s):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=(
                "Username must be 3–32 characters: start with a letter or number, "
                "then letters, numbers, or underscores."
            ),
        )
    return s


def _yo_headline(entry: Entry) -> str:
    yo = next((t for t in entry.translations if t.locale == "yo"), None)
    if yo and yo.headline.strip():
        return yo.headline.strip()
    for t in entry.translations:
        if t.headline.strip():
            return t.headline.strip()
    return entry.slug.replace("-", " ").title()


def _primary_category_slug(entry: Entry) -> str:
    if not entry.categories:
        return "language"
    slug = sorted(ec.category.slug for ec in entry.categories)[0]
    return slug


def _build_recognition(stats: ProfileStats) -> list[RecognitionBadge]:
    badges: list[RecognitionBadge] = []
    if stats.entries >= 1:
        badges.append(
            RecognitionBadge(id="m_first_entry", title_key="milestone_first_entry", icon="dialect")
        )
    if stats.edits >= 5:
        badges.append(
            RecognitionBadge(id="m_active_editor", title_key="milestone_active_editor", icon="language")
        )
    if stats.categories >= 3:
        badges.append(
            RecognitionBadge(
                id="m_category_explorer", title_key="milestone_category_explorer", icon="proverb"
            )
        )
    if stats.entries >= 5:
        badges.append(
            RecognitionBadge(id="m_prolific", title_key="milestone_prolific", icon="history")
        )
    return badges


def _revision_activity_key(revision: EntryRevision) -> tuple[UUID, datetime, str]:
    return (
        revision.entry_id,
        revision.created_at,
        (revision.change_summary or "").strip(),
    )


def _is_initial_entry_revision(revision: EntryRevision) -> bool:
    entry = revision.entry
    return (
        entry is not None
        and entry.created_by == revision.created_by
        and entry.created_at == revision.created_at
    )


async def patch_me_profile(
    session: AsyncSession,
    user_id: UUID,
    body: ProfileUpdateRequest,
) -> Profile:
    profile = await session.get(Profile, user_id)
    if not profile:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Profile not found")

    data = body.model_dump(exclude_unset=True)

    if "display_name" in data:
        dn = data["display_name"]
        if dn is None:
            profile.display_name = None
        else:
            stripped = dn.strip()
            profile.display_name = stripped or None

    if "username" in data:
        new_username = normalize_username_input(data["username"])
        if new_username != profile.username:
            if new_username is not None:
                clash = await session.execute(
                    select(Profile.id).where(Profile.username == new_username, Profile.id != user_id)
                )
                if clash.scalar_one_or_none():
                    raise HTTPException(
                        status.HTTP_409_CONFLICT,
                        detail="That username is already taken.",
                    )
            profile.username = new_username

    await session.flush()
    return profile


async def get_profile_dashboard(
    session: AsyncSession,
    user_id: UUID,
    domain_slug: str,
) -> ProfileDashboardResponse:
    did = (
        await session.execute(select(Domain.id).where(Domain.slug == domain_slug))
    ).scalar_one_or_none()
    if did is None:
        return ProfileDashboardResponse(
            stats=ProfileStats(edits=0, entries=0, categories=0),
            activity=[],
            entries_created=[],
            focus_areas=[],
            recognition=[],
        )

    entries_count = (
        await session.execute(
            select(func.count())
            .select_from(Entry)
            .join(Domain, Entry.domain_id == Domain.id)
            .where(
                Domain.slug == domain_slug,
                Entry.created_by == user_id,
                Entry.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    entries_count = int(entries_count or 0)

    edits_count = (
        await session.execute(
            select(func.count())
            .select_from(EntryRevision)
            .join(Entry, EntryRevision.entry_id == Entry.id)
            .join(Domain, Entry.domain_id == Domain.id)
            .where(
                Domain.slug == domain_slug,
                Entry.deleted_at.is_(None),
                EntryRevision.created_by == user_id,
            )
        )
    ).scalar_one()
    edits_count = int(edits_count or 0)

    cat_count = (
        await session.execute(
            select(func.count(distinct(EntryCategory.category_id)))
            .select_from(EntryCategory)
            .join(Entry, EntryCategory.entry_id == Entry.id)
            .join(Domain, Entry.domain_id == Domain.id)
            .where(
                Domain.slug == domain_slug,
                Entry.created_by == user_id,
                Entry.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    cat_count = int(cat_count or 0)

    stats = ProfileStats(edits=edits_count, entries=entries_count, categories=cat_count)

    # Recent created entries (for activity + grid)
    created_res = await session.execute(
        select(Entry)
        .join(Domain, Entry.domain_id == Domain.id)
        .where(
            Domain.slug == domain_slug,
            Entry.created_by == user_id,
            Entry.deleted_at.is_(None),
        )
        .options(
            selectinload(Entry.categories).selectinload(EntryCategory.category),
            selectinload(Entry.translations),
        )
        .order_by(Entry.created_at.desc())
        .limit(ENTRIES_GRID_LIMIT),
    )
    created_entries = list(created_res.scalars().unique().all())

    rev_res = await session.execute(
        select(EntryRevision)
        .join(Entry, EntryRevision.entry_id == Entry.id)
        .join(Domain, Entry.domain_id == Domain.id)
        .where(
            Domain.slug == domain_slug,
            Entry.deleted_at.is_(None),
            EntryRevision.created_by == user_id,
        )
        .options(
            selectinload(EntryRevision.entry).selectinload(Entry.translations),
            selectinload(EntryRevision.entry).selectinload(Entry.categories).selectinload(
                EntryCategory.category
            ),
        )
        .order_by(EntryRevision.created_at.desc())
        .limit(ACTIVITY_LIMIT),
    )
    revisions = list(rev_res.scalars().unique().all())

    activity_items: list[ProfileDashboardActivity] = []

    for e in created_entries[:ACTIVITY_LIMIT]:
        ts = e.created_at
        activity_items.append(
            ProfileDashboardActivity(
                id=f"e-{e.id}",
                kind="created_entry",
                title=_yo_headline(e),
                excerpt="",
                occurred_at=ts,
                days_ago=days_since(ts),
            )
        )

    seen_revision_activity: set[tuple[UUID, datetime, str]] = set()
    for r in revisions:
        if _is_initial_entry_revision(r):
            continue
        activity_key = _revision_activity_key(r)
        if activity_key in seen_revision_activity:
            continue
        seen_revision_activity.add(activity_key)
        ent = r.entry
        ts = r.created_at
        title = _yo_headline(ent)
        excerpt = (r.change_summary or "").strip()
        activity_items.append(
            ProfileDashboardActivity(
                id=f"r-{r.id}",
                kind="content_update",
                title=title,
                excerpt=excerpt,
                occurred_at=ts,
                days_ago=days_since(ts),
            )
        )

    activity_items.sort(key=lambda x: x.occurred_at, reverse=True)
    activity_items = activity_items[:MERGED_ACTIVITY_SHOW]

    grid = [
        ProfileDashboardEntry(
            slug=e.slug,
            category_slug=_primary_category_slug(e),
            title=_yo_headline(e),
            occurred_at=e.created_at,
        )
        for e in created_entries
    ]

    focus_areas: list[FocusArea] = []
    if entries_count > 0:
        cat_rows = (
            await session.execute(
                select(Category.slug, func.count(distinct(Entry.id)))
                .select_from(Entry)
                .join(Domain, Entry.domain_id == Domain.id)
                .join(EntryCategory, EntryCategory.entry_id == Entry.id)
                .join(Category, EntryCategory.category_id == Category.id)
                .where(
                    Domain.slug == domain_slug,
                    Entry.created_by == user_id,
                    Entry.deleted_at.is_(None),
                )
                .group_by(Category.slug)
                .order_by(func.count(distinct(Entry.id)).desc())
                .limit(FOCUS_TOP_N)
            )
        ).all()
        for slug, cnt in cat_rows:
            pct = min(100, round(100 * int(cnt) / entries_count)) if entries_count else 0
            focus_areas.append(FocusArea(category_slug=slug, percent=pct))

    return ProfileDashboardResponse(
        stats=stats,
        activity=activity_items,
        entries_created=grid,
        focus_areas=focus_areas,
        recognition=_build_recognition(stats),
    )
