# CSC-370--Final_Project--Harsh--Tenzing
# Every Minute Counts: Ambulance Placement as a Maximal Covering Location Problem

Machine Reasoning final project. Harsh Desai and Tenzing Dhendup Dorji.

We place `p` ambulances in San Francisco to maximize the share of medical 911 calls
reachable within 8 minutes of drive time, compare search methods (greedy, hill climbing,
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
python scripts/01_download_data.py --city sf     # step 1: raw calls
python scripts/02_build_demand.py  --city sf     # step 2: clean + grid demand zones
python scripts/03_build_travel_times.py --city sf  # step 3: OSMnx drive-time matrix
python scripts/04_run_methods.py   --city sf --p 20
python scripts/05_simulate.py      --city sf
```

Train (fit demand) on 2023-2024 calls, test on 2025 calls.

## Contributions and commit convention

This is a two-person project by **Harsh Desai** and **Tenzing Dhendup Dorji**.
Much of the work is done together through pair programming, with both of us at
one machine while only one person's account makes the commit.

**Any commit whose message contains the keyword `[PAIR]` was done together by
both teammates and should be credited equally to Harsh Desai and Tenzing
Dhendup Dorji, no matter whose account made the commit.** Commits without
`[PAIR]` were done by the author shown on the commit.

Example commit message:

```
[PAIR] Add grid demand zones for SF calls
```

To count commits per person, including paired ones:

```bash
git shortlog -sn                      # commits per account
git log --oneline --grep="\[PAIR\]"   # commits done together
```

## Status

- [ ] Data download and cleaning (next up)
- [ ] Demand zones and candidate sites
- [ ] Drive-time matrix
- [ ] Methods
- [ ] Simulation
- [ ] Seattle
- [ ] Map demo and report
