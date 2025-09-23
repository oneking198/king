from unittest.mock import patch

from src.ingestion.exchange_announcements import ExchangeAnnouncementCollector
from tests.utils import FakeResponse


@patch("requests.Session.request")
def test_exchange_announcements_normalization(mock_request):
    feed_url = "https://mock.exchange/feed"
    html = """
    <ul>
        <li class="announcement" data-published="2023-09-01 10:00">
            <a href="https://exchange.com/a1">公告一</a>
            <p class="summary">内容摘要一</p>
        </li>
        <li class="announcement" data-time="2023/09/02 09:30">
            <a href="https://exchange.com/a2">公告二</a>
            <span class="summary">内容摘要二</span>
        </li>
    </ul>
    """
    mock_request.return_value = FakeResponse(text=html)

    collector = ExchangeAnnouncementCollector(feed_url=feed_url)
    data = collector.collect()

    assert len(data) == 2
    assert data[0]["title"] == "公告一"
    assert data[0]["url"] == "https://exchange.com/a1"
    assert data[0]["published_at"] == "2023-09-01T10:00:00"
    assert data[0]["summary"] == "内容摘要一"

    assert data[1]["published_at"] == "2023-09-02T09:30:00"
