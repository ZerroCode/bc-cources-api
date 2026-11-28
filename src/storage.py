"""Publish each complete CUNY search result as one atomic database update."""

import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from sqlalchemy import JSON, Column, DateTime, MetaData, String, Table, create_engine, select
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
    engine = create_engine(os.environ.get("DATABASE_URL", f"sqlite:///{path}"))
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


def read_sections(institution: str | None, term: str | None, subject: str | None):
    query = select(snapshots.c.sections).order_by(*snapshots.primary_key)
    if institution is not None:
        query = query.where(snapshots.c.institution == institution.strip().upper())
    if term is not None:
        query = query.where(snapshots.c.term == term)
    if subject is not None:
        query = query.where(snapshots.c.subject == subject.strip().upper())
    with database().connect() as connection:
        return [row for snapshot in connection.scalars(query) for row in snapshot]
