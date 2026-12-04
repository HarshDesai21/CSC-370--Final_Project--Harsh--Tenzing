"""Toy instance checks for the coverage model and greedy."""
import numpy as np

from emc.methods.greedy import greedy
from emc.model.coverage import coverage_matrix, covered_demand


def toy():
    # 3 sites x 4 zones, minutes
    minutes = np.array([[2, 9, 9, 9],
                        [9, 3, 4, 9],
                        [9, 9, 9, 5]])
    return coverage_matrix(minutes, 8), np.array([1.0, 2.0, 3.0, 4.0])


def test_covered_demand():
    a, w = toy()
    assert covered_demand([1], a, w) == 0.5


def test_greedy_p2():
    a, w = toy()
    sel, score = greedy(a, w, 2)
    assert set(sel) == {1, 2} and score == 0.9
