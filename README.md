# King Data Orchestrator

A lightweight scaffold for building a configurable data ingestion and scheduling service. The project
leverages a modern Python toolchain with a `src/` layout, typed configuration models, and reusable
commands for local development or continuous integration.

## Project Goals

* Centralise configuration for multiple upstream data sources.
* Provide a repeatable way to manage secrets (API keys, cookies, custom headers).
* Offer a simple entry point for extending extraction, transformation, and loading pipelines.

## Repository Structure

```
├── config
│   ├── .env.example        # Example environment variables loaded by pydantic-settings
│   ├── settings.yaml       # Global application & scheduler configuration
│   └── sources.yaml        # Per-source API metadata, polling intervals, authentication requirements
├── src
│   ├── __init__.py
│   └── king
│       ├── __init__.py
│       └── config.py       # Typed configuration loader built on Pydantic and YAML
├── Makefile                # Convenience commands for setup, linting, and tests
├── pyproject.toml          # Poetry project definition and dependency management
├── tests                   # Pytest suite with configuration smoke tests
└── README.md
```

## Getting Started

### 1. Install Dependencies

This project is configured for [Poetry](https://python-poetry.org/). Install Poetry and then run:

```bash
poetry install
```

If you prefer `pip`, you can still install the dependencies manually:

```bash
pip install pydantic pydantic-settings pyyaml python-dotenv
```

### 2. Configure Environment Variables

Copy the example secrets file and populate it with real credentials:

```bash
cp config/.env.example config/.env
```

Populate each value with the appropriate API keys, cookies, or headers for your services. The
configuration loader will automatically read from `config/.env` when present, falling back to the
process environment.

### 3. Review Configuration Files

* `config/settings.yaml` – modify application metadata, default scheduler frequency, or concurrency limits.
* `config/sources.yaml` – update, add, or remove source definitions to reflect your upstream providers.

### 4. Run Local Checks

The included `Makefile` exposes helpful commands:

```bash
make install     # Install dependencies using Poetry
make lint        # Run Ruff (or your configured linter) against the source tree
make test        # Execute pytest-based unit tests
make config      # Quick sanity check to print the merged configuration bundle
```

Use `PYTHONPATH=src` when running ad-hoc scripts if the package is not installed in editable mode.

## Local Configuration Loader Example

You can quickly inspect the parsed configuration bundle without writing additional code:

```bash
PYTHONPATH=src python -c "from king.config import EnvironmentSettings, load_configuration;\nsecrets = EnvironmentSettings();\nconfig = load_configuration();\nprint(config.model_dump());\nprint(config.resolved_source_headers(secrets))"
```

## Next Steps

* Add actual extractor modules under `src/king/` to fetch data according to the configuration.
* Integrate orchestrators (Airflow, Dagster, Prefect, etc.) using the typed models as a single source of truth.
* Extend the Makefile or create Poetry scripts / CI workflows for linting, formatting, and deployment pipelines.
