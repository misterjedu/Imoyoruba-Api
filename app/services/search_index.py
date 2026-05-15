from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EntrySearchIndex, EntryTranslation
from app.nlp import build_normalized_forms, fold_for_search


async def rebuild_entry_search_index(
    session: AsyncSession,
    entry_id,
    locale: str,
    headline: str,
    body: dict,
) -> EntrySearchIndex:
    meaning_text = ""
    meaning = body.get("meaning")
    if isinstance(meaning, dict) and meaning.get("format") == "plain":
        meaning_text = " ".join(meaning.get("paragraphs") or [])

    search_text = " ".join(filter(None, [headline, meaning_text, body.get("ipa", "")]))
    normalized = build_normalized_forms(headline, meaning_text)

    result = await session.execute(
        select(EntrySearchIndex).where(
            EntrySearchIndex.entry_id == entry_id,
            EntrySearchIndex.locale == locale,
        )
    )
    row = result.scalar_one_or_none()
    if row is None:
        row = EntrySearchIndex(entry_id=entry_id, locale=locale)
        session.add(row)

    row.search_text = search_text
    row.normalized_forms = normalized
    await session.flush()
    return row


def query_matches_normalized(query: str, forms: list[str]) -> bool:
    q = fold_for_search(query)
    if not q:
        return False
    folded_forms = {fold_for_search(f) for f in forms}
    if q in folded_forms:
        return True
    return any(q in f or f in q for f in folded_forms if len(f) >= 2)
