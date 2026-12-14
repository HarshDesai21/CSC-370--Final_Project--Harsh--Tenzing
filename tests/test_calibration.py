"""Drive time -> response time calibration on made-up zones."""
import numpy as np
import pandas as pd
import pytest

from emc.model.calibration import (apply_response_model, calibration_table, delay_scenarios,
                                   fit_response_model, scenario_rows, score_fit, weighted_median)
from emc.model.coverage import covered_demand


def test_weighted_median():
    assert weighted_median([1, 2, 3], [1, 1, 1]) == 2
    assert weighted_median([1, 2, 3], [1, 1, 10]) == 3


def test_fit_recovers_delay_and_factor():
    rng = np.random.default_rng(0)
    drive = rng.uniform(0.5, 6, 300)
    real = 4.0 + 1.5 * drive + rng.normal(0, 0.3, 300)
    m = fit_response_model(drive, real, weights=rng.integers(20, 200, 300))
    assert abs(m["factor"] - 1.5) <= 0.1 and abs(m["delay"] - 4.0) < 0.3
    assert score_fit(m, drive, real)["mae"] < 0.4


def test_fit_ignores_a_few_wild_zones():
    drive = np.linspace(1, 5, 50)
    real = 3.0 + 1.2 * drive
    real[:3] = 60      # three zones with broken timestamps
    m = fit_response_model(drive, real)
    assert abs(m["delay"] - 3.0) < 0.2 and abs(m["factor"] - 1.2) < 0.06


def test_factor_never_below_one():
    drive = np.linspace(1, 5, 20)
    m = fit_response_model(drive, 5 + 0.5 * drive)
    assert m["factor"] == 1.0


def test_apply_keeps_unreachable():
    out = apply_response_model(np.array([[1.0, np.inf]]), 4.0, 2.0)
    assert out[0, 0] == 6.0 and np.isinf(out[0, 1])


def test_calibration_table_filters_small_zones():
    check = pd.DataFrame({"train_p3_calls": [5, 50, 50], "modeled_drive_min": [1, 2, np.inf],
                          "real_first_unit_med_min": [6, 7, 8]})
    t = calibration_table(check, "real_first_unit_med_min", min_calls=20)
    assert t.index.tolist() == [1]
    assert len(calibration_table(check, "missing_col")) == 0


def test_too_few_zones():
    with pytest.raises(ValueError):
        fit_response_model([1, 2], [5, 6])


def test_delay_scenarios_are_quantiles():
    d = delay_scenarios(np.arange(50.0), k=4)
    assert np.allclose(d, np.quantile(np.arange(50.0), [0.125, 0.375, 0.625, 0.875]))


def test_scenario_rows_expected_coverage():
    # 2 sites x 2 zones; zone 0 is 1 min from site 0, zone 1 is 3 min from site 1
    drive = np.array([[1.0, 9.0],
                      [9.0, 3.0]])
    delays = [2.0, 4.0, 6.0, 8.0]          # 4 equally likely delays, threshold 8
    a, zi, frac = scenario_rows(drive, delays, factor=1.0, threshold=8.0)
    w = np.array([10.0, 10.0])
    ww = w[zi] * frac
    assert np.allclose(np.bincount(zi, weights=frac), [1, 1])
    # zone 0 reached when delay <= 7 (3 of 4), zone 1 when delay <= 5 (2 of 4)
    assert np.isclose(covered_demand([0, 1], a, ww), (10 * 0.75 + 10 * 0.5) / 20)
    assert np.isclose(covered_demand([0], a, ww), 0.75 / 2)
    assert len(a) == 4                      # equal scenarios were merged (2 rows per zone)
