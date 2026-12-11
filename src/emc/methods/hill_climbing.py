"""Hill climbing with swap moves (one site out, one in) and random restarts.

Each step looks at every possible swap (p * (n - p) neighbors) and takes the best one
(steepest ascent). It stops at a local optimum and restarts from a fresh random
placement; the best local optimum over all restarts is returned.
"""
import numpy as np

from emc.model.coverage import make_objective


def _climb(obj, selected, trace, best_so_far):
    selected = list(selected)
    current = obj(selected)
    counts = obj.counts(selected)
    in_sel = np.zeros(obj.n_sites, bool)
    in_sel[selected] = True
    while True:
        best_gain, best_move = 1e-12, None
        for pos, j in enumerate(selected):
            scores = obj.swap_scores(counts, j)
            scores[in_sel] = -np.inf
            k = int(np.argmax(scores))
            if scores[k] - current > best_gain:
                best_gain, best_move = scores[k] - current, (pos, j, k)
        if best_move is None:
            return selected, current
        pos, j, k = best_move
        selected[pos] = k
        in_sel[j], in_sel[k] = False, True
        counts += obj.ai[:, k] - obj.ai[:, j]
        current += best_gain
        if trace is not None:
            trace.append((obj.evals, max(current, best_so_far)))


def hill_climbing(a, w, p, restarts: int = 10, seed: int = 0, objective=None, init=None, trace=None):
    """Return (selected, score). `init` optionally gives the first start (e.g. greedy)."""
    obj = make_objective(a, w, objective)
    rng = np.random.default_rng(seed)
    best_sel, best = None, -np.inf
    for r in range(restarts):
        start = init if (r == 0 and init is not None) else rng.choice(obj.n_sites, p, replace=False)
        sel, score = _climb(obj, start, trace, best)
        if score > best:
            best_sel, best = sel, score
    return [int(s) for s in best_sel], obj(best_sel)
