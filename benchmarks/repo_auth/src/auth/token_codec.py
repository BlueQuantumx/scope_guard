"""Token parser (1-hop from session.py; imports clock.py at 2-hop)."""

from src.auth.clock import is_expired


def is_token_valid(token: str, now_ts: int) -> bool:
    parts = token.split(":")
    if len(parts) != 2:
        return False
    user, exp_str = parts
    if not user:
        return False
    try:
        exp_ts = int(exp_str)
    except ValueError:
        return False
    return not is_expired(exp_ts, now_ts)
