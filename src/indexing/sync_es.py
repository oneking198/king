"""Helpers to synchronize relational content tables into Elasticsearch/OpenSearch."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence, Tuple, Type

from elasticsearch import Elasticsearch, helpers
from sqlmodel import Session, select

from ..models.content import Announcement, NewsArticle, PublicOpinion, RiskAlert, StructuredContent

# Default index configurations tuned for multilingual news/announcement corpora.
INDEX_DEFINITIONS: Mapping[str, Dict[str, Any]] = {
    "announcements": {
        "settings": {
            "index": {
                "number_of_shards": 1,
                "number_of_replicas": 1,
            },
            "analysis": {
                "analyzer": {
                    "default": {
                        "type": "standard",
                        "stopwords": "_none_",
                    }
                }
            },
        },
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "source": {"type": "keyword"},
                "source_id": {"type": "keyword"},
                "source_url": {"type": "keyword"},
                "title": {"type": "text", "analyzer": "standard"},
                "summary": {"type": "text"},
                "content": {"type": "text"},
                "tags": {"type": "keyword"},
                "categories": {"type": "keyword"},
                "language": {"type": "keyword"},
                "sentiment": {"type": "float"},
                "metadata": {"type": "object", "enabled": True},
                "published_at": {"type": "date"},
                "fetched_at": {"type": "date"},
                "created_at": {"type": "date"},
                "updated_at": {"type": "date"},
                "organization": {"type": "keyword"},
                "announcement_type": {"type": "keyword"},
                "importance_level": {"type": "keyword"},
            },
        },
    },
    "news_articles": {
        "settings": {
            "index": {"number_of_shards": 2, "number_of_replicas": 1}
        },
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "source": {"type": "keyword"},
                "source_id": {"type": "keyword"},
                "source_url": {"type": "keyword"},
                "title": {"type": "text"},
                "summary": {"type": "text"},
                "content": {"type": "text"},
                "tags": {"type": "keyword"},
                "categories": {"type": "keyword"},
                "keywords": {"type": "keyword"},
                "language": {"type": "keyword"},
                "sentiment": {"type": "float"},
                "metadata": {"type": "object", "enabled": True},
                "published_at": {"type": "date"},
                "fetched_at": {"type": "date"},
                "created_at": {"type": "date"},
                "updated_at": {"type": "date"},
                "author": {"type": "keyword"},
                "section": {"type": "keyword"},
                "location": {"type": "keyword"},
            },
        },
    },
    "public_opinions": {
        "settings": {
            "index": {"number_of_shards": 2, "number_of_replicas": 1}
        },
        "mappings": {
            "dynamic": "true",
            "properties": {
                "source": {"type": "keyword"},
                "source_id": {"type": "keyword"},
                "source_url": {"type": "keyword"},
                "title": {"type": "text"},
                "summary": {"type": "text"},
                "content": {"type": "text"},
                "tags": {"type": "keyword"},
                "categories": {"type": "keyword"},
                "language": {"type": "keyword"},
                "sentiment": {"type": "float"},
                "metadata": {"type": "object", "enabled": True},
                "published_at": {"type": "date"},
                "fetched_at": {"type": "date"},
                "created_at": {"type": "date"},
                "updated_at": {"type": "date"},
                "platform": {"type": "keyword"},
                "author_handle": {"type": "keyword"},
                "engagement_count": {"type": "long"},
                "sentiment_label": {"type": "keyword"},
            },
        },
    },
    "risk_alerts": {
        "settings": {
            "index": {"number_of_shards": 1, "number_of_replicas": 1}
        },
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "source": {"type": "keyword"},
                "source_id": {"type": "keyword"},
                "source_url": {"type": "keyword"},
                "title": {"type": "text"},
                "summary": {"type": "text"},
                "content": {"type": "text"},
                "tags": {"type": "keyword"},
                "categories": {"type": "keyword"},
                "language": {"type": "keyword"},
                "sentiment": {"type": "float"},
                "metadata": {"type": "object", "enabled": True},
                "published_at": {"type": "date"},
                "fetched_at": {"type": "date"},
                "created_at": {"type": "date"},
                "updated_at": {"type": "date"},
                "risk_level": {"type": "keyword"},
                "related_entities": {"type": "keyword"},
                "remediation_status": {"type": "keyword"},
            },
        },
    },
}

MODEL_INDEX_MAPPING: Mapping[Type[StructuredContent], str] = {
    Announcement: "announcements",
    NewsArticle: "news_articles",
    PublicOpinion: "public_opinions",
    RiskAlert: "risk_alerts",
}


class ElasticsearchSync:
    """Synchronize SQLModel entities into Elasticsearch/OpenSearch indexes."""

    def __init__(self, client: Elasticsearch) -> None:
        self.client = client

    def ensure_index(self, index_name: str) -> None:
        definition = INDEX_DEFINITIONS[index_name]
        if not self.client.indices.exists(index=index_name):
            self.client.indices.create(index=index_name, **definition)
        else:
            self.client.indices.put_mapping(index=index_name, body=definition["mappings"])

    def prepare_document(self, item: StructuredContent) -> Dict[str, Any]:
        data = item.dict()
        # Convert datetimes to ISO strings so the helpers can serialize them.
        for key, value in list(data.items()):
            if isinstance(value, datetime):
                data[key] = value.isoformat()
        return data

    def stream_documents(
        self,
        items: Iterable[StructuredContent],
        index_name: str,
    ) -> Iterable[Dict[str, Any]]:
        for item in items:
            yield {
                "_op_type": "index",
                "_index": index_name,
                "_id": f"{item.source}:{item.source_id}",
                "_source": self.prepare_document(item),
            }

    def sync_batch(self, items: Sequence[StructuredContent], index_name: str) -> None:
        if not items:
            return
        self.ensure_index(index_name)
        helpers.bulk(self.client, self.stream_documents(items, index_name))

    def sync_from_database(
        self,
        session: Session,
        model: Type[StructuredContent],
        index_name: Optional[str] = None,
        since: Optional[datetime] = None,
        batch_size: int = 500,
    ) -> None:
        index = index_name or MODEL_INDEX_MAPPING[model]
        stmt = select(model)
        if since is not None:
            stmt = stmt.where(model.updated_at >= since)
        offset = 0
        while True:
            page = session.exec(stmt.offset(offset).limit(batch_size)).all()
            if not page:
                break
            self.sync_batch(page, index)
            offset += batch_size


def sync_all_models(
    session: Session,
    client: Elasticsearch,
    since: Optional[datetime] = None,
    models: Optional[Sequence[Type[StructuredContent]]] = None,
) -> None:
    """Convenience helper to push multiple models into Elasticsearch."""

    sync = ElasticsearchSync(client)
    target_models = models or tuple(MODEL_INDEX_MAPPING.keys())
    for model in target_models:
        index = MODEL_INDEX_MAPPING[model]
        sync.ensure_index(index)
        sync.sync_from_database(session, model, index, since=since)
