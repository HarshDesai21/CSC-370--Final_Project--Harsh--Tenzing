"""Load a city config from configs/<city>.yaml and expose common paths."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW, INTERIM, PROCESSED, EXTERNAL = (DATA / d for d in ("raw", "interim", "processed", "external"))
RESULTS = ROOT / "results"


def load_config(city: str) -> dict:
    """Return the config dict for `city` (e.g. "sf", "seattle")."""
    with open(ROOT / "configs" / f"{city}.yaml") as f:
        return yaml.safe_load(f)
