"""Replay test-year calls in time order: dispatch the nearest free ambulance.

Report share of calls reached within 8 minutes and response time percentiles,
which captures busy-ambulance effects the static MCLP ignores.
"""


def replay(calls, sites, minutes, service_time_min: float = 45.0):
    """TODO: event loop over calls; track each unit's busy-until time; fall back to
    the nearest unit overall (or queue) when all units are busy."""
    raise NotImplementedError
