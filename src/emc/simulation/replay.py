"""Replay real test-year calls in time order and dispatch the nearest free ambulance.

The static model (steps 3-4) assumes the nearest ambulance is always at its station.
Here ambulances get busy: each call takes the closest FREE ambulance, which stays busy for
the real time that call's ambulance was tied up (patient care, transport, hospital
handoff). When every ambulance is busy the call waits for the one that can get there
first. So a placement that looks great on paper can lose coverage once two calls land
close together.

Response time of a call (same model as step 3):

    response = wait + delay + factor * drive(site of the ambulance, zone of the call)

    wait    minutes until an ambulance frees up (0 when one is free)
    delay   call taking + dispatch + turnout, drawn from the 20 real delay scenarios
    factor  fitted drive-time factor from step 3

Simplifications (say so in the report): one ambulance per site; an ambulance is back at
its own site the moment it frees up (no drive back from the hospital); the dispatcher
knows drive times exactly; no ambulance is moved around to fill gaps.
"""
import numpy as np


def replay(call_time, call_zone, sites, drive, *, delay, factor: float = 1.0,
           service_min, units_per_site: int = 1) -> dict:
    """Run the event loop over calls (already sorted by time).

    call_time   minutes since the start of the period, sorted ascending
    call_zone   zone index of each call (column of `drive`)
    sites       site indices (rows of `drive`) that get ambulances
    drive       drive minutes[site, zone] (free-flow, before the factor)
    delay       delay minutes per call (array) or one number
    service_min minutes the ambulance stays busy after reaching the call (array or number)

    Returns per-call arrays:
        unit, site        which ambulance went and where it is based
        response_min      wait + delay + factor * drive
        wait_min          minutes waiting because every ambulance was busy
        nearest_busy      True when the closest ambulance was busy and a farther one went
        busy_units        how many ambulances were busy when the call came in
    and `busy_minutes` per unit (for utilization).
    """
    call_time = np.asarray(call_time, float)
    call_zone = np.asarray(call_zone, int)
    n = len(call_time)
    if n and np.any(np.diff(call_time) < 0):
        raise ValueError("calls must be sorted by time")
    delay = np.broadcast_to(np.asarray(delay, float), (n,))
    service = np.broadcast_to(np.asarray(service_min, float), (n,))
    unit_site = np.repeat(np.asarray(list(sites), int), units_per_site)
    m = len(unit_site)
    if m == 0:
        raise ValueError("need at least one ambulance")
    travel = factor * np.asarray(drive, float)[unit_site, :]     # [unit, zone]

    free_at = np.zeros(m)
    busy_total = np.zeros(m)
    unit = np.empty(n, int)
    resp = np.empty(n)
    wait = np.zeros(n)
    nearest_busy = np.zeros(n, bool)
    busy_units = np.empty(n, int)
    for i in range(n):
        t, tr = call_time[i], travel[:, call_zone[i]]
        free = free_at <= t
        busy_units[i] = m - free.sum()
        if free.any():
            u = int(np.argmin(np.where(free, tr, np.inf)))
            nearest_busy[i] = tr[u] > tr.min()
            w = 0.0
        else:
            # everyone is busy: take the ambulance that can reach the call first
            arrive = free_at - t + tr
            u = int(np.argmin(arrive))
            w = free_at[u] - t
            nearest_busy[i] = True
        r = w + delay[i] + tr[u]
        if not np.isfinite(r):
            r = np.inf
        unit[i], resp[i], wait[i] = u, r, w
        busy = (r - w) + service[i] if np.isfinite(r) else service[i]
        free_at[u] = t + w + busy
        busy_total[u] += busy
    return {"unit": unit, "site": unit_site[unit], "response_min": resp, "wait_min": wait,
            "nearest_busy": nearest_busy, "busy_units": busy_units, "busy_minutes": busy_total,
            "n_units": m}


def summarize_replay(res: dict, threshold: float, period_min: float, weights=None) -> dict:
    """Headline numbers of one replay: share within the threshold, percentiles, busy effects."""
    r = res["response_min"]
    w = np.ones_like(r) if weights is None else np.asarray(weights, float)
    fin = np.isfinite(r)
    order = np.argsort(np.where(fin, r, np.inf))
    cum = np.cumsum(w[order]) / w.sum()
    pct = lambda q: float(r[order][min(np.searchsorted(cum, q), len(r) - 1)])
    return {
        "calls": int(len(r)),
        "sim_cov": float(w[r <= threshold].sum() / w.sum()),
        "mean_min": float(np.average(r[fin], weights=w[fin])) if fin.any() else np.nan,
        "median_min": pct(0.5),
        "p90_min": pct(0.9),
        "share_waited": float(w[res["wait_min"] > 0].sum() / w.sum()),
        "share_nearest_busy": float(w[res["nearest_busy"]].sum() / w.sum()),
        "mean_busy_units": float(res["busy_units"].mean()),
        "utilization": float(res["busy_minutes"].sum() / (res["n_units"] * period_min)),
    }


def assign_zones(calls, zones, lat0: float, lon0: float, cell_m: float) -> np.ndarray:
    """Zone index (row of the zones table) of each call, -1 if its cell has no zone."""
    import pandas as pd

    from emc.data.demand import to_xy

    x, y = to_xy(calls["lat"], calls["lon"], lat0, lon0)
    key = pd.DataFrame({"row": np.floor(y / cell_m).astype(int), "col": np.floor(x / cell_m).astype(int)})
    pos = pd.Series(np.arange(len(zones)), index=pd.MultiIndex.from_frame(zones[["row", "col"]]))
    idx = pos.reindex(pd.MultiIndex.from_frame(key)).to_numpy()
    return np.where(np.isnan(idx), -1, idx).astype(int)


def service_times(calls, rng, default_min: float = 60.0) -> tuple[np.ndarray, str]:
    """Busy minutes per call: the real ambulance busy time when known, otherwise a draw from
    real busy times of calls with the same transported flag. Falls back to `default_min`
    when the data has no busy times at all (downloads made before step 5)."""
    n = len(calls)
    if "amb_busy_min" not in calls or calls["amb_busy_min"].notna().sum() < 100:
        return np.full(n, float(default_min)), f"fixed {default_min:g} min (no real busy times; rerun step 1)"
    busy = calls["amb_busy_min"].to_numpy(float).copy()
    tr = calls["transported"].fillna(False).to_numpy(bool) if "transported" in calls else np.zeros(n, bool)
    for flag in (True, False):
        pool = busy[(tr == flag) & np.isfinite(busy)]
        if not len(pool):
            pool = busy[np.isfinite(busy)]
        miss = (tr == flag) & ~np.isfinite(busy)
        busy[miss] = rng.choice(pool, miss.sum())
    return busy, "real ambulance busy time per call"
