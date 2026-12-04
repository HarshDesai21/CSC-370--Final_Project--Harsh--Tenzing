"""Clean raw calls into one tidy table.

Output columns (target): call_id, received_time, lat, lon, priority, year, split ("train"/"test").
"""
import pandas as pd


def clean_calls(raw: pd.DataFrame, train_years, test_years) -> pd.DataFrame:
    """Return cleaned calls.

    TODO:
    - parse timestamps, drop rows without coordinates or outside the city boundary
    - keep medical calls only; dedupe so one incident = one row (SF has one row per unit)
    - add `year` and `split` columns from train_years / test_years
    """
    raise NotImplementedError
