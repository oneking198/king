"""Default configuration for collectors.

These settings can be extended or overridden by providing custom dictionaries
when instantiating collectors. They include sensible defaults for headers,
timeouts, and retry behaviour.
"""
from __future__ import annotations

COLLECTOR_CONFIG = {
    "default": {
        "headers": {
            "User-Agent": "KingIngestionBot/1.0",
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
        "timeout": 10,
        "max_retries": 3,
        "retry_delay": 0,
        "proxies": None,
    },
    "exchange_announcements": {
        "feed_url": "https://example.com/exchange",
    },
    "company_announcements": {
        "api_url": "https://example.com/company",
        "auth": {
            "login_url": "https://example.com/company/login",
            "username": "demo",
            "password": "demo",
        },
    },
    "news_feeds": {
        "feed_url": "https://example.com/rss.xml",
    },
    "social_sentiment": {
        "api_url": "https://example.com/social",
        "auth": {
            "login_url": "https://example.com/social/login",
            "username": "demo",
            "password": "demo",
            # Some providers require sending a captcha solution.
            "captcha_code": "0000",
        },
    },
}
