"""MCLP coverage matrix, objectives and evaluation metrics.

Conventions used by every method:
    a[zone, site]  bool, site reaches zone within the coverage threshold
    w[zone]        demand weight (number of calls)
    selected       list of site indices (columns of a)

`Objective` is what the search methods optimize. It scores a placement either by plain
coverage (share of calls within 8 minutes) or by the fairness-aware version from the
proposal: coverage minus a penalty for every neighborhood below a minimum coverage level.
It also counts evaluations so we can compare methods on "placements evaluated".
"""
import numpy as np
import pandas as pd


def clean_groups(groups) -> np.ndarray:
    """Group labels as strings, with None/NaN (zones with no neighborhood) as None."""
    return np.array([None if pd.isna(g) else str(g) for g in groups], dtype=object)


def coverage_matrix(minutes: np.ndarray, threshold: float = 8.0) -> np.ndarray:
    """a[zone, site] = True when the site reaches the zone within `threshold` minutes."""
    return (minutes <= threshold).T


def covered_demand(selected, a: np.ndarray, w: np.ndarray) -> float:
    """Fraction of demand weight `w` covered by at least one selected site."""
    covered = a[:, list(selected)].any(axis=1)
    return float(w[covered].sum() / w.sum())


def group_coverage(selected, a, w, groups) -> dict:
    """Coverage within each group (e.g. neighborhood): {group: covered share of its calls}."""
    covered = a[:, list(selected)].any(axis=1)
    groups = clean_groups(groups)
    out = {}
    for g in sorted(set(groups) - {None}):
        m = groups == g
        if w[m].sum() > 0:
            out[g] = float(w[m & covered].sum() / w[m].sum())
    return out


def fairness_penalized(selected, a, w, groups, lam: float = 0.5, min_level: float = 0.8) -> float:
    """Coverage minus lam * sum over groups of max(0, min_level - group coverage)."""
    gc = np.array(list(group_coverage(selected, a, w, groups).values()))
    return covered_demand(selected, a, w) - lam * float(np.clip(min_level - gc, 0, None).sum())


def response_stats(selected, minutes: np.ndarray, w: np.ndarray) -> dict:
    """Call-weighted mean and 90th percentile of drive time to the nearest selected site.

    `minutes` is [site, zone] like the drive-time matrix.
    """
    t = minutes[list(selected), :].min(axis=0)
    ok = np.isfinite(t) & (w > 0)
    t, ww = t[ok], w[ok]
    order = np.argsort(t)
    cum = np.cumsum(ww[order]) / ww.sum()
    p90 = float(t[order][np.searchsorted(cum, 0.9)])
    return {"mean_min": float(np.average(t, weights=ww)), "p90_min": p90}


class Objective:
    """Fast scorer for placements, with incremental swap evaluation.

    lam = 0 gives plain coverage. lam > 0 adds the neighborhood penalty
    lam * sum_g max(0, min_level - coverage_g).
    """

    def __init__(self, a, w, groups=None, lam: float = 0.0, min_level: float = 0.8):
        self.a = np.asarray(a, dtype=bool)
        self.ai = self.a.astype(np.int32)
        self.w = np.asarray(w, dtype=float)
        self.W = self.w.sum()
        self.lam, self.min_level = lam, min_level
        self.n_zones, self.n_sites = self.a.shape
        self.evals = 0
        if lam > 0:
            if groups is None:
                raise ValueError("fairness objective needs groups")
            groups = clean_groups(groups)
            names = np.array(sorted(set(groups) - {None}), dtype=object)
            onehot = np.zeros((len(names), self.n_zones))
            for k, g in enumerate(names):
                onehot[k, groups == g] = 1.0
            self.Gw = onehot * self.w            # group x zone, weighted
            gw = self.Gw.sum(axis=1)
            self.Gw, self.gw = self.Gw[gw > 0], gw[gw > 0]
            self.group_names = names[gw > 0]

    # scoring -----------------------------------------------------------------
    def score_covered(self, covered: np.ndarray):
        """Score a covered vector (zones,) or a batch of them (zones, m)."""
        cov = self.w @ covered / self.W
        if self.lam > 0:
            gc = self.Gw @ covered
            gc = gc / (self.gw if gc.ndim == 1 else self.gw[:, None])
            cov = cov - self.lam * np.clip(self.min_level - gc, 0, None).sum(axis=0)
        return cov

    def __call__(self, selected) -> float:
        self.evals += 1
        return float(self.score_covered(self.a[:, list(selected)].any(axis=1)))

    def counts(self, selected) -> np.ndarray:
        """How many selected sites cover each zone."""
        return self.ai[:, list(selected)].sum(axis=1)

    def add_scores(self, counts: np.ndarray) -> np.ndarray:
        """Score of adding each site to the placement with these cover counts."""
        self.evals += self.n_sites
        return self.score_covered((counts[:, None] + self.ai) > 0)

    def swap_scores(self, counts: np.ndarray, out_site: int) -> np.ndarray:
        """Score of swapping `out_site` for every site k (index k of the result)."""
        return self.add_scores(counts - self.ai[:, out_site])

    def swap_score(self, counts: np.ndarray, out_site: int, in_site: int) -> float:
        """Score of one swap."""
        self.evals += 1
        return float(self.score_covered((counts - self.ai[:, out_site] + self.ai[:, in_site]) > 0))


def make_objective(a, w, objective=None):
    """Methods accept an Objective or nothing (plain coverage)."""
    return objective if objective is not None else Objective(a, w)
