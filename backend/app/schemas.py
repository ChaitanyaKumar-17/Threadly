"""Pydantic v2 request and response schemas."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ThreadMode = Literal["chat", "series"]
ResumeAction = Literal["approve", "save_only", "regenerate", "re_research", "update", "reject"]


class ThreadCreate(BaseModel):
    """Payload to create a Quick-post or Series thread."""

    mode: ThreadMode = "chat"
    title: str | None = Field(default=None, max_length=255)
    tone: str | None = None
    style_guide: str | None = None
    series_niche: str | None = None
    series_audience: str | None = None
    series_total_days: int | None = Field(default=None, ge=1, le=365)

    @model_validator(mode="after")
    def validate_series_defaults(self) -> "ThreadCreate":
        """Apply sensible defaults based on thread mode."""
        if self.mode == "series" and self.series_total_days is None:
            self.series_total_days = 100
        if self.mode == "chat":
            self.series_niche = None
            self.series_audience = None
            self.series_total_days = None
        return self


class ThreadUpdate(BaseModel):
    """Payload to update thread metadata or overrides."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    pinned: bool | None = None
    archived: bool | None = None
    tone: str | None = None
    style_guide: str | None = None
    series_niche: str | None = None
    series_audience: str | None = None
    series_total_days: int | None = Field(default=None, ge=1, le=365)
    series_outline_json: str | None = None


class ThreadOut(BaseModel):
    """Serialized thread returned to the UI."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    lg_thread_id: str
    title: str
    mode: ThreadMode
    pinned: bool
    archived: bool
    tone: str | None = None
    style_guide: str | None = None
    series_niche: str | None = None
    series_audience: str | None = None
    series_total_days: int | None = None
    series_outline_json: str | None = None
    conversation_summary: str = ""
    posts_summary: str = ""
    created_at: str
    updated_at: str
    has_pending_review: bool = False
    current_day: int | None = None
    posts_count: int = 0


class SettingsOut(BaseModel):
    """Global application settings returned by GET /api/settings."""

    dry_run: bool
    llm_provider: str
    llm_model: str
    llm_fast_model: str
    default_tone: str
    default_style_guide: str
    default_hashtags: str
    emoji_policy: str
    series_marker_format: str
    groq_configured: bool
    tavily_configured: bool
    linkedin_configured: bool


class SettingsUpdate(BaseModel):
    """Mutable global settings via PUT /api/settings."""

    dry_run: bool | None = None
    llm_model: str | None = None
    llm_fast_model: str | None = None
    default_tone: str | None = None
    default_style_guide: str | None = None
    default_hashtags: str | None = None
    emoji_policy: str | None = None
    series_marker_format: str | None = None


class MessageCreate(BaseModel):
    """User message sent to a thread."""

    content: str = Field(min_length=1)


class MessageOut(BaseModel):
    """Serialized message returned to the UI."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    thread_id: int
    post_id: int | None = None
    role: str
    content: str
    meta_json: str | None = None
    created_at: str


class ResumeDecision(BaseModel):
    """Human review decision sent to POST /api/threads/{id}/resume."""

    action: ResumeAction
    text: str | None = None
    feedback: str | None = None
    selected_text: str | None = None
    image_ids: list[int] | None = None
    confirm_publish: bool = False


class DraftOut(BaseModel):
    """Serialized post draft version."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    post_id: int
    version: int
    text: str
    origin: str
    feedback: str | None = None
    created_at: str


class ImageOut(BaseModel):
    """Serialized uploaded image attached to a thread or post."""

    id: int
    thread_id: int
    post_id: int | None = None
    filename: str
    mime_type: str
    size_bytes: int
    alt_text: str | None = None
    position: int = 0
    linkedin_image_urn: str | None = None
    url: str
    created_at: str


class ImageUpdate(BaseModel):
    """Update image alt text or position."""

    alt_text: str | None = None
    position: int | None = Field(default=None, ge=0)


class ImageReorderRequest(BaseModel):
    """Reorder images belonging to a post."""

    image_ids: list[int]


class PostOut(BaseModel):
    """Serialized LinkedIn post with drafts, sources, and images."""

    id: int
    thread_id: int
    day_number: int | None = None
    topic: str | None = None
    status: str
    final_text: str | None = None
    summary: str | None = None
    sources: list[dict[str, Any]] = []
    linkedin_urn: str | None = None
    linkedin_url: str | None = None
    published_at: str | None = None
    created_at: str
    updated_at: str
    drafts: list[DraftOut] = []
    images: list[ImageOut] = []


class PostUpdate(BaseModel):
    """Update post topic or manual draft edit."""

    topic: str | None = None
    final_text: str | None = None


class PostPublishRequest(BaseModel):
    """Explicit confirmation payload to publish an approved post."""

    confirm_publish: bool = False


class PostPublishOut(BaseModel):
    """Response from POST /api/posts/{id}/publish."""

    post: PostOut
    dry_run: bool
    message: str


class ThreadStateOut(BaseModel):
    """Current HITL interrupt and active post state for a thread."""

    thread_id: int
    lg_thread_id: str
    has_pending_interrupt: bool
    interrupt_payload: dict[str, Any] | None = None
    current_post: PostOut | None = None


class OutlineItem(BaseModel):
    """Single day entry in a series outline."""

    day: int = Field(ge=1)
    topic: str = Field(min_length=1, max_length=255)
    angle: str = ""


class OutlineUpdate(BaseModel):
    """User-edited series outline payload."""

    items: list[OutlineItem]


class ConvertToSeriesRequest(BaseModel):
    """Payload to convert a Quick-post thread into a Series thread."""

    series_niche: str = Field(min_length=1, max_length=255)
    series_audience: str | None = None
    series_total_days: int = Field(default=100, ge=1, le=365)
    tone: str | None = None


class LinkedInStatusOut(BaseModel):
    """Sanitized LinkedIn OAuth connection status (never includes tokens)."""

    connected: bool
    name: str | None = None
    person_urn: str | None = None
    expires_at: str | None = None
    days_until_expiry: int | None = None
    expiring_soon: bool = False
    scopes: str | None = None


class SearchResultOut(BaseModel):
    """Display-only search result from FTS5."""

    thread_id: int
    thread_title: str
    thread_mode: ThreadMode
    kind: str
    ref_id: int
    snippet: str




