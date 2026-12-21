"""Phase 4: flag precinct and crime-type counts that moved more than chance explains.

Input: a table with columns dataset, precinct, offense, year, quarter, count
       (built by pipeline.nypd_refresh into data/public/precinct_quarter.csv)
Output: data/public/alerts_latest.csv
Run from the repository root:  python -m pipeline.alerts
"""
import pathlib
import sys

import pandas as pd
from scipy.stats import poisson

SOURCE = pathlib.Path("data/public/precinct_quarter.csv")
OUT = pathlib.Path("data/public/alerts_latest.csv")
BASELINE_YEARS = 3     # compare with the same quarter in the 3 prior years
MIN_EXPECTED = 5       # skip cells too small to test fairly
MIN_PCT_CHANGE = 25    # ignore moves smaller than 25 percent
FDR = 0.05             # accept that about 5% of the flags are false alarms
# The 116th Precinct was carved from the 105th and 113th in December 2024, so their
# baselines mix old and new borders until three full years have passed.
BOUNDARY_CHANGE = {105, 113, 116}
CLEAN_BASELINE_FROM = 2028


def poisson_two_sided(observed: int, expected: float) -> float:
    """Chance of a count this far from 'expected' if nothing really changed."""
    upper = poisson.sf(observed - 1, expected)   # P(X >= observed)
    lower = poisson.cdf(observed, expected)      # P(X <= observed)
    return float(min(1.0, 2 * min(upper, lower)))


def benjamini_hochberg(pvalues: pd.Series, q: float = FDR) -> pd.Series:
    """True where a p-value survives the false discovery rate correction."""
    order = pvalues.sort_values()
    m = len(order)
    thresholds = q * (pd.Series(range(1, m + 1), index=order.index) / m)
    passing = order <= thresholds
    if not passing.any():
        return pd.Series(False, index=pvalues.index)
    cutoff = order[passing].max()
    return pvalues <= cutoff


def build_alerts(counts: pd.DataFrame) -> pd.DataFrame:
    counts = counts.copy()
    counts["period"] = counts["year"] * 4 + counts["quarter"] - 1
    latest = counts["period"].max()
    year, quarter = divmod(latest, 4)
    quarter += 1

    now = counts[counts["period"] == latest]
    base = counts[(counts["quarter"] == quarter)
                  & counts["year"].between(year - BASELINE_YEARS, year - 1)]
    keys = ["dataset", "precinct", "offense"]
    expected = (base.groupby(keys)["count"].sum() / BASELINE_YEARS).rename("expected")
    table = now.set_index(keys)[["count"]].join(expected, how="outer")
    table["count"] = table["count"].fillna(0).astype(int)
    table["expected"] = table["expected"].fillna(0)
    table = table[table["expected"] >= MIN_EXPECTED].reset_index()
    if year < CLEAN_BASELINE_FROM:
        table = table[~table["precinct"].isin(BOUNDARY_CHANGE)]

    table["pct_change"] = 100 * (table["count"] - table["expected"]) / table["expected"]
    table["p_value"] = [poisson_two_sided(o, e)
                        for o, e in zip(table["count"], table["expected"])]
    table["significant"] = benjamini_hochberg(table["p_value"])
    flagged = table[table["significant"] & (table["pct_change"].abs() >= MIN_PCT_CHANGE)]
    flagged = flagged.assign(year=year, quarter=quarter)
    flagged["sentence"] = [
        f"{off.title()} {ds} in precinct {pct}: {cnt} in Q{quarter} {year} vs a "
        f"typical {exp:.0f} (Q{quarter} average, {year - BASELINE_YEARS}-"
        f"{year - 1}), {chg:+.0f}%."
        for ds, pct, off, cnt, exp, chg in zip(
            flagged["dataset"], flagged["precinct"], flagged["offense"],
            flagged["count"], flagged["expected"], flagged["pct_change"])]
    return flagged.sort_values("pct_change", key=abs, ascending=False)


def main() -> int:
    alerts = build_alerts(pd.read_csv(SOURCE))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    alerts.to_csv(OUT, index=False)
    print(f"{len(alerts)} alerts written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
