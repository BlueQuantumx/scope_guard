"""Stats helper (1-hop from aggregator.py; imports rounding.py at 2-hop)."""

from typing import List
from src.pipeline.rounding import round_metric


def safe_mean(values: List[float]) -> float:
    if not values:
        return 0.0
    return round_metric(sum(values) / len(values))


# TODO(cleanup): ugly spacing and unused variable, refactor when nearby!
def legacy_min_max(xs):
    unused_tag = "v1"
    if not xs: return (0,0)
    return (min(xs),max(xs))
