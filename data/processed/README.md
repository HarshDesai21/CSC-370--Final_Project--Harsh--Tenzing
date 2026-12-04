# data/processed

Model-ready inputs:
- `<city>_demand_zones.csv`: zone_id, lat, lon, train_calls, test_calls
- `<city>_candidates.csv`: site_id, lat, lon, is_current_station
- `<city>_coverage.npz`: boolean zone x site matrix (drive time <= threshold)

Ignored by default; un-ignore small CSVs in .gitignore if you want them in the repo.
