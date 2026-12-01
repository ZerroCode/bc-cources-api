from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import TypeAdapter

from .models import Course, ImportCoverage, ScheduleSection
from .storage import read_coverage, read_sections

app = FastAPI(
    title="CUNY Course Schedule API",
    description="Query imported class schedules across CUNY institutions.",
)

snapshot = Path(__file__).with_name("data") / "courses.json"
courses = TypeAdapter(list[Course]).validate_json(snapshot.read_bytes())


@app.get("/v1/courses")
def list_courses(subject: str | None = None) -> list[Course]:
    if subject is None:
        return courses
    return [course for course in courses if course.subject == subject.strip().upper()]


@app.get("/v1/courses/{course_id}")
def get_course(course_id: str) -> Course:
    for course in courses:
        if course.id == course_id:
            return course
    raise HTTPException(status_code=404, detail="Course not found")


@app.get("/v1/sections")
def list_sections(
    institution: str | None = None, term: str | None = None, subject: str | None = None,
    status: str | None = None, mode: str | None = None, career: str | None = None,
    q: str | None = None, catalog_number: str | None = None,
) -> list[ScheduleSection]:
    return read_sections(
        institution, term, subject, status=status, mode=mode, career=career,
        q=q, catalog_number=catalog_number,
    )


@app.get("/v1/coverage")
def list_coverage(
    institution: str | None = None, term: str | None = None,
    subject: str | None = None, career: str | None = None,
) -> list[ImportCoverage]:
    return read_coverage(institution, term, subject, career)
