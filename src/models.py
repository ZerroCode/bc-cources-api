from pydantic import BaseModel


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
