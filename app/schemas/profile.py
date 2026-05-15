from datetime import datetime

from pydantic import BaseModel, Field


class MeProfileResponse(BaseModel):
    user_id: str
    display_name: str | None
    username: str | None
    bio: str | None
    location: str | None
    avatar_url: str | None
    role: str
    created_at: datetime


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=255)
    username: str | None = None


class ProfileStats(BaseModel):
    edits: int
    entries: int
    categories: int


class ProfileDashboardActivity(BaseModel):
    id: str
    kind: str
    title: str
    excerpt: str
    occurred_at: datetime
    days_ago: int


class ProfileDashboardEntry(BaseModel):
    slug: str
    category_slug: str
    title: str
    occurred_at: datetime


class FocusArea(BaseModel):
    category_slug: str
    percent: int


class RecognitionBadge(BaseModel):
    id: str
    title_key: str
    icon: str


class ProfileDashboardResponse(BaseModel):
    stats: ProfileStats
    activity: list[ProfileDashboardActivity]
    entries_created: list[ProfileDashboardEntry]
    focus_areas: list[FocusArea]
    recognition: list[RecognitionBadge]
