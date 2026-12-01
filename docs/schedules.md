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

## Discover choices and import a full schedule

List institution codes and names alongside the available terms. Then pass a college’s name or code and the displayed term label to discover its subject codes and career labels.

```sh
python -m src.schedule_lookup --discover
python -m src.schedule_lookup --discover --institution "Brooklyn College" --term "2026 Fall Term"
python -m src.schedule_lookup --all-subjects --institution "Brooklyn College" --term "2026 Fall Term" --career Undergraduate
```

The batch command saves each subject separately and waits one second before each subject lookup. Its JSON report lists every discovered subject as `imported`, `empty`, or `failed`. A verified empty result replaces that subject’s previous sections with an empty schedule. A failed subject retains its last successful snapshot and the batch continues. The command exits with status 1 if any subject failed. To retry just that subject, use `--subject CODE --save` with the same college, term, and career.

## Check coverage

```sh
curl 'http://127.0.0.1:8000/v1/coverage?institution=BKL01&term=2026%20Fall%20Term&career=Undergraduate'
```

Each row identifies a successfully imported institution, term, subject, and career, with its section count and last successful import time (`imported_at`). All four filters are optional. A count of zero means the latest successful search returned no sections. An absent row means that combination has never been successfully imported.

## Find open sections by instructional mode

Combine the optional `status`, `mode`, and `career` filters with any institution, term, or subject filters. These three filters match whole labels and ignore case.

```sh
curl 'http://127.0.0.1:8000/v1/sections?status=open&mode=Online%20Asynchronous&career=Undergraduate'
```

A section’s `status` is the CUNY enrollment label at import time. It is `null` when the source supplied no label or the snapshot predates status collection. A status filter excludes those unknowns. Check the matching institution, term, subject, and career in `/v1/coverage` for the last successful import time.

## Search by title or catalog number

Use `q` to match part of a course title across imported colleges. Matching ignores case. Use `catalog_number` for an exact string match, including leading zeros and suffixes. Both filters combine with the other section filters.

```sh
curl 'http://127.0.0.1:8000/v1/sections?q=philosophy&term=2026%20Fall%20Term'
curl 'http://127.0.0.1:8000/v1/sections?institution=QNS01&subject=PHIL&catalog_number=101&status=open'
```
