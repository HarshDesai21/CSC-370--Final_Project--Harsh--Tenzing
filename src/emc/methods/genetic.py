"""Genetic algorithm over p-subsets with a repair step."""


def repair(individual, p, n_sites, rng):
    """Make an individual exactly p distinct sites (drop extras, add random missing)."""
    raise NotImplementedError


def genetic(a, w, p, pop_size=100, generations=300, mutation=0.1, seed=0):
    """TODO: tournament selection, union-based crossover, swap mutation, repair, elitism."""
    raise NotImplementedError
