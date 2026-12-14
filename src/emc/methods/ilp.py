"""Exact MCLP as an integer program, solved with HiGHS (scipy.optimize.milp).

    max  sum_i w_i y_i
    s.t. y_i <= sum_{j: a_ij} x_j        zone i counts as covered only if a chosen site reaches it
         sum_j x_j = p
         x binary, 0 <= y <= 1

y can stay continuous: once x is fixed, setting y_i = 1 for every covered zone is always
best (it raises the objective and only helps the group floors), so the relaxed y is
still exact, and HiGHS only has to branch on the site variables. This matters once each
zone is split into delay-scenario rows (thousands of y's).

With `groups` and `min_level`, every group (neighborhood) must also reach that coverage:
    sum_{i in g} w_i y_i >= min_level * sum_{i in g} w_i
This hard-constraint version gives the exact "price of fairness" to compare against the
penalty objective used by the local search methods. It can be infeasible for a large
min_level and small p; then the function returns ([], nan).

We use scipy's HiGHS instead of PuLP because PuLP 4 changed its API and no longer
ships the CBC solver, and scipy is already installed with the geo stack.
"""
import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp


def solve_ilp(a, w, p, time_limit: int = 300, groups=None, min_level=None, allowed=None,
              status_out=None):
    """Return (selected, coverage). `status_out`, if a dict, gets the solver status and MIP gap."""
    a = np.asarray(a, bool)
    w = np.asarray(w, float)
    n_zones, n_sites = a.shape
    # zones with no calls or no reachable site can never add to the objective
    site_ok = np.zeros(n_sites, bool)
    site_ok[list(range(n_sites)) if allowed is None else list(allowed)] = True
    zones = np.flatnonzero((w > 0) & a[:, site_ok].any(axis=1))
    nz = len(zones)

    # variable order: x_0..x_{n_sites-1}, then y for each kept zone
    c = np.concatenate([np.zeros(n_sites), -w[zones]])
    cover = sparse.hstack([-sparse.csr_matrix(a[zones].astype(float)), sparse.eye(nz)])
    cons = [LinearConstraint(cover, -np.inf, 0),
            LinearConstraint(np.concatenate([np.ones(n_sites), np.zeros(nz)])[None, :], p, p)]

    if groups is not None and min_level:
        from emc.model.coverage import clean_groups

        groups = clean_groups(groups)
        rows, lbs = [], []
        for g in sorted(set(groups) - {None}):
            total = w[groups == g].sum()
            if total > 0:
                rows.append(np.concatenate([np.zeros(n_sites), np.where(groups[zones] == g, w[zones], 0.0)]))
                lbs.append(min_level * total)
        if rows:
            cons.append(LinearConstraint(np.array(rows), np.array(lbs), np.inf))

    ub = np.concatenate([site_ok.astype(float), np.ones(nz)])
    integrality = np.concatenate([np.ones(n_sites), np.zeros(nz)])   # only x is integer
    res = milp(c, constraints=cons, integrality=integrality, bounds=Bounds(0, ub),
               options={"time_limit": time_limit})
    if status_out is not None:
        status_out.update(status=res.message, success=bool(res.success),
                          gap=getattr(res, "mip_gap", None))
    if res.x is None:
        return [], float("nan")
    selected = sorted(int(j) for j in np.flatnonzero(res.x[:n_sites] > 0.5))
    covered = a[:, selected].any(axis=1)
    return selected, float(w[covered].sum() / w.sum())
