"""Daily check that every data feed is still fresh. Exit code 1 = something is stale.

Run from the repository root:  python -m pipeline.health_check
"""
import datetime as dt
import json
import pathlib
import sys

import pandas as pd

JAIL = pathlib.Path("data/public/jail_daily.csv")
STATE = pathlib.Path("data/public/source_state.json")
MAX_JAIL_AGE_DAYS = 3      # DOC posts daily; allow for weekends and delays
MAX_NYPD_AGE_DAYS = 150    # quarterly files plus about two months of lag


def main() -> int:
    today = dt.date.today()
    problems = []

    if JAIL.exists():
        last = pd.to_datetime(pd.read_csv(JAIL)["date"]).max().date()
        age = (today - last).days
        print(f"Jail metrics: last snapshot {last} ({age} days old)")
        if age > MAX_JAIL_AGE_DAYS:
            problems.append(f"Jail data is {age} days old")
    else:
        problems.append("data/public/jail_daily.csv is missing")

    if STATE.exists():
        for name, stamp in json.loads(STATE.read_text()).items():
            if not stamp:
                problems.append(f"{name}: no update time recorded")
                continue
            updated = dt.datetime.fromtimestamp(stamp, dt.timezone.utc).date()
            age = (today - updated).days
            print(f"{name}: NYPD last updated {updated} ({age} days ago)")
            if age > MAX_NYPD_AGE_DAYS:
                problems.append(f"{name} has not been updated for {age} days")
    else:
        problems.append("data/public/source_state.json is missing")

    for p in problems:
        print(f"PROBLEM: {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
