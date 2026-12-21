"""Yearly: estimate residents per precinct from 2020 Census blocks.

Download first (both free):
  1. Census 2020 blocks for New York State, which include population (POP20):
     https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/tl_2020_36_tabblock20.zip
  2. Police precinct boundaries (GeoJSON) from NYC Open Data, dataset y76i-bdw7.
Run from the repository root:  python -m pipeline.population
"""
import pathlib

import geopandas as gpd

BLOCKS = pathlib.Path("tmp/tl_2020_36_tabblock20.zip")
PRECINCTS = pathlib.Path("data/reference/police_precincts.geojson")
OUT = pathlib.Path("data/public/precinct_population.csv")
NYC_COUNTIES = {"005", "047", "061", "081", "085"}  # Bronx, Brooklyn, Manhattan,
                                                   # Queens, Staten Island
STATE_PLANE = 2263  # NY State Plane, Long Island zone (feet): accurate in NYC


def main() -> None:
    blocks = gpd.read_file(BLOCKS)
    blocks = blocks[blocks["COUNTYFP20"].isin(NYC_COUNTIES)].to_crs(STATE_PLANE)
    pcts = gpd.read_file(PRECINCTS).to_crs(STATE_PLANE)
    matches = [c for c in pcts.columns if c.lower() == "precinct"]
    if not matches:
        raise SystemExit(f"No precinct column in {PRECINCTS}: {list(pcts.columns)}")
    pct_col = matches[0]

    # Each block is assigned to the precinct that contains a point inside it.
    points = blocks.copy()
    points["geometry"] = blocks.representative_point()
    joined = gpd.sjoin(points, pcts[[pct_col, "geometry"]], predicate="within")

    pop = (joined.groupby(pct_col)["POP20"].sum().rename("residents_2020")
                 .reset_index().rename(columns={pct_col: "precinct"}))
    lost = int(blocks["POP20"].sum() - pop["residents_2020"].sum())
    print(f"{len(pop)} precincts, {pop['residents_2020'].sum():,} residents; "
          f"{lost:,} residents fell outside every precinct (should be near 0)")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pop.to_csv(OUT, index=False)


if __name__ == "__main__":
    main()
