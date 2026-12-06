"""CSV parser (1-hop from runner.py; imports cleaners.py at 2-hop)."""

from typing import List
from src.pipeline.cleaners import clean_numeric_token


def parse_csv_numbers(line: str) -> List[float]:
    result: List[float] = []
    for raw in line.split(","):
        cleaned = clean_numeric_token(raw)
        if cleaned:
            result.append(float(cleaned))
    return result
