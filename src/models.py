from datetime import datetime

from pydantic import BaseModel, Field


class ScheduleSection(BaseModel):
    """One section as reported by CUNY Global Class Search."""

    institution: str
    institution_name: str
    career: str
    term: str
    subject: str
    catalog_number: str
    title: str
    class_number: str = Field(pattern=r"^\d+$")
    section: str = Field(min_length=1)
    days_and_times: list[str]
    mode: str
    status: str | None = None


class Meeting(BaseModel):
    days: list[str]
    start: str
    end: str


class Section(BaseModel):
    term: str
    class_number: str
    section: str
    mode: str
    meetings: list[Meeting]


class Course(BaseModel):
    id: str
    subject: str
    catalog_number: str
    title: str
    credits: float
    catalog_edition: str
    sections: list[Section]


class ImportCoverage(BaseModel):
    institution: str
    term: str
    subject: str
    career: str
    section_count: int
    imported_at: datetime
