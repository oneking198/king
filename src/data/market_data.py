"""Market data ingestion utilities for reports and dashboards."""
from __future__ import annotations

import datetime as _dt
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import requests

_LOGGER = logging.getLogger(__name__)


@dataclass
class MarketSnapshot:
    """A lightweight view of the current market status."""

    index_name: str
    close: float | str
    change_percent: float | str
    turnover: float | str
    northbound_flow: float | str
    additional: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MarketDataConfig:
    """Configuration for fetching market data.

    Attributes
    ----------
    provider:
        Upstream data provider. Supported: ``eastmoney`` (default) and ``yahoo``.
    symbol:
        Instrument or index symbol. For ``eastmoney`` it accepts ``000001.SH`` or
        raw ``1.000001`` format. For ``yahoo`` use Yahoo Finance tickers.
    start_date, end_date:
        Optional boundaries for history retrieval (``YYYY-MM-DD``). When omitted
        a trailing window defined by ``history_window`` is used.
    history_window:
        Number of calendar days to pull when explicit date range is not
        specified.
    northbound_board:
        Identifier used by Eastmoney for northbound capital flows. ``HGT``
        corresponds to ``沪股通`` and ``SGT`` to ``深股通``. ``NORTHBOUND``
        aggregates both channels.
    timeout:
        HTTP timeout seconds for every request.
    """

    provider: str = "eastmoney"
    symbol: str = "000001.SH"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    history_window: int = 90
    northbound_board: str = "NORTHBOUND"
    timeout: int = 10


