# CUNY Course Schedule API

Search imported CUNY class sections by college, term, subject, and enrollment status. Results include course titles, class numbers, and meeting times from [CUNY Global Class Search](https://globalsearch.cuny.edu/CFGlobalSearchTool/search.jsp).

**[Open the live API docs](https://cuny-courses-api.onrender.com/docs)** to try a request in your browser. Check which subjects have been imported and when they were last updated in [live coverage](https://cuny-courses-api.onrender.com/v1/coverage). An empty coverage list means the hosted database has no imported schedules yet.

This request lists the imported Fall 2026 Philosophy sections at Brooklyn College.

```sh
curl 'https://cuny-courses-api.onrender.com/v1/sections?institution=BKL01&subject=PHIL&term=2026%20Fall%20Term'
```

## Quick start

To run the API on your own computer, set up Python 3.11 or newer from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Import a schedule and start the API from the same terminal.

```sh
python -m src.schedule_lookup --institution BKL01 --term "2026 Fall Term" --subject PHIL --save
fastapi dev src/main.py
```

With the local server running, open the [local API docs](http://127.0.0.1:8000/docs) or browse [locally imported sections](http://127.0.0.1:8000/v1/sections).

## Guides

- [Import and query schedules](docs/schedules.md) covers college selection, repeat imports, and API filters.
- [Database setup and testing](docs/development.md) covers SQLite, PostgreSQL, scheduled refreshes, and the test suite.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
