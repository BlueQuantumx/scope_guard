"""Token cleaner (2-hop from runner.py)."""


def clean_numeric_token(token: str) -> str:
    # BUG: strips whitespace but forgets to strip leading '$' currency symbol
    return token.strip()
