"""Greedy: add the site with the largest marginal gain in the objective, p times."""
import numpy as np

from emc.model.coverage import make_objective


def greedy(a, w, p, objective=None, allowed=None, trace=None):
    """Return (selected, score).

    `allowed` optionally restricts the choice to some site indices
    (e.g. current stations only, as a real-world reference).
    """
    obj = make_objective(a, w, objective)
    mask = np.zeros(obj.n_sites, bool)
    mask[list(range(obj.n_sites)) if allowed is None else list(allowed)] = True
    if p > mask.sum():
        raise ValueError(f"p={p} but only {mask.sum()} allowed sites")
    selected, counts = [], np.zeros(obj.n_zones, dtype=np.int32)
    for _ in range(p):
        scores = obj.add_scores(counts)
        scores[~mask] = -np.inf
        best = int(np.argmax(scores))          # ties -> lowest index, so runs are reproducible
        selected.append(best)
        mask[best] = False
        counts += obj.ai[:, best]
        if trace is not None:
            trace.append((obj.evals, float(scores[best])))
    return selected, obj(selected)
