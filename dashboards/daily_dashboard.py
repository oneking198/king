"""Interactive Streamlit dashboard for market intelligence."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

import pandas as pd
import plotly.express as px
import streamlit as st

try:  # optional dependency
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore

try:  # optional
    from wordcloud import WordCloud
except Exception:  # pragma: no cover
    WordCloud = None  # type: ignore

from src.data.market_data import MarketDataClient

_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_dashboard.json"


@st.cache_data(show_spinner=False)
def load_dashboard_config(path: Path | None) -> Dict[str, Any]:
    if path is None or not path.exists():
        return json.loads(_DATA_PATH.read_text(encoding="utf-8"))
    if path.suffix.lower() in {".yml", ".yaml"}:
        if not yaml:
            raise RuntimeError("pyyaml is required to parse YAML dashboard configuration")
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def fetch_market_payload(config: Mapping[str, Any]) -> Dict[str, Any]:
    client = MarketDataClient(config)
    return client.get_dashboard_payload()


def render_timeline(events: Iterable[Mapping[str, Any]]) -> None:
    st.subheader("重点事件时间线")
    if not events:
        st.info("暂无重点事件数据，上传或配置 data.timeline 字段以展示内容。")
        return
    for event in events:
        with st.container():
            st.markdown(f"**{event.get('timestamp', event.get('date', '未知时间'))} · {event.get('title', '未命名事件')}**")
            sentiment = event.get("sentiment")
            if sentiment is not None:
                sentiment_label = sentiment_to_label(sentiment)
                st.markdown(f"情绪: {sentiment_label} ({sentiment:.2f})")
            summary = event.get("summary") or event.get("description")
            if summary:
                st.markdown(summary)
            tags = event.get("tags") or []
            if tags:
                st.markdown("标签: " + ", ".join(f"`{tag}`" for tag in tags))
            link = event.get("link")
            if link:
                st.markdown(f"[查看原文]({link})")


def render_sentiment_trend(sentiment_data: Iterable[Mapping[str, Any]]) -> None:
    st.subheader("情绪趋势")
    data = list(sentiment_data or [])
    if not data:
        st.info("暂无情绪趋势数据。配置 sentiment_trend 字段或上传 CSV。")
        return
    df = pd.DataFrame(data)
    if "date" not in df:
        st.warning("情绪趋势数据缺失 date 字段。")
        return
    df = df.sort_values("date")
    y_axis = None
    for candidate in ("sentiment", "score", "value"):
        if candidate in df:
            y_axis = candidate
            break
    if not y_axis:
        y_axis = df.select_dtypes(include="number").columns.tolist()
        y_axis = y_axis[0] if y_axis else df.columns[1]
    fig = px.line(df, x="date", y=y_axis, markers=True)
    fig.update_layout(height=320, yaxis_title="情绪得分")
    st.plotly_chart(fig, use_container_width=True)


def render_wordcloud(keywords: Iterable[Mapping[str, Any]]) -> None:
    st.subheader("关键词词云")
    items = list(keywords or [])
    if not items:
        st.info("暂无关键词数据。")
        return
    if not WordCloud:
        st.warning("未安装 wordcloud 库，无法渲染词云。请在环境中安装 wordcloud。")
        return
    frequencies = {item.get("text"): item.get("weight", 1) for item in items if item.get("text")}
    wordcloud = WordCloud(width=800, height=400, background_color="white")
    wordcloud.generate_from_frequencies(frequencies)
    st.image(wordcloud.to_array(), use_column_width=True)


def render_announcements(announcements: Iterable[Mapping[str, Any]]) -> None:
    st.subheader("重要公告")
    data = list(announcements or [])
    if not data:
        st.info("暂无公告数据。")
        return
    df = pd.DataFrame(data)
    st.dataframe(df, use_container_width=True)


def render_market_section(config: Mapping[str, Any]) -> None:
    st.subheader("市场行情联动")
    if not config:
        st.info("未配置 market_data 段落，无法展示行情。")
        return
    try:
        payload = fetch_market_payload(config)
    except Exception as exc:  # pragma: no cover - network fallback
        st.error(f"行情数据获取失败: {exc}")
        return

    snapshot = payload.get("snapshot")
    if snapshot:
        cols = st.columns(5)
        cols[0].metric("指数名称", snapshot.index_name)
        cols[1].metric("最新价", snapshot.close)
        cols[2].metric("涨跌幅", f"{snapshot.change_percent}%")
        cols[3].metric("成交额", snapshot.turnover)
        cols[4].metric("北向资金净流入", snapshot.northbound_flow)

    price_series = payload.get("price_series") or []
    if price_series:
        df = pd.DataFrame(price_series)
        if {"open", "high", "low", "close"}.issubset(df.columns):
            fig = px.line(df, x="date", y="close", title="指数收盘价趋势")
            fig.update_layout(height=320)
            st.plotly_chart(fig, use_container_width=True)
        if "volume" in df:
            st.bar_chart(df.set_index("date")["volume"], height=200)

    northbound_series = payload.get("northbound_series") or []
    if northbound_series:
        df = pd.DataFrame(northbound_series)
        fig = px.area(df, x="date", y="net", title="北向资金净流入")
        fig.update_layout(height=240)
        st.plotly_chart(fig, use_container_width=True)


def sentiment_to_label(score: float) -> str:
    if score > 0.2:
        return "正面"
    if score < -0.2:
        return "负面"
    return "中性"


def sidebar_controls(config: Mapping[str, Any]) -> Mapping[str, Any]:
    st.sidebar.header("配置")
    symbol = st.sidebar.text_input("指数代码", value=config.get("market_data", {}).get("symbol", "000001.SH"))
    provider = st.sidebar.selectbox("数据提供商", ["eastmoney", "yahoo"], index=0)
    board = st.sidebar.selectbox("北向渠道", ["NORTHBOUND", "HGT", "SGT"], index=0)
    config.setdefault("market_data", {})
    config["market_data"].update({"symbol": symbol, "provider": provider, "northbound_board": board})
    uploaded = st.sidebar.file_uploader("上传仪表盘配置 (JSON/YAML)")
    if uploaded:
        content = uploaded.read()
        if uploaded.name.endswith((".yaml", ".yml")):
            if not yaml:
                st.sidebar.error("未安装 pyyaml，无法解析 YAML。")
            else:
                config.update(yaml.safe_load(content))
        else:
            config.update(json.loads(content))
    return config


def main() -> None:
    st.set_page_config(page_title="每日监控仪表盘", layout="wide")
    default_path = st.sidebar.text_input("配置文件路径", value=str(_DATA_PATH))
    dashboard_config = load_dashboard_config(Path(default_path))
    dashboard_config = dict(dashboard_config)  # mutable copy
    dashboard_config = sidebar_controls(dashboard_config)

    st.title(dashboard_config.get("title", "每日情报监控仪表盘"))
    st.caption("结合市场行情、舆情情绪与公告事件，实现一站式追踪。")

    cols = st.columns(2)
    with cols[0]:
        render_timeline(dashboard_config.get("timeline", []))
        render_sentiment_trend(dashboard_config.get("sentiment_trend", []))
    with cols[1]:
        render_wordcloud(dashboard_config.get("keywords", []))
        render_announcements(dashboard_config.get("announcements", []))

    st.divider()
    render_market_section(dashboard_config.get("market_data", {}))


if __name__ == "__main__":
    main()

