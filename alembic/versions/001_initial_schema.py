"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-05-15

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "domains",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
    )
    op.create_table(
        "entry_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("domain_id", sa.Integer(), sa.ForeignKey("domains.id"), nullable=True),
    )
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
    )
    op.create_table(
        "dialects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
    )
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
    )
    op.create_table(
        "source_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(32), nullable=False, unique=True),
    )
    op.create_table(
        "profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("display_name", sa.String(255)),
        sa.Column("avatar_url", sa.Text()),
        sa.Column("role", sa.String(32), nullable=False, server_default="contributor"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("domain_id", sa.Integer(), sa.ForeignKey("domains.id"), nullable=False),
        sa.Column("entry_type_id", sa.Integer(), sa.ForeignKey("entry_types.id"), nullable=False),
        sa.Column("primary_dialect_id", sa.Integer(), sa.ForeignKey("dialects.id")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("profiles.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("domain_id", "slug", name="uq_entries_domain_slug"),
    )
    op.create_index("ix_entries_domain_deleted", "entries", ["domain_id", "deleted_at"])

    op.create_table(
        "entry_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("locale", sa.String(8), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="DRAFT"),
        sa.Column("headline", sa.Text(), nullable=False, server_default=""),
        sa.Column("body", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("body_schema_version", sa.Integer(), server_default="1"),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("profiles.id")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("entry_id", "locale", name="uq_entry_translations_entry_locale"),
    )
    op.create_index("ix_entry_translations_status", "entry_translations", ["status"])

    op.create_table(
        "entry_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("locale", sa.String(8), server_default="yo"),
        sa.Column("dialect_id", sa.Integer(), sa.ForeignKey("dialects.id"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("nuance", sa.Text(), server_default=""),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
    )
    op.create_table(
        "entry_usage_examples",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("locale", sa.String(8), nullable=False),
        sa.Column("sentence", sa.Text(), nullable=False),
        sa.Column("context", sa.Text(), server_default=""),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
    )
    op.create_table(
        "entry_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("source_type_id", sa.Integer(), sa.ForeignKey("source_types.id"), nullable=False),
        sa.Column("citation", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
    )
    op.create_table(
        "entry_categories",
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), primary_key=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("categories.id"), primary_key=True),
    )
    op.create_table(
        "entry_tags",
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), primary_key=True),
        sa.Column("tag_id", sa.Integer(), sa.ForeignKey("tags.id"), primary_key=True),
    )
    op.create_table(
        "entry_relations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("from_entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("to_entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("relation_type", sa.String(32), server_default="related"),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
        sa.UniqueConstraint("from_entry_id", "to_entry_id", "relation_type", name="uq_entry_relations"),
    )
    op.create_table(
        "entry_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("locale", sa.String(8)),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(128)),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("metadata", postgresql.JSONB(), server_default="{}"),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
    )
    op.create_table(
        "entry_contributors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("profiles.id")),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("title", sa.String(255)),
        sa.Column("avatar_seed", sa.Integer()),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
    )
    op.create_table(
        "entry_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("locale", sa.String(8), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("change_summary", sa.Text()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("profiles.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("entry_id", "locale", "revision_number", name="uq_entry_revisions"),
    )
    op.create_table(
        "entry_search_index",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entry_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("entries.id"), nullable=False),
        sa.Column("locale", sa.String(8), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("normalized_forms", postgresql.ARRAY(sa.Text()), server_default="{}"),
        sa.Column("tsv", postgresql.TSVECTOR()),
        sa.Column("indexed_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("entry_id", "locale", name="uq_entry_search_index"),
    )


def downgrade() -> None:
    op.drop_table("entry_search_index")
    op.drop_table("entry_revisions")
    op.drop_table("entry_contributors")
    op.drop_table("entry_assets")
    op.drop_table("entry_relations")
    op.drop_table("entry_tags")
    op.drop_table("entry_categories")
    op.drop_table("entry_sources")
    op.drop_table("entry_usage_examples")
    op.drop_table("entry_variants")
    op.drop_table("entry_translations")
    op.drop_table("entries")
    op.drop_table("profiles")
    op.drop_table("source_types")
    op.drop_table("tags")
    op.drop_table("dialects")
    op.drop_table("categories")
    op.drop_table("entry_types")
    op.drop_table("domains")
