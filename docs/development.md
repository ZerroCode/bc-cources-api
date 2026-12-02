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

To refresh multiple colleges in one cycle, add `--also-refresh INSTITUTION TERM CAREER` for each additional selection. Each selection can use its own term and career. For example, to refresh Macaulay followed by Brooklyn in one run, use the following command.

```sh
python -m src.schedule_lookup --refresh --institution MHC01 --term "2026 Fall Term" \
  --also-refresh BKL01 "2026 Fall Term" Undergraduate
```

The importer processes selections in order. For each selection it discovers the current subjects, runs the paced import, and writes one JSON line with the institution, term, career, UTC start and finish times, subject counts, and individual subject results. A discovery failure records an error with zero processed subjects. The cycle continues after a failure and exits with status 1 if any selection failed or partially failed. Check each subject’s last successful import through `/v1/coverage`.

Refreshes for the same institution and term share a lock across careers. If another refresh holds the lock, the importer reports `skipped_overlap` for that selection and continues. A skip counts as a successful exit if all other selections succeed or skip. SQLite uses a local POSIX file lock beside the database. PostgreSQL uses a transaction-level advisory lock shared by workers connected to the same database. Both release on process exit. A failed subject retains its previous sections and coverage timestamp.

### Daily refresh on macOS

With the virtual environment active, install one user LaunchAgent. This example runs immediately and every 24 hours while the user agent is active. Set `--interval-seconds` to change the interval. If you use PostgreSQL, export the API’s `DATABASE_URL` before generating the agent. The generated file includes that value, so keep it private.

```sh
mkdir -p ~/Library/LaunchAgents ~/Library/Logs
agent=~/Library/LaunchAgents/local.cuny-schedule.refresh.plist
(umask 077 && python scripts/refresh_launch_agent.py --institution MHC01 --term "2026 Fall Term" > "$agent")
launchctl bootstrap "gui/$(id -u)" "$agent"
```

The generator accepts the same repeatable `--also-refresh` option. For example, append `--also-refresh BKL01 "2026 Fall Term" Undergraduate` to the generator arguments to schedule Brooklyn after Macaulay under the same LaunchAgent.

Read the latest selection report with `tail -1 ~/Library/Logs/cuny-schedule-refresh.jsonl`. For a completed two-selection cycle, use `tail -2` on that log to see both outcomes. Startup and interpreter errors go to `~/Library/Logs/cuny-schedule-refresh.err`. To change the selections, interval, or database, unload the agent, regenerate the file, and bootstrap it again. To disable future refreshes, unload and remove the agent:

```sh
launchctl bootout "gui/$(id -u)/local.cuny-schedule.refresh"
rm ~/Library/LaunchAgents/local.cuny-schedule.refresh.plist
```

On a Linux host, use the same one-shot refresh command with cron or a systemd timer. Use the checkout as the working directory, its virtual environment’s Python executable, and the API’s database configuration. Append stdout to a persistent JSON Lines log.
