"""Phase 2: rebuild precinct x offense x quarter counts from NYPD open data.

Weekly check (fast, safe to run often):
    python -m pipeline.nypd_refresh
Once a year, after NYPD posts the new Historic files:
    python -m pipeline.nypd_refresh --historic
"""
import io
import json
import pathlib
import sys

import pandas as pd

from pipeline.common import download_csv, download_to_file, source_updated_at

PUBLIC = pathlib.Path("data/public")
STATE = PUBLIC / "source_state.json"
POINTS = pathlib.Path("data/points")

# name: (current-year ID, historic ID, date column, precinct column)
DATASETS = {
    "arrests":    ("uip8-fykc", "8h9b-rp9u", "arrest_date", "arrest_precinct"),
    "complaints": ("5uac-w243", "qgea-i56i", "rpt_dt", "addr_pct_cd"),
}
POINT_COLS = ["ofns_desc", "law_cat_cd", "latitude", "longitude"]


def aggregate(df: pd.DataFrame, name: str) -> pd.DataFrame:
    """Count records per precinct, offense, year and quarter."""
    _, _, date_col, pct_col = DATASETS[name]
    day = pd.to_datetime(df[date_col], errors="coerce", format="mixed")
    out = pd.DataFrame({
        "dataset": name,
        "precinct": pd.to_numeric(df[pct_col], errors="coerce"),
        "offense": df["ofns_desc"].fillna("UNKNOWN").str.strip(),
        "year": day.dt.year,
        "quarter": day.dt.quarter,
    }).dropna(subset=["precinct", "year"])
    out = out.astype({"precinct": int, "year": int, "quarter": int})
    return (out.groupby(["dataset", "precinct", "offense", "year", "quarter"])
               .size().rename("count").reset_index())


def normalise(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    return df


def check_columns(df: pd.DataFrame, name: str) -> None:
    _, _, date_col, pct_col = DATASETS[name]
    missing = {date_col, pct_col, "ofns_desc"} - set(df.columns)
    if missing:
        sys.exit(f"{name}: columns missing {sorted(missing)}. NYPD may have "
                 "changed the dataset; see section 18.")


def rebuild_historic() -> None:
    """Stream each Historic file to disk, then count it in chunks."""
    tmp = pathlib.Path("tmp")
    tmp.mkdir(exist_ok=True)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    parts = []
    for name, (_, hist_id, _, _) in DATASETS.items():
        path = tmp / f"{name}_historic.csv"
        download_to_file(hist_id, path)
        for chunk in pd.read_csv(path, dtype=str, chunksize=500_000):
            chunk = normalise(chunk)
            check_columns(chunk, name)
            parts.append(aggregate(chunk, name))
        path.unlink()  # never keep record-level history in the repository
    hist = pd.concat(parts).groupby(["dataset", "precinct", "offense", "year",
                                     "quarter"], as_index=False)["count"].sum()
    hist.to_csv(PUBLIC / "precinct_quarter_historic.csv", index=False)
    print(f"Historic counts: {len(hist):,} rows")


def refresh_current(force: bool = False) -> bool:
    """Download the Year to Date files if NYPD changed them. Returns True if so."""
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    stamps = {name: source_updated_at(ids[0]) for name, ids in DATASETS.items()}
    if not force and all(stamps[n] and stamps[n] == state.get(n) for n in stamps):
        print("NYPD Year to Date files unchanged; nothing to do.")
        return False

    parts = []
    POINTS.mkdir(parents=True, exist_ok=True)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    for name, (ytd_id, _, date_col, pct_col) in DATASETS.items():
        df = normalise(pd.read_csv(io.BytesIO(download_csv(ytd_id)), dtype=str))
        check_columns(df, name)
        parts.append(aggregate(df, name))
        keep = [c for c in [date_col, pct_col, *POINT_COLS] if c in df.columns]
        df[keep].to_parquet(POINTS / f"{name}_ytd.parquet", index=False)

    current = pd.concat(parts)
    hist_file = PUBLIC / "precinct_quarter_historic.csv"
    hist = pd.read_csv(hist_file) if hist_file.exists() else current.iloc[0:0]
    # The current year comes only from Year to Date, replaced in full each time,
    # so corrections and records NYPD removed (for example sealed cases) vanish.
    # Stray older dates in the Year to Date file are ignored.
    this_year = int(current["year"].max())
    current = current[current["year"] == this_year]
    combined = pd.concat([hist[hist["year"] != this_year], current])
    combined.to_csv(PUBLIC / "precinct_quarter.csv", index=False)

    STATE.write_text(json.dumps(stamps, indent=2))
    print(f"Combined counts: {len(combined):,} rows")
    return True


if __name__ == "__main__":
    if "--historic" in sys.argv:
        rebuild_historic()
    refresh_current(force="--force" in sys.argv or "--historic" in sys.argv)
