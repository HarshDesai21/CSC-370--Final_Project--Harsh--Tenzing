"""Turn modeled drive times into modeled response times, fitted on real SF calls.

Why: the 8-minute standard is a *response* time (call received -> unit on scene), but OSM
gives free-flow *drive* time. In SF the real first-unit time is about 5 minutes longer
than our drive time from the zone's home station, so scoring drive time against 8 minutes
makes almost every placement look perfect.

Model (one line, two numbers):

    response_min = delay + factor * drive_min

    delay   minutes before the wheels turn: call taking, dispatch, crew turnout
    factor  how much slower real driving is than OSM free-flow (traffic, hills, parking)

We fit (delay, factor) on train-year zones only: for each zone, its home station's drive
time vs. the zone's median real first-unit time for priority 3 calls. The fit minimizes
call-weighted absolute error (a median fit, so a few odd zones can't drag it), with
factor >= 1 since real driving isn't faster than free-flow. Test-year zones are only
used to report how well the fit carries over.
"""
import numpy as np
import pandas as pd


def weighted_median(x, w) -> float:
    """Median of x where each value counts w times."""
    x, w = np.asarray(x, float), np.asarray(w, float)
    order = np.argsort(x)
    cum = np.cumsum(w[order])
    return float(x[order][np.searchsorted(cum, 0.5 * cum[-1])])


def fit_response_model(drive, real, weights=None, factors=None) -> dict:
    """Fit real ~ delay + factor * drive by weighted least absolute error.

    For each factor on a grid, the best delay is the weighted median of
    (real - factor * drive); we keep the factor with the smallest weighted error.
    Returns {"delay", "factor", "mae", "n"}.
    """
    drive, real = np.asarray(drive, float), np.asarray(real, float)
    w = np.ones_like(drive) if weights is None else np.asarray(weights, float)
    ok = np.isfinite(drive) & np.isfinite(real) & (w > 0)
    drive, real, w = drive[ok], real[ok], w[ok]
    if len(drive) < 3:
        raise ValueError("need at least 3 zones with real times to calibrate")
    if factors is None:
        factors = np.round(np.arange(1.0, 3.0001, 0.05), 2)
    best = None
    for f in factors:
        d = weighted_median(real - f * drive, w)
        mae = float(np.average(np.abs(real - d - f * drive), weights=w))
        if best is None or mae < best["mae"] - 1e-12:
            best = {"delay": max(d, 0.0), "factor": float(f), "mae": mae, "n": int(len(drive))}
    return best


def apply_response_model(minutes: np.ndarray, delay: float, factor: float) -> np.ndarray:
    """Response minutes = delay + factor * drive minutes (inf stays inf)."""
    return delay + factor * np.asarray(minutes, float)


def score_fit(model: dict, drive, real, weights=None) -> dict:
    """Weighted mean absolute error and bias (real - predicted) of a fitted model."""
    drive, real = np.asarray(drive, float), np.asarray(real, float)
    w = np.ones_like(drive) if weights is None else np.asarray(weights, float)
    ok = np.isfinite(drive) & np.isfinite(real) & (w > 0)
    pred = apply_response_model(drive[ok], model["delay"], model["factor"])
    err = real[ok] - pred
    return {"mae": float(np.average(np.abs(err), weights=w[ok])),
            "bias": float(np.average(err, weights=w[ok])),
            "corr": float(np.corrcoef(pred, real[ok])[0, 1]) if ok.sum() > 2 else np.nan,
            "n": int(ok.sum())}


def calibration_table(check: pd.DataFrame, real_col: str, calls_col: str = "train_p3_calls",
                      min_calls: int = 20) -> pd.DataFrame:
    """Zones usable for fitting or checking: enough priority 3 calls and a real median time."""
    if real_col not in check:
        return check.iloc[:0]
    keep = (check[calls_col].fillna(0) >= min_calls) & check[real_col].notna()
    return check[keep & np.isfinite(check["modeled_drive_min"])]
