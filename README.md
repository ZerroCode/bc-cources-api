# CUNY Course Schedule API

Look up scheduled sections across CUNY colleges by institution, term, and subject. A command-line importer retrieves one college’s subject schedule from Global Class Search, verifies the reported section count, and publishes it to a local database. FastAPI serves the stored results, including closed sections. [CUNY Global Class Search](https://globalsearch.cuny.edu/CFGlobalSearchTool/search.jsp)

## Import and query schedules

From the repository root, set up Python 3.11 or newer:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Import one subject for two colleges, then start the API:

```sh
python -m src.schedule_lookup --institution BKL01 --term "2026 Fall Term" --subject PHIL --save
python -m src.schedule_lookup --institution QNS01 --term "2026 Fall Term" --subject PHIL --save
fastapi dev src/main.py
```

In a second terminal, query both colleges together or narrow the results to Queens:

```sh
curl 'http://127.0.0.1:8000/v1/sections?term=2026%20Fall%20Term&subject=PHIL'
curl 'http://127.0.0.1:8000/v1/sections?institution=QNS01&term=2026%20Fall%20Term&subject=PHIL'
```

Each section includes the institution code and name, academic career, catalog and class numbers, section label, instructional mode, and meeting text as supplied by CUNY. The institution and subject filters ignore case. Use the displayed term label exactly. An empty result means the database contains no matching imported sections. [Interactive API docs](http://127.0.0.1:8000/docs)

## Refresh and storage

- Use the term and subject choices available for the selected college. The CLI defaults to Brooklyn College and the undergraduate career. Set `--career` to another career offered on the college’s search form. Omit `--save` to preview a lookup as JSON.
- Each successful import replaces the schedule for its institution, term, subject, and career in one transaction. A failed lookup or malformed result leaves the previously stored schedule available.
- The default database is `schedules.sqlite3` in the repository root. For PostgreSQL, set `DATABASE_URL` to a SQLAlchemy URL such as `postgresql+psycopg://user:password@localhost:5432/cuny` for both the importer and the API. Create the database first. The application creates its snapshot table.
- The existing `/v1/courses` and `/v1/courses/{course_id}` routes serve the archived Brooklyn catalog sample. Cross-college schedule imports are available at `/v1/sections`.

## Tests

```sh
python -m unittest discover -s tests -v
```
