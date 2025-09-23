# Raw Data Storage

Raw HTTP/API responses are stored locally in this repository under the `data/raw/` directory. Files are organized by **source name** and **collection date** to make discovery and retention policies explicit.

## Directory Layout

```
data/raw/{source}/{YYYY}/{MM}/{DD}/{HHMMSS}_{slug}.jsonl
```

* `source` – short machine-friendly identifier of the upstream system, e.g. `gov_announcements`, `news_api`, `weibo`.
* `YYYY/MM/DD` – UTC date when the response was collected.
* `HHMMSS` – 24-hour timestamp in UTC (hour/minute/second) to guarantee ordering.
* `slug` – sanitized token describing the request or endpoint (for example `latest`, `page_1`, or an entity id).

Each file contains newline-delimited JSON records (`.jsonl`). The first line MUST include the request metadata (URL, parameters, credentials identifier) so the job is reproducible. Subsequent lines contain the payload objects returned by the API. When a response is paginated, save every page as a separate file using incremental suffixes (e.g. `_p01`, `_p02`).

## Retention & Uploads

* Local storage keeps the most recent 90 days. Older files should be synchronized to the long-term object storage bucket `s3://king-data-archive/{source}/` using the same directory layout.
* Upload scripts MUST preserve timestamps in filenames to keep chronological ordering.
* Always validate UTF-8 encoding before persisting the payload to avoid downstream parsing issues.
