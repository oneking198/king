"""Daily intelligence report generator."""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from jinja2 import Environment, FileSystemLoader, TemplateNotFound, select_autoescape

try:  # Optional dependency
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore

try:  # Optional dependency for word cloud
    from wordcloud import WordCloud
except Exception:  # pragma: no cover - library optional
    WordCloud = None  # type: ignore

from ..data.market_data import MarketDataClient, MarketSnapshot
from ..notifications.notifier import MessagePayload, NotifierFactory, NotificationError

_LOGGER = logging.getLogger(__name__)

DEFAULT_TEMPLATES = {
    "markdown": "daily_report.md.j2",
    "html": "daily_report.html.j2",
}


@dataclass
class ReportSettings:
    """User configurable settings for the renderer."""

    templates: Mapping[str, str] = field(default_factory=lambda: DEFAULT_TEMPLATES)
    output_formats: List[str] = field(default_factory=lambda: ["markdown"])
    output_dir: Path = Path("output")
    output_basename: str = "daily_report"
    report_title: str = "每日市场监控"
    report_date: Optional[str] = None
    keywords_image: Optional[str] = None


def load_config(path: Path) -> Dict[str, Any]:
    data = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yml", ".yaml"}:
        if not yaml:
            raise RuntimeError("pyyaml is required to read YAML configuration files")
        return yaml.safe_load(data)
    return json.loads(data)


def resolve_path(maybe_path: Optional[str], base_dir: Path) -> Optional[Path]:
    if not maybe_path:
        return None
    path = Path(maybe_path)
    if not path.is_absolute():
        path = base_dir / path
    return path


def load_structured_data(path: Optional[Path], fallback: Any) -> Any:
    if path is None:
        return fallback
    if not path.exists():
        raise FileNotFoundError(f"Data file not found: {path}")
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yml", ".yaml"}:
        if not yaml:
            raise RuntimeError("pyyaml is required to read YAML data files")
        return yaml.safe_load(text)
    return json.loads(text)


def build_environment(template_dir: Path) -> Environment:
    loader = FileSystemLoader(str(template_dir))
    env = Environment(loader=loader, autoescape=select_autoescape(["html", "xml"]))
    return env


def prepare_settings(config: Mapping[str, Any], cli_args: argparse.Namespace) -> ReportSettings:
    report_cfg: Mapping[str, Any] = config.get("report", {})
    templates_cfg = report_cfg.get("templates") or {}
    templates = {**DEFAULT_TEMPLATES, **templates_cfg}
    output_formats = cli_args.formats or report_cfg.get("output_formats") or ["markdown"]
    output_dir = Path(cli_args.output_dir or report_cfg.get("output_dir", "output"))
    output_basename = report_cfg.get("output_basename") or f"daily_report_{_dt.date.today():%Y%m%d}"
    report_title = cli_args.title or report_cfg.get("title") or "每日市场监控"
    report_date = cli_args.report_date or report_cfg.get("date")
    return ReportSettings(
        templates=templates,
        output_formats=[fmt.lower() for fmt in output_formats],
        output_dir=output_dir,
        output_basename=output_basename,
        report_title=report_title,
        report_date=report_date,
    )


def build_context(
    config: Mapping[str, Any],
    settings: ReportSettings,
    base_dir: Path,
    cli_args: argparse.Namespace,
) -> Dict[str, Any]:
    data_cfg: Mapping[str, Any] = config.get("data", {})
    metrics = load_structured_data(
        resolve_path(cli_args.metrics or data_cfg.get("metrics_file"), base_dir),
        data_cfg.get("metrics", {}),
    )
    highlights = load_structured_data(
        resolve_path(cli_args.highlights or data_cfg.get("highlights_file"), base_dir),
        data_cfg.get("highlights", []),
    )
    keywords: List[str] = load_structured_data(
        resolve_path(cli_args.keywords or data_cfg.get("keywords_file"), base_dir),
        data_cfg.get("keywords", []),
    ) or []

    market_snapshot: Optional[MarketSnapshot] = None
    market_cfg = config.get("market_data", {})
    if cli_args.market_symbol:
        market_cfg = {**market_cfg, "symbol": cli_args.market_symbol}
    if market_cfg:
        client = MarketDataClient(market_cfg)
        try:
            market_snapshot = client.fetch_latest_snapshot()
        except Exception as exc:  # pragma: no cover - network failure defensive
            _LOGGER.warning("Market data unavailable: %s", exc)

    keywords_image = None
    if cli_args.wordcloud or config.get("wordcloud", {}).get("enabled"):
        keywords_image = generate_wordcloud_image(keywords, settings.output_dir)

    generated_at = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report_date = settings.report_date or _dt.date.today().strftime("%Y-%m-%d")

    context: Dict[str, Any] = {
        "report_title": settings.report_title,
        "report_date": report_date,
        "generated_at": generated_at,
        "metrics": metrics,
        "highlights": highlights,
        "keywords": keywords,
        "keywords_image": keywords_image,
        "market_snapshot": market_snapshot,
        "data_timestamp": generated_at,
    }

    return context


