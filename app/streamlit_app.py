"""Interactive explorer. Streamlit Community Cloud runs this file."""
import pathlib

import pandas as pd
import streamlit as st

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "public"
st.set_page_config(page_title="NYC Justice Data Monitor", layout="wide")


@st.cache_data(ttl=3600)  # re-read the files at most once an hour
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name)


st.title("NYC Justice Data Monitor: explorer")
counts = load("precinct_quarter.csv")
dataset = st.radio("Data", ["complaints", "arrests"], horizontal=True)
precinct = st.selectbox("Precinct", sorted(counts["precinct"].unique()))
offenses = sorted(counts.loc[counts["dataset"] == dataset, "offense"].unique())
picked = st.multiselect("Offenses (empty = all)", offenses)

mine = counts[(counts["dataset"] == dataset) & (counts["precinct"] == precinct)]
if picked:
    mine = mine[mine["offense"].isin(picked)]
mine = mine.assign(quarter_start=pd.PeriodIndex.from_fields(
    year=mine["year"], quarter=mine["quarter"], freq="Q").to_timestamp())
trend = mine.groupby("quarter_start")["count"].sum()
st.line_chart(trend)
st.dataframe(mine.sort_values(["year", "quarter"], ascending=False), hide_index=True)
st.caption("Source: NYC Open Data (NYPD). Counts are reports and arrests, not convictions.")
