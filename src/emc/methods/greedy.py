"""Greedy: add the site with the largest marginal coverage gain, p times."""
from emc.model.coverage import covered_demand


def greedy(a, w, p):
    selected = []
    for _ in range(p):
        best = max((j for j in range(a.shape[1]) if j not in selected),
                   key=lambda j: covered_demand(selected + [j], a, w))
        selected.append(best)
    return selected, covered_demand(selected, a, w)