def render_reports(
    env: Environment,
    settings: ReportSettings,
    context: Mapping[str, Any],
) -> Tuple[Dict[str, Path], Dict[str, str]]:
    outputs: Dict[str, Path] = {}
    bodies: Dict[str, str] = {}
    settings.output_dir.mkdir(parents=True, exist_ok=True)

    for fmt in settings.output_formats:
        template_name = settings.templates.get(fmt)
        if not template_name:
            raise ValueError(f"No template configured for format '{fmt}'")
        try:
            template = env.get_template(template_name)
        except TemplateNotFound as exc:
            raise RuntimeError(f"Template not found: {template_name}") from exc

        rendered = template.render(**context)
        bodies[fmt] = rendered
        output_path = write_output(rendered, fmt, settings.output_dir, settings.output_basename)
        outputs[fmt] = output_path
        _LOGGER.info("Rendered %s report -> %s", fmt, output_path)

    return outputs, bodies


def write_output(content: str, fmt: str, output_dir: Path, basename: str) -> Path:
    fmt = fmt.lower()
    extension_map = {"markdown": "md", "md": "md", "html": "html", "pdf": "pdf"}
    extension = extension_map.get(fmt, fmt)
    output_path = output_dir / f"{basename}.{extension}"
    if fmt in {"markdown", "md"}:
        output_path.write_text(content, encoding="utf-8")
    elif fmt == "html":
        output_path.write_text(content, encoding="utf-8")
    elif fmt == "pdf":
        output_path = output_dir / f"{basename}.pdf"
        render_pdf(content, output_path)
    else:
        raise ValueError(f"Unsupported output format: {fmt}")
    return output_path


def render_pdf(html_content: str, output_path: Path) -> None:
    """Convert HTML content into PDF using optional engines."""

    try:
        from weasyprint import HTML  # type: ignore

        HTML(string=html_content).write_pdf(str(output_path))
        return
    except Exception:  # pragma: no cover - optional dependency
        pass

    try:
        import pdfkit  # type: ignore

        pdfkit.from_string(html_content, str(output_path))
        return
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "PDF rendering requires `weasyprint` or `pdfkit` with wkhtmltopdf installed"
        ) from exc


def generate_wordcloud_image(keywords: Iterable[str], output_dir: Path) -> Optional[str]:
    if not keywords or not WordCloud:
        return None
    output_dir.mkdir(parents=True, exist_ok=True)
    image_path = output_dir / "keywords.png"
    try:
        wordcloud = WordCloud(width=800, height=400, font_path=None, background_color="white")
        wordcloud.generate(" ".join(keywords))
        wordcloud.to_file(str(image_path))
        return str(image_path)
    except Exception as exc:  # pragma: no cover - library optional
        _LOGGER.warning("Failed to generate word cloud: %s", exc)
        return None


def maybe_send_notification(
    config: Mapping[str, Any],
    outputs: Mapping[str, Path],
    bodies: Mapping[str, str],
    context: Mapping[str, Any],
    force: bool,
) -> None:
    notify_cfg = config.get("notification") or {}
    enabled = notify_cfg.get("enabled", False) or force
    if not enabled:
        return

    notifier = NotifierFactory.from_config(notify_cfg)
    recipients = notify_cfg.get("recipients")
    if notify_cfg.get("channel") == "email" and not recipients:
        raise NotificationError("Email recipients are required when notifications are enabled")

    body_format = (notify_cfg.get("body_format") or next(iter(bodies))).lower()
    body = bodies.get(body_format) or next(iter(bodies.values()))
    attachment_formats: Iterable[str] = [fmt.lower() for fmt in notify_cfg.get("attachment_formats", [])]
    attachments = [path for fmt, path in outputs.items() if fmt.lower() in attachment_formats]
    payload = MessagePayload(
        subject=notify_cfg.get("subject") or str(context.get("report_title", "每日市场监控")),
        body=body,
        body_format=body_format,
        attachments=attachments,
    )
    notifier.send(payload, recipients)
    _LOGGER.info("Notification sent via %s", notify_cfg.get("channel"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate daily intelligence reports from templates")
    parser.add_argument("--config", type=Path, help="Path to YAML/JSON config file", required=True)
    parser.add_argument("--template-dir", type=Path, default=Path("reports"), help="Template directory")
    parser.add_argument("--output-dir", type=Path, help="Output directory override")
    parser.add_argument("--formats", nargs="*", help="Output formats override (markdown/html/pdf)")
    parser.add_argument("--metrics", help="External metrics data file")
    parser.add_argument("--highlights", help="External highlights data file")
    parser.add_argument("--keywords", help="External keywords data file")
    parser.add_argument("--report-date", dest="report_date", help="Report date override (YYYY-MM-DD)")
    parser.add_argument("--title", help="Report title override")
    parser.add_argument("--market-symbol", help="Market symbol override for the data provider")
    parser.add_argument("--wordcloud", action="store_true", help="Force regenerate keyword word cloud image")
    parser.add_argument("--send", action="store_true", help="Send report via configured notification channel")
    parser.add_argument("--log-level", default="INFO", help="Logging level")
    return parser.parse_args()


def configure_logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(message)s")


def main() -> None:
    args = parse_args()
    configure_logging(args.log_level)

    config_path: Path = args.config
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    config = load_config(config_path)
    base_dir = config_path.parent

    settings = prepare_settings(config, args)
    env = build_environment(args.template_dir)
    context = build_context(config, settings, base_dir, args)
    outputs, bodies = render_reports(env, settings, context)
    maybe_send_notification(config, outputs, bodies, context, force=args.send)

    _LOGGER.info("Report generation finished: %s", ", ".join(f"{k}->{v}" for k, v in outputs.items()))


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    main()

