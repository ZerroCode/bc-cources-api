# Import and query schedules

Run these commands from the repository root after completing the Python setup in the [quick start](../README.md#quick-start).

## Import a subject across colleges

Use the term and subject choices available for the selected college. The CLI defaults to Brooklyn College and the undergraduate career. Set `--career` to another career offered on the college’s search form. Omit `--save` to preview a lookup as JSON.

Import Philosophy for Brooklyn and Queens, then start the API.

```sh
python -m src.schedule_lookup --institution BKL01 --term "2026 Fall Term" --subject PHIL --save
python -m src.schedule_lookup --institution QNS01 --term "2026 Fall Term" --subject PHIL --save
fastapi dev src/main.py
```

## Query sections

In a second terminal, query both colleges together or narrow the results to Queens:

```sh
curl 'http://127.0.0.1:8000/v1/sections?term=2026%20Fall%20Term&subject=PHIL'
curl 'http://127.0.0.1:8000/v1/sections?institution=QNS01&term=2026%20Fall%20Term&subject=PHIL'
```

Each section includes the institution code and name, academic career, catalog and class numbers, section label, instructional mode, and meeting text as supplied by CUNY. The institution and subject filters ignore case. Use the displayed term label exactly. An empty result means the database contains no matching imported sections. [Interactive API docs](http://127.0.0.1:8000/docs)

The existing `/v1/courses` and `/v1/courses/{course_id}` routes serve the archived Brooklyn catalog sample. Cross-college schedule imports are available at `/v1/sections`.

## Refresh a schedule

Each successful import replaces the schedule for its institution, term, subject, and career in one transaction. A failed lookup or malformed result leaves the previously stored schedule available.
