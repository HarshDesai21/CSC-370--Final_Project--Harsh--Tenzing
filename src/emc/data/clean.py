"""Clean raw unit-level SF calls into one row per medical incident.

Output columns:
    call_id, received_time, lat, lon, priority, original_priority, call_type_group,
    year, split, station_area, neighborhood, n_units,
    first_unit_min, first_amb_min, transported
`first_unit_min` / `first_amb_min` are minutes from call received to the first unit /
first ambulance on scene (NaN if never recorded). They are the real-world baseline to
compare our 8-minute coverage numbers against.
"""
import numpy as np
import pandas as pd

AMBULANCE_UNITS = {"MEDIC", "PRIVATE", "BLS"}   # MEDIC = SFFD ALS ambulance, PRIVATE = contract ambulance
MAX_RESPONSE_MIN = 120                         # longer gaps are data errors, set to NaN


def parse_point(s: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse Socrata WKT 'POINT (lon lat)' into (lat, lon) floats."""
    xy = s.str.extract(r"POINT \(([-\d.]+) ([-\d.]+)\)")
    return xy[1].astype(float), xy[0].astype(float)


def _minutes(later: pd.Series, earlier: pd.Series) -> pd.Series:
    m = (later - earlier).dt.total_seconds() / 60
    return m.where((m >= 0) & (m <= MAX_RESPONSE_MIN))


def clean_calls(raw: pd.DataFrame, train_years, test_years, bbox: dict | None = None,
                verbose: bool = True) -> pd.DataFrame:
    """Return one cleaned row per incident, with year and train/test split."""
    log = (lambda *a: print(*a)) if verbose else (lambda *a: None)
    df = raw.copy()
    log(f"raw unit rows: {len(df):,}  incidents: {df['incident_number'].nunique():,}")

    for col in ["received_dttm", "dispatch_dttm", "on_scene_dttm", "transport_dttm"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")
    df["lat"], df["lon"] = parse_point(df["case_location"].fillna(""))

    # per-unit response minutes, then aggregate per incident
    df["unit_min"] = _minutes(df["on_scene_dttm"], df["received_dttm"])
    df["amb_min"] = df["unit_min"].where(df["unit_type"].isin(AMBULANCE_UNITS))
    df["is_transport"] = df["call_final_disposition"].str.contains("Transport", na=False)
    df["seq"] = pd.to_numeric(df["unit_sequence_in_call_dispatch"], errors="coerce")

    df = df.sort_values(["incident_number", "seq"])
    agg = df.groupby("incident_number").agg(
        n_units=("unit_id", "size"),
        first_unit_min=("unit_min", "min"),
        first_amb_min=("amb_min", "min"),
        transported=("is_transport", "any"),
    )
    first = df.drop_duplicates("incident_number").set_index("incident_number")
    out = first[["received_dttm", "lat", "lon", "final_priority", "original_priority",
                 "call_type_group", "station_area", "neighborhoods_analysis_boundaries"]].join(agg)
    out = out.reset_index().rename(columns={
        "incident_number": "call_id", "received_dttm": "received_time",
        "final_priority": "priority", "neighborhoods_analysis_boundaries": "neighborhood"})

    n0 = len(out)
    out = out.dropna(subset=["received_time", "lat", "lon"])
    log(f"dropped {n0 - len(out):,} incidents missing time or coordinates")
    if bbox:
        inside = out["lat"].between(bbox["lat_min"], bbox["lat_max"]) & \
                 out["lon"].between(bbox["lon_min"], bbox["lon_max"])
        log(f"dropped {(~inside).sum():,} incidents outside the city box")
        out = out[inside]

    out["year"] = out["received_time"].dt.year
    years = set(train_years) | set(test_years)
    out = out[out["year"].isin(years)]
    out["split"] = np.where(out["year"].isin(test_years), "test", "train")
    out = out.sort_values("received_time").reset_index(drop=True)
    log(f"clean incidents: {len(out):,}")
    return out


def summarize(calls: pd.DataFrame) -> pd.DataFrame:
    """Per-year table used in the report: counts, priority mix, real response times."""
    g = calls.groupby("year")
    return pd.DataFrame({
        "incidents": g.size(),
        "split": g["split"].first(),
        "pct_life_threatening": g["call_type_group"].apply(
            lambda s: 100 * (s == "Potentially Life-Threatening").mean()).round(1),
        "pct_priority_3": g["priority"].apply(lambda s: 100 * (s == "3").mean()).round(1),
        "median_first_amb_min": g["first_amb_min"].median().round(2),
        "pct_amb_within_8min": g["first_amb_min"].apply(
            lambda s: 100 * (s.dropna() <= 8).mean()).round(1),
        "pct_p3_amb_within_8min": g.apply(
            lambda d: 100 * (d.loc[d["priority"] == "3", "first_amb_min"].dropna() <= 8).mean()).round(1),
        "pct_missing_amb_time": g["first_amb_min"].apply(lambda s: 100 * s.isna().mean()).round(1),
    })
