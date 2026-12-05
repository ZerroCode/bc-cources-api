"""Publish each complete CUNY search result as one atomic database update."""

import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from pydantic_core import from_json
from sqlalchemy import JSON, Column, DateTime, MetaData, String, Table, create_engine, func, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .models import ScheduleSection

metadata = MetaData()
snapshots = Table(
    "schedule_snapshots", metadata,
    Column("institution", String, primary_key=True),
    Column("term", String, primary_key=True),
    Column("subject", String, primary_key=True),
    Column("career", String, primary_key=True),
    Column("imported_at", DateTime(timezone=True), nullable=False),
    Column("sections", JSON, nullable=False),
)


@lru_cache
def database():
    path = Path(__file__).resolve().parents[1] / "schedules.sqlite3"
    url = os.environ.get("DATABASE_URL", f"sqlite:///{path}")
    engine = create_engine(url, json_deserializer=from_json)
    metadata.create_all(engine)
    return engine


def save_snapshot(institution: str, term: str, subject: str, career: str, sections: list[ScheduleSection]):
    engine = database()
    insert = postgres_insert if engine.dialect.name == "postgresql" else sqlite_insert
    statement = insert(snapshots).values(
        institution=institution, term=term, subject=subject, career=career,
        imported_at=datetime.now(timezone.utc), sections=[row.model_dump() for row in sections],
    )
    with engine.begin() as connection:
        connection.execute(statement.on_conflict_do_update(
            index_elements=list(snapshots.primary_key),
            set_={"sections": statement.excluded.sections, "imported_at": statement.excluded.imported_at},
        ))


def filter_snapshots(query, institution, term, subject):
    if institution is not None:
        query = query.where(snapshots.c.institution == institution.strip().upper())
    if term is not None:
        query = query.where(snapshots.c.term == term)
    if subject is not None:
        query = query.where(snapshots.c.subject == subject.strip().upper())
    return query.order_by(*snapshots.primary_key)


def read_sections(institution: str | None, term: str | None, subject: str | None, *,
                  status: str | None = None, mode: str | None = None, career: str | None = None,
                  q: str | None = None, catalog_number: str | None = None):
    query = filter_snapshots(select(snapshots.c.sections), institution, term, subject)
    if career is not None:
        query = query.where(func.lower(snapshots.c.career) == career.strip().lower())
    title_query = q.strip().casefold() if q else ""
    filters = {key: value.strip().casefold() for key, value in (("status", status), ("mode", mode))
               if value is not None}
    rows = []
    with database().connect() as connection:
        for sections in connection.scalars(query):
            if catalog_number is not None:
                sections = [row for row in sections if row["catalog_number"] == catalog_number]
            if title_query:
                sections = [row for row in sections if title_query in row["title"].casefold()]
            for key, value in filters.items():
                sections = [row for row in sections
                            if isinstance(row.get(key), str) and row[key].casefold() == value]
            rows.extend(sections)
    return rows


def read_coverage(institution, term, subject, career):
    # Both supported databases implement json_array_length on JSON columns.
    fields = select(*snapshots.primary_key, snapshots.c.imported_at,
                    func.json_array_length(snapshots.c.sections).label("section_count"))
    query = filter_snapshots(fields, institution, term, subject)
    if career is not None:
        query = query.where(snapshots.c.career == career)
    with database().connect() as connection:
        rows = [dict(row) for row in connection.execute(query).mappings()]
    for row in rows:
        # SQLite drops timezone information on storage. Imports are written in UTC.
        if row["imported_at"].tzinfo is None:
            row["imported_at"] = row["imported_at"].replace(tzinfo=timezone.utc)
    return rows
