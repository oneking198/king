"""Domain models describing structured content such as announcements, news and public opinion."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import Column, String, Text
from sqlalchemy.types import JSON
from sqlmodel import Field, SQLModel


class StructuredContent(SQLModel):
    """Base SQLModel describing shared fields for text-based records."""

    id: Optional[int] = Field(default=None, primary_key=True)
    source: str = Field(index=True, max_length=100, description="Normalized source identifier")
    source_id: str = Field(
        index=True,
        description="Unique identifier from the upstream source, used for deduplication",
        sa_column=Column(String(255), nullable=False),
    )
    source_url: Optional[str] = Field(
        default=None,
        index=True,
        description="Canonical URL of the item when available",
        sa_column=Column(String(1024)),
    )
    title: Optional[str] = Field(default=None, description="Headline or subject of the item")
    summary: Optional[str] = Field(default=None, description="Short abstract of the item")
    content: str = Field(sa_column=Column(Text), description="Full text content of the item")
    tags: List[str] = Field(
        default_factory=list,
        description="Normalized tags extracted from the content",
        sa_column=Column(JSON, nullable=False),
    )
    categories: List[str] = Field(
        default_factory=list,
        description="Optional taxonomy categories",
        sa_column=Column(JSON, nullable=False),
    )
    language: Optional[str] = Field(default=None, max_length=16, description="ISO language code")
    sentiment: Optional[float] = Field(
        default=None,
        description="Sentiment score in range [-1, 1] where positive numbers represent positive tone",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional structured metadata from the scraper",
        sa_column=Column(JSON, nullable=False),
    )
    published_at: datetime = Field(index=True, description="Publication timestamp as reported by the source")
    fetched_at: datetime = Field(
        default_factory=datetime.utcnow,
        index=True,
        description="Timestamp when the record was fetched into the pipeline",
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Record creation timestamp used for auditing",
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Record last update timestamp used for auditing",
    )

    @staticmethod
    def deduplication_fields() -> Sequence[str]:
        """Return tuple of field names used for deduplication strategies."""

        return ("source", "source_id")

    @classmethod
    def deduplication_key(cls, item: "StructuredContent") -> Tuple[Any, ...]:
        """Generate a deduplication key using the configured fields."""

        return tuple(getattr(item, field) for field in cls.deduplication_fields())


class Announcement(StructuredContent, table=True):
    """Formal announcement from an organization or agency."""

    __tablename__ = "announcements"

    organization: Optional[str] = Field(
        default=None,
        description="Publishing organization",
        max_length=255,
    )
    announcement_type: Optional[str] = Field(
        default=None,
        description="Type of announcement such as notice, policy, alert",
        max_length=100,
    )
    importance_level: Optional[str] = Field(
        default=None,
        description="Optional importance label extracted during enrichment",
        max_length=50,
    )


class NewsArticle(StructuredContent, table=True):
    """General news article scraped from public feeds."""

    __tablename__ = "news_articles"

    author: Optional[str] = Field(default=None, max_length=255, description="Author or reporter name")
    section: Optional[str] = Field(default=None, max_length=100, description="News section or desk")
    location: Optional[str] = Field(default=None, max_length=100, description="Geographic focus of the article")
    keywords: List[str] = Field(
        default_factory=list,
        description="Keywords provided by the source",
        sa_column=Column(JSON, nullable=False),
    )


class PublicOpinion(StructuredContent, table=True):
    """Public opinion records such as social posts or forum threads."""

    __tablename__ = "public_opinions"

    platform: Optional[str] = Field(default=None, max_length=100, description="Platform where the item originated")
    author_handle: Optional[str] = Field(default=None, max_length=100, description="Author identifier on the platform")
    engagement_count: Optional[int] = Field(default=None, description="Total engagement metric such as likes or shares")
    sentiment_label: Optional[str] = Field(
        default=None,
        max_length=32,
        description="Categorical sentiment label derived from score",
    )


class RiskAlert(StructuredContent, table=True):
    """Risk or compliance related alert derived from monitoring."""

    __tablename__ = "risk_alerts"

    risk_level: Optional[str] = Field(default=None, max_length=32, description="Risk level such as low/medium/high")
    related_entities: List[str] = Field(
        default_factory=list,
        description="Entities referenced in the alert",
        sa_column=Column(JSON, nullable=False),
    )
    remediation_status: Optional[str] = Field(
        default=None,
        max_length=64,
        description="Status of remediation workflow if applicable",
    )


__all__ = [
    "StructuredContent",
    "Announcement",
    "NewsArticle",
    "PublicOpinion",
    "RiskAlert",
]
