.PHONY: install lint test config format

install:
poetry install

lint:
poetry run ruff check src

format:
poetry run ruff format src

test:
poetry run pytest

config:
PYTHONPATH=src poetry run python -c "from king.config import EnvironmentSettings, load_configuration;\nsecrets = EnvironmentSettings();\nconfig = load_configuration();\nprint(config.model_dump());\nprint(config.resolved_source_headers(secrets))"
