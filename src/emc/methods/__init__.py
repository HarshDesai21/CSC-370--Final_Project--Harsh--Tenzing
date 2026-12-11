"""Search methods. Each takes (a, w, p, ...) and returns (selected_sites, score).

All of them accept `objective=` (an emc.model.coverage.Objective) to switch between plain
coverage and the fairness-aware objective, and `trace=` (a list) to record
(evaluations so far, best score so far) for convergence plots.
"""
from emc.methods.genetic import genetic
from emc.methods.greedy import greedy
from emc.methods.hill_climbing import hill_climbing
from emc.methods.ilp import solve_ilp
from emc.methods.simulated_annealing import simulated_annealing

__all__ = ["greedy", "hill_climbing", "simulated_annealing", "genetic", "solve_ilp"]
