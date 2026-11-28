# Database setup and testing

## Storage

The default database is `schedules.sqlite3` in the repository root. For PostgreSQL, set `DATABASE_URL` to a SQLAlchemy URL such as `postgresql+psycopg://user:password@localhost:5432/cuny` for both the importer and the API. Create the database first. The application creates its snapshot table.

## Run the tests

From the repository root with the project virtual environment active, run the test suite.

```sh
python -m unittest discover -s tests -v
```
