"""Download 911 medical calls from a Socrata open data portal (DataSF, data.seattle.gov).

Start here. Pull a small sample first (limit=1000), look at the columns in
notebooks/01_explore_calls.ipynb, then pull the full date range.
"""
import io
from pathlib import Path

import pandas as pd
import requests

from emc.config import RAW


def socrata_url(domain: str, dataset_id: str) -> str:
    return f"https://{domain}/resource/{dataset_id}.csv"


def download_calls(domain: str, dataset_id: str, start: str, end: str,
                   where_extra: str = "", limit: int = 1000,
                   out_name: str = "calls_sample.csv") -> Path:
    """Download calls between `start` and `end` (ISO dates) and save to data/raw/.

    TODO:
    - confirm the timestamp column name (SF: `received_dttm`) and the call type
      column used to keep medical calls only (SF: `call_type_group` / `call_type`)
    - page with $limit/$offset (Socrata caps one request) until no rows come back
    - optional: use an app token in a SOCRATA_APP_TOKEN env var to avoid throttling
    """
    where = f"received_dttm between '{start}' and '{end}'"
    if where_extra:
        where += f" AND {where_extra}"
    params = {"$where": where, "$limit": limit}
    resp = requests.get(socrata_url(domain, dataset_id), params=params, timeout=120)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text))
    out = RAW / out_name
    df.to_csv(out, index=False)
    return out
