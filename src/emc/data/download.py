"""Download 911 calls and station locations from a Socrata open data portal (DataSF).

Usage from scripts/01_download_data.py. Pull a sample first (--limit 1000), then the full range.
Set SOCRATA_APP_TOKEN in your environment to avoid throttling (optional, free at the portal).
"""
import io
import os
import re
import time
from pathlib import Path

import pandas as pd
import requests

from emc.config import EXTERNAL, RAW

PAGE = 50_000  # rows per request; Socrata handles this fine

# Unit-level columns we keep from nuek-vuh3 (SF). Everything else is dropped at download time.
SF_CALL_COLUMNS = [
    "incident_number", "call_number", "unit_id", "unit_type", "unit_sequence_in_call_dispatch",
    "call_type", "call_type_group", "original_priority", "final_priority",
    "received_dttm", "dispatch_dttm", "on_scene_dttm", "transport_dttm", "available_dttm",
    "call_final_disposition", "city", "station_area", "neighborhoods_analysis_boundaries",
    "case_location",
]


def socrata_url(domain: str, dataset_id: str, fmt: str = "csv") -> str:
    return f"https://{domain}/resource/{dataset_id}.{fmt}"


def _get(url: str, params: dict, tries: int = 4) -> requests.Response:
    headers = {}
    token = os.environ.get("SOCRATA_APP_TOKEN")
    if token:
        headers["X-App-Token"] = token
    for i in range(tries):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=300)
            resp.raise_for_status()
            return resp
        except requests.RequestException:
            if i == tries - 1:
                raise
            time.sleep(2 ** (i + 1))


def fetch_paged(domain: str, dataset_id: str, select: list[str] | None, where: str,
                limit: int | None = None, order: str = ":id") -> pd.DataFrame:
    """Return all rows matching `where`, paging with $limit/$offset. `limit` caps the total."""
    url = socrata_url(domain, dataset_id)
    frames, offset = [], 0
    while True:
        n = PAGE if limit is None else min(PAGE, limit - offset)
        if n <= 0:
            break
        params = {"$where": where, "$order": order, "$limit": n, "$offset": offset}
        if select:
            params["$select"] = ",".join(select)
        df = pd.read_csv(io.StringIO(_get(url, params).text), dtype=str)
        if df.empty:
            break
        frames.append(df)
        offset += len(df)
        print(f"  fetched {offset:,} rows", flush=True)
        if len(df) < n:
            break
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=select)


def download_calls(cfg: dict, start: str, end: str, limit: int | None = None,
                   out_name: str = "calls.csv") -> Path:
    """Download unit-level medical call rows received in [start, end) and save to data/raw/.

    `start`/`end` are ISO dates like "2023-01-01". Filtering on call type is done on the server
    so we only pull medical incidents.
    """
    c = cfg["columns"]
    types = ", ".join(f"'{t}'" for t in cfg["medical_call_types"])
    where = (f"{c['time']} >= '{start}' AND {c['time']} < '{end}' "
             f"AND {c['call_type']} in ({types})")
    select = SF_CALL_COLUMNS if cfg["city"] == "sf" else None
    df = fetch_paged(cfg["socrata_domain"], cfg["dataset_id"], select, where, limit=limit)
    out = RAW / out_name
    df.to_csv(out, index=False)
    return out


# Stations missing from the city facilities dataset. Station 51 is Building 218 on Lincoln
# Blvd at the Presidio Main Post (coordinates read off the map, good to ~100 m, well inside
# one 500 m zone). Without it the Presidio has no nearby candidate site at all.
EXTRA_STATIONS = [
    {"station_id": 51, "name": "Fire Station #51 (Presidio)", "address": "218 LINCOLN BLVD",
     "lat": 37.8016, "lon": -122.4554},
]


def download_sf_stations(cfg: dict, out_path: Path | None = None) -> Path:
    """Build data/external/sf_stations.csv (station_id, name, address, lat, lon) from DataSF.

    Keeps rows named "Fire Station #N" plus Station 49 (the ambulance deployment facility).
    Station 51 (Presidio) is on federal land and not in this dataset, so it is added from
    EXTRA_STATIONS below.
    """
    where = "department_name = 'Fire Department'"
    df = fetch_paged(cfg["socrata_domain"], cfg["stations_dataset_id"],
                     ["common_name", "address", "latitude", "longitude"], where)
    rows = []
    for _, r in df.iterrows():
        m = re.match(r"Fire Station #(\d+)", r["common_name"]) or re.match(r"Station (49)\b", r["common_name"])
        if m:
            rows.append({"station_id": int(m.group(1)), "name": r["common_name"].strip(),
                         "address": r["address"], "lat": float(r["latitude"]),
                         "lon": float(r["longitude"])})
    rows += [r for r in EXTRA_STATIONS if r["station_id"] not in {x["station_id"] for x in rows}]
    st = (pd.DataFrame(rows).sort_values(["station_id", "name"])
          .drop_duplicates("station_id").reset_index(drop=True))  # #7 is listed twice
    out = out_path or EXTERNAL / "sf_stations.csv"
    st.round({"lat": 6, "lon": 6}).to_csv(out, index=False)
    return out
