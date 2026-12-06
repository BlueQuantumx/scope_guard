"""Rounding utility (2-hop from aggregator.py)."""


def round_metric(val: float) -> float:
    # BUG: casts to int instead of rounding to 2 decimals
    return float(int(val))
