# Database setup and testing

## Storage

The default database is `schedules.sqlite3` in the repository root. For PostgreSQL, set `DATABASE_URL` to a SQLAlchemy URL such as `postgresql+psycopg://user:password@localhost:5432/cuny` for both the importer and the API. Create the database first. The application creates its snapshot table.

## Run the tests

From the repository root with the project virtual environment active, run the test suite.

```sh
python -m unittest discover -s tests -v
```

## Scheduled refreshes

Run one refresh from the repository root with the same Python environment and `DATABASE_URL` as the API. By default both use the SQLite database in the checkout.

```sh
python -m src.schedule_lookup --refresh --institution MHC01 --term "2026 Fall Term" --career Undergraduate
```

Each run discovers the current subjects and uses the same paced importer as `--all-subjects`. Its single-line JSON report includes UTC start and finish times, counts of imported, empty, and failed subjects, and each subject’s result. A discovery failure records a run-level error with zero processed subjects. A partial or failed run exits with status 1. Check the last successful import of each subject through `/v1/coverage`.

Refreshes for the same institution and term share a lock across careers. An overlapping batch reports `skipped_overlap` and exits successfully. SQLite uses a local POSIX file lock beside the database. PostgreSQL uses a transaction-level advisory lock shared by workers connected to the same database. Both release on process exit. A failed subject retains its previous sections and coverage timestamp.

### Daily refresh on macOS

With the virtual environment active, install one user LaunchAgent. This example runs immediately and every 24 hours while the user agent is active. Set `--interval-seconds` to change the interval. If you use PostgreSQL, export the API’s `DATABASE_URL` before generating the agent. The generated file includes that value, so keep it private.

```sh
mkdir -p ~/Library/LaunchAgents ~/Library/Logs
agent=~/Library/LaunchAgents/local.cuny-schedule.refresh.plist
(umask 077 && python scripts/refresh_launch_agent.py --institution MHC01 --term "2026 Fall Term" > "$agent")
launchctl bootstrap "gui/$(id -u)" "$agent"
```

Read the latest run with `tail -1 ~/Library/Logs/cuny-schedule-refresh.jsonl`. Startup and interpreter errors go to `~/Library/Logs/cuny-schedule-refresh.err`. To change the institution, term, interval, or database, unload the agent, regenerate the file, and bootstrap it again. To disable future refreshes, unload and remove the agent:

```sh
launchctl bootout "gui/$(id -u)/local.cuny-schedule.refresh"
rm ~/Library/LaunchAgents/local.cuny-schedule.refresh.plist
```

On a Linux host, use the same one-shot refresh command with cron or a systemd timer. Use the checkout as the working directory, its virtual environment’s Python executable, and the API’s database configuration. Append stdout to a persistent JSON Lines log.
