"""Exact MCLP as an ILP (PuLP + CBC) for benchmarking.

max sum_i w_i y_i  s.t.  y_i <= sum_{j: a_ij} x_j,  sum_j x_j = p,  x, y binary.
"""


def solve_ilp(a, w, p, time_limit: int = 300):
    """TODO: build the model with pulp.LpProblem, solve with PULP_CBC_CMD(timeLimit=...)."""
    raise NotImplementedError
