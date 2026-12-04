# data/raw

Untouched downloads. Not committed (see .gitignore). Re-create with
`python scripts/01_download_data.py --city sf`.

Expected files:
- `sf_calls_2023_2025.csv`: SF Fire Dept Calls for Service, medical calls only (DataSF, Socrata id `nuek-vuh3`)
- `seattle_calls_2023_2025.csv`: Seattle Real Time Fire 911 Calls (data.seattle.gov, Socrata id `kzjm-xkqj`)

Confirm dataset ids and column names on the portals before the first full download.
