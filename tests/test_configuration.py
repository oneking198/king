from pathlib import Path

import pytest

from king.config import EnvironmentSettings, load_configuration


@pytest.fixture(scope="session")
def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def test_configuration_loads(project_root: Path) -> None:
    config = load_configuration(
        settings_path=project_root / "config" / "settings.yaml",
        sources_path=project_root / "config" / "sources.yaml",
    )

    assert config.settings.app.name == "King Data Orchestrator"
    assert len(config.sources) >= 1


def test_environment_settings_reads_example_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEWS_API_KEY", "monkey-news")
    secrets = EnvironmentSettings(_env_file=None)

    assert secrets.get_secret("NEWS_API_KEY") == "monkey-news"
    assert secrets.get_secret("MISSING_ENV") is None
