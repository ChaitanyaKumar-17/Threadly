"""SQLAlchemy ORM models for Threadly."""

from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    """Base declarative class for all Threadly ORM models."""


class Thread(Base):
    """Top-level isolated conversation/campaign thread."""

    __tablename__ = "threads"
    __table_args__ = (
        CheckConstraint("mode IN ('chat', 'series')", name="ck_threads_mode"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lg_thread_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    pinned: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    archived: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))

    # Per-thread style overrides (NULL = use global default)
    tone: Mapped[str | None] = mapped_column(Text, nullable=True)
    style_guide: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Series-only fields (NULL for chat threads)
    series_niche: Mapped[str | None] = mapped_column(Text, nullable=True)
    series_audience: Mapped[str | None] = mapped_column(Text, nullable=True)
    series_total_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    series_outline_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Per-thread memory
    conversation_summary: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''")
    )
    posts_summary: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=text("''")
    )

    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utcnow_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utcnow_iso, onupdate=utcnow_iso
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="thread", cascade="all, delete-orphan", passive_deletes=True
    )
    posts: Mapped[list["Post"]] = relationship(
        back_populates="thread", cascade="all, delete-orphan", passive_deletes=True
    )
    images: Mapped[list["Image"]] = relationship(
        back_populates="thread", cascade="all, delete-orphan", passive_deletes=True
    )


class Message(Base):
    """Chat turn inside a thread."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thread_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("threads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    post_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("posts.id", ondelete="SET NULL"), nullable=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    meta_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utcnow_iso)

    thread: Mapped["Thread"] = relationship(back_populates="messages")
    post: Mapped["Post | None"] = relationship(back_populates="messages")


class Post(Base):
    """LinkedIn post produced inside a thread."""

    __tablename__ = "posts"
    __table_args__ = (
        Index(
            "uq_post_day",
            "thread_id",
            "day_number",
            unique=True,
            sqlite_where=text("day_number IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thread_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("threads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    day_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    topic: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="drafting", server_default=text("'drafting'")
    )
    final_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    linkedin_urn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utcnow_iso)
    updated_at: Mapped[str] = mapped_column(
        String(64), nullable=False, default=utcnow_iso, onupdate=utcnow_iso
    )

    thread: Mapped["Thread"] = relationship(back_populates="posts")
    messages: Mapped[list["Message"]] = relationship(back_populates="post")
    drafts: Mapped[list["Draft"]] = relationship(
        back_populates="post", cascade="all, delete-orphan", passive_deletes=True
    )
    images: Mapped[list["Image"]] = relationship(back_populates="post")


class Draft(Base):
    """Versioned draft text for a post."""

    __tablename__ = "drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    post_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    origin: Mapped[str] = mapped_column(String(32), nullable=False)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utcnow_iso)

    post: Mapped["Post"] = relationship(back_populates="drafts")


class Image(Base):
    """User-uploaded image attached to a thread or post."""

    __tablename__ = "images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    thread_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("threads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    post_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("posts.id", ondelete="SET NULL"), nullable=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    alt_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    linkedin_image_urn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False, default=utcnow_iso)

    thread: Mapped["Thread"] = relationship(back_populates="images")
    post: Mapped["Post | None"] = relationship(back_populates="images")


class LinkedInAuth(Base):
    """Global single-row LinkedIn OAuth credentials (encrypted at rest)."""

    __tablename__ = "linkedin_auth"
    __table_args__ = (CheckConstraint("id = 1", name="ck_linkedin_auth_singleton"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_urn: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    access_token_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    refresh_token_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    expires_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scopes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[str | None] = mapped_column(String(64), nullable=True)


class Setting(Base):
    """Global key-value configuration settings."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
