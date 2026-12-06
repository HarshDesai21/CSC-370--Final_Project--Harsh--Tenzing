# data/raw

Untouched downloads. Not committed (see .gitignore). Re-create with
`python scripts/01_download_data.py --city sf`.

Expected files:
- `sf_calls.csv`: SF Fire Dept and EMS Dispatched Calls for Service, `call_type = 'Medical Incident'`, 2023-2025, one row per responding unit (data.sf.gov, Socrata id `nuek-vuh3`, about 740k rows, 166 MB)
- `seattle_calls_2023_2025.csv`: Seattle Real Time Fire 911 Calls (data.seattle.gov, Socrata id `kzjm-xkqj`)

SF id and columns confirmed 2026-12-04. Seattle still to confirm.
