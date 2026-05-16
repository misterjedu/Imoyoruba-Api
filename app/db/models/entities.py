import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Domain(Base):
    __tablename__ = "domains"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class EntryType(Base):
    __tablename__ = "entry_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    domain_id: Mapped[Optional[int]] = mapped_column(ForeignKey("domains.id"), nullable=True)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class Dialect(Base):
    __tablename__ = "dialects"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class SourceType(Base):
    __tablename__ = "source_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(255))
    username: Mapped[Optional[str]] = mapped_column(String(32))
    bio: Mapped[Optional[str]] = mapped_column(Text)
    location: Mapped[Optional[str]] = mapped_column(String(255))
    avatar_url: Mapped[Optional[str]] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(32), default="contributor", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Entry(Base):
    __tablename__ = "entries"
    __table_args__ = (UniqueConstraint("domain_id", "slug", name="uq_entries_domain_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(128), nullable=False)
    domain_id: Mapped[int] = mapped_column(ForeignKey("domains.id"), nullable=False)
    entry_type_id: Mapped[int] = mapped_column(ForeignKey("entry_types.id"), nullable=False)
    primary_dialect_id: Mapped[Optional[int]] = mapped_column(ForeignKey("dialects.id"))
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    comment_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    domain: Mapped["Domain"] = relationship()
    entry_type: Mapped["EntryType"] = relationship()
    primary_dialect: Mapped[Optional["Dialect"]] = relationship()
    translations: Mapped[list["EntryTranslation"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    categories: Mapped[list["EntryCategory"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    variants: Mapped[list["EntryVariant"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    usage_examples: Mapped[list["EntryUsageExample"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan"
    )
    sources: Mapped[list["EntrySource"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    assets: Mapped[list["EntryAsset"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    tags: Mapped[list["EntryTag"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    relations_from: Mapped[list["EntryRelation"]] = relationship(
        back_populates="from_entry",
        foreign_keys="EntryRelation.from_entry_id",
        cascade="all, delete-orphan",
    )
    contributors: Mapped[list["EntryContributor"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan"
    )
    revisions: Mapped[list["EntryRevision"]] = relationship(back_populates="entry", cascade="all, delete-orphan")
    search_indexes: Mapped[list["EntrySearchIndex"]] = relationship(
        back_populates="entry", cascade="all, delete-orphan"
    )
    comments: Mapped[list["EntryComment"]] = relationship(back_populates="entry", cascade="all, delete-orphan")


class EntryTranslation(Base):
    __tablename__ = "entry_translations"
    __table_args__ = (UniqueConstraint("entry_id", "locale", name="uq_entry_translations_entry_locale"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    headline: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    body_schema_version: Mapped[int] = mapped_column(Integer, default=1)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    entry: Mapped["Entry"] = relationship(back_populates="translations")


class EntryVariant(Base):
    __tablename__ = "entry_variants"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    locale: Mapped[str] = mapped_column(String(8), default="yo")
    dialect_id: Mapped[int] = mapped_column(ForeignKey("dialects.id"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    nuance: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    entry: Mapped["Entry"] = relationship(back_populates="variants")
    dialect: Mapped["Dialect"] = relationship()


class EntryUsageExample(Base):
    __tablename__ = "entry_usage_examples"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    sentence: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    entry: Mapped["Entry"] = relationship(back_populates="usage_examples")


class EntrySource(Base):
    __tablename__ = "entry_sources"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    source_type_id: Mapped[int] = mapped_column(ForeignKey("source_types.id"), nullable=False)
    citation: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    entry: Mapped["Entry"] = relationship(back_populates="sources")
    source_type: Mapped["SourceType"] = relationship()


class EntryCategory(Base):
    __tablename__ = "entry_categories"
    __table_args__ = (UniqueConstraint("entry_id", "category_id", name="uq_entry_categories"),)

    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), primary_key=True)

    entry: Mapped["Entry"] = relationship(back_populates="categories")
    category: Mapped["Category"] = relationship()


class EntryTag(Base):
    __tablename__ = "entry_tags"
    __table_args__ = (UniqueConstraint("entry_id", "tag_id", name="uq_entry_tags"),)

    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id"), primary_key=True)

    entry: Mapped["Entry"] = relationship(back_populates="tags")
    tag: Mapped["Tag"] = relationship()


class EntryRelation(Base):
    __tablename__ = "entry_relations"
    __table_args__ = (
        UniqueConstraint("from_entry_id", "to_entry_id", "relation_type", name="uq_entry_relations"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    from_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    to_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    relation_type: Mapped[str] = mapped_column(String(32), default="related")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    from_entry: Mapped["Entry"] = relationship(back_populates="relations_from", foreign_keys=[from_entry_id])


class EntryAsset(Base):
    __tablename__ = "entry_assets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    locale: Mapped[Optional[str]] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[Optional[str]] = mapped_column(String(128))
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer)
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    entry: Mapped["Entry"] = relationship(back_populates="assets")


class EntryContributor(Base):
    __tablename__ = "entry_contributors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    profile_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id"))
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(255))
    avatar_seed: Mapped[Optional[int]] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    entry: Mapped["Entry"] = relationship(back_populates="contributors")


class EntryRevision(Base):
    __tablename__ = "entry_revisions"
    __table_args__ = (
        UniqueConstraint("entry_id", "locale", "revision_number", name="uq_entry_revisions"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    change_summary: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    entry: Mapped["Entry"] = relationship(back_populates="revisions")


class EntryComment(Base):
    __tablename__ = "entry_comments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profiles.id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    entry: Mapped["Entry"] = relationship(back_populates="comments")
    author: Mapped["Profile"] = relationship()


class EntrySearchIndex(Base):
    __tablename__ = "entry_search_index"
    __table_args__ = (UniqueConstraint("entry_id", "locale", name="uq_entry_search_index"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("entries.id"), nullable=False)
    locale: Mapped[str] = mapped_column(String(8), nullable=False)
    search_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    normalized_forms: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    tsv: Mapped[Optional[Any]] = mapped_column(TSVECTOR)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    entry: Mapped["Entry"] = relationship(back_populates="search_indexes")


Index("ix_entries_domain_deleted", Entry.domain_id, Entry.deleted_at)
Index("ix_entry_translations_status", EntryTranslation.status)
Index("ix_entry_comments_entry_created", EntryComment.entry_id, EntryComment.created_at)
