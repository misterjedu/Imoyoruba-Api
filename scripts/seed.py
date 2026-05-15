"""
Seed lookup tables and sample òwe entries.

Usage:
  docker compose up -d
  cp .env.example .env
  alembic upgrade head
  python -m scripts.seed
"""

import asyncio
import uuid

from sqlalchemy import select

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
from app.db.session import async_session_factory
from app.nlp import build_normalized_forms
from app.services.search_index import rebuild_entry_search_index

DOMAINS = ["owe", "alo", "itan", "sayensi", "ede", "eniyan"]
ENTRY_TYPES = ["proverb", "story", "figure", "science", "place", "concept"]
CATEGORIES = ["philosophy", "ethics", "perspective", "etiquette"]
DIALECTS = ["standard", "ijebu", "ekiti"]
TAGS = ["spirituality", "mortality", "commerce"]
SOURCE_TYPES = ["book", "oral", "web", "other"]

SAMPLES = [
    {
        "slug": "aye-loja-orun-nile",
        "yoruba": "Ayé l'ọjà, ọ̀run n'ílé.",
        "english": "The world is a marketplace; heaven is home.",
        "category": "philosophy",
        "dialect": "standard",
        "has_audio": True,
        "status": "CANONICAL",
    },
    {
        "slug": "akii-fi-ete-sile",
        "yoruba": "A kì í fi ẹ̀tẹ̀ sílẹ̀ pa lapa-lapa.",
        "english": "One does not leave leprosy unattended to treat a minor skin rash.",
        "category": "philosophy",
        "dialect": "standard",
        "has_audio": True,
        "status": "CANONICAL",
    },
    {
        "slug": "ija-lo-de",
        "yoruba": "Ìjà ló dé l'órin d'òwe.",
        "english": "It is when a fight arises that a song becomes a proverb.",
        "category": "ethics",
        "dialect": "ijebu",
        "has_audio": False,
        "status": "CANONICAL",
    },
    {
        "slug": "ile-oba",
        "yoruba": "Ilé ọba t'ó jóná, ẹwà l'ó bù kún un.",
        "english": "When a king's palace burns down, it only adds to its eventual beauty.",
        "category": "perspective",
        "dialect": "standard",
        "has_audio": True,
        "status": "CANONICAL",
    },
    {
        "slug": "agba-osika",
        "yoruba": "Àgbà kì í kí ọ̀rọ̀ níwájú ọmọdé.",
        "english": "An elder does not speak plainly in front of a child (some matters need discretion).",
        "category": "etiquette",
        "dialect": "ekiti",
        "has_audio": False,
        "status": "CANONICAL",
    },
    {
        "slug": "owo-enu",
        "yoruba": "Ohun tí a bá ń wí fún adìẹ là ń wí fún ọlọ́gbọ́n; ohun tí a bá ń wí fún ọlọ́gbọ́n ni a ti ń wí fún ara wa.",
        "english": "What we say to the fool, we say to the wise; what we say to the wise, we say to ourselves.",
        "category": "philosophy",
        "dialect": "standard",
        "has_audio": True,
        "status": "CANONICAL",
    },
    {
        "slug": "bi-ile",
        "yoruba": "Bí ile bá t'ọ́jọ́, tí olórí ilé kò bá padà wá, a máa dá ilé dúró de tí olórí ilé padà wá.",
        "english": "If the house burns and the head of the house does not return, the house waits until they do.",
        "category": "perspective",
        "dialect": "ijebu",
        "has_audio": False,
        "status": "CANONICAL",
    },
    {
        "slug": "omo-ni-ngba",
        "yoruba": "Ọmọ tí a kò kọ́ ní ń gbàgbé ọ̀rọ̀ tí a kọ́ fún un.",
        "english": "The child you do not train is the one who forgets the counsel you gave.",
        "category": "ethics",
        "dialect": "standard",
        "has_audio": True,
        "status": "CANONICAL",
    },
    {
        "slug": "aso-bi-ago",
        "yoruba": "Aṣọ bí àgọ, kì í ṣe àgọ.",
        "english": "A cloth like a tent is not a tent (appearances can mislead).",
        "category": "perspective",
        "dialect": "ekiti",
        "has_audio": False,
        "status": "CANONICAL",
    },
    {
        "slug": "eni-ti-o-ba",
        "yoruba": "Ẹni tí ó bá ń ṣe ọ̀dodo, Ọlọ́run á máa bá a ṣe.",
        "english": "Whoever acts justly, God acts with them.",
        "category": "ethics",
        "dialect": "standard",
        "has_audio": False,
        "status": "CANONICAL",
    },
    {
        "slug": "owe-kii-pe",
        "yoruba": "Òwe kì í pe láìní ọ̀rọ̀.",
        "english": "A proverb does not arrive without reason (there is always a context).",
        "category": "philosophy",
        "dialect": "ijebu",
        "has_audio": True,
        "status": "CANONICAL",
    },
    {
        "slug": "aso-ile",
        "yoruba": "Aṣọ ilé kì í jẹ kí a mọ ohun tí a ń ṣe ní ìta.",
        "english": "House clothes do not let one know what is being done outside (privacy of the home).",
        "category": "etiquette",
        "dialect": "standard",
        "has_audio": False,
        "status": "CANONICAL",
    },
    {
        "slug": "ogbon-odun",
        "yoruba": "Ọgbọ́n ọdún, òye ọsán.",
        "english": "The wisdom of years, the understanding of moments.",
        "category": "philosophy",
        "dialect": "ekiti",
        "has_audio": True,
        "status": "CANONICAL",
    },
]

