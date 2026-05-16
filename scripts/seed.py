"""
Seed lookup tables (domains, entry types, categories, dialects, tags, source types).

Does not insert sample entries. Run after `alembic upgrade head`.

Existing databases that were seeded with sample proverbs in the past still
contain those rows until you remove them manually or reset the database.

Usage:
  docker compose up -d
  cp .env.example .env
  alembic upgrade head
  python -m scripts.seed
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Category,
    Dialect,
    Domain,
    EntryType,
    SourceType,
    Tag,
)
from app.db.session import async_session_factory

DOMAINS = ["owe", "alo", "itan", "sayensi", "ede", "eniyan"]
ENTRY_TYPES = ["proverb", "story", "figure", "science", "place", "concept"]
CATEGORIES = ["philosophy", "ethics", "perspective", "etiquette"]
DIALECTS = ["standard", "ijebu", "ekiti"]
TAGS = ["spirituality", "mortality", "commerce"]
SOURCE_TYPES = ["book", "oral", "web", "other"]


async def upsert_lookup(session: AsyncSession, model, slugs: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for i, slug in enumerate(slugs):
        result = await session.execute(select(model).where(model.slug == slug))
        row = result.scalar_one_or_none()
        if row is None:
            row = model(slug=slug, sort_order=i) if hasattr(model, "sort_order") else model(slug=slug)
            session.add(row)
            await session.flush()
        mapping[slug] = row.id
    return mapping


async def seed() -> None:
    async with async_session_factory() as session:
        await upsert_lookup(session, Domain, DOMAINS)
        await upsert_lookup(session, EntryType, ENTRY_TYPES)
        await upsert_lookup(session, Category, CATEGORIES)
        await upsert_lookup(session, Dialect, DIALECTS)
        await upsert_lookup(session, Tag, TAGS)
        await upsert_lookup(session, SourceType, SOURCE_TYPES)

        await session.commit()
        print("Seed complete.")


if __name__ == "__main__":
    asyncio.run(seed())
