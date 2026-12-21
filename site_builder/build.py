"""Build the public static site into _site/ from the files in data/public/.

Run from the repository root:  python -m site_builder.build
"""
import datetime as dt
import json
import pathlib
import shutil

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

DATA = pathlib.Path("data/public")
OUT = pathlib.Path("_site")
env = Environment(loader=FileSystemLoader("site_builder/templates"),
                  autoescape=select_autoescape())
MIN_RESIDENTS_FOR_RATES = 5_000   # tiny precincts (e.g. Central Park) get no rate


def line_spec(df: pd.DataFrame, x: str, y: str, title: str) -> str:
    """A small Vega-Lite line chart, drawn in the browser by vega-embed."""
    return json.dumps({
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "title": title, "width": "container", "height": 220,
        "data": {"values": df[[x, y]].to_dict("records")},
        "mark": {"type": "line", "point": True},
        "encoding": {"x": {"field": x, "type": "temporal", "title": None},
                     "y": {"field": y, "type": "quantitative", "title": None}},
    })


def render(name: str, path: pathlib.Path, **context) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    built = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    path.write_text(env.get_template(name).render(built=built, **context))


def precinct_pages(counts: pd.DataFrame, pop: pd.DataFrame | None) -> list[int]:
    counts = counts[counts["dataset"] == "complaints"].copy()
    counts["period"] = pd.PeriodIndex.from_fields(
        year=counts["year"], quarter=counts["quarter"], freq="Q").to_timestamp()
    residents = pop.set_index("precinct")["residents_2020"] if pop is not None else {}
    precincts = sorted(counts["precinct"].unique())
    for pct in precincts:
        mine = counts[counts["precinct"] == pct]
        trend = mine.groupby("period", as_index=False)["count"].sum()
        latest = mine[mine["period"] == mine["period"].max()]
        top = (latest.groupby("offense")["count"].sum()
                     .sort_values(ascending=False).head(10).reset_index())
        people = int(residents.get(pct, 0)) if len(residents) else 0
        rate = None
        if people >= MIN_RESIDENTS_FOR_RATES:
            yearly = mine[mine["period"] > mine["period"].max() - pd.DateOffset(months=12)]
            rate = round(yearly["count"].sum() / people * 100_000)
        render("precinct.html", OUT / "precinct" / f"{pct}.html", precinct=pct,
               chart=line_spec(trend.assign(period=trend["period"].dt.strftime("%Y-%m-%d")),
                               "period", "count", "Reported crimes per quarter"),
               top=top.to_dict("records"), residents=people, rate=rate,
               latest=f"{mine['period'].max().year} Q{mine['period'].max().quarter}")
    return [int(p) for p in precincts]


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "data").mkdir(parents=True)
    for f in DATA.glob("*.csv"):
        shutil.copy(f, OUT / "data" / f.name)  # downloads page

    counts_file, pop_file = DATA / "precinct_quarter.csv", DATA / "precinct_population.csv"
    pop = pd.read_csv(pop_file) if pop_file.exists() else None
    precincts = precinct_pages(pd.read_csv(counts_file), pop) if counts_file.exists() else []

    alerts_file = DATA / "alerts_latest.csv"
    alerts = pd.read_csv(alerts_file).to_dict("records") if alerts_file.exists() else []

    jail_file = DATA / "jail_daily.csv"
    jail_chart, jail_last = None, None
    if jail_file.exists():
        jail = pd.read_csv(jail_file)
        jail_chart = line_spec(jail, "date", "population", "People in NYC jails, by day")
        jail_last = jail.iloc[-1].to_dict()

    render("index.html", OUT / "index.html", precincts=precincts, alerts=alerts[:5],
           jail_last=jail_last)
    render("alerts.html", OUT / "alerts.html", alerts=alerts)
    render("jail.html", OUT / "jail.html", chart=jail_chart, last=jail_last)
    render("methods.html", OUT / "methods.html")
    render("downloads.html", OUT / "downloads.html",
           files=sorted(p.name for p in (OUT / "data").glob("*.csv")))
    print(f"Built {len(precincts)} precinct pages into {OUT}/")


if __name__ == "__main__":
    main()
