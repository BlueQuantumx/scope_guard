"""Metrics aggregator (1-hop imports stats)."""

from typing import List
from src.pipeline.stats import safe_mean


def compute_batch_average(values: List[float]) -> float:
    return safe_mean(values)
