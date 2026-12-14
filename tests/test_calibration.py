"""Drive time -> response time calibration on made-up zones."""
import numpy as np
import pandas as pd
import pytest

from emc.model.calibration import (apply_response_model, calibration_table, fit_response_model,
                                   score_fit, weighted_median)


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
