from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import TypeAdapter

from .models import Course

app = FastAPI(
    title="Brooklyn College Course API",
    description="Look up catalog courses and their scheduled sections. "
    "The starter dataset covers ACCT 2001 in Fall 2024.",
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
