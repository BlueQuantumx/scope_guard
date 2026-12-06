"""Pipeline runner (1-hop imports parser)."""

from typing import List
from src.pipeline.parser import parse_csv_numbers


def sum_csv_line(line: str) -> float:
    nums: List[float] = parse_csv_numbers(line)
    return sum(nums)
