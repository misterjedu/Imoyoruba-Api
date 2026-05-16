from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

TranslationStatus = Literal[
    "DRAFT",
    "MACHINE_TRANSLATED",
    "COMMUNITY_REVIEWED",
    "CANONICAL",
    "DISPUTED",
]

ModerationAction = Literal["request_revision", "reject"]


class EntryModerationRequest(BaseModel):
    action: ModerationAction
    comment: Optional[str] = None

    @model_validator(mode="after")
    def comment_required_for_revision(self) -> "EntryModerationRequest":
        if self.action == "request_revision":
            if not (self.comment or "").strip():
                raise ValueError("comment is required for request_revision")
        return self


class EntryCommentCreateRequest(BaseModel):
    body: str

    @field_validator("body")
    @classmethod
    def body_must_not_be_blank(cls, value: str) -> str:
        body = value.strip()
        if not body:
            raise ValueError("comment body is required")
        return body


class EntryCommentItem(BaseModel):
    id: UUID
    body: str
    created_at: str
    author_id: UUID
    author_name: Optional[str] = None


class EntryCommentListResponse(BaseModel):
    items: list[EntryCommentItem]
    total: int
    limit: int
    offset: int


class MeaningPlain(BaseModel):
    format: Literal["plain"] = "plain"
    paragraphs: list[str] = Field(default_factory=list)


class TranslationBodyV1(BaseModel):
    ipa: Optional[str] = None
    meaning: Optional[MeaningPlain] = None
    submission_note: Optional[str] = None
    tag_slugs: list[str] = Field(default_factory=list)


class UsageExampleIn(BaseModel):
    sentence: str
    context: str = ""
    sort_order: int = 0


class VariantIn(BaseModel):
    dialect_slug: str
    text: str
    nuance: str = ""
    sort_order: int = 0


class SourceIn(BaseModel):
    source_type: Literal["book", "oral", "web", "other"]
    citation: str
    sort_order: int = 0


class TranslationIn(BaseModel):
    locale: str
    headline: str
    body: TranslationBodyV1 = Field(default_factory=TranslationBodyV1)
    status: TranslationStatus = "DRAFT"
    examples: list[UsageExampleIn] = Field(default_factory=list)
    variants: list[VariantIn] = Field(default_factory=list)


class EntryCreateRequest(BaseModel):
    domain: str = "owe"
    entry_type: str = "proverb"
    slug: Optional[str] = None
    primary_dialect: str = "standard"
    category_slugs: list[str] = Field(default_factory=list)
    tag_slugs: list[str] = Field(default_factory=list)
    translations: list[TranslationIn]
    sources: list[SourceIn] = Field(default_factory=list)
    related_slugs: list[str] = Field(default_factory=list)


class EntryUpdateRequest(BaseModel):
    slug: Optional[str] = None
    primary_dialect: Optional[str] = None
    category_slugs: Optional[list[str]] = None
    tag_slugs: Optional[list[str]] = None
    translations: Optional[list[TranslationIn]] = None
    sources: Optional[list[SourceIn]] = None
    related_slugs: Optional[list[str]] = None


class UsageExampleOut(BaseModel):
    sentence: str
    context: str


class VariantOut(BaseModel):
    dialect_slug: str
    text: str
    nuance: str


class ContributorOut(BaseModel):
    name: str
    title: Optional[str] = None
    seed: Optional[int] = None


class ResolvedTranslationOut(BaseModel):
    locale: str
    status: TranslationStatus
    headline: str
    body: dict[str, Any]
    is_fallback: bool


class EntryListItem(BaseModel):
    slug: str
    yoruba: str
    english: str
    category: str
    dialect: str
    has_audio: bool = False


class EntryListResponse(BaseModel):
    items: list[EntryListItem]
    total: int


class PendingEntryListItem(EntryListItem):
    created_by_user_id: Optional[str] = None
    updated_at: Optional[str] = None


class PendingEntryListResponse(BaseModel):
    items: list[PendingEntryListItem]
    total: int


class EntryDetailResponse(BaseModel):
    slug: str
    domain: str
    entry_type: str
    primary_dialect: str
    categories: list[str]
    tag_keys: list[str]
    has_audio: bool
    resolved: ResolvedTranslationOut
    subtitle: Optional[str] = None
    yo_headline: Optional[str] = None
    en_headline: Optional[str] = None
    meaning: list[str] = Field(default_factory=list)
    usage: list[UsageExampleOut] = Field(default_factory=list)
    variants: list[VariantOut] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    related_slugs: list[str] = Field(default_factory=list)
    contributors: list[ContributorOut] = Field(default_factory=list)
    contributor_overflow_more: Optional[int] = None
    last_edited_days_ago: Optional[int] = None
    last_edited_by: Optional[str] = None
    historical_photo_count: int = 0
    created_by_user_id: Optional[str] = None
    comment_count: int = 0


class RevisionSummary(BaseModel):
    revision_number: int
    locale: str
    change_summary: Optional[str] = None
    created_at: str
    created_by: Optional[UUID] = None


class RevisionDiffResponse(BaseModel):
    from_revision: int
    to_revision: int
    locale: str
    diff: list[dict[str, Any]]
