"""MCLP coverage matrix and objectives."""
import numpy as np


def coverage_matrix(minutes: np.ndarray, threshold: float = 8.0) -> np.ndarray:
    """a[zone, site] = True when the site reaches the zone within `threshold` minutes."""
    return (minutes <= threshold).T


def covered_demand(selected, a: np.ndarray, w: np.ndarray) -> float:
    """Fraction of demand weight `w` covered by at least one selected site."""
    covered = a[:, list(selected)].any(axis=1)
    return float(w[covered].sum() / w.sum())


def fairness_penalized(selected, a, w, groups, lam: float = 0.5) -> float:
    """Coverage minus lam * (gap between best and worst covered group).

    TODO: define `groups` (e.g. neighborhood or supervisor district per zone).
    """
    raise NotImplementedError
