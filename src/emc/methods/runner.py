"""Run any method by name with shared settings, timing it and counting evaluations.

Used by scripts/04_run_methods.py so every method is run and logged the same way.
"""
import time

from emc.methods.genetic import genetic
from emc.methods.greedy import greedy
from emc.methods.hill_climbing import hill_climbing
from emc.methods.ilp import solve_ilp
from emc.methods.simulated_annealing import simulated_annealing

SETTINGS = {
    "full": {"hc_restarts": 20, "sa_iters": 50000, "sa_t0": 0.01,
             "ga_pop": 100, "ga_generations": 300, "ga_mutation": 0.1, "ilp_time_limit": 300},
    "quick": {"hc_restarts": 3, "sa_iters": 5000, "sa_t0": 0.01,
              "ga_pop": 30, "ga_generations": 50, "ga_mutation": 0.1, "ilp_time_limit": 60},
}
METHODS = ["greedy", "hill_climbing", "sa_geometric", "sa_linear", "sa_log", "genetic", "ilp"]
STOCHASTIC = {"hill_climbing", "sa_geometric", "sa_linear", "sa_log", "genetic"}


def run_method(name, obj, p, seed=0, settings="quick", trace=None, groups=None, min_level=None):
    """Return dict(selected, score, runtime_s, evals). `obj` is an emc Objective.

    For "ilp", `groups`/`min_level` turn on the hard per-neighborhood coverage constraint
    (the ILP always maximizes plain coverage; the penalty objective is for local search).
    """
    s = SETTINGS[settings] if isinstance(settings, str) else settings
    a, w = obj.a, obj.w
    e0, t0 = obj.evals, time.perf_counter()
    if name == "greedy":
        sel, score = greedy(a, w, p, objective=obj, trace=trace)
    elif name == "hill_climbing":
        sel, score = hill_climbing(a, w, p, restarts=s["hc_restarts"], seed=seed, objective=obj, trace=trace)
    elif name.startswith("sa_"):
        sel, score = simulated_annealing(a, w, p, schedule=name[3:], t0=s["sa_t0"], iters=s["sa_iters"],
                                         seed=seed, objective=obj, trace=trace)
    elif name == "genetic":
        sel, score = genetic(a, w, p, pop_size=s["ga_pop"], generations=s["ga_generations"],
                             mutation=s["ga_mutation"], seed=seed, objective=obj, trace=trace)
    elif name == "ilp":
        info = {}
        sel, _ = solve_ilp(a, w, p, time_limit=s["ilp_time_limit"], groups=groups,
                           min_level=min_level, status_out=info)
        score = obj(sel) if sel else float("nan")
    else:
        raise ValueError(f"unknown method {name}")
    return {"selected": [int(x) for x in sel], "score": float(score),
            "runtime_s": time.perf_counter() - t0, "evals": obj.evals - e0}
