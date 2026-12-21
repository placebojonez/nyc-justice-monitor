"""Phase 3: find statistically significant hot spots (Getis-Ord Gi*) on a grid.

Used by the brief builder. Needs: geopandas, libpysal, esda.
"""
import geopandas as gpd
import numpy as np
from esda.getisord import G_Local
from libpysal.weights import Queen
from shapely.geometry import box

STATE_PLANE = 2263   # NY State Plane, Long Island zone, in feet
CELL_FT = 820        # about 250 metres; one or two city blocks


def make_grid(bounds, cell=CELL_FT) -> gpd.GeoDataFrame:
    xmin, ymin, xmax, ymax = bounds
    xs = np.arange(xmin, xmax + cell, cell)
    ys = np.arange(ymin, ymax + cell, cell)
    cells = [box(x, y, x + cell, y + cell) for x in xs for y in ys]
    return gpd.GeoDataFrame({"cell": range(len(cells))}, geometry=cells,
                            crs=STATE_PLANE)


def hot_spots(points, city_outline: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """points: a table with latitude/longitude columns, one row per incident."""
    pts = points.dropna(subset=["latitude", "longitude"])
    pts = gpd.GeoDataFrame(
        pts, geometry=gpd.points_from_xy(pts["longitude"].astype(float),
                                         pts["latitude"].astype(float)),
        crs=4326).to_crs(STATE_PLANE)
    outline = city_outline.to_crs(STATE_PLANE)
    grid = make_grid(outline.total_bounds)
    grid = grid[grid.intersects(outline.union_all())].reset_index(drop=True)

    hits = gpd.sjoin(pts[["geometry"]], grid, predicate="within")
    grid["incidents"] = hits.groupby("cell").size().reindex(grid["cell"]).fillna(0).to_numpy()

    w = Queen.from_dataframe(grid, use_index=False)
    w.transform = "B"
    g = G_Local(grid["incidents"].to_numpy(dtype=float), w, transform="B",
                star=True, permutations=999, seed=2026)
    grid["z"] = g.Zs
    grid["p"] = g.p_sim
    grid["hot_spot"] = (grid["z"] > 0) & (grid["p"] < 0.05)
    return grid
