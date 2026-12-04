"""Simulated annealing with swap moves and pluggable cooling schedules."""


def geometric(t0, alpha=0.995):
    """Yield T_k = t0 * alpha**k."""
    t = t0
    while True:
        yield t
        t *= alpha


def simulated_annealing(a, w, p, schedule="geometric", t0=0.05, iters=20000, seed=0):
    """TODO: accept worse swaps with prob exp(delta / T); compare geometric, linear, log schedules."""
    raise NotImplementedError
