from unittest.mock import patch

from src.ingestion.news_feeds import NewsFeedCollector
from tests.utils import FakeResponse


@patch("requests.Session.request")
def test_news_feed_normalization(mock_request):
    feed_url = "https://mock.news/rss"
    xml = """
    <rss version="2.0">
        <channel>
            <item>
                <title>新闻一</title>
                <link>https://news.com/1</link>
                <pubDate>Fri, 01 Sep 2023 10:00:00 +0800</pubDate>
                <description>摘要一</description>
            </item>
        </channel>
    </rss>
    """
    mock_request.return_value = FakeResponse(text=xml)

    collector = NewsFeedCollector(feed_url=feed_url)
    records = collector.collect()

    assert len(records) == 1
    record = records[0]
    assert record["title"] == "新闻一"
    assert record["url"] == "https://news.com/1"
    assert record["summary"] == "摘要一"
    assert record["published_at"].startswith("2023-09-01T10:00:00")
