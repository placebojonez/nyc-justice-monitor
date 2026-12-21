"""Checks for the analysis logic. Run with:  python -m pytest -q"""
import pandas as pd

from pipeline.alerts import benjamini_hochberg, build_alerts, poisson_two_sided
from pipeline.jail_metrics import daily_metrics, suppress_small
from pipeline.nypd_refresh import aggregate


def test_poisson_no_change_is_not_significant():
    assert poisson_two_sided(10, 10) > 0.9


def test_poisson_tripling_is_significant():
    assert poisson_two_sided(30, 10) < 0.001


def test_benjamini_hochberg_cutoff():
    p = pd.Series([0.01, 0.2, 0.03])
    assert benjamini_hochberg(p).tolist() == [True, False, True]


def test_alerts_flags_real_jump_only():
    rows = []
    for year in (2023, 2024, 2025):
        rows += [("complaints", 75, "ROBBERY", year, 3, 100),
                 ("complaints", 1, "ROBBERY", year, 3, 20),
                 ("complaints", 5, "ARSON", year, 3, 3)]
    rows += [("complaints", 75, "ROBBERY", 2026, 3, 160),
             ("complaints", 1, "ROBBERY", 2026, 3, 22),
             ("complaints", 5, "ARSON", 2026, 3, 12)]
    counts = pd.DataFrame(rows, columns=["dataset", "precinct", "offense",
                                         "year", "quarter", "count"])
    alerts = build_alerts(counts)
    assert alerts["precinct"].tolist() == [75]          # arson skipped: too small
    assert "+60%" in alerts["sentence"].iloc[0]


def test_aggregate_counts_by_quarter():
    df = pd.DataFrame({"arrest_date": ["01/15/2026", "02/01/2026", "07/04/2026"],
                       "arrest_precinct": ["75", "75", "75"],
                       "ofns_desc": ["ROBBERY", "ROBBERY", "ROBBERY"]})
    out = aggregate(df, "arrests")
    assert out.set_index("quarter")["count"].to_dict() == {1: 2, 3: 1}


def test_daily_metrics_flows_and_readmission():
    snaps = pd.DataFrame([
        ("A", "2026-01-01", "2026-01-10"), ("B", "2025-12-01", "2026-01-10"),
        ("C", "2024-12-01", "2026-01-10"),
        ("B", "2025-12-01", "2026-01-11"), ("C", "2024-12-01", "2026-01-11"),
        ("D", "2026-01-11", "2026-01-11"),
        ("C", "2024-12-01", "2026-01-13"), ("D", "2026-01-11", "2026-01-13"),
        ("A", "2026-01-12", "2026-01-13"),
    ], columns=["inmateid", "admitted_dt", "snapshot_date"])
    m = daily_metrics(snaps).set_index("date")
    assert m.loc["2026-01-11", "admissions"] == 1     # D came in
    assert m.loc["2026-01-11", "discharges"] == 1     # A left
    assert bool(m.loc["2026-01-11", "flows_exact"])
    assert m.loc["2026-01-13", "readmissions"] == 1   # A came back
    assert not bool(m.loc["2026-01-13", "flows_exact"])  # a day was missed
    assert m.loc["2026-01-10", "held_over_1_year"] == 1  # C, held since 2024


def test_small_counts_are_hidden():
    t = suppress_small(pd.DataFrame({"n": [0, 3, 10, 250]}), ["n"])
    assert t["n"].tolist() == [0, "<10", 10, 250]
