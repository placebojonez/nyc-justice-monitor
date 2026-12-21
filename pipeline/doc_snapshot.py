"""Phase 1: save one copy of the DOC 'Daily Inmates In Custody' dataset per update.

Run from the repository root:  python -m pipeline.doc_snapshot
"""
import datetime as dt
import hashlib
import io
import pathlib
import sys
from zoneinfo import ZoneInfo

import pandas as pd

from pipeline.common import download_csv, source_updated_at

DATASET_ID = "7479-ugqb"
ARCHIVE = pathlib.Path("data/raw/doc_daily")
MANIFEST = ARCHIVE / "manifest.csv"
MIN_ROWS, MAX_ROWS = 2_000, 30_000  # NYC jails hold roughly 6,000-8,000 people
REQUIRED = {"inmateid", "admitted_dt", "inmate_status_code", "top_charge"}
NEW_YORK = ZoneInfo("America/New_York")


def load_manifest() -> pd.DataFrame:
    if MANIFEST.exists():
        return pd.read_csv(MANIFEST, dtype=str)
    return pd.DataFrame(columns=["fetched_at_utc", "source_updated_utc",
                                 "snapshot_date", "rows", "sha256", "file"])


def main() -> int:
    fetched = dt.datetime.now(dt.timezone.utc)
    updated = source_updated_at(DATASET_ID)
    updated_utc = (dt.datetime.fromtimestamp(updated, dt.timezone.utc)
                   if updated else None)

    raw = download_csv(DATASET_ID)
    df = pd.read_csv(io.BytesIO(raw), dtype=str)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

    # 1. Sanity checks: stop loudly instead of saving bad data.
    missing = REQUIRED - set(df.columns)
    if missing:
        print(f"ERROR: columns missing from the download: {sorted(missing)}")
        return 1
    if not MIN_ROWS <= len(df) <= MAX_ROWS:
        print(f"ERROR: {len(df)} rows is outside {MIN_ROWS}-{MAX_ROWS}")
        return 1

    # 2. Fingerprint the content, ignoring row order.
    canonical = df.sort_values(list(df.columns)).to_csv(index=False).encode()
    sha = hashlib.sha256(canonical).hexdigest()

    manifest = load_manifest()
    if len(manifest) and manifest["sha256"].iloc[-1] == sha:
        print("Same content as the last snapshot: DOC has not updated yet.")
        return 0

    # 3. Name the snapshot by the publisher's update date (fallback: today, ET).
    stamp = updated_utc or fetched
    snap_date = stamp.astimezone(NEW_YORK).date()
    out_dir = ARCHIVE / str(snap_date.year) / snap_date.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"doc_{fetched:%Y%m%dT%H%M%SZ}.parquet"
    df["snapshot_date"] = snap_date.isoformat()
    df.to_parquet(out_file, index=False)

    row = {"fetched_at_utc": fetched.isoformat(timespec="seconds"),
           "source_updated_utc": updated_utc.isoformat() if updated_utc else "",
           "snapshot_date": snap_date.isoformat(), "rows": str(len(df)),
           "sha256": sha, "file": str(out_file)}
    manifest = pd.concat([manifest, pd.DataFrame([row])], ignore_index=True)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    manifest.to_csv(MANIFEST, index=False)
    print(f"Saved {len(df):,} rows to {out_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
