"""Configuration loading utilities for the King data ingestion project."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Iterable, Optional

import yaml
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
SETTINGS_FILE = CONFIG_DIR / "settings.yaml"
SOURCES_FILE = CONFIG_DIR / "sources.yaml"
ENV_FILE = CONFIG_DIR / ".env"


class SchedulerSettings(BaseModel):
    """Scheduling configuration for the extraction pipeline."""

    default_frequency_minutes: PositiveInt = Field(
        default=30,
        description="Fallback interval for data source polling when not explicitly defined.",
    )
    max_concurrency: PositiveInt = Field(
        default=4,
        description="Number of extractor jobs that may run in parallel.",
    )


class AppMeta(BaseModel):
    """General application metadata used across the project."""

    name: str = Field(default="King Data Orchestrator", description="Human readable project name")
    environment: str = Field(default="development", description="Runtime environment identifier")
    timezone: str = Field(default="UTC", description="Default timezone for scheduling and logging")


class LoggingSettings(BaseModel):
    """Logging configuration used by orchestrator components."""

    level: str = Field(default="INFO", description="Root logger verbosity level")
    format: str = Field(
        default="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        description="Python logging formatter string",
    )


class ProjectSettings(BaseModel):
    """Wrapper for top-level project configuration settings."""

    model_config = ConfigDict(extra="ignore")

    app: AppMeta = Field(default_factory=AppMeta)
    scheduler: SchedulerSettings = Field(default_factory=SchedulerSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)


class SourceAuthConfig(BaseModel):
    """Authentication metadata for a single source."""

    type: str = Field(description="Authentication strategy identifier, e.g. api_key or cookie")
    header_name: str = Field(default="Authorization", description="Header used when injecting credentials")
    token_env: Optional[str] = Field(
        default=None, description="Environment variable providing the access token or API key"
    )
    cookie_env: Optional[str] = Field(
        default=None, description="Environment variable providing the session cookie value"
    )
    user_agent_env: Optional[str] = Field(
        default=None,
        description="Environment variable that stores a custom user agent, when required",
    )

    def resolved_headers(self, secrets: "EnvironmentSettings") -> Dict[str, str]:
        """Create HTTP headers for the source using the provided secrets."""

        headers: Dict[str, str] = {}
        token = secrets.get_secret(self.token_env)
        cookie = secrets.get_secret(self.cookie_env)
        user_agent = secrets.get_secret(self.user_agent_env)

        if token:
            headers[self.header_name] = token
        if cookie:
            if self.type == "cookie":
                headers[self.header_name] = cookie
            else:
                headers.setdefault(self.header_name, cookie)
        if user_agent:
            headers["User-Agent"] = user_agent

        return headers


class SourceConfig(BaseModel):
    """Describes a remote data source that should be collected."""

    name: str
    api_base_url: AnyHttpUrl
    frequency_minutes: PositiveInt = Field(
        default=60, description="Polling frequency for the source in minutes"
    )
    auth: SourceAuthConfig


class EnvironmentSettings(BaseSettings):
    """Secrets and environment derived configuration.

    The model transparently reads from ``config/.env`` when present and falls back to the
    active environment variables during execution.
    """

    model_config = SettingsConfigDict(env_file=(ENV_FILE, ".env"), env_file_encoding="utf-8", extra="allow")

    news_api_key: Optional[str] = Field(default=None, alias="NEWS_API_KEY")
    weather_api_key: Optional[str] = Field(default=None, alias="WEATHER_API_KEY")
    events_api_token: Optional[str] = Field(default=None, alias="EVENTS_API_TOKEN")
    session_cookie: Optional[str] = Field(default=None, alias="SESSION_COOKIE")
    default_user_agent: Optional[str] = Field(default=None, alias="DEFAULT_USER_AGENT")
    king_environment: Optional[str] = Field(default=None, alias="KING_ENVIRONMENT")

    def get_secret(self, env_name: Optional[str]) -> Optional[str]:
        """Return the secret corresponding to the provided environment variable name."""

        if not env_name:
            return None

        data = self.model_dump(by_alias=True, exclude_none=True)
        if env_name in data:
            return data[env_name]
        return os.getenv(env_name)


class Configuration(BaseModel):
    """Full application configuration bundle."""

    settings: ProjectSettings
    sources: list[SourceConfig]

    def resolved_source_headers(self, secrets: "EnvironmentSettings") -> Dict[str, Dict[str, str]]:
        """Return the HTTP headers that should be used for each source."""

        return {source.name: source.auth.resolved_headers(secrets) for source in self.sources}


def _read_yaml(file_path: Path) -> Dict:
    if not file_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as stream:
        data = yaml.safe_load(stream) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping at top level in {file_path}")
    return data


def load_configuration(
    *,
    settings_path: Path | None = None,
    sources_path: Path | None = None,
) -> Configuration:
    """Load the full configuration bundle from disk."""

    settings_path = settings_path or SETTINGS_FILE
    sources_path = sources_path or SOURCES_FILE

    raw_settings = _read_yaml(settings_path)
    raw_sources = _read_yaml(sources_path)

    settings_model = ProjectSettings(**raw_settings)
    sources_iterable: Iterable[dict] = raw_sources.get("sources", [])
    sources_models = [SourceConfig(**item) for item in sources_iterable]

    return Configuration(settings=settings_model, sources=sources_models)


__all__ = [
    "AppMeta",
    "Configuration",
    "EnvironmentSettings",
    "LoggingSettings",
    "ProjectSettings",
    "SchedulerSettings",
    "SourceAuthConfig",
    "SourceConfig",
    "load_configuration",
]
