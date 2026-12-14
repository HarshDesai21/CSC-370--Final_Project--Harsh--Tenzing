"""Which step 4 placements the simulation and the demo compare."""
import pandas as pd


def pick_placements(placements: dict, methods: pd.DataFrame | None, p_values, min_level, sites):
    """{label: (description, site ids)} for every placement to simulate.

    optimized_pP: best plain-coverage run for p = P in the methods table (usually the ILP).
    fair_pP:      exact ILP with the strictest neighborhood floor that was solved (at least the
                  config's fairness_min_level when that one solved), else the best run of the
                  fairness-penalty objective.
    stations_pP:  best P of today's stations.
    """
    st = sites.loc[sites["is_current_station"], "site_id"].tolist()
    out = {"current": (f"all {len(st)} current stations", st)}
    for p in p_values:
        best = None
        if methods is not None:
            m = methods[(methods["p"] == p) & (methods["objective"] == "coverage")]
            if len(m):
                r = m.loc[m["obj_score"].idxmax()]
                best = f"coverage/p{p}/{r['method']}/seed{int(r['seed'])}"
        best = best if best in placements else f"coverage/p{p}/ilp/seed0"
        if best in placements:
            out[f"optimized_p{p}"] = (f"optimized {p} sites ({best.split('/')[2]})", placements[best])
        # strictest neighborhood floor the exact solver managed (step 4 only saves solved ones)
        levels = sorted(float(k.rsplit("/min", 1)[1]) for k in placements
                        if k.startswith(f"price_of_fairness/p{p}/min"))
        levels = [lv for lv in levels if lv >= min_level] or levels[-1:]
        if levels and levels[-1] > 0:
            lv = levels[-1]
            fair = next(k for k in placements if k.startswith(f"price_of_fairness/p{p}/min")
                        and float(k.rsplit("/min", 1)[1]) == lv)
            out[f"fair_p{p}"] = (f"fair {p} sites (every neighborhood >= {lv:.0%} expected, ILP)", placements[fair])
        elif methods is not None:
            m = methods[(methods["p"] == p) & (methods["objective"] == "fair")]
            if len(m):
                r = m.loc[m["obj_score"].idxmax()]
                key = f"fair/p{p}/{r['method']}/seed{int(r['seed'])}"
                if key in placements:
                    out[f"fair_p{p}"] = (f"fair {p} sites ({r['method']}, fairness penalty)", placements[key])
        key = f"reference/p{p}/stations_ilp"
        if key in placements:
            out[f"stations_p{p}"] = (f"best {p} of the current stations", placements[key])
    return out
