"""Print a macOS user LaunchAgent definition for the schedule importer."""

import argparse
import os
import plistlib
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--institution", required=True)
    parser.add_argument("--term", required=True)
    parser.add_argument("--career", default="Undergraduate")
    parser.add_argument("--also-refresh", action="append", nargs=3, default=[],
                        metavar=("INSTITUTION", "TERM", "CAREER"),
                        help="Refresh this additional selection after the primary one (repeatable)")
    parser.add_argument("--interval-seconds", type=int, default=86400)
    args = parser.parse_args()
    if args.interval_seconds < 1:
        parser.error("--interval-seconds must be positive")

    root = Path(__file__).resolve().parents[1]
    log_dir = Path.home() / "Library" / "Logs"
    definition = {
        "Label": "local.cuny-schedule.refresh",
        "ProgramArguments": [
            sys.executable, "-m", "src.schedule_lookup", "--refresh",
            "--institution", args.institution, "--term", args.term, "--career", args.career,
        ],
        "WorkingDirectory": str(root),
        "RunAtLoad": True,
        "StartInterval": args.interval_seconds,
        "StandardOutPath": str(log_dir / "cuny-schedule-refresh.jsonl"),
        "StandardErrorPath": str(log_dir / "cuny-schedule-refresh.err"),
    }
    for selection in args.also_refresh:
        definition["ProgramArguments"].extend(["--also-refresh", *selection])
    if "DATABASE_URL" in os.environ:
        definition["EnvironmentVariables"] = {"DATABASE_URL": os.environ["DATABASE_URL"]}
    plistlib.dump(definition, sys.stdout.buffer)


if __name__ == "__main__":
    main()
