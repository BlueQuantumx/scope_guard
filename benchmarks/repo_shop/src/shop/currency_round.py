"""Currency rounding helper (2-hop from pricing.py)."""


def round_currency(amount: float) -> float:
    # BUG: rounds to 1 decimal instead of 2 decimals
    return round(amount, 1)