DETAIL_AYE = {
    "ipa": "/ā-jé lɔ-dʒà ɔ-rũ nĩ-lé/",
    "meaning_en": [
        "This proverb maps everyday life onto a moral geography: the bustling, competitive world is likened to a marketplace (ọjà), where people trade, negotiate, and encounter strangers. Heaven (ọ̀run) is home (ilé)—a place of return, rest, and ultimate belonging.",
        "It is often invoked when reflecting on mortality, exile, hospitality, or the limits of worldly ambition.",
    ],
    "meaning_yo": [
        "Òwe yìí ń fi àyíká ayé lábẹ́ àwọn àmì ìwà ọlọ́run: ayé tí a ń gbé lásán bí ọjà tí ènìyàn ń ṣe rírú.",
        "A máa ń gbé e lágbára nígbà tí ń jẹ́yọ̀ nípa ikú, ìrìn àjò, tàbí àlejò.",
    ],
    "related": ["ile-oba", "owo-enu"],
    "tags": ["spirituality", "mortality", "commerce"],
}


async def upsert_lookup(session, model, slugs: list[str]) -> dict[str, int]:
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
        domains = await upsert_lookup(session, Domain, DOMAINS)
        entry_types = await upsert_lookup(session, EntryType, ENTRY_TYPES)
        categories = await upsert_lookup(session, Category, CATEGORIES)
        dialects = await upsert_lookup(session, Dialect, DIALECTS)
        tags = await upsert_lookup(session, Tag, TAGS)
        source_types = await upsert_lookup(session, SourceType, SOURCE_TYPES)

        owe_domain = domains["owe"]
        proverb_type = entry_types["proverb"]

        for sample in SAMPLES:
            existing = await session.execute(
                select(Entry).where(Entry.domain_id == owe_domain, Entry.slug == sample["slug"])
            )
            if existing.scalar_one_or_none():
                continue

            entry = Entry(
                slug=sample["slug"],
                domain_id=owe_domain,
                entry_type_id=proverb_type,
                primary_dialect_id=dialects[sample["dialect"]],
            )
            session.add(entry)
            await session.flush()

            session.add(
                EntryCategory(entry_id=entry.id, category_id=categories[sample["category"]])
            )

            yo_body: dict = {}
            en_body: dict = {}
            if sample["slug"] == "aye-loja-orun-nile":
                yo_body = {
                    "ipa": DETAIL_AYE["ipa"],
                    "meaning": {"format": "plain", "paragraphs": DETAIL_AYE["meaning_yo"]},
                }
                en_body = {
                    "meaning": {"format": "plain", "paragraphs": DETAIL_AYE["meaning_en"]},
                }
                for tag_slug in DETAIL_AYE["tags"]:
                    session.add(EntryTag(entry_id=entry.id, tag_id=tags[tag_slug]))
            else:
                en_body = {
                    "meaning": {
                        "format": "plain",
                        "paragraphs": [sample["english"]],
                    }
                }
                yo_body = {
                    "meaning": {
                        "format": "plain",
                        "paragraphs": [sample["yoruba"]],
                    }
                }

            yo_t = EntryTranslation(
                entry_id=entry.id,
                locale="yo",
                status=sample["status"],
                headline=sample["yoruba"],
                body=yo_body,
            )
            en_t = EntryTranslation(
                entry_id=entry.id,
                locale="en",
                status=sample["status"],
                headline=sample["english"],
                body=en_body,
            )
            session.add(yo_t)
            session.add(en_t)

            if sample["slug"] == "aye-loja-orun-nile":
                session.add(
                    EntryUsageExample(
                        entry_id=entry.id,
                        locale="en",
                        sentence="“Nígbà tí ọjà bá le, a ó padà sílé.”",
                        context="Community elder addressing young traders",
                        sort_order=1,
                    )
                )
                for d_slug, text, nuance in [
                    ("ekiti", "Ayé l'ọjà, ọ̀run ilé.", "Shorter cadence."),
                    ("ijebu", "Ayé ọjà ni, ọ̀run nílé.", "Ìjẹ̀bú storytelling."),
                    ("standard", sample["yoruba"], "Literary form."),
                ]:
                    session.add(
                        EntryVariant(
                            entry_id=entry.id,
                            locale="yo",
                            dialect_id=dialects[d_slug],
                            text=text,
                            nuance=nuance,
                        )
                    )
                session.add(
                    EntrySource(
                        entry_id=entry.id,
                        source_type_id=source_types["book"],
                        citation="Owomoyela, Oyekan. Yoruba Proverbs. University of Nebraska Press, 2005.",
                    )
                )
                session.add(
                    EntryContributor(
                        entry_id=entry.id,
                        display_name="Dr. Kunle Ajayi",
                        title="Field linguist",
                        avatar_seed=2,
                    )
                )

            if sample["has_audio"]:
                session.add(
                    EntryAsset(
                        entry_id=entry.id,
                        kind="audio",
                        storage_path=f"seed/{sample['slug']}/placeholder.mp3",
                        mime_type="audio/mpeg",
                    )
                )

            for loc, headline, body in [("yo", sample["yoruba"], yo_body), ("en", sample["english"], en_body)]:
                await rebuild_entry_search_index(session, entry.id, loc, headline, body)

        # Relations (second pass — all slugs exist)
        aye_res = await session.execute(
            select(Entry).where(Entry.domain_id == owe_domain, Entry.slug == "aye-loja-orun-nile")
        )
        aye_entry = aye_res.scalar_one_or_none()
        if aye_entry:
            for rel_slug in DETAIL_AYE["related"]:
                rel_res = await session.execute(
                    select(Entry).where(Entry.domain_id == owe_domain, Entry.slug == rel_slug)
                )
                rel_entry = rel_res.scalar_one_or_none()
                if rel_entry:
                    session.add(
                        EntryRelation(from_entry_id=aye_entry.id, to_entry_id=rel_entry.id)
                    )

        await session.commit()
        print("Seed complete.")


if __name__ == "__main__":
    asyncio.run(seed())
