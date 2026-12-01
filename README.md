# CUNY Course Schedule API

Look up scheduled sections across CUNY colleges by institution, term, and subject. A command-line importer retrieves one college’s subject schedule from Global Class Search, verifies the reported section count, and publishes it to a local database. FastAPI serves the stored results, including closed sections. [CUNY Global Class Search](https://globalsearch.cuny.edu/CFGlobalSearchTool/search.jsp)

## Quick start

From the repository root, set up Python 3.11 or newer:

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

Browse imported sections at [GET /v1/sections](http://127.0.0.1:8000/v1/sections) or explore the [interactive API docs](http://127.0.0.1:8000/docs).

## Guides

- [Import and query schedules](docs/schedules.md) covers college selection, repeat imports, and API filters.
- [Database setup and testing](docs/development.md) covers SQLite, PostgreSQL, scheduled refreshes, and the test suite.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.