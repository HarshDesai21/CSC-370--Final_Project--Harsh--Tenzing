"""Nearest-free-ambulance replay on tiny hand-made cases."""
import numpy as np
import pandas as pd
import pytest

from emc.simulation.replay import assign_zones, replay, service_times, summarize_replay

# 2 sites x 2 zones: site 0 is next to zone 0, site 1 next to zone 1
DRIVE = np.array([[2.0, 9.0],
                  [9.0, 2.0]])


def test_nearest_free_ambulance_goes():
    res = replay([0, 100], [0, 1], [0, 1], DRIVE, delay=1.0, service_min=30)
    assert list(res["site"]) == [0, 1]
    assert np.allclose(res["response_min"], [3.0, 3.0])
    assert not res["nearest_busy"].any() and not (res["wait_min"] > 0).any()


def test_busy_nearest_sends_the_farther_one():
    # two calls in zone 0, one minute apart: the second gets the far ambulance
    res = replay([0, 1], [0, 0], [0, 1], DRIVE, delay=1.0, service_min=30)
    assert list(res["site"]) == [0, 1]
    assert res["response_min"][1] == pytest.approx(10.0)
    assert res["nearest_busy"][1]
    assert res["busy_units"][1] == 1


def test_everyone_busy_means_waiting():
    # one ambulance, busy until 0 + 3 (response) + 30 (service) = 33
    res = replay([0, 10], [0, 0], [0], DRIVE, delay=1.0, service_min=30)
    assert res["wait_min"][1] == pytest.approx(23.0)
    assert res["response_min"][1] == pytest.approx(26.0)
    assert res["busy_minutes"][0] == pytest.approx(66.0)


def test_waiting_picks_earliest_arrival():
    # both busy; unit at site 1 frees later but is close, unit at site 0 frees sooner but far
    res = replay([0, 0.5, 1.0], [0, 1, 0], [0, 1], np.array([[2.0, 2.0], [9.0, 2.0]]),
                 delay=0.0, service_min=[5, 30, 0])
    # unit 0 free at 7, unit 1 free at 32.5; call 3 in zone 0: unit 0 arrives at 9
    assert res["unit"][2] == 0 and res["wait_min"][2] == pytest.approx(6.0)


def test_unsorted_calls_rejected():
    with pytest.raises(ValueError):
        replay([5, 1], [0, 0], [0], DRIVE, delay=0, service_min=1)


def test_summary_numbers():
    res = replay([0, 100, 200, 300], [0, 1, 0, 1], [0, 1], DRIVE, delay=[1, 1, 10, 1], service_min=10)
    s = summarize_replay(res, threshold=8, period_min=300)
    assert s["calls"] == 4 and s["sim_cov"] == pytest.approx(0.75)
    assert s["utilization"] == pytest.approx((3 + 10 + 3 + 10 + 12 + 10 + 3 + 10) / 600)


def test_assign_zones_and_service_times():
    zones = pd.DataFrame({"row": [0, 1], "col": [0, 0]})
    calls = pd.DataFrame({"lat": [37.7001, 37.7060, 37.79], "lon": [-122.5299, -122.5299, -122.40]})
    assert list(assign_zones(calls, zones, 37.70, -122.53, 500)) == [0, 1, -1]
    rng = np.random.default_rng(0)
    busy, how = service_times(pd.DataFrame({"amb_busy_min": [np.nan] * 3}), rng, default_min=45)
    assert np.all(busy == 45) and "fixed" in how
    c = pd.DataFrame({"amb_busy_min": [60.0] * 150 + [20.0] * 150 + [np.nan, np.nan],
                      "transported": [True] * 150 + [False] * 150 + [True, False]})
    busy, how = service_times(c, rng)
    assert busy[-2] == 60 and busy[-1] == 20 and "real" in how
