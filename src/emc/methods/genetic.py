"""Genetic algorithm over p-subsets with a repair step.

- individual: array of p distinct site indices
- selection: tournament of size `tournament`
- crossover: keep the sites both parents share, fill the rest from the union at random
- mutation: with prob `mutation` per gene, move that ambulance to a random site
- repair: drop duplicates, then top up with random unused sites (always exactly p)
- elitism: the best `elite` individuals survive unchanged
"""
import numpy as np

from emc.model.coverage import make_objective


def repair(individual, p, n_sites, rng):
    """Make an individual exactly p distinct sites (drop extras, add random missing)."""
    ind = list(dict.fromkeys(int(s) for s in individual))  # dedupe, keep order
    if len(ind) > p:
        ind = list(rng.choice(ind, p, replace=False))
    if len(ind) < p:
        free = np.setdiff1d(np.arange(n_sites), ind)
        ind += list(rng.choice(free, p - len(ind), replace=False))
    return np.array(sorted(int(s) for s in ind))


def crossover(mom, dad, p, n_sites, rng):
    common = np.intersect1d(mom, dad)
    rest = np.setdiff1d(np.union1d(mom, dad), common)
    take = rng.choice(rest, min(p - len(common), len(rest)), replace=False) if len(rest) else []
    return repair(np.concatenate([common, take]), p, n_sites, rng)


def mutate(ind, rate, n_sites, rng):
    ind = ind.copy()
    for g in np.flatnonzero(rng.random(len(ind)) < rate):
        ind[g] = rng.integers(n_sites)
    return ind


def genetic(a, w, p, pop_size=100, generations=300, mutation=0.1, tournament=3, elite=2,
            seed=0, objective=None, init=None, trace=None):
    """Return (selected, score) of the best individual found."""
    obj = make_objective(a, w, objective)
    rng = np.random.default_rng(seed)
    n = obj.n_sites
    pop = [np.sort(rng.choice(n, p, replace=False)) for _ in range(pop_size)]
    if init is not None:
        pop[0] = np.sort(np.asarray(init))
    fit = np.array([obj(ind) for ind in pop])

    def pick():
        idx = rng.choice(pop_size, tournament, replace=False)
        return pop[idx[np.argmax(fit[idx])]]

    for _ in range(generations):
        order = np.argsort(-fit)
        children = [pop[i] for i in order[:elite]]
        while len(children) < pop_size:
            child = crossover(pick(), pick(), p, n, rng)
            children.append(repair(mutate(child, mutation, n, rng), p, n, rng))
        pop = children
        fit = np.concatenate([fit[order[:elite]], [obj(c) for c in pop[elite:]]])
        if trace is not None:
            trace.append((obj.evals, float(fit.max())))
    best = pop[int(np.argmax(fit))]
    return [int(s) for s in best], obj(best)
