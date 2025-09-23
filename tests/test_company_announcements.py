from unittest.mock import patch

from src.ingestion.company_announcements import CompanyAnnouncementCollector
from tests.utils import FakeResponse


@patch("requests.Session.request")
def test_company_announcements_with_captcha_and_authentication(mock_request):
    login_url = "https://mock.company/login"
    api_url = "https://mock.company/api"

    payload = {
        "announcements": [
            {
                "title": "年度报告",
                "url": "https://mock.company/a1",
                "published_at": "2023-09-01T10:00:00",
                "summary": "年度报告摘要",
            }
        ]
    }

    mock_request.side_effect = [
        FakeResponse(json_data={"captcha_required": True}),
        FakeResponse(json_data={"token": "abc123"}),
        FakeResponse(json_data=payload),
    ]

    collector = CompanyAnnouncementCollector(
        api_url=api_url,
        config={
            "auth": {
                "login_url": login_url,
                "username": "user",
                "password": "pass",
                "captcha_code": "4321",
            }
        },
    )

    records = collector.collect()

    assert len(records) == 1
    record = records[0]
    assert record["title"] == "年度报告"
    assert record["url"] == "https://mock.company/a1"
    assert record["summary"] == "年度报告摘要"
    assert mock_request.call_count == 3
