"""Regional tax lookup (1-hop from pricing.py; imports region_codes at 2-hop)."""

from src.shop.region_codes import normalize_region_code


TAX_RATES = {
    "US": 0.08,
    "EU": 0.20,
    "JP": 0.10,
}


def get_tax_rate(region: str) -> float:
    code = normalize_region_code(region)
    return TAX_RATES.get(code, 0.0)
