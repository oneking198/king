# 市场监控报告与仪表盘工具集

本项目提供一套用于生成每日市场监控报告、推送多渠道通知以及搭建交互式仪表盘的工具。

## 目录结构

```
config/                # 配置示例
reports/               # Jinja2 模板
src/reporting/         # 报告生成脚本
src/notifications/     # 邮件/飞书/企业微信通知模块
src/data/              # 行情数据采集
dashboards/            # Streamlit 仪表盘应用
data/                  # 示例数据
```

## 安装依赖

推荐使用虚拟环境：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt  # 如未提供，可按照下表手动安装
```

必须依赖：

- `jinja2`
- `requests`
- `pandas`
- `plotly`
- `streamlit`
- `wordcloud`（可选，用于词云生成）
- `pyyaml`
- `weasyprint` 或 `pdfkit`（可选，将 HTML 转换为 PDF）

如使用 `pdfkit` 生成 PDF，请确保已安装系统级的 `wkhtmltopdf`。

## 快速开始：生成每日报告

1. 根据业务需求调整 `config/sample_report.yml`，主要字段包括：
   - `report`：模板路径、输出格式、文件输出位置。
   - `data`：指标、重点事件、关键词来源，可以直接写入配置或指向外部 JSON/YAML 文件。
   - `market_data`：行情数据提供商（`eastmoney` 或 `yahoo`）、标的代码、北向资金渠道。
   - `wordcloud.enabled`：是否生成关键词词云图片。
   - `notification`：通知渠道、凭据、收件人及需要附带的文件格式。

2. 执行报告生成脚本：

```bash
python -m src.reporting.generate_daily \
  --config config/sample_report.yml \
  --template-dir reports \
  --output-dir output
```

生成的 Markdown/HTML 文件会放在 `output/` 目录，若启用了词云会生成 `keywords.png`。

### 常用参数

- `--formats markdown html pdf`：覆盖配置中的输出格式。
- `--metrics` / `--highlights` / `--keywords`：从外部文件注入数据。
- `--market-symbol`：运行时切换行情标的，例如 `000300.SH`。
- `--send`：执行完毕后立即调用通知模块推送。

## 通知推送

`src/notifications/notifier.py` 实现了三种渠道：

- **邮件**：使用 SMTP 发送 Markdown/HTML 正文及附件。
- **飞书机器人**：支持文本/富文本 `post` 消息，可附带附件文件信息摘要。
- **企业微信机器人**：使用 Markdown 消息推送并附带附件摘要。

### 邮件示例

```yaml
notification:
  enabled: true
  channel: email
  params:
    host: smtp.example.com
    port: 587
    username: report@example.com
    password: app_password
    sender: report@example.com
  recipients:
    - ceo@example.com
    - analyst@example.com
  body_format: markdown
  attachment_formats: [pdf]
```

### 飞书 / 企业微信

将 `channel` 设置为 `feishu` 或 `wecom`，`params` 中提供机器人 `webhook` 和可选 `secret`，`recipients` 字段可留空。

## 行情数据采集

`src/data/market_data.py` 支持以下数据源：

- `eastmoney`：默认，适用于 A 股指数。提供最新快照、日 K 线（含成交量）、北向资金净流入。
- `yahoo`：适用于海外市场行情（不包含北向资金）。

可配置字段：

```yaml
market_data:
  provider: eastmoney
  symbol: 000001.SH
  northbound_board: NORTHBOUND  # 可选 HGT / SGT
  history_window: 120           # 默认为最近 90 天
```

## Streamlit 仪表盘

`dashboards/daily_dashboard.py` 搭建了一个集成时间线、情绪趋势、关键词词云、公告列表和行情联动的仪表盘。

### 启动方式

```bash
streamlit run dashboards/daily_dashboard.py
```

侧边栏可实时调整：

- 仪表盘配置文件路径（默认载入 `data/sample_dashboard.json`）。
- 行情标的、数据提供商、北向资金渠道。
- 上传自定义 JSON / YAML 配置以替换示例数据。

仪表盘组件：

- **重点事件时间线**：展示舆情或公告事件及情绪。
- **情绪趋势折线图**：支持按日期查看情绪得分。
- **关键词词云**：基于高频词权重生成，可在环境中安装 `wordcloud` 即时渲染。
- **重要公告列表**：以表格形式展示公司公告摘要。
- **市场行情联动**：展示实时指标、价格趋势、成交量和北向资金净流入。

## 常见问题

1. **无法获取 PDF**：请安装 `weasyprint` 或 `pdfkit` 以及 `wkhtmltopdf`。
2. **飞书/企业微信 webhook 签名失败**：请检查配置中的 `secret` 是否正确，服务器时间需与标准时间同步。
3. **行情数据为空**：确认是否能够访问东财 API，或切换到 `yahoo` 数据源。

## 后续扩展建议

- 接入情绪分析模型对事件进行自动打分。
- 支持 Superset 仪表盘导出及权限控制。
- 增加数据库持久化层存储历史报告与行情数据。

