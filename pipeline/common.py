"""Shared helpers: talking to NYC Open Data (Socrata) safely."""
import os
import sys
import time

import requests

PORTAL = "https://data.cityofnewyork.us"
RETRY_STATUS = {429, 500, 502, 503, 504}


def app_token() -> str:
    """Read the Socrata app token from the environment, never from code."""
    token = os.environ.get("SOCRATA_APP_TOKEN", "").strip()
    if not token:
        sys.exit("SOCRATA_APP_TOKEN is not set. See section 6, step 4.")
    return token


def get(url: str, params: dict | None = None, timeout: int = 600) -> requests.Response:
    """GET with the app token, retrying slow or throttled requests 5 times."""
    headers = {"X-App-Token": app_token()}
    for attempt in range(1, 6):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=timeout)
        except requests.RequestException as err:
            print(f"Attempt {attempt}: network error {err}")
        else:
            if resp.status_code == 200:
                return resp
            print(f"Attempt {attempt}: HTTP {resp.status_code} from {url}")
            if resp.status_code not in RETRY_STATUS:
                resp.raise_for_status()
        time.sleep(30 * attempt)  # wait 30 s, 60 s, 90 s ...
    raise RuntimeError(f"Gave up on {url} after 5 attempts")


def source_updated_at(dataset_id: str) -> int | None:
    """Return when the publisher last changed the rows (Unix seconds), if known."""
    try:
        meta = get(f"{PORTAL}/api/views/{dataset_id}.json", timeout=60).json()
    except Exception as err:  # metadata is helpful but not essential
        print(f"Could not read metadata for {dataset_id}: {err}")
        return None
    value = meta.get("rowsUpdatedAt") or meta.get("dataUpdatedAt")
    return int(value) if value else None


def download_csv(dataset_id: str) -> bytes:
    """Download a whole dataset as CSV. Tries the SODA3 export, then SODA2."""
    try:
        resp = get(f"{PORTAL}/api/v3/views/{dataset_id}/export.csv")
        if resp.content.strip():
            return resp.content
    except Exception as err:
        print(f"SODA3 export failed ({err}); trying the SODA2 endpoint")
    resp = get(f"{PORTAL}/resource/{dataset_id}.csv", params={"$limit": 5_000_000})
    return resp.content


def download_to_file(dataset_id: str, path, chunk_mb: int = 8) -> None:
    """Stream a large dataset straight to disk so it never fills the memory."""
    url = f"{PORTAL}/api/v3/views/{dataset_id}/export.csv"
    headers = {"X-App-Token": app_token()}
    with requests.get(url, headers=headers, stream=True, timeout=3600) as resp:
        resp.raise_for_status()
        with open(path, "wb") as handle:
            for block in resp.iter_content(chunk_size=chunk_mb * 1024 * 1024):
                handle.write(block)