class MarketDataClient:
    """Simple HTTP client that orchestrates market data retrieval."""

    def __init__(self, config: MarketDataConfig | Dict[str, Any] | None = None) -> None:
        if isinstance(config, MarketDataConfig):
            self.config = config
        else:
            self.config = MarketDataConfig(**(config or {}))
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (compatible; MarketDataClient/1.0; +https://example.com)"
            }
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def fetch_latest_snapshot(self) -> Optional[MarketSnapshot]:
        """Pull the most recent quote with turnover and capital flow info."""

        provider = self.config.provider.lower()
        try:
            if provider == "eastmoney":
                return self._fetch_eastmoney_snapshot()
            if provider == "yahoo":
                return self._fetch_yahoo_snapshot()
        except Exception as exc:  # pragma: no cover - defensive logging
            _LOGGER.exception("Failed to fetch latest snapshot from %s", provider)
            raise RuntimeError(f"market data snapshot unavailable: {exc}") from exc

        raise ValueError(f"Unsupported market data provider: {self.config.provider}")

    def fetch_price_series(self) -> List[Dict[str, Any]]:
        """Fetch OHLCV time-series data suitable for charting."""

        provider = self.config.provider.lower()
        if provider == "eastmoney":
            return self._fetch_eastmoney_price_series()
        if provider == "yahoo":
            return self._fetch_yahoo_price_series()
        raise ValueError(f"Unsupported market data provider: {self.config.provider}")

    def fetch_northbound_series(self) -> List[Dict[str, Any]]:
        """Fetch northbound capital flow history (daily)."""

        provider = self.config.provider.lower()
        if provider == "eastmoney":
            return self._fetch_eastmoney_northbound_series()
        # Yahoo does not provide northbound capital flows.
        return []

    def get_dashboard_payload(self) -> Dict[str, Any]:
        """Convenience wrapper returning combined datasets for the dashboard."""

        payload = {
            "price_series": self.fetch_price_series(),
            "northbound_series": self.fetch_northbound_series(),
        }
        try:
            payload["snapshot"] = self.fetch_latest_snapshot()
        except Exception as exc:  # pragma: no cover - optional enrichment
            _LOGGER.warning("Snapshot unavailable: {exc}")
        return payload

    # ------------------------------------------------------------------
    # Provider specific implementations
    # ------------------------------------------------------------------
    def _fetch_eastmoney_snapshot(self) -> Optional[MarketSnapshot]:
        secid = _normalize_eastmoney_symbol(self.config.symbol)
        url = "https://push2.eastmoney.com/api/qt/stock/get"
        params = {
            "secid": secid,
            "fields": "f57,f58,f43,f170,f46,f60,f86,f84",
        }
        response = self._session.get(url, params=params, timeout=self.config.timeout)
        response.raise_for_status()
        data = response.json().get("data") or {}
        if not data:
            _LOGGER.warning("Empty response from Eastmoney for %s", secid)
            return None

        northbound = self._fetch_eastmoney_northbound()
        additional = {}
        turnover_rate = data.get("f60")
        if turnover_rate is not None:
            additional["换手率"] = f"{turnover_rate / 100:.2f}%" if isinstance(turnover_rate, (int, float)) else turnover_rate

        return MarketSnapshot(
            index_name=data.get("f58", secid),
            close=_safe_divide(data.get("f43"), 100),
            change_percent=_safe_divide(data.get("f170"), 100),
            turnover=_format_billions(data.get("f46")),
            northbound_flow=northbound,
            additional=additional,
        )

    def _fetch_eastmoney_price_series(self) -> List[Dict[str, Any]]:
        secid = _normalize_eastmoney_symbol(self.config.symbol)
        end = self.config.end_date or _dt.date.today().strftime("%Y%m%d")
        start = self.config.start_date or (
            ( _dt.date.today() - _dt.timedelta(days=self.config.history_window) ).strftime("%Y%m%d")
        )
        url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        params = {
            "secid": secid,
            "fields1": "f1,f2,f3,f4,f5",
            "fields2": "f51,f52,f53,f54,f55,f59",
            "beg": start,
            "end": end,
            "klt": "101",  # daily
            "fqt": "1",  # 前复权
        }
        response = self._session.get(url, params=params, timeout=self.config.timeout)
        response.raise_for_status()
        data = response.json().get("data") or {}
        klines = data.get("klines") or []
        series: List[Dict[str, Any]] = []
        for item in klines:
            # Format: "2023-06-01,3600.12,3650.23,3590.12,3640.99,123456789,1.23,2.34"
            try:
                date_str, open_, close, high, low, volume, change, change_pct = item.split(",")[:8]
            except ValueError:  # pragma: no cover - skip malformed line
                continue
            series.append(
                {
                    "date": date_str,
                    "open": float(open_),
                    "close": float(close),
                    "high": float(high),
                    "low": float(low),
                    "volume": float(volume),
                    "change": float(change),
                    "change_percent": float(change_pct),
                }
            )
        return series

    def _fetch_eastmoney_northbound_series(self) -> List[Dict[str, Any]]:
        board = self.config.northbound_board.upper()
        fields2 = "f51,f52,f53,f54"
        url = "https://push2.eastmoney.com/api/qt/kamt/get"
        params = {
            "fields1": "f1,f2,f3,f4",
            "fields2": fields2,
            "ut": "5eea745d5c3b86a8def3fefa80f1a0a3",
        }
        response = self._session.get(url, params=params, timeout=self.config.timeout)
        response.raise_for_status()
        data = response.json().get("data") or {}
        board_data = data.get(board) or {}
        klines = board_data.get("klines") or []
        series: List[Dict[str, Any]] = []
        for record in klines:
            # Format: "2023-10-19,123456789,987654321,5000000"
            try:
                date_str, buy, sell, net = record.split(",")[:4]
                series.append(
                    {
                        "date": date_str,
                        "buy": float(buy),
                        "sell": float(sell),
                        "net": float(net),
                    }
                )
            except ValueError:  # pragma: no cover
                continue
        return series

    def _fetch_eastmoney_northbound(self) -> str:
        series = self._fetch_eastmoney_northbound_series()
        if not series:
            return "N/A"
        latest = series[-1]
        net = latest.get("net")
        return _format_billions(net)

    def _fetch_yahoo_snapshot(self) -> Optional[MarketSnapshot]:
        symbol = self.config.symbol
        params = {"symbols": symbol}
        url = "https://query1.finance.yahoo.com/v7/finance/quote"
        response = self._session.get(url, params=params, timeout=self.config.timeout)
        response.raise_for_status()
        quotes = response.json().get("quoteResponse", {}).get("result") or []
        if not quotes:
            _LOGGER.warning("Empty Yahoo Finance response for %s", symbol)
            return None
        quote = quotes[0]
        change_percent = quote.get("regularMarketChangePercent")
        turnover = quote.get("regularMarketVolume")
        return MarketSnapshot(
            index_name=quote.get("shortName") or symbol,
            close=quote.get("regularMarketPrice"),
            change_percent=round(change_percent, 2) if change_percent is not None else "N/A",
            turnover=_format_billions(turnover),
            northbound_flow="N/A",
            additional={
                "成交量": turnover,
            },
        )

    def _fetch_yahoo_price_series(self) -> List[Dict[str, Any]]:
        symbol = self.config.symbol
        end = int(
            (_dt.datetime.strptime(self.config.end_date, "%Y-%m-%d") if self.config.end_date else _dt.datetime.utcnow()).timestamp()
        )
        if self.config.start_date:
            start = int(_dt.datetime.strptime(self.config.start_date, "%Y-%m-%d").timestamp())
        else:
            start = end - self.config.history_window * 24 * 3600
        params = {
            "period1": start,
            "period2": end,
            "interval": "1d",
        }
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        response = self._session.get(url, params=params, timeout=self.config.timeout)
        response.raise_for_status()
        json_data = response.json()
        result = json_data.get("chart", {}).get("result") or []
        if not result:
            return []
        result = result[0]
        timestamps = result.get("timestamp") or []
        indicators = result.get("indicators", {})
        ohlc = indicators.get("quote", [{}])[0]
        volume = ohlc.get("volume") or []
        opens = ohlc.get("open") or []
        highs = ohlc.get("high") or []
        lows = ohlc.get("low") or []
        closes = ohlc.get("close") or []
        series: List[Dict[str, Any]] = []
        for ts, open_, high, low, close, vol in zip(timestamps, opens, highs, lows, closes, volume):
            series.append(
                {
                    "date": _dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d"),
                    "open": open_,
                    "close": close,
                    "high": high,
                    "low": low,
                    "volume": vol,
                }
            )
        return series


# ----------------------------------------------------------------------
# Helper functions
# ----------------------------------------------------------------------
def _normalize_eastmoney_symbol(symbol: str) -> str:
    if symbol.startswith(("0.", "1.")):
        return symbol
    if "." in symbol:
        code, market = symbol.split(".")
        market = market.upper()
        prefix = "1" if market in {"SH", "SS"} else "0"
        return f"{prefix}.{code}"
    # default to Shanghai if unspecified
    return f"1.{symbol}"


def _format_billions(value: Any) -> str:
    if value in (None, "", "N/A"):
        return "N/A"
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(numeric) >= 1e8:
        return f"{numeric / 1e8:.2f}亿"
    if abs(numeric) >= 1e4:
        return f"{numeric / 1e4:.2f}万"
    return f"{numeric:.2f}"


def _safe_divide(value: Any, denominator: float) -> Any:
    try:
        return round(float(value) / denominator, 2)
    except (TypeError, ValueError, ZeroDivisionError):
        return value

