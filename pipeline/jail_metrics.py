"""Phase 5: turn the daily DOC snapshots into public, aggregate-only metrics.

Run from the repository root:  python -m pipeline.jail_metrics
Reads:  data/raw/doc_daily/YYYY/YYYY-MM-DD/*.parquet   (private archive)
Writes: data/public/jail_daily.csv        (safe to publish)
"""
import pathlib
import sys

import pandas as pd

ARCHIVE = pathlib.Path("data/raw/doc_daily")
OUT = pathlib.Path("data/public/jail_daily.csv")
MIN_CELL = 10  # publish no count smaller than this


def load_snapshots(folder: pathlib.Path = ARCHIVE) -> pd.DataFrame:
    files = sorted(folder.glob("*/*/*.parquet"))
    if not files:
        sys.exit("No snapshots found. Run pipeline.doc_snapshot first.")
    frames = [pd.read_parquet(f, columns=["inmateid", "admitted_dt",
                                          "inmate_status_code", "snapshot_date"])
              for f in files]
    df = pd.concat(frames, ignore_index=True)
    # If a day was saved twice, keep only its latest file (files sort by time).
    return df.drop_duplicates(["snapshot_date", "inmateid"], keep="last")


def daily_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """One row per snapshot day: population, admissions, discharges, stays."""
    df = df.copy()
    df["snapshot_date"] = pd.to_datetime(df["snapshot_date"])
    df["admit_day"] = pd.to_datetime(df["admitted_dt"], errors="coerce").dt.normalize()
    df["days_in"] = (df["snapshot_date"] - df["admit_day"]).dt.days

    rows, prev_ids, prev_day, seen = [], None, None, {}
    for day, today in df.groupby("snapshot_date", sort=True):
        ids = set(today["inmateid"])
        gap = (day - prev_day).days if prev_day is not None else None
        exact = gap == 1  # admissions/discharges are exact only day to day
        admits = len(ids - prev_ids) if prev_ids is not None else None
        leaves = len(prev_ids - ids) if prev_ids is not None else None

        # Readmission: an ID seen before, now back with a new admission date.
        readmits = 0
        for pid, adm in zip(today["inmateid"], today["admit_day"]):
            earlier = seen.get(pid)
            if earlier is not None and pd.notna(adm) and adm > earlier:
                readmits += 1
            seen[pid] = adm

        rows.append({
            "date": day.date().isoformat(),
            "population": len(ids),
            "admissions": admits,
            "discharges": leaves,
            "readmissions": readmits if prev_ids is not None else None,
            "days_since_last_snapshot": gap,
            "flows_exact": exact,
            "median_days_in_custody": float(today["days_in"].median()),
            "held_over_1_year": int((today["days_in"] > 365).sum()),
        })
        prev_ids, prev_day = ids, day
    out = pd.DataFrame(rows)
    whole = ["admissions", "discharges", "readmissions", "days_since_last_snapshot"]
    out[whole] = out[whole].astype("Int64")  # whole numbers, blanks allowed
    return out


def suppress_small(table: pd.DataFrame, count_cols: list[str]) -> pd.DataFrame:
    """Blank out counts between 1 and MIN_CELL - 1 so no one can be singled out."""
    out = table.copy()
    for col in count_cols:
        values = pd.to_numeric(out[col], errors="coerce").astype("Int64")
        out[col] = values.astype("object")
        out.loc[(values > 0) & (values < MIN_CELL), col] = f"<{MIN_CELL}"
    return out


def main() -> int:
    metrics = daily_metrics(load_snapshots())
    metrics = suppress_small(metrics, ["admissions", "discharges",
                                       "readmissions", "held_over_1_year"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(OUT, index=False)
    print(f"Wrote {len(metrics)} days to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
