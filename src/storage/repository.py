"""Data access layer for persisting structured content records."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator, Mapping, MutableMapping, Optional, Sequence, Tuple, Type, TypeVar, Union

from sqlalchemy import and_, tuple_
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from ..models.content import StructuredContent

ModelType = TypeVar("ModelType", bound=StructuredContent)
RecordInput = Union[ModelType, Mapping[str, Any]]


class ContentRepository:
    """Repository wrapping SQLModel sessions with batching, deduplication and transactions."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        session = Session(self.engine)
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def _normalize_records(
        self,
        model: Type[ModelType],
        records: Sequence[RecordInput],
    ) -> Sequence[ModelType]:
        normalized: list[ModelType] = []
        now = datetime.utcnow()
        for record in records:
            if isinstance(record, model):
                obj = record
            elif isinstance(record, Mapping):
                obj = model(**record)
            else:
                raise TypeError(f"Unsupported record type: {type(record)!r}")

            if getattr(obj, "fetched_at", None) is None:
                obj.fetched_at = now
            obj.updated_at = now
            if getattr(obj, "created_at", None) is None:
                obj.created_at = now
            normalized.append(obj)
        return normalized

    def _dedup_fields(self, model: Type[ModelType], dedup_fields: Optional[Sequence[str]]) -> Tuple[str, ...]:
        if dedup_fields:
            return tuple(dedup_fields)
        if hasattr(model, "deduplication_fields"):
            fields = tuple(model.deduplication_fields())  # type: ignore[attr-defined]
            if fields:
                return fields
        return ("source", "source_id")

    def _existing_keys(
        self,
        session: Session,
        model: Type[ModelType],
        dedup_fields: Tuple[str, ...],
        keys: Sequence[Tuple[Any, ...]],
    ) -> set[Tuple[Any, ...]]:
        if not keys:
            return set()
        if len(dedup_fields) == 1:
            column = getattr(model, dedup_fields[0])
            values = [key[0] for key in keys]
            stmt = select(column).where(column.in_(values))
            result = { (value,) for value in session.exec(stmt).all() }
            return result
        columns = tuple(getattr(model, field) for field in dedup_fields)
        stmt = select(*columns).where(tuple_(*columns).in_(keys))
        return {tuple(row) for row in session.exec(stmt).all()}

    def _key_filter(
        self,
        model: Type[ModelType],
        dedup_fields: Tuple[str, ...],
        key: Tuple[Any, ...],
    ):
        conditions = [getattr(model, field) == value for field, value in zip(dedup_fields, key)]
        return and_(*conditions)

    def _merge_records(
        self,
        session: Session,
        model: Type[ModelType],
        dedup_fields: Tuple[str, ...],
        existing_keys: set[Tuple[Any, ...]],
        pending: MutableMapping[Tuple[Any, ...], ModelType],
        update_fields: Optional[Sequence[str]],
    ) -> None:
        if not existing_keys:
            return
        fields_to_update = tuple(update_fields or ())
        for key in existing_keys:
            record = pending.get(key)
            if record is None:
                continue
            stmt = select(model).where(self._key_filter(model, dedup_fields, key)).limit(1)
            existing = session.exec(stmt).one()
            if fields_to_update:
                for field in fields_to_update:
                    setattr(existing, field, getattr(record, field))
            else:
                # Default update strategy: refresh mutable fields.
                existing.content = record.content
                existing.summary = record.summary
                existing.tags = record.tags
                existing.categories = record.categories
                existing.metadata = record.metadata
                existing.sentiment = record.sentiment
            existing.fetched_at = record.fetched_at
            existing.updated_at = datetime.utcnow()

    def bulk_upsert(
        self,
        model: Type[ModelType],
        records: Sequence[RecordInput],
        *,
        dedup_fields: Optional[Sequence[str]] = None,
        update_fields: Optional[Sequence[str]] = None,
    ) -> Tuple[int, int]:
        """Insert a batch of records with deduplication.

        Returns a tuple ``(inserted, updated)``.
        """

        if not records:
            return (0, 0)
        normalized = self._normalize_records(model, records)
        keys_to_records: dict[Tuple[Any, ...], ModelType] = {}
        dedup = self._dedup_fields(model, dedup_fields)
        for record in normalized:
            key = tuple(getattr(record, field) for field in dedup)
            previous = keys_to_records.get(key)
            if previous is None or record.fetched_at >= previous.fetched_at:
                keys_to_records[key] = record

        with self.session_scope() as session:
            existing = self._existing_keys(session, model, dedup, list(keys_to_records.keys()))
            inserts = [record for key, record in keys_to_records.items() if key not in existing]
            for record in inserts:
                session.add(record)
            self._merge_records(session, model, dedup, existing, keys_to_records, update_fields)
            inserted = len(inserts)
            updated = len(existing)
        return inserted, updated

    def delete_by_source(self, model: Type[ModelType], source: str) -> int:
        with self.session_scope() as session:
            stmt = select(model).where(model.source == source)
            records = session.exec(stmt).all()
            for record in records:
                session.delete(record)
            return len(records)


__all__ = ["ContentRepository"]
