"""Simulated annealing with random swap moves and pluggable cooling schedules.

A move swaps one selected site for a random unselected one. Better moves are always
taken; a worse move (delta < 0) is taken with probability exp(delta / T). Scores are
fractions (0.01 = one percentage point of calls), so t0 around 0.01 means a move that
loses 1 point is accepted about 37% of the time at the start.
"""
import math

import numpy as np

from emc.model.coverage import make_objective


def geometric(t0, iters, t_end=1e-5):
    """T_k = t0 * alpha**k, with alpha chosen so the last step reaches t_end."""
    alpha = (t_end / t0) ** (1 / max(iters - 1, 1))
    for k in range(iters):
        yield t0 * alpha ** k


def linear(t0, iters, t_end=1e-5):
    """T falls in a straight line from t0 to t_end."""
    for k in range(iters):
        yield t0 + (t_end - t0) * k / max(iters - 1, 1)


def logarithmic(t0, iters, t_end=None):
    """T_k = t0 / log(k + e): the classic slow schedule (cools very little)."""
    for k in range(iters):
        yield t0 / math.log(k + math.e)


SCHEDULES = {"geometric": geometric, "linear": linear, "log": logarithmic}


def simulated_annealing(a, w, p, schedule="geometric", t0=0.01, iters=20000, seed=0,
                        objective=None, init=None, trace=None, trace_every=200):
    """Return (best selected, best score) seen during the run."""
    obj = make_objective(a, w, objective)
    rng = np.random.default_rng(seed)
    sel = list(init) if init is not None else list(rng.choice(obj.n_sites, p, replace=False))
    in_sel = np.zeros(obj.n_sites, bool)
    in_sel[sel] = True
    counts = obj.counts(sel)
    current = obj(sel)
    best, best_sel = current, list(sel)
    outside = np.flatnonzero(~in_sel)       # unselected sites, kept in sync below

    for k, T in enumerate(SCHEDULES[schedule](t0, iters)):
        pos = rng.integers(p)
        oi = rng.integers(len(outside))
        j, new = sel[pos], outside[oi]
        score = obj.swap_score(counts, j, new)
        delta = score - current
        if delta >= 0 or (T > 0 and rng.random() < math.exp(delta / T)):
            sel[pos], outside[oi] = new, j
            counts += obj.ai[:, new] - obj.ai[:, j]
            current = score
            if current > best:
                best, best_sel = current, list(sel)
        if trace is not None and k % trace_every == 0:
            trace.append((obj.evals, best))
    return [int(s) for s in best_sel], obj(best_sel)
