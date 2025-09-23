# News Analytics Pipeline

This repository contains a Prefect-based orchestration project that collects market news, performs ETL transformations, evaluates data quality and publishes a daily sentiment report. Structured logging, Prometheus metrics and webhook-based alerting are integrated to offer observability across the workflow.

## Features

- **Prefect orchestration** with retry policies, a cron schedule and modular tasks.
- **Structured logging** powered by `structlog` with JSON output.
- **Prometheus metrics** exported for each task run with push-gateway integration.
- **Alerting hooks** for operational failures and quality threshold breaches.
- **Data quality checks** covering deduplication, field completeness and sentiment accuracy estimates.
- **Automated CI pipeline** running formatting, linting and tests before merge.

## Project Layout

```
orchestration/      # Prefect flow and task definitions
src/
  alerts/          # Alerting helpers
  config/          # Logging configuration
  monitoring/      # Prometheus metrics utilities
  quality/         # Data quality checks
reports/            # Generated analytical reports (ignored by git)
tests/              # Pytest suite
```

## Getting Started

1. Create and activate a Python 3.10+ environment.
2. Install dependencies:

   ```bash
   pip install -r requirements-dev.txt
   ```

3. Run the orchestration flow locally:

   ```bash
   python orchestration/flow.py
   ```

   This command starts a Prefect server-less deployment with a `0 6 * * *` schedule. For ad-hoc execution use:

   ```bash
   prefect deployment run "daily-news-pipeline/news_pipeline"
   ```

4. Export `ALERT_WEBHOOK_URL` to enable webhook notifications.

## Observability

- Logs are emitted in JSON using `structlog`. Configure `LOG_LEVEL` to adjust verbosity.
- Task metrics (`pipeline_task_runs_total`, `pipeline_task_duration_seconds`) are pushed to a Prometheus Pushgateway when available. Customize the gateway host via `PROMETHEUS_PUSHGATEWAY` environment variable.
- Alerts are delivered via HTTP POST webhooks and emitted in logs when delivery fails.

## Data Quality

`src/quality/checks.py` implements deduplication rate, field completeness and sampled sentiment accuracy metrics. `orchestration/flow.py` enforces thresholds (0.9, 0.95 and 0.85 respectively) and triggers alerts whenever data quality deteriorates.

## Continuous Integration

GitHub Actions (`.github/workflows/ci.yml`) installs dependencies, runs `isort`, `black`, `ruff` and executes the pytest suite to guarantee code quality before merges.

## 合规与安全

- **数据来源合规**：采集任务仅用于演示，实际部署时必须审核目标站点的服务条款（ToS）与隐私政策，确认允许自动化访问与数据再利用。
- **robots.txt**：在配置真实抓取逻辑前，应主动读取目标站点的 `robots.txt` 并遵守抓取速率、禁止路径等限制。
- **身份与授权**：对需要身份验证的数据源，应使用获授权的账户与 API Key，并妥善保管凭据（使用 Secrets 管理）。
- **错误处理与回滚**：Prefect 任务在失败时会重试，同时触发 webhook 告警，便于及时响应。
- **数据保护**：所有日志均为结构化 JSON，避免记录敏感字段；在导出或共享报告前需要执行脱敏与访问控制。

## License

MIT
