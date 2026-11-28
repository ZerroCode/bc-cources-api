# Brooklyn College Course API

A read-only FastAPI service for looking up Brooklyn College courses and their scheduled sections. A catalog course describes what students study and how many credits they earn. A section describes one offering in a particular term, including its class number, instructional mode, and meeting times.

The starter serves a bundled snapshot of **ACCT 2001, Principles of Accounting I (Financial)**, with two Fall 2024 sections. One met online on Mondays and Wednesdays. The other was asynchronous and has an empty meeting list. The records come from the [2024–2025 undergraduate bulletin, p. 86](https://www.brooklyn.edu/wp-content/uploads/2024-2025-Undergraduate-Bulletin.pdf#page=89) and the [Fall 2024 course schedule, p. 1](https://www.brooklyn.edu/wp-content/uploads/REG-Course-Schedule-Fall-2024.pdf#page=1).

The project aims to import catalog editions and term schedules into PostgreSQL and serve the latest successful import through the API. A command-line lookup retrieves live schedules for one undergraduate subject at a time. Catalog imports, scheduled refreshes, and database storage are planned. The intended sources are the [Brooklyn College bulletins](https://www.brooklyn.edu/registrar/bulletins/) and [CUNY Global Class Search](https://globalsearch.cuny.edu/CFGlobalSearchTool/search.jsp).

## Run locally

Use Python 3.11 or newer. From the repository root, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
fastapi dev src/main.py
```

Open the [interactive API docs](http://127.0.0.1:8000/docs), or query the running service from another terminal:

```sh
curl 'http://127.0.0.1:8000/v1/courses?subject=ACCT'
curl 'http://127.0.0.1:8000/v1/courses/acct-2001'
```

| Route | Result |
| --- | --- |
| `GET /v1/courses` | Lists courses with their sections. The optional `subject` filter ignores case. A search with no matches returns an empty list. |
| `GET /v1/courses/{course_id}` | Returns a course by the ID from the list, or HTTP 404 for an unknown ID. |

## Development

The routes live in `src/main.py`, the response models in `src/models.py`, and the sample records in `src/data/courses.json`. The app validates the snapshot when it loads. Keep catalog numbers and class numbers as strings so that leading zeros and suffixes survive.

Run the API checks from the repository root with the virtual environment active:

```sh
python -m unittest discover -s tests -v
```

## Look up a live schedule

With the dependencies installed, run a one-subject undergraduate search from the repository root. Use the term label displayed by CUNY and the subject code for Brooklyn College. [CUNY Global Class Search](https://globalsearch.cuny.edu/CFGlobalSearchTool/search.jsp)

```sh
python -m src.schedule_lookup --term "2026 Fall Term" --subject ACCT
```

The command submits the institution and term, then the subject and career in the same HTTP session. It includes closed sections and prints JSON to standard output after checking the returned section count against CUNY’s summary. Each row is validated against the `ScheduleSection` model in `src/models.py`. It preserves the full section label and the source meeting text, including `TBA`. The API continues to serve its bundled snapshot.

A lookup on November 27, 2026 returned 60 sections. For ACCT 2001, class `41351` had section label `EMW8-LEC Regular` and meeting time `MoWe 8:00PM - 9:15PM`. Class `41365` was online asynchronous with `TBA` in the time column. The offline parser tests use a two-row excerpt from that result.
