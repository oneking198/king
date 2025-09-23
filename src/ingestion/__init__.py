"""Ingestion collectors exposed as a package."""
from .base import (
    AuthenticationError,
    BaseCollector,
    CaptchaRequiredError,
    CollectorError,
)
from .exchange_announcements import ExchangeAnnouncementCollector
from .company_announcements import CompanyAnnouncementCollector
from .news_feeds import NewsFeedCollector
from .social_sentiment import SocialSentimentCollector

__all__ = [
    "AuthenticationError",
    "BaseCollector",
    "CaptchaRequiredError",
    "CollectorError",
    "ExchangeAnnouncementCollector",
    "CompanyAnnouncementCollector",
    "NewsFeedCollector",
    "SocialSentimentCollector",
]
