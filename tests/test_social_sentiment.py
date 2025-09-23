from unittest.mock import patch

from src.ingestion.social_sentiment import SocialSentimentCollector
from tests.utils import FakeResponse


@patch("requests.Session.request")
def test_social_sentiment_authentication_and_normalization(mock_request):
    login_url = "https://mock.social/login"
    api_url = "https://mock.social/api"

    payload = {
        "posts": [
            {
                "platform": "weibo",
                "user": "user1",
                "content": "市场情绪积极",
                "sentiment": 0.8,
                "published_at": "2023-09-01T09:00:00",
                "url": "https://weibo.com/status/1",
            }
        ]
    }

    mock_request.side_effect = [
        FakeResponse(json_data={"captcha_required": True}),
        FakeResponse(json_data={"token": "token-xyz"}),
        FakeResponse(json_data=payload),
    ]

    collector = SocialSentimentCollector(
        api_url=api_url,
        config={
            "auth": {
                "login_url": login_url,
                "username": "user",
                "password": "pass",
                "captcha_code": "abcd",
            }
        },
    )

    records = collector.collect()

    assert len(records) == 1
    record = records[0]
    assert record["platform"] == "weibo"
    assert record["sentiment"] == 0.8
    assert mock_request.call_count == 3
