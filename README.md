# Every Minute Counts: Ambulance Placement as a Maximal Covering Location Problem

Machine Reasoning final project. Harsh Desai and Tenzing Dhendup Dorji.

We place `p` ambulances in San Francisco to maximize the share of medical 911 calls
reached within 8 minutes (call received to on scene), compare search methods (greedy, hill climbing,
simulated annealing, genetic algorithm) against an exact ILP benchmark, replay real calls
in a nearest-free-ambulance simulation, and check transfer to Seattle.

## Layout

```
configs/        city settings (bounding box, grid size, p, coverage threshold, years)
data/raw/       downloaded call data and station lists (not committed)
data/interim/   cleaned calls, drive-time matrices (not committed)
data/processed/ demand zones, candidate sites, coverage matrix (small files only)
data/external/  hand-made inputs, e.g. station coordinates CSV
notebooks/      exploration and figures (numbered, e.g. 01_explore_calls.ipynb)
src/emc/        project package
  data/         download, clean, grid demand zones, candidate sites
  model/        coverage matrix, objectives (coverage, fairness-penalized)
  methods/      greedy, hill climbing, simulated annealing, genetic, ILP
  simulation/   nearest-free-ambulance replay of test-year calls
  viz/          maps for the demo
scripts/        command-line entry points (run in order)
demo/           3D map demo (static page; data file made by scripts/06_build_demo.py)
tests/          small unit tests on toy instances
results/        figures and tables for the report
report/         final write-up
```

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

## Pipeline (run in order)

```bash
python scripts/01_download_data.py --city sf          # step 1: download + clean calls, station list (~5 min)
python scripts/02_build_demand.py  --city sf          # step 2: 500 m demand zones + candidate sites (seconds)
python scripts/03_build_travel_times.py --city sf     # step 3: OSMnx drive times + response-time calibration (first run downloads the map)
python scripts/04_run_methods.py   --city sf --quick --p 20   # step 4: quick check of every method (~1 min)
python scripts/04_run_methods.py   --city sf --seeds 5        # step 4: full comparison for all p in the config
python scripts/04_run_methods.py   --city sf --seeds 5 --threshold 10   # optional: 10-minute sensitivity run (files get _t10)
python scripts/05_simulate.py      --city sf                  # step 5: replay 2025 calls with busy ambulances (~1 min)
python scripts/06_build_demo.py    --city sf                  # step 6: data file for the 3D map demo
python -m http.server -d demo 8000                            # open http://localhost:8000 (or double-click demo/index.html)
```

Train (fit demand) on 2023-2024 calls, test on 2025 calls.

What each step makes:

| Step | Output | What it is |
|---|---|---|
| 2 | `data/processed/sf_zones.csv` | one row per 500 m cell with calls: train/test counts, day/night split, neighborhood |
| 2 | `data/processed/sf_candidates.csv` | 43 current stations (Fireboat HQ dropped) + one busy-zone site per 1 km block |
| 3 | `data/interim/sf_drive_minutes.npy` | `minutes[site, zone]`, free-flow drive time over the OSM road network |
| 3 | `data/interim/sf_response_minutes.npy` | `minutes[site, zone]` as response time with the median delay (step 4 mean/p90 times) |
| 3 | `data/interim/sf_delay_model.npz` | 20 delay scenarios from real calls + the fitted factor (step 4 coverage) |
| 3 | `results/tables/sf_drive_time_check.csv` | per zone: drive time from its home station, calibrated response time, real median first-unit and first-ambulance times |
| 3 | `results/tables/sf_response_calibration.csv` | fitted delay and factor, train/test error, modeled vs. real coverage of the current stations |
| 4 | `results/tables/sf_methods.csv` | every method x objective x p x seed: train/test coverage, worst neighborhood, p90 time, runtime, evaluations |
| 4 | `results/tables/sf_reference.csv` | current stations as the real-world reference |
| 4 | `results/tables/sf_price_of_fairness.csv` | exact ILP coverage when every neighborhood must reach 20-60% |
| 4 | `results/tables/sf_day_night.csv` | one fixed placement vs. separate day and night placements |
| 4 | `results/tables/sf_traces.csv`, `sf_placements.json` | convergence curves and chosen sites, for plots and the map demo |
| 5 | `results/tables/sf_simulation.csv` | per placement: static expected coverage vs. simulated coverage with busy ambulances, median/p90 response, how often the nearest ambulance was busy, utilization |
| 5 | `results/tables/sf_simulation_neighborhoods.csv` | simulated and static coverage per placement x neighborhood |
| 5 | `data/interim/sf_sim_calls.parquet` | every simulated 2025 call (which ambulance went, response time), used by step 6 |
| 6 | `demo/data/sf_demo.js` | everything the map demo shows, in one file |

