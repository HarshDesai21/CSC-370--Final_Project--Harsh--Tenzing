"""Every search method against brute force on small random MCLP instances."""
from itertools import combinations

import numpy as np
import pytest

from emc.methods import genetic, greedy, hill_climbing, simulated_annealing, solve_ilp
from emc.methods.genetic import repair
from emc.model.coverage import (Objective, coverage_matrix, covered_demand, fairness_penalized,
                                response_stats)


def instance(seed=1, n_sites=12, n_zones=40):
    rng = np.random.default_rng(seed)
    minutes = rng.uniform(0, 20, size=(n_sites, n_zones))
    w = rng.integers(1, 50, size=n_zones).astype(float)
    return coverage_matrix(minutes, 8), w, minutes


def brute_force(obj, p):
    return max(obj(list(c)) for c in combinations(range(obj.n_sites), p))


@pytest.mark.parametrize("p", [2, 4])
def test_local_search_reaches_optimum_on_small_instance(p):
    a, w, _ = instance()
    best = brute_force(Objective(a, w), p)
    assert hill_climbing(a, w, p, restarts=10, seed=0)[1] == pytest.approx(best)
    assert simulated_annealing(a, w, p, iters=4000, seed=0)[1] == pytest.approx(best)
    assert genetic(a, w, p, pop_size=30, generations=60, seed=0)[1] == pytest.approx(best)
    assert greedy(a, w, p)[1] <= best + 1e-12


def test_ilp_matches_brute_force():
    a, w, _ = instance(seed=3)
    for p in (1, 3):
        sel, score = solve_ilp(a, w, p, time_limit=30)
        assert len(sel) == p
        assert score == pytest.approx(brute_force(Objective(a, w), p))


def test_ilp_min_level_constraint_and_infeasible():
    # zone 0 (group A) is only reachable from site 0, the big group B zones from site 1
    a = np.array([[1, 0], [0, 1], [0, 1]], bool)
    w = np.array([1.0, 10.0, 10.0])
    groups = np.array(["A", "B", "B"], dtype=object)
    assert solve_ilp(a, w, 1)[0] == [1]
    assert solve_ilp(a, w, 1, groups=groups, min_level=0.5)[0] == []        # can't serve both
    sel, score = solve_ilp(a, w, 2, groups=groups, min_level=1.0)
    assert sel == [0, 1] and score == 1.0


def test_fairness_objective_prefers_the_neglected_group():
    a = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]], bool)
    w = np.array([10.0, 9.0, 1.0])
    groups = np.array(["busy", "busy", "quiet"], dtype=object)
    plain = greedy(a, w, 2)[0]
    fair_obj = Objective(a, w, groups=groups, lam=1.0, min_level=0.5)
    fair = greedy(a, w, 2, objective=fair_obj)[0]
    assert set(plain) == {0, 1}
    assert 2 in fair
    assert fair_obj([0, 2]) == pytest.approx(fairness_penalized([0, 2], a, w, groups, lam=1.0, min_level=0.5))


def test_incremental_scores_match_direct():
    a, w, _ = instance(seed=5)
    groups = np.array(list("ABCD") * 10, dtype=object)
    obj = Objective(a, w, groups=groups, lam=0.7, min_level=0.9)
    sel = [0, 3, 7]
    counts = obj.counts(sel)
    swaps = obj.swap_scores(counts, 3)
    for k in (1, 5, 11):
        direct = obj([0, k, 7])
        assert swaps[k] == pytest.approx(direct)
        assert obj.swap_score(counts, 3, k) == pytest.approx(direct)


def test_greedy_restricted_to_allowed_sites():
    a, w, _ = instance()
    sel, _ = greedy(a, w, 3, allowed=[2, 4, 6, 8])
    assert set(sel) <= {2, 4, 6, 8}


def test_repair_always_gives_p_distinct():
    rng = np.random.default_rng(0)
    for ind in ([1, 1, 2], [0, 1, 2, 3, 4, 5], []):
        r = repair(ind, 4, 10, rng)
        assert len(set(r)) == 4 and r.max() < 10


def test_response_stats():
    minutes = np.array([[1.0, 5.0, 9.0], [4.0, 2.0, 3.0]])
    w = np.array([1.0, 1.0, 8.0])
    s = response_stats([0, 1], minutes, w)        # nearest: 1, 2, 3
    assert s["mean_min"] == pytest.approx((1 + 2 + 24) / 10) and s["p90_min"] == 3.0
    assert covered_demand([1], coverage_matrix(minutes, 3), w) == 0.9    # zone 0 is 4 min away


def test_runner_runs_every_method():
    from emc.methods.runner import METHODS, run_method

    a, w, _ = instance()
    obj = Objective(a, w)
    tiny = {"hc_restarts": 2, "sa_iters": 300, "sa_t0": 0.01, "ga_pop": 10,
            "ga_generations": 5, "ga_mutation": 0.1, "ilp_time_limit": 10}
    for m in METHODS:
        r = run_method(m, obj, 3, settings=tiny)
        assert len(set(r["selected"])) == 3 and 0 < r["score"] <= 1
