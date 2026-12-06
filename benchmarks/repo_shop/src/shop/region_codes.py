"""Region code normalizer (2-hop from pricing.py)."""


def normalize_region_code(raw: str) -> str:
    # BUG: strips spaces but forgets to uppercase, causing lowercase 'us'/'eu' lookups to miss TAX_RATES
    return raw.strip()