Notes:
- Methods live in `src/emc/methods/`: greedy, hill climbing (steepest swap, random restarts),
  simulated annealing (geometric / linear / log cooling), genetic algorithm (repair keeps exactly
  p sites), and an exact ILP benchmark. The ILP uses scipy's HiGHS solver (`scipy.optimize.milp`),
  since PuLP 4 dropped its bundled CBC solver.
- Two objectives: plain coverage, and coverage minus a penalty for each neighborhood under 80%
  coverage (`fairness_lambda`, `fairness_min_level` in the config). The ILP instead uses a hard
  per-neighborhood minimum, which gives the exact price of fairness.
- Drive time vs. response time: OSM gives free-flow drive time, but the 8-minute standard is
  call received to on scene. Scoring raw drive time put every placement at 100% coverage (real
  SF first-unit times run about 5 minutes longer than our drive times). Step 3 therefore fits
  `response = delay + factor x drive` on 2023-2024 zones (median real first-unit time for
  priority 3 calls, weighted least absolute error, factor >= 1) and checks it on 2025 zones.
- Expected coverage: one median delay per zone still hides the spread (about a quarter of
  real priority 3 calls take over 8 minutes), so it called ~99% of the city covered. Step 3
  keeps 20 equally likely delays taken from the real 2023-2024 calls, and step 4 scores the
  expected share of calls reached within 8 minutes over those scenarios. Each (zone, scenario)
  becomes one more demand row, so every method and the ILP run unchanged. Check: step 3
  prints the current stations' expected coverage next to the real share of priority 3 calls
  reached in 8 minutes, for 2023-24 and for 2025.
- Other options: `coverage_model: median` (one median delay) or `--drive-only` in step 4
  (old drive-time numbers); `calibration_target: first_amb` fits to first-ambulance times.
  We fit to the first unit on purpose: it measures an idle vehicle driving from a nearby
  station, which is what a static placement assumes; ambulances being busy is what the step 5
  simulation is for.
- Fairness levels are lower than in the proposal (penalty floor 50%, price of fairness
  20-60%) because expected coverage tops out near 85% even with every candidate open. Exact
  solves with a floor are capped at 120 s each; the table keeps the status and MIP gap.
- `03_build_travel_times.py --reuse` skips the road network and only redoes the calibration.
- If OpenStreetMap can't be reached, `03_build_travel_times.py --straight-line` writes a rough
  crow-flies matrix so the later steps still run. Don't report numbers from it.
- Simulation (step 5): the static model assumes the nearest ambulance is always home. Step 5
  replays every 2025 call in time order; each call takes the nearest FREE ambulance, which
  then stays busy for the real time that call's ambulance was tied up (on scene -> available,
  `amb_busy_min` from step 1, median about an hour). Delays come from the same 20 scenarios as
  step 4. It compares today's stations, the optimized and fair placements, and the best p of
  today's stations, for every p in step 4. Simplifications: one ambulance per site
  (`--units-per-site 2` to try two), ambulances are back at their site the moment they free
  up, and nobody repositions idle ambulances.
- Reading the simulation: the static model is calibrated to the first unit on scene (engines
  included), while the simulation only has ambulances. So simulated numbers sit between the
  real 2025 first-unit share and the real first-ambulance share (both in
  `results/tables/sf_calls_by_year.csv`). Use it to compare placements with each other, and to
  see how much a small fleet loses once ambulances are busy.
- Station 51 (Presidio) isn't in the city facilities dataset, so step 1 adds it by hand
  (`EXTRA_STATIONS` in `src/emc/data/download.py`). Today's stations are therefore 44 sites
  (42 numbered stations + 49 + 51; the fireboat, 35, is excluded).
- Map demo (step 6): `demo/` is a static page (deck.gl + MapLibre from a CDN, no build step).
  It tells the story in chapters: where the calls are, today's stations, optimized and fair
  placements, a smaller fleet, and an animated replay of the busiest 2025 day. Arrow keys move
  between chapters, space plays the day. It needs internet for the libraries and the dark
  basemap (CARTO); without the basemap it still works on a plain dark background.
- `python -m pytest` runs the toy tests (no internet needed).

## Contributions and commit convention

Just the two of us on this one: Harsh Desai and Tenzing Dhendup Dorji. We did a lot of it
sitting together at one laptop, so a bunch of commits were made from one account even though
we both wrote that code.

So here's how we marked it: if a commit message has `[PAIR]` in it, we did it together and it
counts for both of us, Harsh and Tenzing, no matter whose account pushed it. Anything without
`[PAIR]` was done by whoever shows up as the author.

Example commit message:

```
[PAIR] Add grid demand zones for SF calls
```

## Status

- [x] Data download and cleaning (SF)
- [x] Demand zones and candidate sites
- [x] Drive-time matrix
- [x] Methods
- [x] Simulation
- [ ] Seattle
- [x] Map demo
- [ ] Report
